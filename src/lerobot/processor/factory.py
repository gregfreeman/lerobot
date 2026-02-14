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

from .converters import (
    observation_to_transition,
    robot_action_observation_to_transition,
    transition_to_observation,
    transition_to_robot_action,
)
from .core import RobotAction, RobotObservation
from .pipeline import IdentityProcessorStep, RobotProcessorPipeline
from .velocity_limit_processor import VelocityLimitProcessorStep


def make_default_teleop_action_processor() -> RobotProcessorPipeline[
    tuple[RobotAction, RobotObservation], RobotAction
]:
    teleop_action_processor = RobotProcessorPipeline[tuple[RobotAction, RobotObservation], RobotAction](
        steps=[IdentityProcessorStep()],
        to_transition=robot_action_observation_to_transition,
        to_output=transition_to_robot_action,
    )
    return teleop_action_processor


def make_default_robot_action_processor() -> RobotProcessorPipeline[
    tuple[RobotAction, RobotObservation], RobotAction
]:
    robot_action_processor = RobotProcessorPipeline[tuple[RobotAction, RobotObservation], RobotAction](
        steps=[IdentityProcessorStep()],
        to_transition=robot_action_observation_to_transition,
        to_output=transition_to_robot_action,
    )
    return robot_action_processor


def make_default_robot_observation_processor() -> RobotProcessorPipeline[RobotObservation, RobotObservation]:
    robot_observation_processor = RobotProcessorPipeline[RobotObservation, RobotObservation](
        steps=[IdentityProcessorStep()],
        to_transition=observation_to_transition,
        to_output=transition_to_observation,
    )
    return robot_observation_processor


def make_velocity_limited_robot_action_processor(
    max_delta: float = 5.0,
    position_key: str = "state.pos",
    exclude_keys: set[str] | None = None,
) -> RobotProcessorPipeline[tuple[RobotAction, RobotObservation], RobotAction]:
    """
    Creates a robot action processor with velocity limiting.

    This processor limits how much the action can change per control step,
    preventing sudden large movements. It uses the current robot position
    from the observation to calculate the allowed delta.

    Args:
        max_delta: Maximum change allowed per control step (in normalized units).
                   For a 60Hz loop with [-100, 100] range, max_delta=5.0 means
                   the motor can move at most 300 units/second.
        position_key: The key in observation containing current positions.
                      Default is "state.pos" for standard arm robots.
        exclude_keys: Set of motor names to exclude from velocity limiting
                      (e.g., {"gripper"} for fast gripper response).

    Returns:
        A RobotProcessorPipeline with velocity limiting.

    Example:
        >>> processor = make_velocity_limited_robot_action_processor(
        ...     max_delta=3.0,  # Slower, smoother motion
        ...     exclude_keys={"gripper"}  # Let gripper move freely
        ... )
    """
    if exclude_keys is None:
        exclude_keys = set()

    robot_action_processor = RobotProcessorPipeline[tuple[RobotAction, RobotObservation], RobotAction](
        steps=[
            VelocityLimitProcessorStep(
                max_delta=max_delta,
                position_key=position_key,
                exclude_keys=exclude_keys,
            )
        ],
        to_transition=robot_action_observation_to_transition,
        to_output=transition_to_robot_action,
    )
    return robot_action_processor


def make_default_processors():
    teleop_action_processor = make_default_teleop_action_processor()
    robot_action_processor = make_default_robot_action_processor()
    robot_observation_processor = make_default_robot_observation_processor()
    return (teleop_action_processor, robot_action_processor, robot_observation_processor)


def make_velocity_limited_processors(
    max_delta: float = 5.0,
    position_key: str = "state.pos",
    exclude_keys: set[str] | None = None,
):
    """
    Creates the standard set of processors but with velocity limiting on robot actions.

    Args:
        max_delta: Maximum change allowed per control step.
        position_key: The key in observation containing current positions.
        exclude_keys: Set of motor names to exclude from velocity limiting.

    Returns:
        Tuple of (teleop_action_processor, robot_action_processor, robot_observation_processor)
    """
    teleop_action_processor = make_default_teleop_action_processor()
    robot_action_processor = make_velocity_limited_robot_action_processor(
        max_delta=max_delta,
        position_key=position_key,
        exclude_keys=exclude_keys,
    )
    robot_observation_processor = make_default_robot_observation_processor()
    return (teleop_action_processor, robot_action_processor, robot_observation_processor)
