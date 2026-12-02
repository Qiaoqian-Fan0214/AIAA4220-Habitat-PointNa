"""Sensor-modality frontier extensions using Track 5 #2 3-bin depth clearance.

These controllers are NOT the primary 2-float comparison; they establish the
sensor-efficiency frontier by comparing:
1. ``ReactiveDepthController``: standalone Track 5 #2 central depth avoidance
   without KPB topology (shows why raw depth without topological memory fails).
2. ``KPBDepthController``: fuses a narrow robot-width 3-bin depth lookahead
   (left / center / right) with KPB v2.0's Pledge-Bug topology.

Zero Habitat dependency; operates on ``(d_left, d_center, d_right)`` depth
clearances extracted from a central horizontal depth band.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite, radians
from typing import Optional, Sequence, Tuple

from .controllers import FORWARD, LEFT, RIGHT, STOP, _pointgoal
from .kinesthetic_bug import KPBConfig, KinestheticPledgeBugController


def _validate_depth_3bin(depth_3bin: Sequence[float]) -> Tuple[float, float, float]:
    if len(depth_3bin) != 3:
        raise ValueError("depth_3bin must contain exactly (left_m, center_m, right_m)")
    vals = tuple(float(v) for v in depth_3bin)
    if any(not isfinite(v) or v < 0 for v in vals):
        raise ValueError("depth_3bin values must be finite and nonnegative")
    return vals  # type: ignore[return-value]


def extract_narrow_3bin_depth(depth_image, max_depth_m: float = 10.0) -> Tuple[float, float, float]:
    """Compute robust 3-bin clearances (left, narrow center, right) in meters.

    The central beam spans columns ``[0.39W, 0.61W]`` (~22 deg of a 90 deg FOV),
    matching the 0.20 m agent cylinder width at 0.50 m lookahead, over vertical
    body band ``[0.35H, 0.65H]``. Zero-depth mesh holes (``<= 0.01 m``) are
    excluded before taking lower percentiles.
    """
    import numpy as np

    d = np.asarray(depth_image, dtype=np.float32)
    if d.ndim == 3:
        d = d[:, :, 0]
    d = d * float(max_depth_m)
    h, w = d.shape
    band = d[int(h * 0.35) : int(h * 0.65), :]

    def _pct(region, q: float) -> float:
        valid = region[region > 0.01]
        return float(np.percentile(valid, q)) if valid.size > 0 else float(max_depth_m)

    c1 = int(w * 0.39)
    c2 = int(w * 0.61)
    return (_pct(band[:, :c1], 25.0), _pct(band[:, c1:c2], 15.0), _pct(band[:, c2:], 25.0))


class ReactiveDepthController:
    """Standalone Track 5 #2 reactive 3-bin depth avoidance (no Pledge topology)."""

    def __init__(self, clear_m: float = 0.45, stop_distance_m: float = 0.2, alignment_threshold_deg: float = 15.0) -> None:
        self.clear_m = clear_m
        self.stop_distance_m = stop_distance_m
        self.alignment_threshold_deg = alignment_threshold_deg
        self.reset()

    def reset(self) -> None:
        self.state = "navigate"
        self.action_count = 0
        self.recovery_count = 0

    def act_with_depth(self, pointgoal: Sequence[float], depth_3bin: Sequence[float]) -> int:
        r, ang = _pointgoal(pointgoal)
        dl, dc, dr = _validate_depth_3bin(depth_3bin)
        self.action_count += 1
        if r < self.stop_distance_m:
            self.state = "stopped"
            return STOP
        if dc < self.clear_m and r > dc + 0.12:
            self.state = "depth_avoid"
            self.recovery_count += 1
            return LEFT if dl >= dr else RIGHT
        self.state = "navigate"
        if abs(ang) > radians(self.alignment_threshold_deg):
            return LEFT if ang > 0 else RIGHT
        return FORWARD


@dataclass(frozen=True)
class KPBDepthConfig:
    nav_clear_m: float = 0.40
    probe_clear_m: float = 0.38
    bf_hug_clear_m: float = 0.36
    max_visual_skips: int = 4


class KPBDepthController(KinestheticPledgeBugController):
    """Fuses narrow-beam 3-bin depth lookahead with KPB v2.0 Pledge topology."""

    def __init__(
        self,
        config: Optional[KPBConfig] = None,
        depth_config: Optional[KPBDepthConfig] = None,
    ) -> None:
        self.depth_config = depth_config if depth_config is not None else KPBDepthConfig()
        self._vis_skip_streak = 0
        super().__init__(config)

    def reset(self) -> None:
        super().reset()
        self._vis_skip_streak = 0

    def act_with_depth(self, pointgoal: Sequence[float], depth_3bin: Sequence[float]) -> int:
        dl_d, dc_d, dr_d = _validate_depth_3bin(depth_3bin)
        r, ang = _pointgoal(pointgoal)
        cfg = self.config
        dc = self.depth_config
        if r < cfg.stop_distance_m:
            return self.act(pointgoal)

        can_skip = self._vis_skip_streak < dc.max_visual_skips

        # 1. Proactive collision-free obstacle trigger in NAVIGATE
        if (
            self.state == "navigate"
            and abs(ang) <= radians(cfg.alignment_threshold_deg)
            and dc_d < dc.nav_clear_m
            and r > dc_d + 0.15
            and can_skip
        ):
            self._vis_skip_streak += 1
            self._update_odometry(r, ang)
            side_dl = (0.05 if dl_d > dr_d else -0.05) if abs(dl_d - dr_d) > 0.10 else 0.0
            self._start_recovery(r, ang, 0.0, side_dl, 0.0)
            action = LEFT if self._turn_dir > 0 else RIGHT
            self._turn_queue -= 1
            self.recovery_action_count += 1
            self._prev_pg = (r, ang)
            self.previous_action = action
            self.action_count += 1
            return action

        # 2. Visual lookahead skip during CONE_PROBE
        if (
            self.state == "cone_probe"
            and self._turn_queue == 0
            and dc_d < dc.probe_clear_m
            and r > dc_d + 0.12
            and can_skip
        ):
            self._vis_skip_streak += 1
            self._update_odometry(r, ang)
            self._r_best = min(self._r_best, r)
            next_deg = None
            for deg in cfg.cone_schedule_deg:
                sd = self._snap_deg(deg)
                if sd > self._cone_offset_deg + 1e-6:
                    next_deg = sd
                    break
            if next_deg is not None:
                delta = next_deg - self._cone_offset_deg
                self._cone_offset_deg = next_deg
                self._queue_turn(self.hand, delta)
            elif cfg.enable_bidir_cone and self._cone_stage == 0:
                self._cone_stage = 1
                self.hand = -self._cone_primary_hand
                self._cone_offset_deg = self._snap_deg(cfg.cone_schedule_deg[0])
                target_psi = self._hit_psi + self.hand * radians(self._cone_offset_deg)
                self._queue_turn_to_psi(target_psi)
            else:
                self.state = "boundary_follow"
                self._free_streak = 0
                self._open_hug_deg = 0.0
                self._open_goal_streak = 0
                self._bf_trail = [(self.pos_xy[0], self.pos_xy[1], self.psi)]
                self._queue_turn(self.hand, self._snap_deg(cfg.probe_away_deg))
            action = LEFT if self._turn_dir > 0 else RIGHT
            self._turn_queue -= 1
            self.recovery_action_count += 1
            self._prev_pg = (r, ang)
            self.previous_action = action
            self.action_count += 1
            return action

        # 3. Visual lookahead guard on hug-back checks in BOUNDARY_FOLLOW (leaves doorways open!)
        if (
            self.state == "boundary_follow"
            and self._turn_queue == 0
            and not self._post_flip_reset
            and self._last_was_hug
            and dc_d < dc.bf_hug_clear_m
            and r > dc_d + 0.12
            and can_skip
        ):
            self._vis_skip_streak += 1
            self._update_odometry(r, ang)
            self._r_best = min(self._r_best, r)
            self._free_streak = 0
            self._free_hug_streak = 0
            self._open_goal_streak = 0
            self._open_hug_deg = 0.0
            if cfg.enable_aimd_stride and not self.fine_scan:
                self.hug_stride = min(cfg.max_hug_stride, self.hug_stride + 1)
            turn_deg = self._hug_deg(r)
            self._last_was_hug = False
            self._queue_turn(self.hand, turn_deg)
            action = LEFT if self._turn_dir > 0 else RIGHT
            self._turn_queue -= 1
            self.recovery_action_count += 1
            self._prev_pg = (r, ang)
            self.previous_action = action
            self.action_count += 1
            return action

        action = self.act(pointgoal)
        if action == FORWARD:
            self._vis_skip_streak = 0
        return action
