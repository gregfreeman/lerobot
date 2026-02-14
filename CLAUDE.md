# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

LeRobot is Hugging Face's robotics library providing models, datasets, and tools for real-world robotics in PyTorch. It offers a hardware-agnostic Python interface for robot control, a standardized dataset format (LeRobotDataset), and state-of-the-art policy implementations.

## Development Commands

### Installation
```bash
pip install -e ".[dev,test]"  # Development install with test dependencies
pre-commit install            # Set up pre-commit hooks
git lfs install && git lfs pull  # Required for test artifacts
```

### Code Quality
```bash
pre-commit run --all-files    # Run all linting/formatting checks
ruff format src tests         # Format code
ruff check src tests --fix    # Lint and auto-fix
mypy src/lerobot              # Type checking (enabled for select modules)
```

### Testing
```bash
pytest -sv ./tests                        # Run full test suite
pytest -sv tests/test_specific.py         # Run single test file
pytest -sv tests/test_specific.py::test_name  # Run single test
pytest -sv tests/policies/               # Run tests for a module
```

### CLI Commands
All CLI commands are prefixed with `lerobot-`:
- `lerobot-train` - Train a policy
- `lerobot-eval` - Evaluate a policy
- `lerobot-record` - Record robot demonstrations
- `lerobot-teleoperate` - Teleoperate a robot
- `lerobot-calibrate` - Calibrate robot motors
- `lerobot-find-port` - Find serial port for motors
- `lerobot-find-cameras` - Find available cameras
- `lerobot-dataset-viz` - Visualize dataset

Example training command:
```bash
lerobot-train --policy=act --dataset.repo_id=lerobot/aloha_mobile_cabinet
```

## Architecture

### Source Layout
Source code is in `src/lerobot/`. Key modules:

- **policies/** - Neural network policy implementations (ACT, Diffusion, Pi0, Pi05, SmolVLA, GROOT, TDMPC, VQ-BeT, etc.)
- **robots/** - Robot hardware interfaces (SO100, Koch, LeKiwi, Reachy2, HopeJR, etc.)
- **teleoperators/** - Teleoperation device interfaces (gamepads, phones, etc.)
- **cameras/** - Camera interfaces (OpenCV, Intel RealSense, ZMQ)
- **motors/** - Motor bus implementations (Dynamixel, Feetech)
- **datasets/** - LeRobotDataset class and data utilities
- **envs/** - Simulation environment wrappers (LIBERO, MetaWorld, Aloha, PushT)
- **processor/** - Data processing pipelines for policies
- **configs/** - Configuration dataclasses using draccus
- **scripts/** - CLI entry points

### Configuration System
Uses `draccus` for configuration management. Training configs are in `src/lerobot/configs/train.py`. Policy configs are in each policy's `configuration_*.py` file.

### Robot Interface Pattern
All robots inherit from `Robot` base class (`src/lerobot/robots/robot.py`):
```python
robot = MyRobot(config=...)
robot.connect()
obs = robot.get_observation()
robot.send_action(action)
robot.disconnect()
```
Robots support context managers (`with robot:`) for automatic connect/disconnect.

### Policy Interface Pattern
Policies follow the Hugging Face PreTrained pattern with:
- `configuration_*.py` - Config dataclass inheriting from `PreTrainedConfig`
- `modeling_*.py` - Model implementation inheriting from `PreTrainedModel`
- `processor_*.py` - Input/output processing

### LeRobotDataset Format
Dataset format v3.0 uses Parquet for tabular data and MP4 for video. Stored locally in `~/.cache/huggingface/lerobot/` or custom root. Datasets can be loaded from Hugging Face Hub:
```python
from lerobot.datasets.lerobot_dataset import LeRobotDataset
dataset = LeRobotDataset("lerobot/aloha_mobile_cabinet")
```

### Optional Dependencies
Hardware and policy extras are installed separately:
```bash
pip install lerobot[dynamixel]    # Dynamixel motors
pip install lerobot[feetech]      # Feetech motors
pip install lerobot[intelrealsense]  # RealSense cameras
pip install lerobot[smolvla]      # SmolVLA policy dependencies
pip install lerobot[groot]        # GROOT policy dependencies
pip install lerobot[aloha]        # Aloha simulation
pip install lerobot[pusht]        # PushT simulation
```

## Key Implementation Notes

- Available policies, robots, cameras, and motors are listed in `src/lerobot/__init__.py`
- Test fixtures are in `tests/fixtures/` and loaded via pytest plugins in `tests/conftest.py`
- Pre-commit runs ruff, mypy, typos, bandit, and gitleaks
- Python 3.10+ required

## Notes

Notes and plans for previous sessions is store in `agent/`
