"""Deterministic unit & contract tests for Kinesthetic Pledge-Bug (KPB).

These tests require no Habitat installation and verify the strict 2-float
observation boundary, ego-odometry reconstruction, three-regime contact
dynamics, bidirectional cone discovery, AIMD wall-hugging, unified Pledge
winding (leave + loop), post-flip re-anchoring, and reset isolation.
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
        # Alignment > 15 deg turns left/right; <= 15 deg moves forward; < 0.2 stops.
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
        # Simulate exact turns + forward steps in 2D and verify reconstructed ego pose
        script = [
            (0.0, 0.0),   # initial
            (0.0, 0.0),   # after LEFT
            (0.0, 0.0),   # after LEFT
            (0.25, 0.0),  # forward step along psi
        ]
        # Drive manually by feeding exact polar pointgoals matching each action
        for step in range(8):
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

    def test_hard_stall_triggers_cone_probe_immediately_and_uses_lateral_sign(self):
        ctrl = make_kpb_controller("kpb")
        # Step 1: facing goal at r=5.0 -> FORWARD
        self.assertEqual(ctrl.act((5.0, 0.0)), FORWARD)
        # Step 2: dead-stop wall hit (dstep < 0.008) with tiny right-side deflection (dl < 0)
        # Goal moves slightly left in ego frame => robot slid right => dl < 0 => hand = -1 (RIGHT)
        # Recall: dl = r0*sin(a0) - r1*sin(a1). If a1 = +0.0005, dl = -5*0.0005 = -0.0025 < -0.001
        act = ctrl.act((5.0, 0.0005))
        self.assertEqual(ctrl.state, "cone_probe")
        self.assertEqual(ctrl.recovery_count, 1)
        self.assertEqual(ctrl.hand, -1)
        self.assertEqual(act, RIGHT)

    def test_sustained_graze_reflex_only_fires_after_streak_and_far_from_goal(self):
        ctrl = make_kpb_controller("kpb")
        # Near goal (r <= 1.0): never deflect away from goal even on repeated grazing
        self.assertEqual(ctrl.act((0.90, 0.0)), FORWARD)
        self.assertEqual(ctrl.act((0.75, -0.04)), FORWARD)  # df=0.15, dl=+0.03 -> streak ignored (r<=1.0)
        self.assertEqual(ctrl.act((0.60, -0.08)), FORWARD)
        self.assertEqual(ctrl.state, "navigate")

        # Far from goal (r > 1.0): 2 consecutive grazing steps (df < 0.22, dl > 0.012) trigger 10-deg steer
        ctrl.reset()
        self.assertEqual(ctrl.act((5.00, 0.0)), FORWARD)
        # Step 1 graze: df = 5.0 - 4.80*cos(-0.01) ~ 0.20, dl = -4.80*sin(-0.01) ~ +0.048
        self.assertEqual(ctrl.act((4.80, -0.01)), FORWARD)
        # Step 2 graze: streak reaches 2 -> gentle LEFT turn + 2-step forward commit
        self.assertEqual(ctrl.act((4.60, -0.02)), LEFT)
        self.assertEqual(ctrl.state, "navigate")
        # Next two steps commit forward even if angle temporarily exceeds 15 deg? Wait: here angle is small
        self.assertEqual(ctrl.act((4.60, -0.35)), FORWARD)
        self.assertEqual(ctrl.act((4.40, -0.35)), FORWARD)

    def test_bidirectional_cone_switches_to_opposite_quadrant_before_retreat(self):
        ctrl = make_kpb_controller("kpb")
        # Force dead-stop wall directly ahead -> hand=+1 (default when dl=0, ang=0)
        self.assertEqual(ctrl.act((5.0, 0.0)), FORWARD)
        self.assertEqual(ctrl.act((5.0, 0.0)), LEFT)  # enters cone_probe at +30 deg (3 LEFTs)
        self.assertEqual(ctrl.state, "cone_probe")
        self.assertEqual(ctrl.hand, 1)
        # Finish 30 deg turn (2 more LEFTs), then probe FORWARD (blocked), then 60 (3 LEFTs + F blocked),
        # then 90 (3 LEFTs + F blocked) -> must flip to opposite quadrant (hand = -1, stage = 1)!
        psi = math.radians(10.0)
        saw_stage1 = False
        for _ in range(40):
            ang = wrap_angle(-psi)
            act = ctrl.act((5.0, ang))
            if act == LEFT:
                psi += math.radians(10.0)
            elif act == RIGHT:
                psi -= math.radians(10.0)
            if ctrl.state == "cone_probe" and ctrl.hand == -1:
                saw_stage1 = True
                break
        self.assertTrue(saw_stage1, "Bidirectional cone failed to probe opposite forward quadrant")

    def test_unilateral_ablation_skips_opposite_cone_quadrant(self):
        ctrl = make_kpb_controller("kpb_no_bidir")
        self.assertEqual(ctrl.act((5.0, 0.0)), FORWARD)
        self.assertEqual(ctrl.act((5.0, 0.0)), LEFT)
        psi = math.radians(10.0)
        for _ in range(40):
            ang = wrap_angle(-psi)
            act = ctrl.act((5.0, ang))
            if act == LEFT:
                psi += math.radians(10.0)
            elif act == RIGHT:
                psi -= math.radians(10.0)
            if ctrl.state == "boundary_follow":
                break
        self.assertEqual(ctrl.state, "boundary_follow")
        self.assertEqual(ctrl.hand, 1)

    def test_pledge_unwinding_leaves_open_hall_even_when_farther_than_hit(self):
        ctrl = make_kpb_controller("kpb")
        # Put controller into boundary_follow with r_hit=5.0, unwound heading pointing at goal (W_goal=0),
        # at r=6.5 > r_hit, moved > 0.45m from hit_xy, then take 2 consecutive free goal-facing steps.
        goal = (5.0, 0.0)
        ctrl.act(_pointgoal_from_pose((0.0, 0.0), 0.0, goal))
        # Simulate being in boundary_follow after escaping a concave alcove to (-1.5, 0.0) facing goal
        ctrl.state = "boundary_follow"
        ctrl._r_hit = 5.0
        ctrl._hit_xy = (0.0, 0.0)
        ctrl.hand = 1
        ctrl.psi = 0.0
        ctrl.phi = 0.0  # unwound: W_goal = 0 deg
        ctrl._prev_pg = _pointgoal_from_pose((-1.5, 0.0), 0.0, goal)
        ctrl.previous_action = FORWARD
        # Free step 1 toward goal: (-1.5,0) -> (-1.25,0), r=6.25 > r_hit=5.0
        act1 = ctrl.act(_pointgoal_from_pose((-1.25, 0.0), 0.0, goal))
        self.assertEqual(act1, FORWARD)
        self.assertEqual(ctrl.state, "boundary_follow")
        # Free step 2 toward goal: (-1.25,0) -> (-1.00,0), r=6.00 > r_hit=5.0 -> Pledge unwind leave!
        act2 = ctrl.act(_pointgoal_from_pose((-1.00, 0.0), 0.0, goal))
        self.assertEqual(act2, FORWARD)
        self.assertEqual(ctrl.state, "navigate")

    def test_pledge_loop_detection_and_post_flip_reanchoring(self):
        ctrl = make_kpb_controller("kpb")
        ctrl.act((10.0, 0.0))
        ctrl.state = "boundary_follow"
        ctrl._r_hit = 10.0
        ctrl._r_best = 10.0
        ctrl.hand = 1
        ctrl._bf_travel = 4.0
        # Populate trail showing full 360-deg winding loop returning to origin
        ctrl._bf_trail = [(0.0, 0.0, 0.0)] + [(float(i) * 0.2, 1.0, float(i) * 0.3) for i in range(1, 14)]
        ctrl.pos_xy = (0.05, 0.05)
        ctrl.psi = math.radians(360.0)
        self.assertTrue(ctrl._detect_loop())

        # Trigger loop break -> flips hand to -1, sets fine_scan=True, queues 180 deg turn,
        # and defers bf_trail & phi reset until AFTER the 180-deg flip completes!
        ctrl._prev_pg = None
        ctrl.previous_action = LEFT
        # Feed pose at (0.05, 0.05) with psi=350 deg so after previous LEFT it becomes 360 deg
        ctrl.psi = math.radians(350.0)
        act = ctrl.act((9.95, 0.0))
        self.assertEqual(ctrl.loop_breaks, 1)
        self.assertEqual(ctrl.hand, -1)
        self.assertTrue(ctrl.fine_scan)
        self.assertTrue(ctrl._post_flip_reset)
        self.assertEqual(act, RIGHT)
        # Execute remaining 17 right turns (180 deg total)
        for _ in range(17):
            self.assertEqual(ctrl.act((9.95, 0.0)), RIGHT)
        # Next call executes post_flip_reset so W_goal is anchored cleanly (NOT +180/+360!)
        ctrl.act((9.95, 0.0))
        self.assertFalse(ctrl._post_flip_reset)
        self.assertLessEqual(abs(ctrl.winding_goal_deg()), 15.0)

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
            {"channel_df_m": 0.25, "free_df_m": 0.23},
            {"cone_schedule_deg": (90.0, 30.0)},
            {"cone_schedule_deg": ()},
            {"stall_streak_trigger": 0},
            {"max_hug_stride": True},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                KPBConfig(**bad)
        with self.assertRaises(ValueError):
            make_kpb_controller("unknown_variant")


if __name__ == "__main__":
    unittest.main()
