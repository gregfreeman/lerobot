#!/usr/bin/env python3
"""
Script to show all motors on a bus and their configuration.

Usage:
    python show_motor_config.py --port /dev/ttyUSB0 --type dynamixel
    python show_motor_config.py --port /dev/ttyACM0 --type feetech
    python show_motor_config.py --port /dev/ttyUSB0 --type dynamixel --baudrate 1000000
    python show_motor_config.py --port /dev/ttyUSB0 --scan  # Scan all baudrates
"""

import argparse
import sys


def scan_port(port: str, motor_type: str) -> dict[int, dict]:
    """Scan a port for motors at all supported baudrates."""
    if motor_type == "dynamixel":
        from lerobot.motors.dynamixel import DynamixelMotorsBus

        bus_class = DynamixelMotorsBus
    else:
        from lerobot.motors.feetech import FeetechMotorsBus

        bus_class = FeetechMotorsBus

    print(f"Scanning {port} for {motor_type} motors at all supported baudrates...")
    print("This may take a moment...\n")

    results = bus_class.scan_port(port)

    if not any(results.values()):
        print("No motors found at any baudrate.")
        return {}

    all_motors = {}
    for baudrate, motor_ids in results.items():
        if motor_ids:
            print(f"Baudrate {baudrate}: Found motors with IDs: {motor_ids}")
            for motor_id in motor_ids:
                all_motors[motor_id] = {"baudrate": baudrate}

    return all_motors


def get_motor_info(bus, motor_name: str, motor_type: str) -> dict:
    """Read all configuration info from a motor."""
    info = {}

    # Common registers to read
    common_registers = [
        "Model_Number",
        "ID",
        "Baud_Rate",
        "Torque_Enable",
        "Present_Position",
        "Present_Velocity",
        "Present_Temperature",
    ]

    # Dynamixel-specific registers
    dynamixel_registers = [
        "Firmware_Version",
        "Drive_Mode",
        "Operating_Mode",
        "Homing_Offset",
        "Temperature_Limit",
        "Max_Voltage_Limit",
        "Min_Voltage_Limit",
        "PWM_Limit",
        "Velocity_Limit",
        "Max_Position_Limit",
        "Min_Position_Limit",
        "Present_Current",
        "LED",
    ]

    # Feetech-specific registers
    feetech_registers = [
        "Firmware_Major_Version",
        "Firmware_Minor_Version",
        "Lock",
        "Min_Position_Limit",
        "Max_Position_Limit",
        "Present_Load",
        "Present_Voltage",
        "Acceleration",
    ]

    registers_to_read = common_registers.copy()
    if motor_type == "dynamixel":
        registers_to_read.extend(dynamixel_registers)
    else:
        registers_to_read.extend(feetech_registers)

    for reg in registers_to_read:
        try:
            # Read raw value (not normalized) for configuration display
            value = bus.read(reg, motor_name, normalize=False)
            info[reg] = value
        except Exception:
            # Register may not exist for this motor model
            pass

    return info


def format_baudrate(raw_value: int, motor_type: str) -> str:
    """Convert raw baudrate register value to actual baudrate."""
    if motor_type == "dynamixel":
        # Dynamixel baudrate mapping
        baudrate_map = {
            0: 9600,
            1: 57600,
            2: 115200,
            3: 1000000,
            4: 2000000,
            5: 3000000,
            6: 4000000,
        }
        return str(baudrate_map.get(raw_value, f"Unknown ({raw_value})"))
    else:
        # Feetech baudrate mapping
        baudrate_map = {
            0: 1000000,
            1: 500000,
            2: 250000,
            3: 128000,
            4: 115200,
            5: 76800,
            6: 57600,
            7: 38400,
        }
        return str(baudrate_map.get(raw_value, f"Unknown ({raw_value})"))


def format_operating_mode(value: int) -> str:
    """Format Dynamixel operating mode."""
    modes = {
        0: "Current Control",
        1: "Velocity Control",
        3: "Position Control",
        4: "Extended Position Control",
        5: "Current-based Position Control",
        16: "PWM Control",
    }
    return modes.get(value, f"Unknown ({value})")


def format_drive_mode(value: int) -> str:
    """Format drive mode."""
    direction = "Reverse" if value & 0x01 else "Normal"
    profile = "Time-based" if value & 0x04 else "Velocity-based"
    return f"{direction}, {profile} Profile (raw: {value})"


def print_motor_config(motor_name: str, motor_id: int, model: str, info: dict, motor_type: str):
    """Print formatted motor configuration."""
    print(f"\n{'=' * 60}")
    print(f"Motor: {motor_name}")
    print(f"{'=' * 60}")

    # Basic info
    print(f"  ID:              {motor_id}")
    print(f"  Model:           {model}")

    # Operating mode
    if "Operating_Mode" in info:
        print(f"  Mode:            {format_operating_mode(info['Operating_Mode'])}")

    # Drive mode (direction)
    if "Drive_Mode" in info:
        direction = "Reversed" if info["Drive_Mode"] & 0x01 else "Normal"
        print(f"  Drive Mode:      {direction} (raw: {info['Drive_Mode']})")

    # Homing offset
    if "Homing_Offset" in info:
        print(f"  Homing Offset:   {info['Homing_Offset']}")

    # Position limits
    min_pos = info.get("Min_Position_Limit", "?")
    max_pos = info.get("Max_Position_Limit", "?")
    print(f"  Position Range:  {min_pos} to {max_pos}")


def discover_motors(port: str, motor_type: str, baudrate: int) -> dict[int, int]:
    """Discover motors on the bus using broadcast ping."""
    from lerobot.motors.motors_bus import Motor, MotorNormMode

    if motor_type == "dynamixel":
        from lerobot.motors.dynamixel import DynamixelMotorsBus

        bus_class = DynamixelMotorsBus
    else:
        from lerobot.motors.feetech import FeetechMotorsBus

        bus_class = FeetechMotorsBus

    # Create a temporary bus with no motors to do discovery
    bus = bus_class(port=port, motors={})
    bus.connect(handshake=False)
    bus.set_baudrate(baudrate)

    try:
        # Use broadcast ping to find all motors
        found = bus.broadcast_ping()
        return found
    except Exception as e:
        print(f"Broadcast ping failed: {e}")
        print("Trying sequential ping for IDs 0-20...")
        found = {}
        for motor_id in range(21):
            try:
                # Create temp motor entry
                temp_name = f"probe_{motor_id}"
                bus.motors[temp_name] = Motor(id=motor_id, model="xl430-w250", norm_mode=MotorNormMode.DEGREES)
                model_num = bus.ping(temp_name)
                if model_num is not None:
                    found[motor_id] = model_num
                del bus.motors[temp_name]
            except Exception:
                if temp_name in bus.motors:
                    del bus.motors[temp_name]
        return found
    finally:
        bus.disconnect(disable_torque=False)


def get_model_name(model_number: int, motor_type: str) -> str:
    """Get motor model name from model number."""
    if motor_type == "dynamixel":
        from lerobot.motors.dynamixel.tables import MODEL_NUMBER_TABLE

        for name, num in MODEL_NUMBER_TABLE.items():
            if num == model_number:
                return name
        return f"Unknown ({model_number})"
    else:
        from lerobot.motors.feetech.tables import MODEL_NUMBER_TABLE

        for name, num in MODEL_NUMBER_TABLE.items():
            if num == model_number:
                return name
        return f"Unknown ({model_number})"


def main():
    parser = argparse.ArgumentParser(description="Show motor configuration for all motors on a bus")
    parser.add_argument("--port", "-p", required=True, help="Serial port (e.g., /dev/ttyUSB0)")
    parser.add_argument(
        "--type",
        "-t",
        choices=["dynamixel", "feetech"],
        default="dynamixel",
        help="Motor type (default: dynamixel)",
    )
    parser.add_argument("--baudrate", "-b", type=int, default=1000000, help="Baudrate (default: 1000000)")
    parser.add_argument("--scan", "-s", action="store_true", help="Scan all baudrates to find motors")

    args = parser.parse_args()

    if args.scan:
        scan_port(args.port, args.type)
        return

    print(f"Discovering motors on {args.port} at baudrate {args.baudrate}...")
    print(f"Motor type: {args.type}")
    print()

    # Discover motors
    found_motors = discover_motors(args.port, args.type, args.baudrate)

    if not found_motors:
        print("No motors found on the bus.")
        print("\nTry:")
        print(f"  - Different baudrate: python {sys.argv[0]} --port {args.port} --type {args.type} --baudrate 57600")
        print(f"  - Scan all baudrates: python {sys.argv[0]} --port {args.port} --type {args.type} --scan")
        return

    print(f"Found {len(found_motors)} motor(s): {list(found_motors.keys())}")

    # Now create a proper bus with the discovered motors
    from lerobot.motors.motors_bus import Motor, MotorNormMode

    if args.type == "dynamixel":
        from lerobot.motors.dynamixel import DynamixelMotorsBus

        bus_class = DynamixelMotorsBus
    else:
        from lerobot.motors.feetech import FeetechMotorsBus

        bus_class = FeetechMotorsBus

    # Build motor dict with discovered motors
    motors = {}
    for motor_id, model_number in found_motors.items():
        model_name = get_model_name(model_number, args.type)
        motor_name = f"motor_{motor_id}"
        motors[motor_name] = Motor(id=motor_id, model=model_name, norm_mode=MotorNormMode.DEGREES)

    # Connect and read configuration
    bus = bus_class(port=args.port, motors=motors)
    bus.connect(handshake=False)
    bus.set_baudrate(args.baudrate)

    try:
        for motor_name, motor in motors.items():
            info = get_motor_info(bus, motor_name, args.type)
            print_motor_config(motor_name, motor.id, motor.model, info, args.type)
    finally:
        bus.disconnect(disable_torque=False)


if __name__ == "__main__":
    main()
