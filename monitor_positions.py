#!/usr/bin/env python
"""
Monitor all motor positions in real-time.

Usage:
    python monitor_positions.py --port=/dev/serial/by-id/usb-1a86_USB_Single_Serial_585A008467-if00

Press Ctrl+C to exit.
"""

import argparse

from lerobot.motors import Motor, MotorNormMode
from lerobot.motors.dynamixel import DynamixelMotorsBus
import time

DEFAULT_PORT = "/dev/serial/by-id/usb-1a86_USB_Single_Serial_585A008467-if00"

MOTORS = {
    "shoulder_pan": Motor(1, "xl330-m077", MotorNormMode.RANGE_M100_100),
    "shoulder_lift": Motor(2, "xl330-m077", MotorNormMode.RANGE_M100_100),
    "elbow_flex": Motor(3, "xl330-m077", MotorNormMode.RANGE_M100_100),
    "wrist_flex": Motor(4, "xl330-m077", MotorNormMode.RANGE_M100_100),
    "wrist_roll": Motor(5, "xl330-m077", MotorNormMode.RANGE_M100_100),
    "gripper": Motor(6, "xl330-m077", MotorNormMode.RANGE_0_100),
}


def main():
    parser = argparse.ArgumentParser(description="Monitor motor positions in real-time")
    parser.add_argument("--port", type=str, default=DEFAULT_PORT,
                        help="Serial port for the motor bus")
    args = parser.parse_args()

    bus = DynamixelMotorsBus(port=args.port, motors=MOTORS)
    bus.connect(handshake=False)
    bus.set_baudrate(1000000)

    print("Monitoring motor positions (Ctrl+C to exit)")
    print("=" * 65)
    print(f"{'MOTOR':<15} | {'POS':>7} | {'STATUS':<30}")
    print("-" * 65)

    try:
        while True:
            positions = bus.sync_read("Present_Position", normalize=False)

            # Move cursor up to overwrite
            print(f"\033[{len(MOTORS)}A", end="")

            for motor, pos in positions.items():
                if pos < 0:
                    status = "⚠️  NEGATIVE (multi-turn)"
                elif pos < 500:
                    status = "⚠️  Near 0 boundary"
                elif pos > 4095:
                    status = "⚠️  ABOVE 4095 (multi-turn)"
                elif pos > 3595:
                    status = "⚠️  Near 4095 boundary"
                else:
                    status = "✓ OK"

                print(f"{motor:<15} | {pos:>7} | {status:<30}")

            time.sleep(0.1)

    except KeyboardInterrupt:
        print("\n\nStopped.")

    bus.disconnect()


if __name__ == "__main__":
    main()
