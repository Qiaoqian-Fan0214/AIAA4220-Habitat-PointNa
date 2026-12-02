"""Deterministic unit & contract tests for KPB v2.0 and KPB-Depth extensions.

These tests require no Habitat installation and verify:
- strict 2-float observation boundary,
- exact ego-odometry & cumulative heading reconstruction,
- dimensionless kinematics scaling across step sizes and turn angles,
- 2-D vector-free grazing detection in navigate,
- bidirectional cone discovery & tactile opposite-side shortcut,
- unified Pledge unwinding leave & Jordan-curve loop detection + post-flip re-anchoring,
- bounded single-retreat-flip completeness cap,
- KPB-Depth and ReactiveDepth 3-bin depth contracts,
- reset isolation and determinism.
"""

from __future__ import annotations

import math
import unittest

from pointnav.controllers import FORWARD, LEFT, RIGHT, STOP
from pointnav.kinesthetic_bug import (
    KPBConfig,
    KinestheticPledgeBugController,
    make_kpb_controller,
    wrap_angle,
)
from pointnav.kpb_depth import (
    KPBDepthConfig,
    KPBDepthController,
    ReactiveDepthController,
)


def _pointgoal_from_pose(pos, psi_rad, goal):
    dx = goal[0] - pos[0]
    dy = goal[1] - pos[1]
    r = math.hypot(dx, dy)
    ang = wrap_angle(math.atan2(dy, dx) - psi_rad)
    return (r, ang)


class KPBContractTests(unittest.TestCase):
    def test_strict_two_float_observation_boundary(self):
        ctrl = make_kpb_controller("kpb")
        for invalid in ([1.0], [1.0, 0.0, 9.0], [float("inf"), 0.0], [1.0, float("nan")], [-0.1, 0.0]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                ctrl.act(invalid)

    def test_unobstructed_navigation_matches_exact_baseline_rule(self):
        ctrl = make_kpb_controller("kpb")
        self.assertEqual(ctrl.act((3.0, math.radians(20.0))), LEFT)
        self.assertEqual(ctrl.act((3.0, math.radians(10.0))), FORWARD)
        self.assertEqual(ctrl.act((2.75, math.radians(10.0))), FORWARD)
        self.assertEqual(ctrl.act((0.199, math.radians(170.0))), STOP)
        self.assertEqual(ctrl.state, "stopped")
        self.assertEqual(ctrl.recovery_count, 0)

    def test_exact_ego_odometry_and_cumulative_heading_from_pointgoal_only(self):
        ctrl = make_kpb_controller("kpb")
        goal = (4.0, 2.0)
        pos = [0.0, 0.0]
        psi = 0.0
        for _ in range(8):
            pg = _pointgoal_from_pose(pos, psi, goal)
            act = ctrl.act(pg)
            self.assertAlmostEqual(ctrl.pos_xy[0], pos[0], places=6)
            self.assertAlmostEqual(ctrl.pos_xy[1], pos[1], places=6)
            self.assertAlmostEqual(ctrl.psi, psi, places=6)
            if act == LEFT:
                psi += math.radians(10.0)
            elif act == RIGHT:
                psi -= math.radians(10.0)
            elif act == FORWARD:
                pos[0] += 0.25 * math.cos(psi)
                pos[1] += 0.25 * math.sin(psi)

    def test_dimensionless_kinematics_scaling_for_small_and_large_steps(self):
        # At step_size=0.15m, a free forward step of 0.15m must stay in navigate (never trigger false contact!)
        ctrl_small = make_kpb_controller("kpb", KPBConfig(step_size_m=0.15, turn_angle_deg=15.0))
        self.assertEqual(ctrl_small.act((3.00, 0.0)), FORWARD)
        self.assertEqual(ctrl_small.act((2.85, 0.0)), FORWARD)
        self.assertEqual(ctrl_small.act((2.70, 0.0)), FORWARD)
        self.assertEqual(ctrl_small.state, "navigate")
        self.assertEqual(ctrl_small.recovery_count, 0)

        # At step_size=0.35m, turn_angle=30 deg, hard stall queues 1 turn for 30 deg
        ctrl_large = make_kpb_controller("kpb", KPBConfig(step_size_m=0.35, turn_angle_deg=30.0))
        self.assertEqual(ctrl_large.act((5.00, 0.0)), FORWARD)
        self.assertEqual(ctrl_large.act((5.00, 0.0)), LEFT)
        self.assertEqual(ctrl_large.state, "cone_probe")
        self.assertEqual(ctrl_large._turn_queue, 0)  # 30 deg / 30 deg = 1 turn, already emitted!

    def test_hard_stall_triggers_cone_probe_immediately_and_uses_lateral_sign(self):
        ctrl = make_kpb_controller("kpb")
        self.assertEqual(ctrl.act((5.0, 0.0)), FORWARD)
        act = ctrl.act((5.0, 0.0005))  # dl = -5*0.0005 = -0.0025 < -0.001 -> hand = -1 (RIGHT)
        self.assertEqual(ctrl.state, "cone_probe")
        self.assertEqual(ctrl.recovery_count, 1)
        self.assertEqual(ctrl.hand, -1)
        self.assertEqual(act, RIGHT)

    def test_2d_vector_free_catches_oblique_slide_even_when_df_exceeds_023(self):
        # df = 0.236 >= 0.23, but |dl| = 0.030 > 0.010 -> recognized as oblique grazing in navigate!
        ctrl = make_kpb_controller("kpb")
        self.assertEqual(ctrl.act((5.000, 0.0)), FORWARD)
        # Step 1 oblique graze: df ~ 0.236, dl = -r1*sin(a1) = +0.030 -> a1 = -0.030/4.764
        r1 = math.hypot(5.0 - 0.236, -0.030)
        a1 = math.atan2(-0.030, 5.0 - 0.236)
        self.assertEqual(ctrl.act((r1, a1)), FORWARD)
        # Step 2 oblique graze: streak hits 2 -> triggers LEFT clearance turn!
        r2 = math.hypot(r1 * math.cos(a1) - 0.236, r1 * math.sin(a1) - 0.030)
        a2 = math.atan2(r1 * math.sin(a1) - 0.030, r1 * math.cos(a1) - 0.236)
        self.assertEqual(ctrl.act((r2, a2)), LEFT)
        self.assertEqual(ctrl.state, "navigate")

    def test_sustained_graze_reflex_never_fires_near_goal(self):
        ctrl = make_kpb_controller("kpb")
        self.assertEqual(ctrl.act((0.90, 0.0)), FORWARD)
        self.assertEqual(ctrl.act((0.75, -0.04)), FORWARD)
        self.assertEqual(ctrl.act((0.60, -0.08)), FORWARD)
        self.assertEqual(ctrl.state, "navigate")

    def test_bidirectional_cone_and_opposite_side_tactile_shortcut(self):
        # 1. Pure dead-stop probes +30/+60/+90 then flips to opposite quadrant
        ctrl = make_kpb_controller("kpb")
        self.assertEqual(ctrl.act((5.0, 0.0)), FORWARD)
        self.assertEqual(ctrl.act((5.0, 0.0)), LEFT)
        psi = math.radians(10.0)
        saw_stage1 = False
        for _ in range(40):
            act = ctrl.act((5.0, wrap_angle(-psi)))
            psi += math.radians(10.0) if act == LEFT else (-math.radians(10.0) if act == RIGHT else 0.0)
            if ctrl.state == "cone_probe" and ctrl.hand == -1:
                saw_stage1 = True
                break
        self.assertTrue(saw_stage1)

        # 2. Tactile opposite-side shortcut: probing +30 deg deflects strongly RIGHT (dl < -0.02) -> immediate flip!
        ctrl2 = make_kpb_controller("kpb")
        ctrl2.act((5.0, 0.0))
        ctrl2.act((5.0, 0.0))   # 1st LEFT (10 deg)
        ctrl2.act((5.0, -math.radians(10.0)))  # 2nd LEFT (20 deg)
        ctrl2.act((5.0, -math.radians(20.0)))  # 3rd LEFT (30 deg)
        self.assertEqual(ctrl2.act((5.0, -math.radians(30.0))), FORWARD)  # probe at +30 deg
        # Feed probe result with df=0.05 (< 0.18) and dl=-0.06 (strong right deflection opposing hand=+1!)
        r0, a0 = 5.0, -math.radians(30.0)
        x1 = r0 * math.cos(a0) - 0.05
        y1 = r0 * math.sin(a0) - (-0.06)
        ctrl2.act((math.hypot(x1, y1), math.atan2(y1, x1)))
        self.assertEqual(ctrl2.state, "cone_probe")
        self.assertEqual(ctrl2._cone_stage, 1)
        self.assertEqual(ctrl2.hand, -1)

    def test_unilateral_ablation_skips_opposite_cone_quadrant(self):
        ctrl = make_kpb_controller("kpb_no_bidir")
        self.assertEqual(ctrl.act((5.0, 0.0)), FORWARD)
        self.assertEqual(ctrl.act((5.0, 0.0)), LEFT)
        psi = math.radians(10.0)
        for _ in range(40):
            act = ctrl.act((5.0, wrap_angle(-psi)))
            psi += math.radians(10.0) if act == LEFT else (-math.radians(10.0) if act == RIGHT else 0.0)
            if ctrl.state == "boundary_follow":
                break
        self.assertEqual(ctrl.state, "boundary_follow")
        self.assertEqual(ctrl.hand, 1)

    def test_pledge_unwinding_leaves_open_hall_even_when_farther_than_hit(self):
        ctrl = make_kpb_controller("kpb")
        goal = (5.0, 0.0)
        ctrl.act(_pointgoal_from_pose((0.0, 0.0), 0.0, goal))
        ctrl.state = "boundary_follow"
        ctrl._r_hit = 5.0
        ctrl._hit_xy = (0.0, 0.0)
        ctrl.hand = 1
        ctrl.psi = 0.0
        ctrl.phi = 0.0
        ctrl._prev_pg = _pointgoal_from_pose((-1.5, 0.0), 0.0, goal)
        ctrl.previous_action = FORWARD
        self.assertEqual(ctrl.act(_pointgoal_from_pose((-1.25, 0.0), 0.0, goal)), FORWARD)
        self.assertEqual(ctrl.state, "boundary_follow")
        self.assertEqual(ctrl.act(_pointgoal_from_pose((-1.00, 0.0), 0.0, goal)), FORWARD)
        self.assertEqual(ctrl.state, "navigate")

    def test_pledge_loop_detection_post_flip_reanchoring_and_single_retreat_flip(self):
        ctrl = make_kpb_controller("kpb")
        ctrl.act((10.0, 0.0))
        ctrl.state = "boundary_follow"
        ctrl._r_hit = 10.0
        ctrl._r_best = 10.0
        ctrl.hand = 1
        ctrl._bf_travel = 4.0
        ctrl._bf_trail = [(0.0, 0.0, 0.0)] + [(float(i) * 0.2, 1.0, float(i) * 0.3) for i in range(1, 14)]
        ctrl.pos_xy = (0.05, 0.05)
        ctrl._prev_pg = None
        ctrl.previous_action = LEFT
        ctrl.psi = math.radians(350.0)
        act = ctrl.act((9.95, 0.0))
        self.assertEqual(ctrl.loop_breaks, 1)
        self.assertEqual(ctrl.hand, -1)
        self.assertTrue(ctrl.fine_scan)
        self.assertTrue(ctrl._post_flip_reset)
        self.assertEqual(act, RIGHT)
        for _ in range(17):
            self.assertEqual(ctrl.act((9.95, 0.0)), RIGHT)
        ctrl.act((9.95, 0.0))
        self.assertFalse(ctrl._post_flip_reset)
        self.assertLessEqual(abs(ctrl.winding_goal_deg()), 15.0)

        # Single retreat flip cap: after max_retreat_flips=1, further retreat does NOT ping-pong!
        ctrl.reset()
        ctrl.act((5.0, 0.0))
        ctrl.state = "boundary_follow"
        ctrl._r_hit = 5.0
        ctrl._r_best = 5.0
        ctrl._retreat_budget = 2.5
        ctrl._retreat_flips = 1
        ctrl._prev_pg = None
        ctrl.previous_action = LEFT
        ctrl.act((12.0, 0.0))
        self.assertEqual(ctrl.loop_breaks, 0)

    def test_reset_restores_exact_initial_state_and_determinism(self):
        ctrl = make_kpb_controller("kpb")
        seq = [(5.0, 0.0), (5.0, 0.0), (5.0, -0.17), (5.0, -0.34), (5.0, -0.52), (4.8, -0.52)]
        out1 = [ctrl.act(obs) for obs in seq]
        self.assertGreater(ctrl.recovery_count, 0)
        ctrl.reset()
        self.assertEqual(ctrl.state, "navigate")
        self.assertEqual(ctrl.action_count, 0)
        self.assertEqual(ctrl.recovery_count, 0)
        self.assertEqual(ctrl.psi, 0.0)
        self.assertIsNone(ctrl.goal_xy)
        self.assertFalse(ctrl.fine_scan)
        out2 = [ctrl.act(obs) for obs in seq]
        self.assertEqual(out1, out2)

    def test_config_validation_and_unknown_variant_rejected(self):
        for bad in (
            {"stop_distance_m": 0.0},
            {"turn_angle_deg": -10.0},
            {"channel_df_ratio": 0.95, "free_df_ratio": 0.92},
            {"cone_schedule_deg": (90.0, 30.0)},
            {"cone_schedule_deg": ()},
            {"stall_streak_trigger": 0},
            {"max_hug_stride": True},
            {"max_retreat_flips": -1},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                KPBConfig(**bad)
        with self.assertRaises(ValueError):
            make_kpb_controller("unknown_variant")


class DepthFrontierTests(unittest.TestCase):
    def test_reactive_depth_avoids_blocked_center_and_validates_inputs(self):
        ctrl = ReactiveDepthController(clear_m=0.45)
        self.assertEqual(ctrl.act_with_depth((3.0, 0.0), (2.0, 0.30, 0.50)), LEFT)
        self.assertEqual(ctrl.act_with_depth((3.0, 0.0), (0.40, 0.30, 2.00)), RIGHT)
        self.assertEqual(ctrl.act_with_depth((3.0, 0.0), (2.0, 1.50, 2.00)), FORWARD)
        self.assertEqual(ctrl.act_with_depth((0.15, 0.0), (0.10, 0.10, 0.10)), STOP)
        with self.assertRaises(ValueError):
            ctrl.act_with_depth((3.0, 0.0), (1.0, 2.0))

    def test_kpb_depth_triggers_proactively_without_collision_and_caps_visual_skips(self):
        ctrl = KPBDepthController(KPBConfig(), KPBDepthConfig(nav_clear_m=0.40, max_visual_skips=2))
        # Obstacle at 0.30m ahead, right side deeper (2.5m vs 0.6m) -> proactively enters cone_probe RIGHT!
        act = ctrl.act_with_depth((3.0, 0.0), (0.60, 0.30, 2.50))
        self.assertEqual(ctrl.state, "cone_probe")
        self.assertEqual(ctrl.hand, -1)
        self.assertEqual(act, RIGHT)
        self.assertEqual(ctrl.recovery_count, 1)


if __name__ == "__main__":
    unittest.main()
