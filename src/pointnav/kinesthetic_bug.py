"""Kinesthetic Pledge-Bug (KPB): Zero-map PointGoal-only embodied navigation.

This module implements a deterministic finite-state collision-recovery controller
that uses *strictly* the unmodified two-float ``pointgoal_with_gps_compass``
observation ``[distance_m, angle_rad]`` and its own discrete action history. It
never receives world-coordinate goals, simulator pose, depth/RGB imagery,
top-down maps, ground-truth collision flags, or shortest-path actions.

Four coupled geometric invariants drive navigation without any occupancy map:
1. Three-regime kinesthetic deflection sensing ``(df, dl)`` in the ego frame,
   separating free motion, doorway/wall channeling, and dead-stop blockages,
   with a sustained-graze wall-clearance reflex during ``navigate``.
2. Tactile-prioritized bidirectional forward-hemisphere tangent discovery
   (``cone_probe``), searching both forward quadrants up to 90 deg before ever
   retreating backward out of a concave alcove.
3. Multi-scale AIMD wall-hugging (``boundary_follow``), smoothly backing off
   wall checks on long walls while clamping to fine 0.25 m resolution near
   goals and inside narrow-doorway loop zones.
4. Unified Goal-Relative Pledge Winding ``W_goal = (psi - phi) * hand`` plus
   start-anchored ego odometry reconstructed strictly from ``[r, theta]``,
   governing *both* topological unwinding exit (allowing escape into open halls
   even when ``r >= r_hit``) and Jordan-curve loop immunity with post-flip
   re-anchoring.

This module has zero third-party dependencies.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import atan2, cos, degrees, hypot, isfinite, radians, sin
from numbers import Integral
from typing import Dict, List, Optional, Sequence, Tuple, Union

from .controllers import FORWARD, LEFT, RIGHT, STOP, _pointgoal


def wrap_angle(angle_rad: float) -> float:
    """Wrap an angle in radians into ``(-pi, pi]``."""
    return atan2(sin(angle_rad), cos(angle_rad))


@dataclass(frozen=True)
class KPBConfig:
    """Configuration for the Kinesthetic Pledge-Bug (KPB) controller.

    The first three fields match the course Track-5 baseline exactly and stay
    fixed across primary comparisons. Boolean ``enable_*`` flags isolate each
    architectural pillar for controlled ablations.
    """

    # Baseline-matched geometry & reactive thresholds
    stop_distance_m: float = 0.2
    alignment_threshold_deg: float = 15.0
    turn_angle_deg: float = 10.0
    step_size_m: float = 0.25

    # Pillar 1: Three-regime kinesthetic sensing, channeling & grazing reflex
    free_df_m: float = 0.23
    cone_clear_df_m: float = 0.18
    channel_df_m: float = 0.11
    hard_stall_m: float = 0.008
    stall_dr_m: float = 0.012
    stall_streak_trigger: int = 2
    lat_signal_m: float = 0.001
    channel_steer_dl_m: float = 0.015
    nav_graze_df_max_m: float = 0.22
    nav_graze_min_r_m: float = 1.0
    nav_graze_dl_m: float = 0.012
    nav_graze_streak_trigger: int = 2
    nav_graze_commit: int = 2

    # Pillar 2: Bidirectional forward-hemisphere tangent discovery
    cone_schedule_deg: Tuple[float, ...] = (30.0, 60.0, 90.0)

    # Pillar 3: Multi-scale AIMD wall-hugging
    probe_away_deg: float = 30.0
    hug_near_deg: float = 40.0
    hug_far_deg: float = 30.0
    init_far_stride: int = 1
    max_hug_stride: int = 4
    near_goal_m: float = 2.2

    # Pillar 4: Unified Pledge winding (leave + loop) & relative retreat budget
    leave_margin_m: float = 0.08
    two_hug_leave: bool = True
    pledge_unwind_tol_deg: float = 20.0
    pledge_open_steps: int = 2
    retreat_min_m: float = 2.5
    retreat_ratio: float = 0.45
    max_open_hug_deg: float = 240.0
    loop_min_travel_m: float = 2.2
    loop_revisit_radius_m: float = 0.40
    loop_heading_tol_deg: float = 35.0
    loop_winding_deg: float = 270.0
    fine_zone_radius_m: float = 2.5

    # Controlled ablation switches (all True in the primary KPB controller)
    enable_tactile_side: bool = True
    enable_bidir_cone: bool = True
    enable_channeling: bool = True
    enable_nav_graze: bool = True
    enable_aimd_stride: bool = True
    enable_pledge_unwind: bool = True
    enable_pledge_loop: bool = True

    def __post_init__(self) -> None:
        positive_floats = (
            "stop_distance_m",
            "alignment_threshold_deg",
            "turn_angle_deg",
            "step_size_m",
            "free_df_m",
            "cone_clear_df_m",
            "channel_df_m",
            "hard_stall_m",
            "stall_dr_m",
            "lat_signal_m",
            "channel_steer_dl_m",
            "nav_graze_df_max_m",
            "nav_graze_min_r_m",
            "nav_graze_dl_m",
            "probe_away_deg",
            "hug_near_deg",
            "hug_far_deg",
            "near_goal_m",
            "leave_margin_m",
            "pledge_unwind_tol_deg",
            "retreat_min_m",
            "retreat_ratio",
            "max_open_hug_deg",
            "loop_min_travel_m",
            "loop_revisit_radius_m",
            "loop_heading_tol_deg",
            "loop_winding_deg",
            "fine_zone_radius_m",
        )
        for name in positive_floats:
            val = getattr(self, name)
            if not isfinite(val) or val <= 0:
                raise ValueError(f"{name} must be finite and positive")
        if self.alignment_threshold_deg >= 180 or self.turn_angle_deg > 180:
            raise ValueError("alignment_threshold_deg must be <180 and turn_angle_deg <=180")
        if not (self.channel_df_m < self.free_df_m):
            raise ValueError("channel_df_m must be strictly less than free_df_m")
        if not self.cone_schedule_deg or any(
            not isfinite(a) or a <= 0 or a > 180 for a in self.cone_schedule_deg
        ):
            raise ValueError("cone_schedule_deg must contain angles in (0, 180]")
        if list(self.cone_schedule_deg) != sorted(self.cone_schedule_deg):
            raise ValueError("cone_schedule_deg must be sorted ascending")
        for name, minimum in (
            ("stall_streak_trigger", 1),
            ("nav_graze_streak_trigger", 1),
            ("nav_graze_commit", 0),
            ("init_far_stride", 1),
            ("max_hug_stride", 1),
            ("pledge_open_steps", 1),
        ):
            val = getattr(self, name)
            if isinstance(val, bool) or not isinstance(val, Integral) or val < minimum:
                raise ValueError(f"{name} must be an integer >= {minimum}")


class KinestheticPledgeBugController:
    """Deterministic zero-map PointGoal-only Kinesthetic Pledge-Bug controller."""

    def __init__(self, config: Optional[KPBConfig] = None) -> None:
        self.config = config if config is not None else KPBConfig()
        self.reset()

    def reset(self) -> None:
        """Reset all per-episode memory and odometry."""
        self.state: str = "navigate"
        self.previous_action: Optional[int] = None
        self._prev_pg: Optional[Tuple[float, float]] = None

        # Exact cumulative ego heading and start-anchored ego odometry
        self.psi: float = 0.0
        self.phi: Optional[float] = None
        self.goal_xy: Optional[Tuple[float, float]] = None
        self.pos_xy: Tuple[float, float] = (0.0, 0.0)

        # Counters & telemetry
        self.action_count: int = 0
        self.recovery_count: int = 0
        self.recovery_action_count: int = 0
        self.blocked_streak: int = 0
        self.blocked_forward_total: int = 0
        self.inferred_displacement_m: Optional[float] = None
        self.forward_disp_m: Optional[float] = None
        self.lateral_disp_m: Optional[float] = None

        # Navigate kinesthetic state
        self._recent_slide_side: int = 0
        self._low_prog_streak: int = 0
        self._graze_streak: int = 0
        self._nav_fwd_commit: int = 0

        # Turn queue & bidirectional cone discovery state
        self._turn_queue: int = 0
        self._turn_dir: int = 1
        self._post_flip_reset: bool = False
        self._hit_psi: float = 0.0
        self._cone_primary_hand: int = 1
        self._cone_stage: int = 0
        self._cone_offset_deg: float = 0.0

        # Boundary-follow & Pledge topological state
        self.hand: int = 1
        self._r_hit: float = float("inf")
        self._r_best: float = float("inf")
        self._hit_xy: Tuple[float, float] = (0.0, 0.0)
        self._bf_travel: float = 0.0
        self._free_streak: int = 0
        self._free_hug_streak: int = 0
        self._open_goal_streak: int = 0
        self.hug_stride: int = 1
        self._open_hug_deg: float = 0.0
        self._last_was_hug: bool = False
        self._retreat_budget: float = self.config.retreat_min_m
        self._bf_trail: List[Tuple[float, float, float]] = []
        self._hit_history: List[Tuple[float, float, int]] = []
        self._fine_zones: List[Tuple[float, float]] = []
        self.loop_breaks: int = 0
        self.fine_scan: bool = False

    def _queue_turn(self, direction: int, deg: float) -> None:
        steps = int(round(abs(deg) / self.config.turn_angle_deg))
        if steps <= 0:
            self._turn_queue = 0
            return
        self._turn_dir = 1 if direction > 0 else -1
        self._turn_queue = steps

    def _queue_turn_to_psi(self, target_psi: float) -> None:
        delta_deg = degrees(wrap_angle(target_psi - self.psi))
        steps = int(round(abs(delta_deg) / self.config.turn_angle_deg))
        if steps <= 0:
            self._turn_queue = 0
            return
        self._turn_dir = 1 if delta_deg > 0 else -1
        self._turn_queue = steps

    def _reactive_action(self, r: float, ang: float) -> int:
        if r < self.config.stop_distance_m:
            return STOP
        if abs(ang) > radians(self.config.alignment_threshold_deg):
            return LEFT if ang > 0 else RIGHT
        return FORWARD

    def _update_odometry(self, r: float, ang: float) -> None:
        dpsi = radians(self.config.turn_angle_deg)
        if self.previous_action == LEFT:
            self.psi += dpsi
        elif self.previous_action == RIGHT:
            self.psi -= dpsi
        wga = self.psi + ang
        if self.goal_xy is None:
            self.goal_xy = (r * cos(ang), r * sin(ang))
            self.pos_xy = (0.0, 0.0)
            self.phi = wga
        else:
            assert self.phi is not None
            self.phi += wrap_angle(wga - self.phi)
            self.pos_xy = (
                self.goal_xy[0] - r * cos(wga),
                self.goal_xy[1] - r * sin(wga),
            )

    def winding_goal_deg(self) -> float:
        """Return signed Goal-Relative Pledge Winding angle in degrees.

        Positive values indicate net avoidance rotation in direction ``hand``
        away from the unwrapped goal ray; returning to ``<= 0`` indicates
        topological unwinding around the obstacle boundary.
        """
        if self.phi is None:
            return 0.0
        return degrees((self.psi - self.phi) * self.hand)

    def _realign_phi(self, ang: float) -> None:
        self.phi = self.psi + ang

    def _in_fine_zone(self) -> bool:
        px, py = self.pos_xy
        rad = self.config.fine_zone_radius_m
        for fx, fy in self._fine_zones:
            if hypot(px - fx, py - fy) < rad:
                return True
        return False

    def _choose_primary_hand(self, ang: float, dl: float) -> int:
        px, py = self.pos_xy
        for hx, hy, prev_h in reversed(self._hit_history):
            if hypot(px - hx, py - hy) < 0.50:
                return -prev_h
        if self.config.enable_tactile_side:
            if abs(dl) > self.config.lat_signal_m:
                return 1 if dl > 0 else -1
            if self._recent_slide_side != 0:
                return self._recent_slide_side
        if abs(ang) > radians(1.0):
            return 1 if ang > 0 else -1
        return 1

    def _start_recovery(self, r: float, ang: float, df: float, dl: float, dstep: float) -> None:
        cfg = self.config
        self.recovery_count += 1
        self._r_hit = r
        self._r_best = r
        self._hit_xy = self.pos_xy
        self._hit_psi = self.psi
        self._realign_phi(ang)
        self._bf_travel = 0.0
        self._free_streak = 0
        self._free_hug_streak = 0
        self._open_goal_streak = 0
        self.fine_scan = self._in_fine_zone()
        self.hug_stride = (
            1
            if (not cfg.enable_aimd_stride or self.fine_scan or r < cfg.near_goal_m)
            else cfg.init_far_stride
        )
        self._open_hug_deg = 0.0
        self._last_was_hug = False
        self._post_flip_reset = False
        self.loop_breaks = 0
        self._graze_streak = 0
        self._nav_fwd_commit = 0
        self._retreat_budget = max(cfg.retreat_min_m, cfg.retreat_ratio * r)
        self._bf_trail = [(self.pos_xy[0], self.pos_xy[1], self.psi)]
        self.hand = self._choose_primary_hand(ang, dl)
        self._cone_primary_hand = self.hand
        self._hit_history.append((self.pos_xy[0], self.pos_xy[1], self.hand))

        sched = cfg.cone_schedule_deg
        first_deg = sched[0]
        if cfg.enable_tactile_side and dstep >= 0.04 and abs(dl) > 0.005 and (dl * self.hand > 0):
            tan_deg = degrees(atan2(abs(dl), max(df, 1e-4)))
            first_deg = max(20.0, min(90.0, round(tan_deg / 10.0) * 10.0))

        self.state = "cone_probe"
        self._cone_stage = 0
        self._cone_offset_deg = first_deg
        self._queue_turn(self.hand, first_deg)

    def _detect_loop(self) -> bool:
        cfg = self.config
        if not cfg.enable_pledge_loop:
            return False
        if self._bf_travel < cfg.loop_min_travel_m or len(self._bf_trail) < 12:
            return False
        px, py = self.pos_xy
        heading_tol = radians(cfg.loop_heading_tol_deg)
        for ox, oy, opsi in self._bf_trail[:-10]:
            if hypot(px - ox, py - oy) < cfg.loop_revisit_radius_m:
                if abs(wrap_angle(self.psi - opsi)) < heading_tol:
                    if abs(degrees(self.psi - opsi)) >= cfg.loop_winding_deg or self._bf_travel >= 5.0:
                        return True
        return False

    def _effective_stride(self, r: float) -> int:
        cfg = self.config
        if not cfg.enable_aimd_stride or self.fine_scan or r < cfg.near_goal_m:
            return 1
        cap = min(cfg.max_hug_stride, max(2, int(r / 1.5)))
        return min(self.hug_stride, cap)

    def _hug_deg(self, r: float) -> float:
        return self.config.hug_near_deg if r < self.config.near_goal_m else self.config.hug_far_deg

    def act(self, pointgoal: Sequence[float]) -> int:
        """Select the next discrete Habitat action from ``[distance_m, angle_rad]``."""
        cfg = self.config
        r, ang = _pointgoal(pointgoal)
        self._update_odometry(r, ang)

        df = dl = dr = dstep = None
        if self.previous_action == FORWARD and self._prev_pg is not None:
            r0, a0 = self._prev_pg
            df = r0 * cos(a0) - r * cos(ang)
            dl = r0 * sin(a0) - r * sin(ang)
            dr = r0 - r
            dstep = hypot(df, dl)
            if dstep < 0.03:
                self.blocked_streak += 1
                self.blocked_forward_total += 1
            else:
                self.blocked_streak = 0
            if self.state == "boundary_follow":
                self._bf_travel += dstep
                if dstep >= 0.05:
                    self._bf_trail.append((self.pos_xy[0], self.pos_xy[1], self.psi))
        else:
            self.blocked_streak = 0

        self.inferred_displacement_m = dstep
        self.forward_disp_m = df
        self.lateral_disp_m = dl

        if r < cfg.stop_distance_m:
            self.state = "stopped"
            self._turn_queue = 0
            action = STOP
        elif self.state == "navigate":
            triggered = False
            graze_action: Optional[int] = None
            if df is not None and dl is not None and dr is not None and dstep is not None:
                if df < cfg.free_df_m:
                    if abs(dl) > cfg.lat_signal_m:
                        self._recent_slide_side = 1 if dl > 0 else -1
                    if dstep < cfg.hard_stall_m and dr < cfg.stall_dr_m:
                        self._start_recovery(r, ang, df, dl, dstep)
                        triggered = True
                    elif dr < cfg.stall_dr_m:
                        self._low_prog_streak += 1
                        if self._low_prog_streak >= cfg.stall_streak_trigger:
                            self._start_recovery(r, ang, df, dl, dstep)
                            triggered = True
                    else:
                        self._low_prog_streak = 0
                        if (
                            cfg.enable_nav_graze
                            and r > cfg.nav_graze_min_r_m
                            and df < cfg.nav_graze_df_max_m
                            and abs(dl) > cfg.nav_graze_dl_m
                            and abs(ang) <= radians(cfg.alignment_threshold_deg)
                        ):
                            self._graze_streak += 1
                            if self._graze_streak >= cfg.nav_graze_streak_trigger:
                                graze_action = LEFT if dl > 0 else RIGHT
                                self._nav_fwd_commit = cfg.nav_graze_commit
                                self._graze_streak = 0
                        else:
                            self._graze_streak = 0
                else:
                    self._low_prog_streak = 0
                    self._graze_streak = 0
                    self._recent_slide_side = 0
            if not triggered:
                if graze_action is not None:
                    action = graze_action
                elif self._nav_fwd_commit > 0:
                    self._nav_fwd_commit -= 1
                    action = FORWARD
                else:
                    action = self._reactive_action(r, ang)

        # CONE_PROBE: Bidirectional Forward-Hemisphere Tangent Discovery
        if r >= cfg.stop_distance_m and self.state == "cone_probe":
            self._r_best = min(self._r_best, r)
            if self._turn_queue > 0:
                action = LEFT if self._turn_dir > 0 else RIGHT
                self._turn_queue -= 1
            elif df is not None and dstep is not None:
                if df >= cfg.cone_clear_df_m:
                    self.state = "boundary_follow"
                    self._free_streak = 1
                    self._free_hug_streak = 0
                    self._open_goal_streak = 0
                    self._bf_travel = dstep
                    self._bf_trail = [
                        (self._hit_xy[0], self._hit_xy[1], self._hit_psi),
                        (self.pos_xy[0], self.pos_xy[1], self.psi),
                    ]
                    if self._hit_history:
                        hx, hy, _ = self._hit_history[-1]
                        self._hit_history[-1] = (hx, hy, self.hand)
                    if r < self._r_hit - cfg.leave_margin_m and abs(ang) <= radians(cfg.alignment_threshold_deg):
                        self.state = "navigate"
                        self._low_prog_streak = 0
                        action = FORWARD
                    else:
                        k_hug = self._effective_stride(r)
                        if self._free_streak >= k_hug and abs(ang) > radians(cfg.alignment_threshold_deg):
                            self._free_streak = 0
                            hug_deg = self._hug_deg(r)
                            if (ang * (-self.hand) > 0) and abs(degrees(ang)) < hug_deg:
                                hug_deg = max(10.0, round(abs(degrees(ang)) / 10.0) * 10.0)
                            self._open_hug_deg = hug_deg
                            self._last_was_hug = True
                            self._queue_turn(-self.hand, hug_deg)
                            action = LEFT if self._turn_dir > 0 else RIGHT
                            self._turn_queue -= 1
                        else:
                            action = FORWARD
                else:
                    next_deg: Optional[float] = None
                    for deg in cfg.cone_schedule_deg:
                        if deg > self._cone_offset_deg + 1e-6:
                            next_deg = deg
                            break
                    if next_deg is not None:
                        delta = next_deg - self._cone_offset_deg
                        self._cone_offset_deg = next_deg
                        self._queue_turn(self.hand, delta)
                        action = LEFT if self._turn_dir > 0 else RIGHT
                        self._turn_queue -= 1
                    elif cfg.enable_bidir_cone and self._cone_stage == 0:
                        self._cone_stage = 1
                        self.hand = -self._cone_primary_hand
                        self._cone_offset_deg = cfg.cone_schedule_deg[0]
                        target_psi = self._hit_psi + self.hand * radians(self._cone_offset_deg)
                        self._queue_turn_to_psi(target_psi)
                        action = LEFT if self._turn_dir > 0 else RIGHT
                        self._turn_queue -= 1
                    else:
                        self.state = "boundary_follow"
                        self._free_streak = 0
                        self._open_hug_deg = 0.0
                        self._open_goal_streak = 0
                        self._bf_trail = [(self.pos_xy[0], self.pos_xy[1], self.psi)]
                        self._queue_turn(self.hand, cfg.probe_away_deg)
                        action = LEFT if self._turn_dir > 0 else RIGHT
                        self._turn_queue -= 1
            else:
                action = FORWARD

        # BOUNDARY_FOLLOW: Three-Regime Channeling, AIMD Hugging & Unified Pledge Leave/Loop
        elif r >= cfg.stop_distance_m and self.state == "boundary_follow":
            self._r_best = min(self._r_best, r)
            if self._turn_queue > 0:
                action = LEFT if self._turn_dir > 0 else RIGHT
                self._turn_queue -= 1
            else:
                if self._post_flip_reset:
                    # Re-anchor winding and loop trail strictly AFTER the 180-deg flip completes
                    self._post_flip_reset = False
                    self._bf_travel = 0.0
                    self._bf_trail = [(self.pos_xy[0], self.pos_xy[1], self.psi)]
                    self._realign_phi(ang)

                loop_hit = self._detect_loop()
                anchor_r = min(self._r_hit, self._r_best)
                retreat_hit = (
                    cfg.enable_pledge_loop
                    and self._retreat_budget > 0
                    and r > anchor_r + self._retreat_budget
                )

                if loop_hit or retreat_hit:
                    if retreat_hit:
                        self._retreat_budget *= 2.0
                    self.loop_breaks += 1
                    self._bf_travel = 0.0
                    self._bf_trail = []
                    self._free_streak = 0
                    self._free_hug_streak = 0
                    self._open_goal_streak = 0
                    self.hug_stride = 1
                    self._open_hug_deg = 0.0
                    self._last_was_hug = False
                    if loop_hit:
                        self.fine_scan = True
                        self._fine_zones.append(self.pos_xy)
                    if self.loop_breaks <= 2:
                        self.hand = -self.hand
                        self._post_flip_reset = True
                        self._queue_turn(self.hand, 180.0)
                        action = LEFT if self._turn_dir > 0 else RIGHT
                        self._turn_queue -= 1
                    else:
                        self.state = "navigate"
                        self._low_prog_streak = 0
                        action = self._reactive_action(r, ang)
                elif df is not None and dl is not None and dr is not None and dstep is not None:
                    hard_block_thresh = cfg.channel_df_m if cfg.enable_channeling else cfg.free_df_m
                    if df < hard_block_thresh:
                        self._free_streak = 0
                        self._free_hug_streak = 0
                        self._open_goal_streak = 0
                        self._open_hug_deg = 0.0
                        if self._last_was_hug and cfg.enable_aimd_stride and not self.fine_scan:
                            self.hug_stride = min(cfg.max_hug_stride, self.hug_stride + 1)
                        turn_deg = cfg.probe_away_deg
                        if (
                            cfg.enable_tactile_side
                            and dstep >= 0.04
                            and abs(dl) > 0.005
                            and (dl * self.hand > 0)
                        ):
                            tan_deg = degrees(atan2(abs(dl), max(df, 1e-4)))
                            turn_deg = max(20.0, min(60.0, round(tan_deg / 10.0) * 10.0))
                        elif self._last_was_hug:
                            turn_deg = self._hug_deg(r)
                        self._last_was_hug = False
                        self._queue_turn(self.hand, turn_deg)
                        action = LEFT if self._turn_dir > 0 else RIGHT
                        self._turn_queue -= 1
                    elif df < cfg.free_df_m:
                        # Regime 2: Kinesthetic doorway/wall channeling
                        self._open_hug_deg = 0.0
                        self._free_hug_streak = 0
                        self._open_goal_streak = 0
                        was_hug = self._last_was_hug
                        self._last_was_hug = False
                        if was_hug and cfg.enable_aimd_stride and not self.fine_scan:
                            self.hug_stride = min(cfg.max_hug_stride, self.hug_stride + 1)
                        if r < self._r_hit - cfg.leave_margin_m and abs(ang) <= radians(cfg.alignment_threshold_deg):
                            self.state = "navigate"
                            self._low_prog_streak = 0
                            action = FORWARD
                        elif (
                            r < self._r_hit - cfg.leave_margin_m
                            and (ang * self.hand >= 0)
                            and abs(ang) <= radians(90.0)
                        ):
                            self.state = "navigate"
                            self._low_prog_streak = 0
                            action = self._reactive_action(r, ang)
                        elif abs(dl) > cfg.channel_steer_dl_m:
                            action = LEFT if dl > 0 else RIGHT
                        else:
                            action = FORWARD
                    else:
                        # Regime 3: Free unobstructed step
                        self._free_streak += 1
                        was_hug = self._last_was_hug
                        self._last_was_hug = False
                        if was_hug:
                            self.hug_stride = 1
                            self._free_hug_streak += 1
                        else:
                            self._free_hug_streak = 0

                        w_goal = self.winding_goal_deg()
                        facing_goal = abs(ang) <= radians(cfg.alignment_threshold_deg)
                        unwound = (w_goal <= cfg.pledge_unwind_tol_deg) and (w_goal >= -60.0)
                        if facing_goal and dr > 0.15:
                            self._open_goal_streak += 1
                        else:
                            self._open_goal_streak = 0

                        dist_from_hit = hypot(
                            self.pos_xy[0] - self._hit_xy[0],
                            self.pos_xy[1] - self._hit_xy[1],
                        )

                        # Exit 1: DistBug progress leave (strictly closer than hit point)
                        if r < self._r_hit - cfg.leave_margin_m and facing_goal:
                            self.state = "navigate"
                            self._low_prog_streak = 0
                            action = FORWARD
                        elif was_hug and r < self._r_hit - cfg.leave_margin_m and (ang * (-self.hand) >= 0):
                            self.state = "navigate"
                            self._low_prog_streak = 0
                            action = self._reactive_action(r, ang)
                        elif (
                            r < self._r_hit - cfg.leave_margin_m
                            and (ang * self.hand >= 0)
                            and abs(ang) <= radians(90.0)
                        ):
                            self.state = "navigate"
                            self._low_prog_streak = 0
                            action = self._reactive_action(r, ang)
                        # Exit 2: Unified Pledge Topological Unwinding Leave (even when r >= r_hit)
                        elif (
                            cfg.enable_pledge_unwind
                            and unwound
                            and facing_goal
                            and self._open_goal_streak >= cfg.pledge_open_steps
                            and dist_from_hit >= 0.45
                        ):
                            self.state = "navigate"
                            self._low_prog_streak = 0
                            action = FORWARD
                        # Exit 3: Two-hug open-space corner clearance
                        elif (
                            cfg.two_hug_leave
                            and self._free_hug_streak >= 2
                            and abs(ang) <= radians(75.0)
                            and r <= self._r_hit + 0.35
                        ):
                            self.state = "navigate"
                            self._low_prog_streak = 0
                            action = self._reactive_action(r, ang)
                        else:
                            if facing_goal and (r < self._r_hit or (cfg.enable_pledge_unwind and unwound)):
                                action = FORWARD
                            else:
                                k_hug = self._effective_stride(r)
                                if self._free_streak >= k_hug:
                                    self._free_streak = 0
                                    if self._open_hug_deg >= cfg.max_open_hug_deg:
                                        self._open_hug_deg = 0.0
                                        self.state = "navigate"
                                        self._low_prog_streak = 0
                                        action = self._reactive_action(r, ang)
                                    else:
                                        base_hug = self._hug_deg(r)
                                        hug_deg = base_hug
                                        if was_hug and (ang * (-self.hand) > 0):
                                            hug_deg = min(
                                                60.0,
                                                max(base_hug, round(abs(degrees(ang)) / 10.0) * 10.0),
                                            )
                                        elif (ang * (-self.hand) > 0) and abs(degrees(ang)) < hug_deg:
                                            hug_deg = max(10.0, round(abs(degrees(ang)) / 10.0) * 10.0)
                                        self._open_hug_deg += hug_deg
                                        self._last_was_hug = True
                                        self._queue_turn(-self.hand, hug_deg)
                                        action = LEFT if self._turn_dir > 0 else RIGHT
                                        self._turn_queue -= 1
                                else:
                                    action = FORWARD
                else:
                    action = FORWARD

        if self.state in ("cone_probe", "boundary_follow"):
            self.recovery_action_count += 1
        self._prev_pg = (r, ang)
        self.previous_action = action
        self.action_count += 1
        return action

    @property
    def diagnostics(self) -> Dict[str, Union[str, int, float, bool, None]]:
        """Read-only telemetry for analysis; never alters decisions."""
        return {
            "state": self.state,
            "action_count": self.action_count,
            "previous_action": self.previous_action,
            "recovery_count": self.recovery_count,
            "recovery_action_count": self.recovery_action_count,
            "blocked_streak": self.blocked_streak,
            "blocked_forward_total": self.blocked_forward_total,
            "inferred_displacement_m": self.inferred_displacement_m,
            "forward_disp_m": self.forward_disp_m,
            "lateral_disp_m": self.lateral_disp_m,
            "winding_goal_deg": self.winding_goal_deg(),
            "hand": self.hand,
            "hug_stride": self.hug_stride,
            "loop_breaks": self.loop_breaks,
            "fine_scan": self.fine_scan,
        }


KPB_ABLATION_OVERRIDES: Dict[str, Dict[str, object]] = {
    "kpb": {},
    "kpb_no_tactile": {"enable_tactile_side": False},
    "kpb_no_bidir": {"enable_bidir_cone": False},
    "kpb_no_channeling": {"enable_channeling": False},
    "kpb_no_nav_graze": {"enable_nav_graze": False},
    "kpb_no_aimd": {"enable_aimd_stride": False},
    "kpb_no_pledge_unwind": {"enable_pledge_unwind": False},
    "kpb_no_pledge_loop": {"enable_pledge_loop": False},
}


def make_kpb_controller(name: str = "kpb", config: Optional[KPBConfig] = None) -> KinestheticPledgeBugController:
    """Construct the primary KPB controller or a single-pillar ablation."""
    if name not in KPB_ABLATION_OVERRIDES:
        raise ValueError(f"Unknown KPB controller variant {name!r}")
    base = config if config is not None else KPBConfig()
    overrides = KPB_ABLATION_OVERRIDES[name]
    effective = replace(base, **overrides) if overrides else base
    return KinestheticPledgeBugController(effective)
