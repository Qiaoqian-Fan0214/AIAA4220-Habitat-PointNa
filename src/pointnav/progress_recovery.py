"""Exploratory stall detector using only PointGoal observations."""
from collections import deque
from math import hypot
from .controllers import CollisionRecoveryController, FORWARD, _goal_vector


class ProgressRecovery(CollisionRecoveryController):
    """Allow six slow forwards to demonstrate measurable net motion."""

    def reset(self):
        super().reset()
        self._slow_vectors = deque(maxlen=7)
        self._stationary = 0

    def _observe_previous_action(self, pointgoal):
        super()._observe_previous_action(pointgoal)
        motion = self.inferred_displacement_m
        if self.previous_action != FORWARD or motion is None or motion >= self.config.blocked_displacement_m:
            self._slow_vectors.clear()
            self._stationary = 0
            return
        if not self._slow_vectors:
            self._slow_vectors.append(_goal_vector(self._previous_pointgoal))
        self._slow_vectors.append(_goal_vector(pointgoal))
        self._stationary = self._stationary + 1 if motion <= 0.001 else 0
        first, last = self._slow_vectors[0], self._slow_vectors[-1]
        net = hypot(last[0] - first[0], last[1] - first[1])
        blocked = self._stationary >= 3 or (len(self._slow_vectors) == 7 and net < 0.03)
        self.blocked_streak = self.config.blocked_steps if blocked else 0
