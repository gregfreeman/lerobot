#!/usr/bin/env python3
"""
Fix multi-turn calibration wrap issues on Dynamixel motors.

When a Dynamixel motor is in Extended Position Mode, its Present_Position can
accumulate beyond 0-4095 across power cycles. If the motor has drifted by one
or more full turns (4096 steps), the Present_Position will be outside the
calibrated range, causing the normalized value to be stuck at -100 or +100.

This script:
  1. Reads the current motor positions from the bus
  2. Loads the calibration file
  3. Diagnoses which motors are wrapped (Present_Position outside range)
  4. Computes the needed homing_offset correction (+/- N*4096)
  5. Backs up the calibration file
  6. Applies the fix (with user confirmation)

The Dynamixel formula is:
    Present_Position = Actual_Position + Homing_Offset

So to shift Present_Position by -4096 we add +4096 to Homing_Offset, and vice versa.

Usage:
    python fix_multiturn_calibration.py \\
        --port /dev/serial/by-id/usb-1a86_USB_Single_Serial_585A008467-if00 \\
        --calibration ~/.cache/huggingface/lerobot/calibration/teleoperators/koch_leader/my_koch_leader_arm.json

    # Or for follower:
    python fix_multiturn_calibration.py \\
        --port /dev/serial/by-id/usb-SOME_FOLLOWER_PORT \\
        --calibration ~/.cache/huggingface/lerobot/calibration/robots/koch_follower/my_koch_follower_arm.json
"""

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

from lerobot.motors import Motor, MotorNormMode
from lerobot.motors.dynamixel import DynamixelMotorsBus

FULL_TURN = 4096


def load_calibration(fpath: Path) -> dict:
    with open(fpath) as f:
        return json.load(f)


def save_calibration(fpath: Path, calibration: dict) -> None:
    with open(fpath, "w") as f:
        json.dump(calibration, f, indent=4)
    print(f"Saved calibration to {fpath}")


def backup_calibration(fpath: Path) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = fpath.with_suffix(f".backup_{timestamp}.json")
    shutil.copy2(fpath, backup)
    return backup


def build_motors_from_calibration(calibration: dict) -> dict[str, Motor]:
    """Build a motors dict from calibration data for reading positions."""
    motors = {}
    for name, cal in calibration.items():
        motor_id = cal["id"]
        # Use xl330-m077 as default; the model doesn't affect raw position reads
        norm_mode = MotorNormMode.RANGE_0_100 if name == "gripper" else MotorNormMode.RANGE_M100_100
        motors[name] = Motor(motor_id, "xl330-m077", norm_mode)
    return motors


def diagnose(calibration: dict, positions: dict[str, int], margin: int = 100) -> tuple[list[dict], list[dict]]:
    """Identify motors whose Present_Position is outside calibrated range.

    Args:
        margin: The corrected position must land within [range_min - margin, range_max + margin]
            for the fix to be applied. Motors that are wrapped but whose corrected position
            would still be out of range (beyond the margin) are reported separately as skipped.

    Returns:
        (fixable, skipped) - two lists of issue dicts.
    """
    fixable = []
    skipped = []
    for name, cal in calibration.items():
        pos = positions[name]
        range_min = cal["range_min"]
        range_max = cal["range_max"]
        homing_offset = cal["homing_offset"]
        range_span = range_max - range_min
        mid = (range_min + range_max) / 2

        if range_min <= pos <= range_max:
            continue

        drive_mode = cal.get("drive_mode", 0)

        # How far off are we from the midpoint of the range?
        delta = pos - mid
        # How many full turns to correct
        turns = round(delta / FULL_TURN)
        if turns == 0:
            # Position is outside range but less than a full turn off.
            # This could be normal slight overshoot, but flag it anyway.
            distance = pos - range_max if pos > range_max else range_min - pos
            if distance > range_span * 0.5:
                turns = 1 if pos > range_max else -1
            else:
                continue

        # The expected position after unwrapping is always pos shifted back by N turns
        corrected_pos = pos - turns * FULL_TURN

        # The offset correction direction depends on drive_mode:
        #   Normal  (drive_mode=0): Present = Actual + Offset → decrease offset to decrease position
        #   Inverted(drive_mode=1): Present = Actual - Offset → increase offset to decrease position
        if drive_mode:
            correction = turns * FULL_TURN
        else:
            correction = -turns * FULL_TURN
        new_offset = homing_offset + correction

        entry = {
            "motor": name,
            "drive_mode": drive_mode,
            "current_pos": pos,
            "range_min": range_min,
            "range_max": range_max,
            "current_offset": homing_offset,
            "turns_off": turns,
            "correction": correction,
            "new_offset": new_offset,
            "corrected_pos": corrected_pos,
        }

        # Only include in fixable list if corrected position lands within range + margin
        if (range_min - margin) <= corrected_pos <= (range_max + margin):
            fixable.append(entry)
        else:
            skipped.append(entry)

    return fixable, skipped


def print_status(calibration: dict, positions: dict[str, int]) -> None:
    """Print a status table for all motors."""
    header = f"{'Motor':<16} {'Pos':>7} {'Range Min':>10} {'Range Max':>10} {'Offset':>8} {'Status':<20}"
    print(header)
    print("-" * len(header))
    for name, cal in calibration.items():
        pos = positions[name]
        rmin = cal["range_min"]
        rmax = cal["range_max"]
        offset = cal["homing_offset"]

        if pos < rmin:
            status = f"WRAPPED ({pos - rmin:+d})"
        elif pos > rmax:
            status = f"WRAPPED ({pos - rmax:+d})"
        else:
            pct = (pos - rmin) / (rmax - rmin) * 100 if rmax != rmin else 0
            status = f"OK ({pct:.0f}%)"

        print(f"{name:<16} {pos:>7} {rmin:>10} {rmax:>10} {offset:>8} {status:<20}")


def _print_issue(issue: dict) -> None:
    """Print details for a single motor issue."""
    name = issue["motor"]
    in_range = issue['range_min'] <= issue['corrected_pos'] <= issue['range_max']
    dm = "inverted" if issue.get("drive_mode") else "normal"
    print(f"  Motor: {name} (drive_mode: {dm})")
    print(f"    Current Position:    {issue['current_pos']}")
    print(f"    Calibrated Range:    [{issue['range_min']}, {issue['range_max']}]")
    print(f"    Turns Drifted:       {issue['turns_off']:+d} turn(s) ({issue['turns_off'] * FULL_TURN:+d} steps)")
    print(f"    Current Offset:      {issue['current_offset']}")
    print(f"    New Offset:          {issue['new_offset']} (correction: {issue['correction']:+d})")
    print(f"    Corrected Position:  {issue['corrected_pos']}")
    print(f"    In Range After Fix:  {'Yes' if in_range else 'No'}")
    print()


def print_diagnosis(fixable: list[dict], skipped: list[dict], margin: int) -> None:
    """Print detailed diagnosis for affected motors."""
    total = len(fixable) + len(skipped)
    print(f"\n{'='*60}")
    print(f"DIAGNOSIS: {total} motor(s) wrapped, {len(fixable)} fixable, {len(skipped)} skipped")
    print(f"{'='*60}")

    if fixable:
        print(f"\nWill fix ({len(fixable)}):")
        for issue in fixable:
            _print_issue(issue)

    if skipped:
        print(f"Skipped — corrected position outside range +/- {margin} margin ({len(skipped)}):")
        print("  (Move these joints closer to mid-range and retry, or recalibrate)\n")
        for issue in skipped:
            _print_issue(issue)


def main():
    parser = argparse.ArgumentParser(
        description="Fix multi-turn calibration wrap issues on Dynamixel motors",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--port", "-p", required=True,
        help="Serial port for the motor bus",
    )
    parser.add_argument(
        "--calibration", "-c", required=True,
        help="Path to the calibration JSON file",
    )
    parser.add_argument(
        "--baudrate", "-b", type=int, default=1000000,
        help="Baudrate (default: 1000000)",
    )
    parser.add_argument(
        "--margin", "-m", type=int, default=100,
        help="Only fix motors whose corrected position lands within range +/- this margin (default: 100)",
    )
    parser.add_argument(
        "--dry-run", "-n", action="store_true",
        help="Show diagnosis only, do not modify anything",
    )
    args = parser.parse_args()

    cal_path = Path(args.calibration).expanduser().resolve()
    if not cal_path.is_file():
        print(f"Error: Calibration file not found: {cal_path}")
        sys.exit(1)

    # Load calibration
    calibration = load_calibration(cal_path)
    print(f"Loaded calibration from {cal_path}")
    print(f"Motors: {list(calibration.keys())}\n")

    # Connect to motor bus and read positions
    motors = build_motors_from_calibration(calibration)
    bus = DynamixelMotorsBus(port=args.port, motors=motors)
    bus.connect(handshake=False)
    bus.set_baudrate(args.baudrate)

    try:
        # Check for hardware offset mismatches (e.g. from a previous bad fix)
        hw_offsets = bus.sync_read("Homing_Offset", normalize=False)
        mismatches = {}
        for name, cal in calibration.items():
            hw_val = hw_offsets[name]
            file_val = cal["homing_offset"]
            if hw_val != file_val:
                mismatches[name] = {"hardware": hw_val, "file": file_val}

        if mismatches:
            print("WARNING: Hardware offset does not match calibration file:")
            for name, vals in mismatches.items():
                print(f"  {name}: hardware={vals['hardware']}, file={vals['file']}")
            print()
            resp = input("Write file offsets to hardware before proceeding? [y/N]: ").strip().lower()
            if resp == "y":
                bus.disable_torque()
                for name, vals in mismatches.items():
                    print(f"  Restoring {name} Homing_Offset to {vals['file']}...")
                    bus.write("Homing_Offset", name, vals["file"])
                print()

        # Read raw positions (with homing offset applied by the motor firmware)
        positions = bus.sync_read("Present_Position", normalize=False)
    finally:
        bus.disconnect(disable_torque=False)

    # Show current status
    print("Current Motor Status:")
    print_status(calibration, positions)

    # Diagnose
    fixable, skipped = diagnose(calibration, positions, margin=args.margin)

    if not fixable and not skipped:
        print("\nAll motors are within their calibrated ranges. No fix needed.")
        sys.exit(0)

    print_diagnosis(fixable, skipped, margin=args.margin)

    if not fixable:
        print("No motors are fixable. Move joints closer to mid-range and retry, or recalibrate.")
        sys.exit(0)

    if args.dry_run:
        print("Dry run mode - no changes made.")
        sys.exit(0)

    # Prompt user for confirmation
    print("This will:")
    backup_name = cal_path.with_suffix(f".backup_*.json").name
    print(f"  1. Back up {cal_path.name} to {backup_name}")
    print(f"  2. Update homing_offset for: {', '.join(i['motor'] for i in fixable)}")
    print(f"  3. Write new homing_offset to the motor hardware")
    print()
    response = input("Apply fix? [y/N]: ").strip().lower()
    if response != "y":
        print("Aborted.")
        sys.exit(0)

    # Backup
    backup_path = backup_calibration(cal_path)
    print(f"Backup saved to {backup_path}")

    # Apply fix to calibration dict
    for issue in fixable:
        name = issue["motor"]
        calibration[name]["homing_offset"] = issue["new_offset"]

    # Save updated calibration file
    save_calibration(cal_path, calibration)

    # Write new offsets to motor hardware
    bus = DynamixelMotorsBus(port=args.port, motors=motors)
    bus.connect(handshake=False)
    bus.set_baudrate(args.baudrate)

    try:
        bus.disable_torque()
        for issue in fixable:
            name = issue["motor"]
            new_offset = issue["new_offset"]
            print(f"Writing Homing_Offset={new_offset} to motor '{name}'...")
            bus.write("Homing_Offset", name, new_offset)

        # Verify the fix
        print("\nVerifying...")
        positions = bus.sync_read("Present_Position", normalize=False)
        print("\nUpdated Motor Status:")
        print_status(calibration, positions)

        # Check all fixed
        still_fixable, still_skipped = diagnose(calibration, positions, margin=args.margin)
        if still_fixable:
            print(f"\nWarning: {len(still_fixable)} motor(s) still out of range after fix.")
            print("You may need to run full recalibration.")
        else:
            print("\nFixed motors are now within their calibrated ranges.")
        if skipped:
            print(f"Note: {len(skipped)} motor(s) were skipped and still need attention.")
    finally:
        bus.disconnect(disable_torque=False)


if __name__ == "__main__":
    main()
