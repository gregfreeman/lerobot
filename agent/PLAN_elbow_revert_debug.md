# Plan: Debug and Fix Elbow Revert During Teleoperate

## Context

After running `fix_multiturn_calibration.py`, the elbow_flex motor is in a good state. `monitor_positions_normalized.py` confirms this, even after power cycling. But running `lerobot-teleoperate` reverts the elbow to a bad state.

**Key difference between the two scripts:**
- `monitor_positions_normalized.py` — read-only. Connects to bus, reads positions. **Writes nothing.**
- `lerobot-teleoperate` (via `KochLeader.connect()`) — writes motor configuration:
  1. Checks `is_calibrated` (reads hardware registers, compares to calibration file)
  2. If mismatch → `calibrate()` → `write_calibration()` — **writes Homing_Offset and Min/Max limits but NOT Drive_Mode**
  3. Always calls `configure()` → **writes Operating_Mode to every motor**

**Brainstormed root causes (ordered by likelihood):**

1. **`configure()` writes `Operating_Mode = EXTENDED_POSITION` every connect** — On XL330, writing Operating_Mode (even the same value) may reset the multi-turn position counter. Additionally, the elbow typically starts in a bent position near its limit. With the adjusted Homing_Offset (e.g., 2052 for an inverted motor), the Present_Position at the extremes can land outside the Min/Max_Position_Limit range (0-4095). The firmware may enforce these limits momentarily during the Operating_Mode write, causing the position counter to snap/reset.

2. **`is_calibrated` returns False unexpectedly** — triggering `calibrate()` → `write_calibration()`, which writes the file's Homing_Offset but does NOT write Drive_Mode. If Drive_Mode was already wrong on hardware, it stays wrong.

3. **`write_calibration()` missing Drive_Mode write** — `read_calibration()` reads Drive_Mode from hardware, but `write_calibration()` never writes it. If Drive_Mode gets reset, the `calibrate()` path can't restore it.

## Plan

### Step 1: Update `monitor_positions_normalized.py` to match teleoperate initialization

Currently monitor_positions_normalized.py uses a bare `bus.connect(handshake=False)` and skips all the configuration that teleoperate does. This means it can show correct positions while teleoperate would break them — hiding the real problem.

**Change the initialization to mirror what `lerobot-teleoperate` does:**
- Use the same `KochLeader` (or `KochFollower`) class to connect, calibrate, and configure
- This means calling `connect()` which runs `is_calibrated` check, optional `calibrate()`, and `configure()` — exactly like teleoperate
- This way, if teleoperate would break the elbow, monitor_positions_normalized will too, making the bug reproducible and debuggable

**Add hardware diagnostics that run after connect (always shown):**

Read and display all calibration-related hardware registers, compared to the calibration file:
- `Homing_Offset` (hardware vs file)
- `Drive_Mode` (hardware vs file)
- `Operating_Mode` (hardware value, expected: 4 for EXTENDED_POSITION)
- `Min_Position_Limit` (hardware vs file range_min)
- `Max_Position_Limit` (hardware vs file range_max)
- `Present_Position` raw value and whether it's in range
- **Highlight any mismatches with warnings**

This lets us: run monitor → see warnings → understand what broke.

**File:** `monitor_positions_normalized.py`

### Step 2: Run diagnostics to identify root cause

User runs:
1. `monitor_positions_normalized.py --diag` → capture "good" state
2. `lerobot-teleoperate` → let it connect, then exit
3. `monitor_positions_normalized.py --diag` → capture "bad" state
4. Compare the two outputs

### Step 3: Fix based on findings (likely fixes)

**If Operating_Mode write resets position:**
- In `koch_leader.py` `configure()`: read current Operating_Mode first, only write if different
- Same for `koch_follower.py`

**If `is_calibrated` returns False (triggering unwanted calibrate):**
- Add logging to `connect()` to see whether calibrate was triggered
- Fix `write_calibration()` in `dynamixel.py` to also write Drive_Mode

**If Drive_Mode gets reset:**
- Add Drive_Mode write to `write_calibration()` in `dynamixel.py`
- Or add Drive_Mode write to `configure()` using cached calibration

**Files to modify:**
- `monitor_positions_normalized.py` — add `--diag` flag
- `src/lerobot/motors/dynamixel/dynamixel.py:193` — add Drive_Mode to `write_calibration()`
- `src/lerobot/teleoperators/koch_leader/koch_leader.py:134` — conditional Operating_Mode write in `configure()`
- `src/lerobot/robots/koch_follower/koch_follower.py:154` — same for follower

## Calibration File Locations

- Leader: `~/.cache/huggingface/lerobot/calibration/teleoperators/koch_leader/my_koch_leader_arm.json`
- Follower: `~/.cache/huggingface/lerobot/calibration/robots/koch_follower/my_koch_follower_arm.json`
- Backups: same directory, `*.backup_YYYYMMDD_HHMMSS.json`

## Verification

1. Run `monitor_positions_normalized.py` (now uses same init as teleoperate) → check diagnostics for warnings
2. Run `lerobot-teleoperate` → let it connect, then exit
3. Run `monitor_positions_normalized.py` again → compare diagnostics
4. If both show the same issue, the monitor now reproduces the bug and can be used to iterate on fixes
5. Confirm elbow_flex position stays in range after both scripts
