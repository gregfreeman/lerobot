#!/usr/bin/env python3
"""Toggle the LED on the Koch leader arm's wrist_roll motor (ID 5, xl330-m077)."""

import argparse

from lerobot.motors.dynamixel.dynamixel import DynamixelMotorsBus
from lerobot.motors.motors_bus import Motor, MotorNormMode

PORT = "/dev/serial/by-id/usb-1a86_USB_Single_Serial_585A008467-if00"

parser = argparse.ArgumentParser()
parser.add_argument("state", choices=["on", "off"], help="Turn LED on or off")
args = parser.parse_args()

bus = DynamixelMotorsBus(
    port=PORT,
    motors={
        "shoulder_pan": Motor(1, "xl330-m077", MotorNormMode.RANGE_M100_100),
        "shoulder_lift": Motor(2, "xl330-m077", MotorNormMode.RANGE_M100_100),
        "elbow_flex": Motor(3, "xl330-m077", MotorNormMode.RANGE_M100_100),
        "wrist_flex": Motor(4, "xl330-m077", MotorNormMode.RANGE_M100_100),
        "wrist_roll": Motor(5, "xl330-m077", MotorNormMode.RANGE_M100_100),
        "gripper": Motor(6, "xl330-m077", MotorNormMode.RANGE_0_100),
    },
)

bus.connect()
for motor_name in bus.motors:
    bus.write("LED", motor_name, 1 if args.state == "on" else 0)
bus.disconnect()
print(f"wrist_roll LED: {args.state}")
