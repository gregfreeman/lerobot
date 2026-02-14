# Koch Leader/Follower Motor Technical Notes

This document captures technical details learned while debugging calibration issues with the Koch arm and Dynamixel motors.

## Dynamixel XL330 Motor Fundamentals

### Encoder Resolution
- 12-bit encoder: 0-4095 positions per rotation
- Half-turn position: 2048
- Full resolution: 4096 steps per 360°

### Operating Modes
| Mode | Value | Description |
|------|-------|-------------|
| POSITION | 3 | Single-turn, positions clamped to 0-4095 |
| EXTENDED_POSITION | 4 | Multi-turn, range -1,048,575 to 1,048,575 |
| CURRENT_POSITION | 5 | Position control with current limiting (used for gripper) |

### Critical Formula (CORRECTED)
The original lerobot code had this wrong. The actual Dynamixel behavior is:

```
Present_Position = Actual_Position - Homing_Offset
```

**NOT** `Present_Position = Actual_Position + Homing_Offset` as was documented.

To center position at 2048:
```
Homing_Offset = Actual_Position - 2048
```

### Min/Max Position Limit Registers
- Only accept values 0-4095
- **NOT used in Extended Position Mode** (per Dynamixel documentation)
- Attempting to write values outside 0-4095 causes: `[RxPacketError] The data value is out of range!`

### EEPROM vs RAM
These settings persist in EEPROM (survive power cycle):
- Homing_Offset
- Operating_Mode
- Drive_Mode
- Min_Position_Limit / Max_Position_Limit
- Motor ID
- Baudrate

Torque must be disabled to write EEPROM values.

## Koch Leader Arm Configuration

### Motor Layout
| Motor Name     | ID | Model       | Drive Mode | Notes |
|----------------|----|-----------  |------------|-------|
| shoulder_pan   | 1  | xl330-m077  | 0 (normal) | Full turn motor |
| shoulder_lift  | 2  | xl330-m077  | 0 (normal) | |
| elbow_flex     | 3  | xl330-m077  | 1 (inverted) | Often problematic |
| wrist_flex     | 4  | xl330-m077  | 0 (normal) | |
| wrist_roll     | 5  | xl330-m077  | 0 (normal) | Full turn motor |
| gripper        | 6  | xl330-m077  | 0 (normal) | Uses CURRENT_POSITION mode |

### Koch Follower Motors
| Motor Name     | ID | Model       |
|----------------|----|-----------  |
| shoulder_pan   | 1  | xl430-w250  |
| shoulder_lift  | 2  | xl430-w250  |
| elbow_flex     | 3  | xl330-m288  |
| wrist_flex     | 4  | xl330-m288  |
| wrist_roll     | 5  | xl330-m288  |
| gripper        | 6  | xl330-m288  |

### Drive Mode
- `0` = NON_INVERTED: Positive position = default rotation direction
- `1` = INVERTED: Positive position = opposite rotation direction
- Used to compensate for motors mounted in reverse orientation
- No documentation exists on expected sign conventions - it's implicit in assembly

### Calibration File Location
```
~/.cache/huggingface/lerobot/calibration/teleoperators/koch_leader/<robot_id>.json
~/.cache/huggingface/lerobot/calibration/robots/koch_follower/<robot_id>.json
```

### Calibration Data Structure
```json
{
  "motor_name": {
    "id": 1,
    "drive_mode": 0,
    "homing_offset": 1234,
    "range_min": 500,
    "range_max": 3500
  }
}
```

## Calibration Process Flow

### Sequence
1. Disable torque
2. Set all motors to EXTENDED_POSITION mode
3. Set elbow_flex to INVERTED drive mode
4. **User prompt**: "Move to middle of range and press ENTER"
5. `set_half_turn_homings()`:
   - `reset_calibration()` - sets Homing_Offset=0, limits to 0/4095
   - Read Present_Position (raw, no offset)
   - Calculate: `offset = position - 2048`
   - Write Homing_Offset
6. **User prompt**: "Move through range of motion"
7. `record_ranges_of_motion()` - tracks min/max positions
8. `write_calibration()`:
   - Write Homing_Offset
   - **Clamp** range_min/max to 0-4095 before writing to limit registers

### Important: Reset Timing
The `reset_calibration()` happens **AFTER** the user moves to middle position. This means:
- User positions arm with old offset active
- After pressing ENTER, offset resets to 0
- Raw multi-turn position is exposed
- Moving from start to middle could cross wrap boundary, changing multi-turn count

## Bug Fixes Applied

### 1. Inverted Homing Offset Formula
**File**: `src/lerobot/motors/dynamixel/dynamixel.py` line ~246

Before (WRONG):
```python
half_turn_homings[motor] = int(max_res / 2) - pos
```

After (CORRECT):
```python
half_turn_homings[motor] = pos - int(max_res / 2)
```

### 2. Clamped Position Limits
**File**: `src/lerobot/motors/dynamixel/dynamixel.py` line ~198

```python
range_min = max(0, min(4095, calibration.range_min))
range_max = max(0, min(4095, calibration.range_max))
```

This prevents "data value is out of range" errors when calibrating in extended position mode.

## Multi-Turn Position Issues

### Problem
When a motor accumulates rotations (from previous use or crossing the 0/4095 boundary), the raw position can be outside 0-4095 even after resetting Homing_Offset to 0.

Example:
- Motor rotated 1.5 turns from zero
- Raw position: 6144 (4096 + 2048)
- After reset, position still reads 6144
- Moving arm can push values even higher (e.g., 7000+)

### Symptoms
- Calibration fails with "data value is out of range" error
- Position values shown during calibration exceed 4095
- elbow_flex is most commonly affected (due to physical assembly orientation)

### Root Cause
- Extended Position Mode tracks multi-turn positions
- Homing_Offset only shifts reported value, doesn't reset multi-turn counter
- Previous calibrations leave residual state in motors
- Switching Operating_Mode doesn't reliably reset position counter

### Solutions

#### Solution 1: Homing Offset Compensation (Preferred)
Calculate offset to bring position into range:
```python
offset = raw_position - 2048
# Present = raw_position - offset = 2048
```

This is what the fixed calibration code does.

#### Solution 2: Physical Repositioning
If raw position (with offset=0) is near 0 or 4095 boundary:
1. Rotate joint to bring position toward 2048
2. Then run calibration

Use the reset script to check/adjust:
```bash
python reset_before_calibration.py
```

## Useful Scripts

### Monitor All Positions
```bash
python monitor_positions.py
```
Shows real-time positions for all 6 motors with boundary warnings.

### Reset Elbow Before Calibration
```bash
python reset_before_calibration.py
```
Resets elbow_flex homing offset and calculates correct offset.

## Useful Commands

### Find Motor Port
```bash
lerobot-find-port
```

### Setup Motors (set IDs and baudrate)
```bash
lerobot-setup-motors \
    --teleop.type=koch_leader \
    --teleop.port=/dev/serial/by-id/usb-xxx
```

### Calibrate
```bash
lerobot-calibrate \
    --teleop.type=koch_leader \
    --teleop.port=/dev/serial/by-id/usb-xxx \
    --teleop.id=my_koch_leader_arm
```

### Scan for Motors on Port
```python
from lerobot.motors.dynamixel import DynamixelMotorsBus
result = DynamixelMotorsBus.scan_port("/dev/serial/by-id/usb-xxx")
print(result)  # {1000000: [1, 2, 3, 4, 5, 6]}
```

## Debugging Tips

1. **Always check raw position first**: Reset Homing_Offset to 0 and read Present_Position to see true encoder state

2. **Watch for boundary positions**: Values near 0 or 4095 will cause issues when arm moves during calibration

3. **Monitor during calibration**: The calibration shows a table of MIN/POS/MAX - watch for values outside 0-4095

4. **Power cycle awareness**: EEPROM values persist, including problematic homing offsets from failed calibrations

5. **elbow_flex is special**:
   - Only motor with INVERTED drive mode on Koch leader
   - Often assembled in orientation that puts it near wrap boundary
   - Most common source of calibration failures

6. **Baudrate**: All motors should be at 1000000 baud after setup

## Key File Locations

| File | Purpose |
|------|---------|
| `src/lerobot/motors/dynamixel/dynamixel.py` | Dynamixel motor bus implementation, homing offset calculation |
| `src/lerobot/motors/motors_bus.py` | Base motor bus class, reset_calibration, set_half_turn_homings |
| `src/lerobot/teleoperators/koch_leader/koch_leader.py` | Koch leader teleoperator, calibrate() method |
| `src/lerobot/robots/koch_follower/koch_follower.py` | Koch follower robot |
| `src/lerobot/scripts/lerobot_calibrate.py` | Calibration CLI entry point |

## Related Documentation

- [Koch v1.0 Design](https://github.com/AlexanderKoch-Koch/low_cost_robot)
- [Koch v1.1 Design](https://github.com/jess-moss/koch-v1-1)
- [Dynamixel XL330 Control Table](https://emanual.robotis.com/docs/en/dxl/x/xl330-m077/)
