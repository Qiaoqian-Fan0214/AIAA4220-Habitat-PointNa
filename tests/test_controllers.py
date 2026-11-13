"""Contract tests for the observation-only controllers; no Habitat install needed."""

import math
import unittest
from dataclasses import replace

from pointnav.controllers import (
    FORWARD, LEFT, RIGHT, STOP, ControllerConfig, inferred_translation, make_controller,
)


class ReactiveContractTests(unittest.TestCase):
    def test_exact_course_rule_and_angle_sign(self):
        controller = make_controller("baseline")
        for observation, expected in [
            ([0.199, 3.0], STOP), ([0.2, 0.0], FORWARD),
            ([2.0, 0.0], FORWARD), ([2.0, math.radians(15)], FORWARD),
            ([2.0, math.radians(-15)], FORWARD),
            ([2.0, math.radians(15.01)], LEFT),
            ([2.0, math.radians(-15.01)], RIGHT),
        ]:
            with self.subTest(observation=observation):
                self.assertEqual(controller.act(observation), expected)

    def test_baseline_remains_memoryless_when_blocked(self):
        controller = make_controller("reactive")
        self.assertEqual([controller.act([5.0, 0]) for _ in range(20)], [FORWARD] * 20)
        self.assertEqual(controller.recovery_count, 0)
        self.assertEqual(controller.act([5.0, -1]), RIGHT)

    def test_rejects_privileged_extra_inputs_and_nonfinite_values(self):
        controller = make_controller("baseline")
        for invalid in ([1, 0, 9], [float("inf"), 0], [1, float("nan")], [-1, 0]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                controller.act(invalid)


class RecoveryContractTests(unittest.TestCase):
    def setUp(self):
        self.config = ControllerConfig(
            blocked_steps=3, turn_angle_deg=30, recovery_turn_deg=90,
            recovery_forward_steps=4,
        )

    def trigger(self, controller):
        # First action has no prior motion to evaluate. Three *outcomes* are
        # required, so the fourth decision begins the recovery.
        self.assertEqual(controller.act([5, 0]), FORWARD)
        self.assertEqual(controller.act([5, 0]), FORWARD)
        self.assertEqual(controller.act([5, 0]), FORWARD)
        self.assertEqual(controller.act([5, 0]), LEFT)

    def test_trigger_counts_outcomes_not_initial_observation(self):
        controller = make_controller("recovery", self.config)
        self.trigger(controller)
        self.assertEqual(controller.recovery_count, 1)
        self.assertEqual(controller.blocked_forward_total, 3)
        self.assertEqual(controller.state, "recovery_turn")

    def test_vector_displacement_detects_sideways_motion_at_same_range(self):
        # Both readings have range 1 m; a range-only proxy would claim stuck.
        d = inferred_translation([1.0, 0.0], [1.0, 0.2])
        self.assertAlmostEqual(d, 2 * math.sin(0.1))
        controller = make_controller("recovery", self.config)
        controller.act([1.0, 0.0])
        controller.act([1.0, 0.2])
        self.assertEqual(controller.blocked_streak, 0)
        self.assertAlmostEqual(controller.inferred_displacement_m, d)

    def test_translation_proxy_is_invariant_to_goal_bearing_and_wraparound(self):
        old = [2.0, 0.3]
        new = [1.8, 0.25]
        d = inferred_translation(old, new)
        for rotation in (-math.pi, -0.8, 1.5, 2 * math.pi):
            self.assertAlmostEqual(d, inferred_translation(
                [old[0], old[1] + rotation], [new[0], new[1] + rotation]))
        self.assertLess(inferred_translation([2, math.pi - 1e-8], [2, -math.pi + 1e-8]), 1e-6)

    def test_turn_outcomes_do_not_count_as_blockages(self):
        controller = make_controller("recovery", self.config)
        for _ in range(12):
            self.assertEqual(controller.act([5, 1]), LEFT)
        self.assertEqual(controller.blocked_forward_total, 0)
        self.assertIsNone(controller.inferred_displacement_m)

    def test_motion_breaks_consecutive_blockage_streak(self):
        controller = make_controller("recovery", self.config)
        for observation in ([5, 0], [5, 0], [5, 0], [4.75, 0], [4.75, 0], [4.75, 0]):
            self.assertEqual(controller.act(observation), FORWARD)
        self.assertEqual(controller.recovery_count, 0)
        self.assertEqual(controller.blocked_streak, 2)

    def test_recovery_commits_then_returns_to_reactive_rule(self):
        controller = make_controller("recovery", self.config)
        self.trigger(controller)
        self.assertEqual(controller.act([5, -0.5]), LEFT)
        self.assertEqual(controller.act([5, -1]), LEFT)
        # Heading is now 90 degrees off goal; recovery must still move before
        # reapplying the usual rule, otherwise it would undo the escape turn.
        for observation in ([5, -1.5], [4.8, -1.5], [4.6, -1.5], [4.4, -1.5]):
            self.assertEqual(controller.act(observation), FORWARD)
            self.assertEqual(controller.state, "recovery_forward")
        self.assertEqual(controller.act([4.2, -1.5]), RIGHT)
        self.assertEqual(controller.state, "navigate")
        self.assertEqual(controller.recovery_action_count, 3 + 4)

    def test_blocked_detour_restarts_opposite_with_bounded_turn_budget(self):
        controller = make_controller("recovery", self.config)
        self.trigger(controller)
        controller.act([5, -0.5])
        controller.act([5, -1])
        self.assertEqual(controller.act([5, -1.5]), FORWARD)
        self.assertEqual(controller.act([5, -1.5]), FORWARD)
        self.assertEqual(controller.act([5, -1.5]), FORWARD)
        self.assertEqual(controller.act([5, -1.5]), RIGHT)
        self.assertEqual(controller.recovery_count, 2)
        self.assertEqual(controller.recovery_restarts, 1)
        # The first right turn was already emitted, so exactly five remain.
        self.assertEqual(controller.diagnostics["turn_remaining"], 5)
        for _ in range(5):
            self.assertEqual(controller.act([5, -1.5]), RIGHT)
        self.assertEqual(controller.act([5, -1.5]), FORWARD)

    def test_stop_overrides_recovery_and_reset_clears_history(self):
        controller = make_controller("recovery", self.config)
        self.trigger(controller)
        self.assertEqual(controller.act([0.1, 2]), STOP)
        self.assertEqual(controller.state, "stopped")
        self.assertEqual(controller.diagnostics["turn_remaining"], 0)
        controller.reset()
        self.assertEqual(controller.diagnostics["action_count"], 0)
        self.assertEqual(controller.recovery_count, 0)
        self.assertEqual(controller.blocked_forward_total, 0)
        self.assertIsNone(controller.previous_action)
        self.trigger(controller)  # Initial recovery side resets as well.

    def test_no_commit_ablation_changes_only_commitment(self):
        controller = make_controller("recovery_no_commit", self.config)
        self.assertEqual(controller.config, replace(self.config, recovery_forward_steps=0))
        self.trigger(controller)
        controller.act([5, -0.5])
        controller.act([5, -1])
        self.assertEqual(controller.act([5, -1.5]), RIGHT)
        self.assertEqual(controller.state, "navigate")

    def test_immediate_ablation_changes_only_trigger(self):
        controller = make_controller("recovery_immediate", self.config)
        self.assertEqual(controller.config, replace(self.config, blocked_steps=1))
        self.assertEqual(controller.act([5, 0]), FORWARD)
        self.assertEqual(controller.act([5, 0]), LEFT)

    def test_turn_budget_rounds_up_and_can_start_right(self):
        config = replace(self.config, blocked_steps=1, turn_angle_deg=20, recovery_turn_deg=45, initial_turn="right")
        controller = make_controller("recovery", config)
        controller.act([5, 0])
        self.assertEqual(controller.act([5, 0]), RIGHT)
        self.assertEqual(controller.diagnostics["turn_remaining"], 2)


class ConfigurationTests(unittest.TestCase):
    def test_invalid_configuration_is_rejected(self):
        invalid = [
            {"blocked_steps": 0}, {"blocked_steps": 1.2}, {"blocked_steps": True},
            {"recovery_forward_steps": -1}, {"turn_angle_deg": 0},
            {"recovery_turn_deg": 181}, {"initial_turn": "north"},
            {"blocked_displacement_m": float("nan")},
        ]
        for kwargs in invalid:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                ControllerConfig(**kwargs)
        with self.assertRaises(ValueError):
            make_controller("oracle")  # Oracle must remain a separate evaluator.


if __name__ == "__main__":
    unittest.main()
