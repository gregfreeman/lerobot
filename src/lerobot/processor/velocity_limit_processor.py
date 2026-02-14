#!/usr/bin/env python

# Copyright 2025 The HuggingFace Inc. team. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""
Velocity limiting processor step for teleoperation.

This processor limits the rate of change of actions to prevent sudden movements.
It clamps the delta between the current robot position and target action.
"""

from dataclasses import dataclass, field
from typing import Any

from lerobot.configs.types import PipelineFeatureType, PolicyFeature

from .core import EnvTransition, RobotAction, RobotObservation, TransitionKey
from .pipeline import ProcessorStep, ProcessorStepRegistry


@ProcessorStepRegistry.register("velocity_limit_processor")
@dataclass
class VelocityLimitProcessorStep(ProcessorStep):
    """
    Limits the velocity (rate of change) of robot actions.

    This processor compares the target action with the current robot position
    and clamps the delta to a maximum value per control step. This prevents
    sudden large movements that could be dangerous or cause jerky motion.

    The processor uses the observation's state.pos values as the current position
    and limits how far the action can deviate from that position in a single step.

    Attributes:
        max_delta: Maximum change allowed per control step (in normalized units).
                   For a 60Hz loop, max_delta=2.0 means max 120 units/second.
        position_key: The key in observation containing current positions.
                      Default is "state.pos" which is the standard for arm robots.
        exclude_keys: Set of motor names to exclude from velocity limiting
                      (e.g., gripper which may need fast response).
    """

    max_delta: float = 5.0  # Max change per step in normalized units [-100, 100]
    position_key: str = "state.pos"
    exclude_keys: set[str] = field(default_factory=set)

    # Internal state for tracking
    _initialized: bool = field(default=False, init=False, repr=False)
    _last_action: dict[str, float] = field(default_factory=dict, init=False, repr=False)

    def __call__(self, transition: EnvTransition) -> EnvTransition:
        """
        Applies velocity limiting to the action.

        Args:
            transition: The environment transition containing action and observation.

        Returns:
            Modified transition with velocity-limited action.
        """
        new_transition = transition.copy()

        action = new_transition.get(TransitionKey.ACTION)
        observation = new_transition.get(TransitionKey.OBSERVATION)

        if action is None or not isinstance(action, dict):
            return new_transition

        # Get current positions from observation
        current_positions = self._get_current_positions(observation)

        # Apply velocity limiting
        limited_action = self._apply_velocity_limit(action, current_positions)

        new_transition[TransitionKey.ACTION] = limited_action
        return new_transition

    def _get_current_positions(self, observation: RobotObservation | None) -> dict[str, float]:
        """Extract current motor positions from observation."""
        if observation is None:
            return {}

        positions = observation.get(self.position_key)
        if positions is None:
            return {}

        if isinstance(positions, dict):
            return {k: float(v) for k, v in positions.items()}

        return {}

    def _apply_velocity_limit(
        self, target_action: RobotAction, current_positions: dict[str, float]
    ) -> RobotAction:
        """
        Clamp the action to be within max_delta of current position.

        If no current position is available (first step or missing data),
        uses the last sent action as reference to still provide smoothing.
        """
        limited_action: RobotAction = {}

        for motor_name, target_value in target_action.items():
            target = float(target_value)

            # Skip excluded motors (e.g., gripper)
            if motor_name in self.exclude_keys:
                limited_action[motor_name] = target
                self._last_action[motor_name] = target
                continue

            # Get reference position (prefer current, fall back to last action)
            if motor_name in current_positions:
                reference = current_positions[motor_name]
            elif motor_name in self._last_action:
                reference = self._last_action[motor_name]
            else:
                # No reference available, accept target but store it
                limited_action[motor_name] = target
                self._last_action[motor_name] = target
                continue

            # Calculate and clamp delta
            delta = target - reference
            clamped_delta = max(-self.max_delta, min(self.max_delta, delta))
            limited_value = reference + clamped_delta

            limited_action[motor_name] = limited_value
            self._last_action[motor_name] = limited_value

        self._initialized = True
        return limited_action

    def reset(self) -> None:
        """Reset internal state, typically called at episode boundaries."""
        self._initialized = False
        self._last_action.clear()

    def get_config(self) -> dict[str, Any]:
        """Returns the configuration for serialization."""
        return {
            "max_delta": self.max_delta,
            "position_key": self.position_key,
            "exclude_keys": list(self.exclude_keys),
        }

    def transform_features(
        self, features: dict[PipelineFeatureType, dict[str, PolicyFeature]]
    ) -> dict[PipelineFeatureType, dict[str, PolicyFeature]]:
        """Features are unchanged by velocity limiting."""
        return features
