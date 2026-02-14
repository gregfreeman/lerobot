# Calibration Issue Analysis

## Problem Summary

Two calibration issues were discovered with the Koch leader arm:

1. **Elbow wrap-around issue**: The `elbow_flex` motor reports positions outside the valid 0-4095 range (e.g., 5193-7132) in Extended Position Mode, causing calibration to fail when writing `Min_Position_Limit`.

2. **Wrist roll offset issue**: After calibration, `wrist_roll` showed normalized value of 100 when it should show 0 (half-turn offset). This was caused by an incorrect sign fix attempt.

## Issue 1: Extended Position Mode Multi-Turn Wrap-Around

### Root Cause

The Koch leader calibration sets motors to `EXTENDED_POSITION` mode:

```python
for motor in self.bus.motors:
    self.bus.write("Operating_Mode", motor, OperatingMode.EXTENDED_POSITION.value)
```

In extended position mode, Dynamixel motors track **multi-turn positions**. The `Present_Position` register can report values far outside 0-4095 (range: -1,048,575 to 1,048,575) based on accumulated rotations.

The `Min_Position_Limit` and `Max_Position_Limit` registers **only accept values 0-4095** per the Dynamixel spec. When calibration records range values in extended position mode (which can exceed 4095) and tries to write them to limit registers, it fails.

### Solution Applied: Modulo Unrolling

Instead of clamping values (which loses position information), use modulo to unroll multi-turn positions back into the valid 0-4095 range:

```python
# In write_calibration() - dynamixel.py
range_min = calibration.range_min % 4096
range_max = calibration.range_max % 4096
self.write("Min_Position_Limit", motor, range_min)
self.write("Max_Position_Limit", motor, range_max)
```

**Why modulo is better than clamping:**
- `5193 % 4096 = 1097` (preserves position within the turn)
- `-500 % 4096 = 3596` (Python's modulo handles negatives correctly)
- Clamping would lose information: `min(4095, 5193) = 4095` (wrong position)

## Issue 2: Wrist Roll Sign Convention Error

### Symptoms

After calibration, `wrist_roll` showed:
- Normalized value: **100** (should be **0**)
- This is exactly a half-turn (2048 encoder ticks) offset

Motors with small homing offsets (like `shoulder_pan` with offset -8) appeared to work correctly, masking the bug. Motors with larger offsets (like `wrist_roll` with offset -1063) showed obvious errors.

### Root Cause: Incorrect Sign Fix Attempt

An earlier fix attempt incorrectly changed the sign convention in `_get_half_turn_homings()`:

```python
# INCORRECT (attempted fix):
# Assumed: Present_Position = Actual_Position - Homing_Offset
half_turn_homings[motor] = pos - int(max_res / 2)

# CORRECT (original):
# Actual: Present_Position = Actual_Position + Homing_Offset
half_turn_homings[motor] = int(max_res / 2) - pos
```

### Dynamixel Homing Offset Behavior

The Dynamixel XL330 uses the formula:
```
Present_Position = Actual_Position + Homing_Offset
```

To center position at half-turn (2048):
- If Actual_Position = 984, we want Present_Position = 2048
- Therefore: Homing_Offset = 2048 - 984 = 1064
- Formula in code: `int(max_res / 2) - pos`

### Solution Applied: Reverted Sign

Reverted `_get_half_turn_homings()` to original formula:

```python
def _get_half_turn_homings(self, positions: dict[NameOrID, Value]) -> dict[NameOrID, Value]:
    """
    On Dynamixel Motors:
    Present_Position = Actual_Position + Homing_Offset
    """
    half_turn_homings = {}
    for motor, pos in positions.items():
        model = self._get_motor_model(motor)
        max_res = self.model_resolution_table[model] - 1
        half_turn_homings[motor] = int(max_res / 2) - pos

    return half_turn_homings
```

## Summary of Fixes Applied

| File | Change | Purpose |
|------|--------|---------|
| `dynamixel.py` | `range_min % 4096` instead of `max(0, min(4095, ...))` | Unroll multi-turn positions for limit registers |
| `dynamixel.py` | `int(max_res / 2) - pos` (reverted) | Correct sign convention for homing offset |

## Lessons Learned

1. **Test with various offset magnitudes**: Small offsets can mask sign errors. Test with motors that have large homing offsets.

2. **Verify motor documentation**: The Dynamixel homing offset formula `Present = Actual + Offset` differs from what might be intuitive (`Present = Actual - Offset`).

3. **Modulo vs Clamp**: When dealing with cyclic values (encoder positions), modulo preserves position information while clamping destroys it.

## Additional Context: Full-Turn Motors

The calibration treats `shoulder_pan` and `wrist_roll` as "full turn motors" with hardcoded range [0, 4095]:

```python
# koch_leader.py
full_turn_motors = ["shoulder_pan", "wrist_roll"]
for motor in full_turn_motors:
    range_mins[motor] = 0
    range_maxes[motor] = 4095
```

This means their normalized range spans a full rotation, and positions outside [0, 4095] (in extended mode) will clip during normalization. The homing offset should ideally position these motors so their working range stays within [0, 4095].

## Files Modified

- `src/lerobot/motors/dynamixel/dynamixel.py`:
  - `write_calibration()`: modulo instead of clamp for limit registers
  - `_get_half_turn_homings()`: correct sign convention

## References

- Dynamixel XL330 Control Table: Homing_Offset (address 20), Operating_Mode (address 11)
- Extended Position Mode allows -256 to +256 rotations from home
- Position Control Mode clamps to single rotation (0-4095)
- Min/Max_Position_Limit registers only accept 0-4095
