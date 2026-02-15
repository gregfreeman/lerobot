#!/usr/bin/env python
"""
Monitor all motor positions in real-time with NORMALIZED values.

Initializes via the real KochLeader/KochFollower.connect() — the same path as
lerobot-teleoperate — so any hardware state changes caused by configure() are
visible here too.

After connect, prints a diagnostics table comparing hardware registers to the
calibration file. Mismatches are flagged with WARNING.

Usage:
    # Leader arm
    python monitor_positions_normalized.py \\
        --teleop.type=koch_leader \\
        --teleop.port=/dev/serial/by-id/usb-1a86_USB_Single_Serial_585A008467-if00 \\
        --teleop.id=my_koch_leader_arm

    # Follower arm
    python monitor_positions_normalized.py \\
        --robot.type=koch_follower \\
        --robot.port=/dev/serial/by-id/usb-1a86_USB_Single_Serial_585A008492-if00 \\
        --robot.id=my_koch_follower_arm

Press Ctrl+C to exit.
"""

import argparse
import time

from lerobot.motors import MotorNormMode
from lerobot.robots.koch_follower import KochFollower
from lerobot.robots.koch_follower.config_koch_follower import KochFollowerConfig
from lerobot.teleoperators.koch_leader import KochLeader
from lerobot.teleoperators.koch_leader.config_koch_leader import KochLeaderConfig

# Expected Operating_Mode values (Dynamixel register values)
EXTENDED_POSITION = 4
CURRENT_POSITION = 5


def show_diagnostics(bus, calibration: dict) -> None:
    """Read hardware registers and compare to calibration file. Flag any mismatches."""
    print("\n" + "=" * 100)
    print("HARDWARE DIAGNOSTICS — hardware registers vs calibration file")
    print("=" * 100)

    hw_homing = bus.sync_read("Homing_Offset", normalize=False)
    hw_drive = bus.sync_read("Drive_Mode", normalize=False)
    hw_opmode = bus.sync_read("Operating_Mode", normalize=False)
    hw_min = bus.sync_read("Min_Position_Limit", normalize=False)
    hw_max = bus.sync_read("Max_Position_Limit", normalize=False)
    hw_pos = bus.sync_read("Present_Position", normalize=False)

    fmt = f"{'MOTOR':<15} | {'DRV hw/file':>12} | {'HOM_OFF hw/file':>18} | {'MIN hw/file':>14} | {'MAX hw/file':>14} | {'OP_MODE':>7} | {'POS_RAW':>8} | STATUS"
    print(fmt)
    print("-" * 115)

    any_warning = False
    for motor in bus.motors:
        calib = calibration.get(motor)
        if calib is None:
            print(f"{motor:<15} | NO CALIBRATION FILE ENTRY")
            continue

        drv_hw, drv_file = hw_drive[motor], calib.drive_mode
        hom_hw, hom_file = hw_homing[motor], calib.homing_offset
        min_hw, min_file = hw_min[motor], calib.range_min % 4096
        max_hw, max_file = hw_max[motor], calib.range_max % 4096
        op_hw = hw_opmode[motor]
        pos_raw = hw_pos[motor]

        expected_op = CURRENT_POSITION if motor == "gripper" else EXTENDED_POSITION

        warns = []
        if drv_hw != drv_file:
            warns.append("DRIVE_MODE")
        if hom_hw != hom_file:
            warns.append("HOMING_OFFSET")
        if min_hw != min_file:
            warns.append("MIN_LIMIT")
        if max_hw != max_file:
            warns.append("MAX_LIMIT")
        if op_hw != expected_op:
            warns.append(f"OP_MODE(hw={op_hw} want={expected_op})")

        status = ("WARNING: " + ", ".join(warns)) if warns else "OK"
        if warns:
            any_warning = True

        print(
            f"{motor:<15} | {str(drv_hw)+'/'+str(drv_file):>12} | {str(hom_hw)+'/'+str(hom_file):>18} | "
            f"{str(min_hw)+'/'+str(min_file):>14} | {str(max_hw)+'/'+str(max_file):>14} | "
            f"{op_hw:>7} | {pos_raw:>8} | {status}"
        )

    print("-" * 115)
    if any_warning:
        print("*** MISMATCHES DETECTED — hardware does not match calibration file ***")
    else:
        print("All registers match calibration file.")
    print("=" * 100 + "\n")


def parse_args():
    parser = argparse.ArgumentParser(description="Monitor normalized motor positions in real-time")
    parser.add_argument("--teleop.type", dest="teleop_type", default=None)
    parser.add_argument("--teleop.port", dest="teleop_port", default=None)
    parser.add_argument("--teleop.id", dest="teleop_id", default=None)
    parser.add_argument("--robot.type", dest="robot_type", default=None)
    parser.add_argument("--robot.port", dest="robot_port", default=None)
    parser.add_argument("--robot.id", dest="robot_id", default=None)
    return parser.parse_args()


def main():
    args = parse_args()

    if args.teleop_type and args.teleop_port and args.teleop_id:
        if args.teleop_type != "koch_leader":
            print(f"Error: only 'koch_leader' teleop is supported, got '{args.teleop_type}'")
            return
        config = KochLeaderConfig(port=args.teleop_port, id=args.teleop_id)
        device = KochLeader(config)
        device_name = f"koch_leader ({args.teleop_id})"

    elif args.robot_type and args.robot_port and args.robot_id:
        if args.robot_type != "koch_follower":
            print(f"Error: only 'koch_follower' robot is supported, got '{args.robot_type}'")
            return
        config = KochFollowerConfig(port=args.robot_port, id=args.robot_id)
        device = KochFollower(config)
        device_name = f"koch_follower ({args.robot_id})"

    else:
        print("Error: must specify either --teleop.type/port/id or --robot.type/port/id")
        return

    print(f"Device: {device_name}")
    print("Connecting (same init path as lerobot-teleoperate) ...")
    device.connect(calibrate=True)

    bus = device.bus
    calibration = device.calibration

    # Ensure torque is off for safe passive monitoring — KochFollower.configure()
    # uses a torque_disabled() context manager that re-enables torque on exit.
    bus.disable_torque()
    print("Torque disabled on all motors.")

    show_diagnostics(bus, calibration)

    motors = bus.motors
    print("Monitoring NORMALIZED motor positions (Ctrl+C to exit)")
    print("Values are in range [-100, 100] for joints and [0, 100] for gripper")
    print("=" * 80)
    print(f"{'MOTOR':<15} | {'NORMALIZED':>10} | {'RAW':>7} | {'RANGE':<20} | {'STATUS':<10}")
    print("-" * 80)

    try:
        while True:
            positions_norm = bus.sync_read("Present_Position", normalize=True)
            positions_raw = bus.sync_read("Present_Position", normalize=False)

            print(f"\033[{len(motors)}A", end="")

            for motor in motors:
                norm_val = positions_norm[motor]
                raw_val = positions_raw[motor]
                calib = calibration.get(motor)
                range_str = f"[{calib.range_min}, {calib.range_max}]" if calib else "N/A"

                motor_info = motors[motor]
                if motor_info.norm_mode == MotorNormMode.RANGE_0_100:
                    status = "MIN" if norm_val < 5 else ("MAX" if norm_val > 95 else "OK")
                else:
                    status = "MIN" if norm_val < -95 else ("MAX" if norm_val > 95 else "OK")

                print(f"{motor:<15} | {norm_val:>10.2f} | {raw_val:>7} | {range_str:<20} | {status:<10}")

            time.sleep(0.1)

    except KeyboardInterrupt:
        print("\n\nStopped.")

    device.disconnect()


if __name__ == "__main__":
    main()
