# Plan: Move Custom Scripts into LeRobot Package as CLI Commands

## Context

Several custom diagnostic/utility scripts were created in the repo root during Koch arm
calibration work. They should be moved into `src/lerobot/scripts/` with proper `main()`
entry points and draccus-based configs to match the rest of the LeRobot CLI.

Two scripts are **skipped** because they are too hardcoded to be useful CLI commands:
- `reset_before_calibration.py` — hardcoded to motor 3, no args, single-use utility
- `setup_remaining.py` — interactive prompt-based, no args, no `main()` function

## Approach

Convert each script to the draccus pattern used across all LeRobot CLI scripts:
1. `@dataclass` config with field defaults and `__post_init__` validation
2. `@draccus.wrap()` decorated function (replaces argparse)
3. `main()` calling `register_third_party_plugins()` then the decorated function

## Scripts to Create (in order of complexity)

| Step | New File | Command | Config Fields |
|------|----------|---------|---------------|
| 1 | `lerobot_show_homing_offsets.py` | `lerobot-show-homing-offsets` | `port` (required), `baudrate=1_000_000` |
| 2 | `lerobot_monitor_positions.py` | `lerobot-monitor-positions` | `port` (default), `baudrate=1_000_000` |
| 3 | `lerobot_show_motor_config.py` | `lerobot-show-motor-config` | `port` (required), `type=dynamixel`, `baudrate`, `scan=False` |
| 4 | `lerobot_fix_multiturn_calibration.py` | `lerobot-fix-multiturn-calibration` | `port`, `calibration: Path`, `baudrate`, `margin=100`, `dry_run=False` |
| 5 | `lerobot_monitor_positions_normalized.py` | `lerobot-monitor-positions-normalized` | `teleop: DeviceConfig\|None`, `robot: DeviceConfig\|None`, `baudrate` |

All new files go in: `src/lerobot/scripts/`
Source scripts are in the repo root (e.g., `/home/pi/lerobot/lerobot/fix_multiturn_calibration.py`)

## Implementation Details

### Required boilerplate (same for all scripts)
```python
from lerobot.utils.import_utils import register_third_party_plugins
from lerobot.utils.utils import init_logging

@draccus.wrap()
def my_function(cfg: MyConfig):
    init_logging()
    ...

def main():
    register_third_party_plugins()
    my_function()
```

### Step 1 & 2: Flat config (show_homing_offsets, monitor_positions)
```python
@dataclass
class ShowHomingOffsetsConfig:
    port: str = ""
    baudrate: int = 1_000_000

    def __post_init__(self):
        if not self.port:
            raise ValueError("--port is required.")
```
- Replace `args.port` → `cfg.port` throughout
- Keep hardcoded `MOTORS` dict as module-level constant (Koch 6-joint, IDs 1-6)
- `monitor_positions.py` also replaces hardcoded `DEFAULT_PORT` constant with config default

### Step 3: show_motor_config
```python
@dataclass
class ShowMotorConfigConfig:
    port: str = ""
    type: Literal["dynamixel", "feetech"] = "dynamixel"
    baudrate: int = 1_000_000
    scan: bool = False
```
- Replace `sys.argv[0]` hint message with literal `"lerobot-show-motor-config"` string

### Step 4: fix_multiturn_calibration
```python
@dataclass
class FixMultiturnCalibrationConfig:
    port: str = ""
    calibration: Path = Path("")
    baudrate: int = 1_000_000
    margin: int = 100
    dry_run: bool = False  # NOTE: CLI uses --dry_run (underscore), not --dry-run
```
- `calibration` field: call `.expanduser().resolve()` in `__post_init__`
- Test with `--dry_run` before a live run

### Step 5: monitor_positions_normalized (most complex — nested config)
```python
@dataclass
class DeviceConfig:
    type: str = ""
    port: str = ""
    id: str = ""

@dataclass
class MonitorPositionsNormalizedConfig:
    teleop: DeviceConfig | None = None
    robot: DeviceConfig | None = None
    baudrate: int = 1_000_000

    def __post_init__(self):
        # Exactly one of teleop or robot must be fully specified
```
- Remove custom `parse_dotted_args()` entirely (draccus handles dotted format natively)
- Keep `load_calibration()` and `get_calibration_path()` helpers unchanged
- CLI: `--teleop.type=koch_leader --teleop.port=/dev/... --teleop.id=my_arm`

## pyproject.toml Changes

Add to `[project.scripts]` section after the existing entries (after line 205):

```toml
lerobot-fix-multiturn-calibration="lerobot.scripts.lerobot_fix_multiturn_calibration:main"
lerobot-monitor-positions="lerobot.scripts.lerobot_monitor_positions:main"
lerobot-monitor-positions-normalized="lerobot.scripts.lerobot_monitor_positions_normalized:main"
lerobot-show-homing-offsets="lerobot.scripts.lerobot_show_homing_offsets:main"
lerobot-show-motor-config="lerobot.scripts.lerobot_show_motor_config:main"
```

Then re-run: `pip install -e .`

## Critical Reference Files
- **Pattern**: `src/lerobot/scripts/lerobot_calibrate.py`
- **Second reference**: `src/lerobot/scripts/lerobot_find_joint_limits.py`
- **pyproject.toml**: lines 190-205 for existing `[project.scripts]` entries

## Verification
After each script:
1. Run `lerobot-<command> --help` to verify draccus generates correct help output
2. Run without required args to verify `__post_init__` raises a useful error
3. Run with actual hardware for the read-only scripts (show_*, monitor_*)
4. For `fix_multiturn_calibration`: run with `--dry_run` first before live test
