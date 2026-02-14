#!/usr/bin/env python
"""
Monitor all motor positions in real-time with NORMALIZED values.

Shows positions as used by lerobot policies: -100 to 100 or 0 to 100 depending
on the motor's norm_mode setting.

Usage:
    # For leader arm (teleoperator):
    python monitor_positions_normalized.py \
        --teleop.type=koch_leader \
        --teleop.port=/dev/serial/by-id/usb-1a86_USB_Single_Serial_585A008467-if00 \
        --teleop.id=my_koch_leader_arm

    # For follower arm (robot):
    python monitor_positions_normalized.py \
        --robot.type=koch_follower \
        --robot.port=/dev/serial/by-id/usb-1a86_USB_Single_Serial_585A008492-if00 \
        --robot.id=my_koch_follower_arm

Press Ctrl+C to exit.
"""

import argparse
from pathlib import Path
import time

import draccus

from lerobot.motors import Motor, MotorCalibration, MotorNormMode
from lerobot.motors.dynamixel import DynamixelMotorsBus

MOTORS = {
    "shoulder_pan": Motor(1, "xl330-m077", MotorNormMode.RANGE_M100_100),
    "shoulder_lift": Motor(2, "xl330-m077", MotorNormMode.RANGE_M100_100),
    "elbow_flex": Motor(3, "xl330-m077", MotorNormMode.RANGE_M100_100),
    "wrist_flex": Motor(4, "xl330-m077", MotorNormMode.RANGE_M100_100),
    "wrist_roll": Motor(5, "xl330-m077", MotorNormMode.RANGE_M100_100),
    "gripper": Motor(6, "xl330-m077", MotorNormMode.RANGE_0_100),
}


def load_calibration(fpath: Path) -> dict[str, MotorCalibration]:
    """Load calibration from JSON file."""
    with open(fpath) as f, draccus.config_type("json"):
        return draccus.load(dict[str, MotorCalibration], f)


def get_calibration_path(device_category: str, device_type: str, device_id: str) -> Path:
    """Get calibration file path based on device type and id."""
    # device_category is either 'teleoperators' or 'robots'
    return Path.home() / ".cache/huggingface/lerobot/calibration" / device_category / device_type / f"{device_id}.json"


def parse_dotted_args():
    """Parse arguments in the dotted format like --teleop.type=koch_leader."""
    parser = argparse.ArgumentParser(description="Monitor normalized motor positions in real-time")

    # Teleoperator args
    parser.add_argument("--teleop.type", dest="teleop_type", type=str, default=None,
                        help="Teleoperator type (e.g., koch_leader)")
    parser.add_argument("--teleop.port", dest="teleop_port", type=str, default=None,
                        help="Serial port for the teleoperator")
    parser.add_argument("--teleop.id", dest="teleop_id", type=str, default=None,
                        help="Teleoperator ID for calibration lookup")

    # Robot args
    parser.add_argument("--robot.type", dest="robot_type", type=str, default=None,
                        help="Robot type (e.g., koch_follower)")
    parser.add_argument("--robot.port", dest="robot_port", type=str, default=None,
                        help="Serial port for the robot")
    parser.add_argument("--robot.id", dest="robot_id", type=str, default=None,
                        help="Robot ID for calibration lookup")

    return parser.parse_args()


def main():
    args = parse_dotted_args()

    # Determine if we're using teleop or robot config
    if args.teleop_type and args.teleop_port and args.teleop_id:
        port = args.teleop_port
        calibration_path = get_calibration_path("teleoperators", args.teleop_type, args.teleop_id)
        device_name = f"{args.teleop_type} ({args.teleop_id})"
    elif args.robot_type and args.robot_port and args.robot_id:
        port = args.robot_port
        calibration_path = get_calibration_path("robots", args.robot_type, args.robot_id)
        device_name = f"{args.robot_type} ({args.robot_id})"
    else:
        print("Error: Must specify either teleop or robot configuration")
        print("\nFor leader arm (teleoperator):")
        print("  --teleop.type=koch_leader --teleop.port=<PORT> --teleop.id=<ID>")
        print("\nFor follower arm (robot):")
        print("  --robot.type=koch_follower --robot.port=<PORT> --robot.id=<ID>")
        return

    # Load calibration
    if not calibration_path.exists():
        print(f"Error: Calibration file not found: {calibration_path}")
        print("Run calibration first using lerobot-calibrate")
        return

    calibration = load_calibration(calibration_path)
    print(f"Device: {device_name}")
    print(f"Port: {port}")
    print(f"Calibration: {calibration_path}")

    # Connect with calibration
    bus = DynamixelMotorsBus(port=port, motors=MOTORS, calibration=calibration)
    bus.connect(handshake=False)
    bus.set_baudrate(1000000)

    print("\nMonitoring NORMALIZED motor positions (Ctrl+C to exit)")
    print("Values are in range [-100, 100] for joints and [0, 100] for gripper")
    print("=" * 80)
    print(f"{'MOTOR':<15} | {'NORMALIZED':>10} | {'RAW':>7} | {'RANGE':<20} | {'STATUS':<10}")
    print("-" * 80)

    try:
        while True:
            # Read both normalized and raw positions
            positions_norm = bus.sync_read("Present_Position", normalize=True)
            positions_raw = bus.sync_read("Present_Position", normalize=False)

            # Move cursor up to overwrite
            print(f"\033[{len(MOTORS)}A", end="")

            for motor in MOTORS:
                norm_val = positions_norm[motor]
                raw_val = positions_raw[motor]
                calib = calibration[motor]
                range_str = f"[{calib.range_min}, {calib.range_max}]"

                # Determine status based on normalized value
                motor_info = MOTORS[motor]
                if motor_info.norm_mode == MotorNormMode.RANGE_0_100:
                    # Gripper: 0 to 100
                    if norm_val < 5:
                        status = "MIN"
                    elif norm_val > 95:
                        status = "MAX"
                    else:
                        status = "OK"
                else:
                    # Joints: -100 to 100
                    if norm_val < -95:
                        status = "MIN"
                    elif norm_val > 95:
                        status = "MAX"
                    else:
                        status = "OK"

                print(f"{motor:<15} | {norm_val:>10.2f} | {raw_val:>7} | {range_str:<20} | {status:<10}")

            time.sleep(0.1)

    except KeyboardInterrupt:
        print("\n\nStopped.")

    bus.disconnect()


if __name__ == "__main__":
    main()
