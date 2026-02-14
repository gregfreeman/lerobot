# Gamepad Support in LeRobot

## Overview

LeRobot has gamepad support primarily for **RL (Reinforcement Learning) / Human-in-the-Loop training**, not the standard `lerobot-record` script.

## Gamepad Button Mappings

### Episode Control Buttons

| Button | Action | Description |
|--------|--------|-------------|
| Y / Triangle | SUCCESS | End episode with success (reward=1.0) |
| A / Cross | FAILURE | End episode with failure |
| X / Square | RERECORD | Discard and re-record episode |
| B / Circle | EXIT | Exit the program |

### Robot Control

| Input | Action |
|-------|--------|
| Left Stick | Move in X-Y plane |
| Right Stick (vertical) | Move in Z axis |
| RB | Intervention flag (override policy with human control) |
| RT | Open gripper |
| LT | Close gripper |

## Recording Controls Comparison

| Feature | `lerobot-record` | RL Training (`lerobot/rl/`) |
|---------|------------------|----------------------------|
| Episode control | Keyboard only | Gamepad + Keyboard |
| End episode | Right Arrow | Y/Triangle (gamepad) |
| Re-record | Left Arrow | X/Square (gamepad) |
| Stop recording | ESC | B/Circle (gamepad) |
| Human intervention | N/A | RB button |

## Code Architecture

### Key Files

1. **`src/lerobot/teleoperators/gamepad/teleop_gamepad.py`**
   - Main gamepad teleoperator class
   - Exposes `get_teleop_events()` for episode control signals

2. **`src/lerobot/teleoperators/gamepad/gamepad_utils.py`**
   - `GamepadController` - Uses pygame (Linux/Windows)
   - `GamepadControllerHID` - Uses hidapi (macOS)

3. **`src/lerobot/teleoperators/utils.py`**
   - Defines `TeleopEvents` enum:
     - `SUCCESS`
     - `FAILURE`
     - `RERECORD_EPISODE`
     - `IS_INTERVENTION`
     - `TERMINATE_EPISODE`

4. **`src/lerobot/processor/hil_processor.py`**
   - `AddTeleopEventsAsInfoStep` - Extracts gamepad events into transition info
   - `InterventionActionProcessorStep` - Handles human override of policy actions

5. **`src/lerobot/rl/gym_manipulator.py`**
   - RL training environment that uses gamepad events

### Event Flow

```
GamepadController.update()
    ↓
GamepadTeleop.get_teleop_events()
    ↓
AddTeleopEventsAsInfoStep (adds to transition.info)
    ↓
InterventionActionProcessorStep
    ├── SUCCESS → reward=1.0, optionally terminate
    ├── FAILURE → terminate episode
    ├── RERECORD → flag for re-recording
    └── IS_INTERVENTION → override policy with human action
```

## Using Gamepad with lerobot-record

The standard `lerobot-record` script uses keyboard controls (via `init_keyboard_listener()` in `control_utils.py`). To use gamepad for recording:

### Option 1: Keyboard Mapper (No Code Changes)

Use `antimicrox` to map gamepad buttons to keyboard keys:

```bash
sudo apt install antimicrox
```

Map:
- Gamepad Y → Right Arrow (save episode)
- Gamepad X → Left Arrow (re-record)
- Gamepad B → Escape (stop)

### Option 2: Use RL Training Scripts

The RL training scripts in `src/lerobot/rl/` have full gamepad support for episode control.

## Gamepad Configuration

Add gamepad as teleoperator in config:

```yaml
teleop:
  type: gamepad
  use_gripper: true
```

Or via CLI:

```bash
--teleop.type=gamepad --teleop.use_gripper=true
```

## Supported Controllers

The HID implementation looks for controllers with these product strings:
- Logitech
- Xbox
- PS4
- PS5

Other controllers may work but might need button mapping adjustments in `gamepad_utils.py`.
