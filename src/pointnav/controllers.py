"""Deterministic PointNav controllers using only a two-value PointGoal sensor.

The course baseline is intentionally reactive. The sole primary modification is
bounded collision recovery. Recovery infers blocked translation from changes in
the *observed* ego-centric goal vector following a forward action; it never
receives simulator pose, collision measurements, depth, maps, or oracle actions.

Habitat's 2-D polar observation is ``[distance, -atan2(right, forward)]``.
Thus positive bearing means the goal lies to the left. These conventions and
the default action IDs are documented by the upstream implementation:
https://github.com/facebookresearch/habitat-lab/blob/main/habitat-lab/habitat/tasks/nav/nav.py
https://github.com/facebookresearch/habitat-lab/blob/main/habitat-lab/habitat/sims/habitat_simulator/actions.py

This module is independent of Habitat and has no third-party dependencies.
Arrays, lists and tuples containing exactly two finite numbers are accepted.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import ceil, cos, hypot, isfinite, radians, sin
from numbers import Integral
from typing import Dict, Optional, Sequence, Tuple, Union

STOP, FORWARD, LEFT, RIGHT = 0, 1, 2, 3
ACTION_NAMES = {STOP: "stop", FORWARD: "move_forward", LEFT: "turn_left", RIGHT: "turn_right"}


@dataclass(frozen=True)
class ControllerConfig:
    """Controller settings, serialized with every experimental run.

    ``turn_angle_deg`` must equal the simulator's turn increment. The first two
    thresholds define the required baseline and must stay fixed in the primary
    comparison. Remaining parameters may be selected on development episodes.

    A blocked forward action has inferred translation strictly below
    ``blocked_displacement_m``. This is a motion-stall proxy, not ground-truth
    collision sensing: partial obstacle sliding can produce a nonblocked step.
    ``blocked_steps`` is the number of consecutive blocked forward actions needed
    to trigger recovery. Rotations and successful translation clear the streak.

    Each recovery turns by ``ceil(recovery_turn_deg / turn_angle_deg)`` actions,
    then attempts ``recovery_forward_steps`` forward actions before returning to
    baseline navigation. A new blockage during this detour triggers the opposite
    side with twice that turn budget. The environment's episode horizon provides
    the overall bound; each individual recovery attempt has a finite budget.
    """

    stop_distance_m: float = 0.2
    alignment_threshold_deg: float = 15.0
    turn_angle_deg: float = 10.0
    blocked_displacement_m: float = 0.03
    blocked_steps: int = 3
    recovery_turn_deg: float = 90.0
    recovery_forward_steps: int = 8
    initial_turn: str = "left"

    def __post_init__(self) -> None:
        for name in ("stop_distance_m", "alignment_threshold_deg", "turn_angle_deg",
                     "blocked_displacement_m", "recovery_turn_deg"):
            value = getattr(self, name)
            if not isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be finite and positive")
        if self.alignment_threshold_deg >= 180 or self.turn_angle_deg > 180:
            raise ValueError("alignment threshold must be <180 and turn increment <=180 degrees")
        if self.recovery_turn_deg > 180:
            raise ValueError("recovery_turn_deg must be at most 180 degrees")
        for name, minimum in (("blocked_steps", 1), ("recovery_forward_steps", 0)):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, Integral) or value < minimum:
                raise ValueError(f"{name} must be an integer >= {minimum}")
        if self.initial_turn not in ("left", "right"):
            raise ValueError("initial_turn must be 'left' or 'right'")


def _pointgoal(observation: Sequence[float]) -> Tuple[float, float]:
    """Validate only the allowed two-dimensional sensor, rejecting extra inputs."""
    if len(observation) != 2:
        raise ValueError("PointGoal must contain exactly [distance_m, angle_rad]")
    distance, angle = float(observation[0]), float(observation[1])
    if not isfinite(distance) or not isfinite(angle) or distance < 0:
        raise ValueError("PointGoal values must be finite and distance nonnegative")
    return distance, angle


def _goal_vector(pointgoal: Tuple[float, float]) -> Tuple[float, float]:
    distance, angle = pointgoal
    # Forward/left basis; it is used only across an action that keeps yaw fixed.
    return distance * cos(angle), distance * sin(angle)


def inferred_translation(previous: Sequence[float], current: Sequence[float]) -> float:
    """Return planar translation inferred from two same-heading goal vectors.

    The caller must ensure no rotation occurred between observations, as is true
    for Habitat's standard deterministic ``move_forward`` action. Taking the
    norm of the vector difference also detects sideways obstacle sliding. Merely
    subtracting goal distances would incorrectly call some lateral motion a
    blockage. This function is not an absolute/world-coordinate position sensor.
    """
    old = _goal_vector(_pointgoal(previous))
    new = _goal_vector(_pointgoal(current))
    return hypot(new[0] - old[0], new[1] - old[1])


class ReactiveController:
    """Unmodified handbook controller; its next action is memoryless."""

    def __init__(self, config: Optional[ControllerConfig] = None) -> None:
        self.config = config if config is not None else ControllerConfig()
        self.reset()

    def reset(self) -> None:
        self.state = "navigate"
        self.previous_action: Optional[int] = None
        self.action_count = 0
        self.recovery_count = 0
        self.blocked_streak = 0
        self.blocked_forward_total = 0

    def _reactive_action(self, pointgoal: Tuple[float, float]) -> int:
        distance, angle = pointgoal
        if distance < self.config.stop_distance_m:
            return STOP
        if abs(angle) > radians(self.config.alignment_threshold_deg):
            return LEFT if angle > 0 else RIGHT
        return FORWARD

    def act(self, pointgoal: Sequence[float]) -> int:
        action = self._reactive_action(_pointgoal(pointgoal))
        self.previous_action = action
        self.action_count += 1
        self.state = "stopped" if action == STOP else "navigate"
        return action

    @property
    def diagnostics(self) -> Dict[str, Union[str, int, float, None]]:
        """Telemetry is for analysis and never changes the baseline decisions."""
        return {
            "state": self.state,
            "action_count": self.action_count,
            "previous_action": self.previous_action,
            "recovery_count": self.recovery_count,
            "blocked_streak": self.blocked_streak,
            "blocked_forward_total": self.blocked_forward_total,
        }


class CollisionRecoveryController(ReactiveController):
    """Reactive navigation with deterministic motion-stall recovery.

    There are three active states: navigate, recovery_turn, recovery_forward.
    Reaching the goal always overrides recovery. No recovery is entered due to
    a turn or a single range-only fluctuation. Alternating detour sides avoids
    always committing to the same local escape direction, without consulting
    geometry. This local heuristic is intentionally not a complete path planner.
    """

    def reset(self) -> None:
        super().reset()
        self._previous_pointgoal: Optional[Tuple[float, float]] = None
        self._mode = "navigate"
        self._turn_remaining = 0
        self._forward_remaining = 0
        self._turn_action = LEFT if self.config.initial_turn == "left" else RIGHT
        self._next_turn_action = self._turn_action
        self.inferred_displacement_m: Optional[float] = None
        self.recovery_action_count = 0
        self.recovery_restarts = 0

    def _observe_previous_action(self, pointgoal: Tuple[float, float]) -> None:
        self.inferred_displacement_m = None
        if self.previous_action == FORWARD and self._previous_pointgoal is not None:
            self.inferred_displacement_m = inferred_translation(self._previous_pointgoal, pointgoal)
            if self.inferred_displacement_m < self.config.blocked_displacement_m:
                self.blocked_streak += 1
                self.blocked_forward_total += 1
            else:
                self.blocked_streak = 0
        else:
            # Ego-centric bearings rotate during a turn. Never compare vectors
            # across that turn as if they were in a fixed coordinate frame.
            self.blocked_streak = 0

    def _start_recovery(self, during_detour: bool) -> None:
        self.recovery_count += 1
        self.recovery_restarts += int(during_detour)
        self._turn_action = self._next_turn_action
        self._next_turn_action = RIGHT if self._turn_action == LEFT else LEFT
        multiplier = 2 if during_detour else 1
        self._turn_remaining = multiplier * ceil(self.config.recovery_turn_deg / self.config.turn_angle_deg)
        self._forward_remaining = self.config.recovery_forward_steps
        self.blocked_streak = 0
        self._mode = "recovery_turn"

    def act(self, pointgoal: Sequence[float]) -> int:
        observation = _pointgoal(pointgoal)
        self._observe_previous_action(observation)
        if observation[0] < self.config.stop_distance_m:
            self._mode = "stopped"
            self._turn_remaining = self._forward_remaining = 0
            action = STOP
        else:
            if self.blocked_streak >= self.config.blocked_steps:
                self._start_recovery(during_detour=self._mode == "recovery_forward")
            if self._mode == "recovery_turn" and self._turn_remaining == 0:
                self._mode = "recovery_forward"
            if self._mode == "recovery_forward" and self._forward_remaining == 0:
                self._mode = "navigate"
            if self._mode == "recovery_turn":
                action = self._turn_action
                self._turn_remaining -= 1
                self.recovery_action_count += 1
            elif self._mode == "recovery_forward":
                action = FORWARD
                self._forward_remaining -= 1
                self.recovery_action_count += 1
            else:
                # Permits reuse after STOP without hiding the episode's stop
                # decision. The evaluator must still reset between episodes.
                self._mode = "navigate"
                action = self._reactive_action(observation)
        self._previous_pointgoal = observation
        self.previous_action = action
        self.action_count += 1
        self.state = self._mode
        return action

    @property
    def diagnostics(self) -> Dict[str, Union[str, int, float, None]]:
        return {
            **super().diagnostics,
            "inferred_displacement_m": self.inferred_displacement_m,
            "recovery_action_count": self.recovery_action_count,
            "recovery_restarts": self.recovery_restarts,
            "turn_remaining": self._turn_remaining,
            "forward_remaining": self._forward_remaining,
        }


def make_controller(name: str, config: Optional[ControllerConfig] = None) -> ReactiveController:
    """Construct a baseline, primary recovery policy, or explicitly named ablation.

    ``reactive`` and ``baseline`` are synonyms, as are ``recovery`` and
    ``modified``. ``recovery_immediate`` changes only the trigger to one blocked
    action. ``recovery_no_commit`` removes only the detour's forward commitment;
    it can undo its turn when normal alignment resumes and is an ablation rather
    than a second claimed improvement.
    """
    config = config if config is not None else ControllerConfig()
    if name in ("baseline", "reactive"):
        return ReactiveController(config)
    if name in ("recovery", "modified"):
        return CollisionRecoveryController(config)
    if name == "recovery_immediate":
        return CollisionRecoveryController(replace(config, blocked_steps=1))
    if name == "recovery_no_commit":
        return CollisionRecoveryController(replace(config, recovery_forward_steps=0))
    raise ValueError(f"Unknown controller {name!r}")
