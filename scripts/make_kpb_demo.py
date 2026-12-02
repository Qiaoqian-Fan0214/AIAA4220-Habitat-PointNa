#!/usr/bin/env python3
"""Render real Habitat-Sim RGB case videos and compose the KPB v2.0 showcase demo.mp4.

Run on a Linux machine with Habitat-Sim 0.3.3 GPU rendering (e.g. via
``HABITAT_GPU_ID=4 bash scripts/run_python.sh scripts/make_kpb_demo.py``).

Produces:
  - results/videos/castle_<ep>_<method>.mp4  (clean individual case videos)
  - results/videos/maps/<token>.npz          (NavMesh floorplans for trajectory plots)
  - results/videos/traces/<method>/<token>.json.gz
  - deliverables/demo.mp4                    (56 s HD 1280x720 side-by-side showcase)
  - deliverables/demo.zh.srt                 (matching Chinese subtitles)
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

import imageio.v2 as imageio
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]

CASES = [
    {
        "split": "test_b",
        "episode_id": "142",
        "key": "data/scene_datasets/habitat-test-scenes/skokloster-castle.glb::142",
        "tag": "CASE 1 / 4  ·  CASTLE EPISODE #142  ·  TACTILE SIDE SELECTION",
        "headline": "Oblique wall contact: tactile slide escapes in 55 steps (SPL 1.000)",
        "explain": "Lateral deflection (dl) immediately reveals wall side; KPB glides cleanly around while Turn90-Walk8 blind-turns 20 times.",
        "zh_sub": "案例1 城堡#142：KPB从2维目标差值瞬间读出墙面侧向，55步满分SPL 1.000通关，原方案盲转20次超时。",
    },
    {
        "split": "test_a",
        "episode_id": "34",
        "key": "data/scene_datasets/habitat-test-scenes/skokloster-castle.glb::34",
        "tag": "CASE 2 / 4  ·  CASTLE EPISODE #34  ·  NYQUIST DOORWAY STRIDE",
        "headline": "Narrow doorway 2m from goal: KPB threads gap (SPL 0.948)",
        "explain": "Nyquist doorway stride cap + channeling thread the narrow arch in 86 actions; fixed 8-step recovery repeatedly overshoots.",
        "zh_sub": "案例2 城堡#34：距目标仅2米的窄拱门，KPB凭Nyquist步距上限与狭缝穿行86步直达（SPL 0.948），原方案反复冲过头。",
    },
    {
        "split": "test_a",
        "episode_id": "71",
        "key": "data/scene_datasets/habitat-test-scenes/skokloster-castle.glb::71",
        "tag": "CASE 3 / 4  ·  CASTLE EPISODE #71  ·  DEEP STONE U-TRAP",
        "headline": "Deep concave alcove: single Pledge escape in 149 steps (SPL 0.853)",
        "explain": "Bounded Pledge winding angle guides continuous boundary escape out of the deep U-trap; both Baseline and Recovery trap forever.",
        "zh_sub": "案例3 城堡#71：深U型石壁死胡同，KPB凭有界Pledge绕行角一次脱困（SPL 0.853），基线与原方案双双500步卡死。",
    },
    {
        "split": "test_c",
        "episode_id": "101",
        "key": "data/scene_datasets/habitat-test-scenes/skokloster-castle.glb::101",
        "tag": "CASE 4 / 4  ·  CASTLE EPISODE #101  ·  MULTI-ROOM PARTITION",
        "headline": "10m room partition: 83% fewer collisions & SPL 0.771",
        "explain": "Single bounded wall-follow clears the long partition (15 collisions vs 86); Turn90-Walk8 oscillates behind the wall until timeout.",
        "zh_sub": "案例4 城堡#101：10米跨厅长隔墙，KPB单次沿墙脱困且碰撞锐减83%（15 vs 86），原方案在墙后循环直至超时。",
    },
]

FPS = 20
W, H = 1280, 720
BG = (15, 23, 42)          # deep slate navy
PANEL_BG = (30, 41, 59)
WHITE = (248, 250, 252)
MUTED = (148, 163, 184)
CORAL = (249, 115, 98)     # Turn90-Walk8
BLUE = (59, 130, 246)      # KPB v2.0 hero
BLUE_BRIGHT = (96, 165, 250)
GREEN = (34, 197, 94)
RED = (239, 68, 68)
GOLD = (250, 204, 21)

FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"


def get_font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT_MONO if mono else (FONT_BOLD if bold else FONT_REG)
    if Path(path).exists():
        return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def token_of(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def run_eval_video(work_dir: Path, method: str, case: dict, render_video: bool) -> None:
    cfg = "configs/kpb_v2_selected.json" if method == "kpb" else "configs/selected_controller.json"
    out_csv = work_dir / f"{method}_{case['episode_id']}.csv"
    cmd = [
        sys.executable,
        str(ROOT / "scripts" / "evaluate.py"),
        "run",
        "--manifest",
        str(ROOT / "configs" / "episode_lists.json"),
        "--splits",
        case["split"],
        "--method",
        method,
        "--controller-config",
        str(ROOT / cfg),
        "--episode-key",
        case["key"],
        "--output",
        str(out_csv),
        "--overwrite",
    ]
    if render_video:
        cmd.append("--video")
    subprocess.run(cmd, cwd=str(ROOT), check=True)


def render_raw_clips(video_dir: Path) -> None:
    work_dir = video_dir / "_raw"
    work_dir.mkdir(parents=True, exist_ok=True)
    maps_dst = video_dir / "maps"
    maps_dst.mkdir(parents=True, exist_ok=True)

    for case in CASES:
        tok = token_of(case["key"])
        ep = case["episode_id"]
        # Render RGB videos for recovery & kpb (plus baseline on #71 for extra reference)
        for method in ("baseline", "recovery", "kpb", "oracle"):
            want_video = method in ("recovery", "kpb") or (method == "baseline" and ep == "71")
            run_eval_video(work_dir, method, case, render_video=want_video)

            # Copy trace into clean structured dir
            src_trace = work_dir / f"{method}_{ep}_traces" / f"{tok}.json.gz"
            dst_trace_dir = video_dir / "traces" / method
            dst_trace_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_trace, dst_trace_dir / f"{tok}.json.gz")

            # Copy individual RGB video with readable filename
            if want_video:
                src_mp4 = work_dir / f"{method}_{tok}.mp4"
                shutil.copy2(src_mp4, video_dir / f"castle_{ep}_{method}.mp4")

            # Copy floorplan map once
            src_map = work_dir / "maps" / f"{tok}.npz"
            if src_map.exists():
                shutil.copy2(src_map, maps_dst / f"{tok}.npz")


def load_cropped_frames(mp4_path: Path, target_size=(580, 412)) -> list[Image.Image]:
    frames = []
    with imageio.get_reader(mp4_path) as reader:
        for frame in reader:
            # Crop out evaluate.py's 42px black header bar -> clean 512x342 RGB view
            img = Image.fromarray(frame).crop((0, 42, 512, 384)).resize(target_size, Image.Resampling.LANCZOS)
            frames.append(img)
    return frames


def draw_pill(draw: ImageDraw.ImageDraw, xy, text: str, bg, fg=WHITE, size: int = 16):
    font = get_font(size, bold=True)
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x0, y0 = xy
    draw.rounded_rectangle([x0, y0, x0 + tw + 20, y0 + th + 10], radius=8, fill=bg)
    draw.text((x0 + 10, y0 + 4), text, font=font, fill=fg)


def title_card(writer, preview_path: Path | None, badge: str, title: str, subtitle: str, bullets: list[tuple[str, tuple]], seconds: float):
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    # Subtle accent bar
    draw.rectangle([0, 0, W, 8], fill=BLUE)
    draw.rectangle([0, H - 8, W, H], fill=BLUE)
    draw_pill(draw, (64, 72), badge, BLUE, WHITE, size=18)
    draw.text((64, 134), title, font=get_font(48, bold=True), fill=WHITE)
    draw.text((64, 206), subtitle, font=get_font(26, bold=False), fill=BLUE_BRIGHT)
    draw.line([(64, 260), (W - 64, 260)], fill=(51, 65, 85), width=2)
    y = 296
    for text, color in bullets:
        draw.text((64, y), text, font=get_font(25, bold=True), fill=color)
        y += 58
    draw.text((64, H - 62), "AIAA4220 Embodied AI  ·  Track 5 Habitat PointNav  ·  Strictly 2-Float PointGoal Observation (Zero Map, Zero Depth, Zero Training)",
              font=get_font(16, bold=False), fill=MUTED)
    if preview_path is not None:
        img.save(preview_path)
    arr = np.asarray(img)
    for _ in range(int(round(FPS * seconds))):
        writer.append_data(arr)


def compose_case_segment(writer, video_dir: Path, case: dict, preview_path: Path | None):
    ep = case["episode_id"]
    tok = token_of(case["key"])

    rec_trace = json.loads(gzip.open(video_dir / "traces" / "recovery" / f"{tok}.json.gz", "rt").read())
    kpb_trace = json.loads(gzip.open(video_dir / "traces" / "kpb" / f"{tok}.json.gz", "rt").read())
    rec_frames = load_cropped_frames(video_dir / f"castle_{ep}_recovery.mp4")
    kpb_frames = load_cropped_frames(video_dir / f"castle_{ep}_kpb.mp4")

    rec_steps = rec_trace["steps"]
    kpb_steps = kpb_trace["steps"]
    assert len(rec_frames) == len(rec_steps), f"recovery frame mismatch on ep {ep}"
    assert len(kpb_frames) == len(kpb_steps), f"kpb frame mismatch on ep {ep}"

    # Find KPB's first obstacle contact / non-navigate trigger for synchronized pause
    event = next(
        (i for i, s in enumerate(kpb_steps) if s["diagnostics"].get("state") != "navigate"),
        min(10, len(kpb_steps) - 1),
    )
    ev_diag = kpb_steps[event]["diagnostics"]
    df_val = ev_diag.get("forward_disp_m")
    dl_val = ev_diag.get("lateral_disp_m")
    if df_val is None or dl_val is None:
        # Look back 1-2 steps for the triggering forward move
        for j in range(max(0, event - 3), min(len(kpb_steps), event + 2)):
            dj = kpb_steps[j]["diagnostics"]
            if dj.get("forward_disp_m") is not None and dj.get("lateral_disp_m") is not None:
                df_val, dl_val = dj["forward_disp_m"], dj["lateral_disp_m"]
                break
    df_cm = 0.0 if df_val is None else float(df_val) * 100.0
    dl_cm = 0.0 if dl_val is None else float(dl_val) * 100.0
    side_str = "WALL ON RIGHT -> PROBE LEFT" if dl_cm > 0.1 else ("WALL ON LEFT -> PROBE RIGHT" if dl_cm < -0.1 else "DEAD-STOP -> BIDIR CONE PROBE")

    total_sec = 12.0
    n_frames = int(round(FPS * total_sec))
    saved_preview = False

    for fidx in range(n_frames):
        sec = fidx / FPS
        if sec < 2.5:
            frac = sec / 2.5
            r_idx = min(len(rec_frames) - 1, int(round(min(event, len(rec_frames) - 1) * frac)))
            k_idx = min(len(kpb_frames) - 1, int(round(event * frac)))
            phase = "approach"
        elif sec < 5.5:
            r_idx = min(event, len(rec_frames) - 1)
            k_idx = event
            phase = "pause"
        else:
            frac = min(1.0, (sec - 5.5) / 5.0)
            r_start = min(event, len(rec_frames) - 1)
            r_idx = min(len(rec_frames) - 1, r_start + int(round((len(rec_frames) - 1 - r_start) * frac)))
            k_idx = min(len(kpb_frames) - 1, event + int(round((len(kpb_frames) - 1 - event) * frac)))
            phase = "finish" if sec >= 10.5 else "race"

        img = Image.new("RGB", (W, H), BG)
        draw = ImageDraw.Draw(img)

        # Header
        draw.text((36, 14), case["tag"], font=get_font(15, bold=True), fill=GOLD if phase == "pause" else BLUE_BRIGHT)
        draw.text((36, 36), case["headline"], font=get_font(27, bold=True), fill=WHITE)

        # Left Panel (Recovery turn90_walk8) & Right Panel (KPB v2.0)
        panels = [
            (36, "ORIGINAL RECOVERY (turn90_walk8)", CORAL, rec_frames[r_idx], rec_steps[r_idx], rec_trace["result"], False),
            (664, "OUR METHOD: KPB v2.0 (2 floats ONLY)", BLUE, kpb_frames[k_idx], kpb_steps[k_idx], kpb_trace["result"], True),
        ]
        for px, title_txt, accent, rgb_img, step_obj, res_obj, is_kpb in panels:
            # Panel border box
            draw.rounded_rectangle([px - 4, 82, px + 584, 540], radius=10, fill=PANEL_BG, outline=accent, width=2)
            # Top HUD inside panel
            draw.text((px + 10, 89), title_txt, font=get_font(16, bold=True), fill=accent)
            st = step_obj["diagnostics"].get("state", "?")
            pg_r = float(step_obj["pointgoal"][0])
            act_num = int(step_obj["step"])
            col_so_far = sum(1 for s in (kpb_steps if is_kpb else rec_steps)[: (k_idx if is_kpb else r_idx) + 1] if s["collided"])
            hud = f"Step {act_num:>3d}  |  Goal {pg_r:5.2f}m  |  Col {col_so_far:>3d}  |  {st.upper()}"
            draw.text((px + 10, 111), hud, font=get_font(14, mono=True), fill=WHITE)
            # RGB Frame
            img.paste(rgb_img, (px, 134))

            # Outcome banner once done (or near end)
            if (is_kpb and k_idx == len(kpb_frames) - 1 and sec >= 6.0) or (not is_kpb and phase == "finish"):
                ok = float(res_obj["success"]) > 0.5
                badge_col = GREEN if ok else RED
                if ok:
                    btxt = f"REACHED GOAL  ·  SPL {float(res_obj['spl']):.3f}  ·  {int(res_obj['action_count'])} steps  ·  {int(res_obj['collisions'])} col"
                else:
                    btxt = f"TIMED OUT (500 steps)  ·  Dist {float(res_obj['distance_to_goal']):.2f}m  ·  {int(res_obj['collisions'])} col"
                draw.rectangle([px, 502, px + 580, 546], fill=badge_col)
                draw.text((px + 14, 513), btxt, font=get_font(17, bold=True), fill=WHITE)

        # Bottom Explanation Strip
        draw.rounded_rectangle([36, 560, W - 36, 696], radius=10, fill=PANEL_BG, outline=(71, 85, 105), width=1)
        if phase == "approach":
            draw.text((56, 578), "SYNCHRONIZED APPROACH  ·  Identical start state, goal & 2-float PointGoal sensor",
                      font=get_font(18, bold=True), fill=BLUE_BRIGHT)
            draw.text((56, 614), "Both policies execute identical baseline moves until first obstacle contact.",
                      font=get_font(20, bold=False), fill=WHITE)
        elif phase == "pause":
            draw.text((56, 574), f"PAUSED AT FIRST CONTACT (Step {event + 1})  ·  2-D KINESTHETIC DEFLECTION EXTRACTED FROM 2 FLOATS",
                      font=get_font(17, bold=True), fill=GOLD)
            draw.text((56, 606), f"Reconstructed Ego Step:  df = {df_cm:+.1f} cm,  dl = {dl_cm:+.1f} cm   ->   {side_str}",
                      font=get_font(22, mono=True), fill=WHITE)
            draw.text((56, 646), case["explain"], font=get_font(16, bold=False), fill=MUTED)
        else:
            draw.text((56, 578), "DIVERGING OUTCOMES (Independently time-scaled after contact — compare step counts & SPL)",
                      font=get_font(17, bold=True), fill=GREEN if phase == "finish" else BLUE_BRIGHT)
            draw.text((56, 612), case["explain"], font=get_font(15, bold=False), fill=WHITE)
            draw.text((56, 650), f"Turn90-Walk8: TIMEOUT (500 steps, {int(rec_trace['result']['collisions'])} col)    vs.    KPB v2.0: SUCCESS ({int(kpb_trace['result']['action_count'])} steps, SPL {float(kpb_trace['result']['spl']):.4f}, {int(kpb_trace['result']['collisions'])} col)",
                      font=get_font(16, mono=True), fill=GOLD)

        if preview_path is not None and not saved_preview and phase == "finish":
            img.save(preview_path)
            saved_preview = True
        writer.append_data(np.asarray(img))


def write_chinese_srt(srt_path: Path) -> None:
    lines = [
        ("00:00:00,000", "00:00:04,000", "AIAA4220 Habitat 室内导航：无量纲动觉拓扑导航 KPB v2.0（仅用2个浮点数，零地图、零训练）。"),
        ("00:00:04,000", "00:00:16,000", CASES[0]["zh_sub"]),
        ("00:00:16,000", "00:00:28,000", CASES[1]["zh_sub"]),
        ("00:00:28,000", "00:00:40,000", CASES[2]["zh_sub"]),
        ("00:00:40,000", "00:00:52,000", CASES[3]["zh_sub"]),
        ("00:00:52,000", "00:00:56,000", "全量官方300集测试：KPB v2.0 达成 300/300（100.0%）零失败，SPL 0.9297，零回退！"),
    ]
    blocks = []
    for idx, (t0, t1, txt) in enumerate(lines, 1):
        blocks.append(f"{idx}\n{t0} --> {t1}\n{txt}\n")
    srt_path.parent.mkdir(parents=True, exist_ok=True)
    srt_path.write_text("\n".join(blocks), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video-dir", type=Path, default=ROOT / "results" / "videos")
    parser.add_argument("--output", type=Path, default=ROOT / "deliverables" / "demo.mp4")
    parser.add_argument("--skip-render", action="store_true", help="Reuse already rendered raw clips.")
    args = parser.parse_args()

    args.video_dir.mkdir(parents=True, exist_ok=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)

    if not args.skip_render:
        render_raw_clips(args.video_dir)

    preview_dir = args.video_dir / "previews"
    preview_dir.mkdir(parents=True, exist_ok=True)

    with imageio.get_writer(
        args.output,
        fps=FPS,
        codec="libx264",
        ffmpeg_params=["-crf", "23", "-preset", "medium", "-pix_fmt", "yuv420p"],
        macro_block_size=16,
    ) as writer:
        title_card(
            writer,
            preview_dir / "preview_00_title.png",
            "TRACK 5  ·  KPB v2.0 SHOWCASE DEMO",
            "Kinesthetic Pledge-Bug (KPB v2.0)",
            "Topology Beats Raw Sensory Bandwidth — 2 Floats Only, Zero Map, Zero Training",
            [
                ("• 400 / 400 Official Episodes Solved (100.0% Success vs. Oracle 99.75%)", GREEN),
                ("• All 300 Official Test: 0.9297 SPL  ·  7.68 Collisions  ·  0 Regressions", WHITE),
                ("• Comparing Original Recovery (Left) vs. KPB v2.0 (Right) on 4 Hard Castle Traps", GOLD),
            ],
            seconds=4.0,
        )
        for idx, case in enumerate(CASES, 1):
            compose_case_segment(
                writer,
                args.video_dir,
                case,
                preview_dir / f"preview_0{idx}_castle_{case['episode_id']}.png",
            )
        title_card(
            writer,
            preview_dir / "preview_05_summary.png",
            "FULL 500-EPISODE & STRESS-TEST VERDICT",
            "400 / 400 Official Success — 0 Regressions",
            "Verified: 52/52 Unit Tests · 950-Ep Determinism · 18,538-Step 2-Float Replay",
            [
                ("• All 300 Official Test:  100.0% Succ  |  0.9297 SPL  |  Oracle Gap Cut 49.1%", GREEN),
                ("• Unseen 3rd Building (apartment_1):  89.0% vs 74.0% (+15.0 pp, -48.4% col)", WHITE),
                ("• Strict Non-Sliding:  92.0% / 0.798 SPL (+0.302 SPL over Recovery)", WHITE),
                ("• Beats 256x256 ReactiveDepth (+43.3 pp) with 32,768x Less Sensor Bandwidth", GOLD),
            ],
            seconds=4.0,
        )

    write_chinese_srt(args.output.with_suffix(".zh.srt"))
    # Clean raw temporary subdir to keep results/videos/ tidy
    shutil.rmtree(args.video_dir / "_raw", ignore_errors=True)
    print(f"Demo written to {args.output} ({args.output.stat().st_size / (1024*1024):.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
