"""Render genuine RGB rollouts with trace-timed explanations of the first recovery."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

import imageio.v2 as imageio
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FPS = 24
BG, WHITE, MUTED, TEAL, GOLD = "#102532", "#f5f7f8", "#c6d2d5", "#78e5cc", "#ffd18e"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans"
METHODS = ("baseline", "recovery")
HEADLINES = {
    "14": "Recovery reaches the goal after one detour",
    "29": "A second blocked route opens after turning",
    "142": "A slow slide triggers an unnecessary detour",
    "71": "Repeated detours never clear the obstruction",
}
EXPLAIN = {
    "14": "The agent is stationary. Recovery turns 90° and attempts eight forward steps.",
    "29": "Three blocked moves trigger a detour. Baseline keeps heading into the obstacle.",
    "142": "Each move is below 3 cm. Baseline keeps sliding and reaches the goal in 52 actions.",
    "71": "Small motions trigger recovery. Twenty attempts still end short of the goal.",
}


def label(draw, xy, value, size=22, color=WHITE, bold=False):
    suffix = "-Bold.ttf" if bold else ".ttf"
    font = ImageFont.truetype(FONT + suffix, size)
    draw.text(xy, value, font=font, fill=color)


def title_card(writer, lines, seconds):
    frame = Image.new("RGB", (1024, 576), BG)
    draw = ImageDraw.Draw(frame)
    for y, val, size, color in lines:
        label(draw, (40,y), val, size, color, True)
    for _ in range(FPS*seconds):
        writer.append_data(np.asarray(frame))


def render_case(writer, case, video_dir, trace_dir):
    ep = str(case["recovery"]["episode_id"])
    token = hashlib.sha256(case["key"].encode()).hexdigest()[:16]
    with gzip.open(trace_dir / (token+".json.gz")) as f:
        steps = json.load(f)["steps"]
    event = next(i for i,s in enumerate(steps) if s["diagnostics"]["state"] == "recovery_turn")
    cm = [s["diagnostics"]["inferred_displacement_m"]*100 for s in steps[event-2:event+1]]
    streams = {}
    for method in METHODS:
        with imageio.get_reader(video_dir / f"{method}_{token}.mp4") as reader:
            streams[method] = [Image.fromarray(frame).crop((0,43,512,384)) for frame in reader]
        assert len(streams[method]) == case[method]["action_count"]
    for t in range(FPS*12):
        sec = t/FPS
        frame = Image.new("RGB", (1024,576),BG)
        draw = ImageDraw.Draw(frame)
        label(draw,(16,6),f"CASTLE  /  EPISODE {ep}",14,MUTED,True)
        label(draw,(16,25),HEADLINES[ep],28,WHITE,True)
        for col,method in enumerate(METHODS):
            x = col*512
            frames = streams[method]
            if sec < 3:
                idx = round(event*sec/3)
            elif sec < 6:
                idx = event
            else:
                idx = event + round((len(frames)-1-event)*min(1,(sec-6)/4.5))
            frame.paste(frames[idx],(x,96))
            color = MUTED if col==0 else TEAL
            label(draw,(x+16,66),f"{method.upper()}   /   ACTION {idx+1}",17,color,True)
            if sec>=10.5:
                result = case[method]
                end = "REACHED GOAL" if result["success"] else "TIMED OUT"
                label(draw,(x+16,443),f"{end}   ·   {result['action_count']} actions",20,color,True)
        if sec < 3:
            label(draw,(16,485),"Both agents approach the same obstacle.",24,WHITE,True)
            label(draw,(16,530),"Matched actions until the first recovery decision.",18,MUTED)
        elif sec < 6:
            label(draw,(16,461),f"PAUSED  /  FIRST RECOVERY DECISION   ·   ACTION {event+1}",18,GOLD,True)
            label(draw,(16,495),"Last three forward displacements:  "+"  /  ".join(f"{x:.1f} cm" for x in cm),25,WHITE,True)
            label(draw,(16,538),EXPLAIN[ep],19,MUTED)
        else:
            label(draw,(16,491),EXPLAIN[ep],20,WHITE,True)
            label(draw,(16,533),"Each side is accelerated independently after the pause. Compare action counts.",18,MUTED)
        writer.append_data(np.asarray(frame))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cases", required=True, type=Path)
    p.add_argument("--video-dir", default="results/videos",type=Path)
    p.add_argument("--trace-dir", default="results/test/recovery_traces",type=Path)
    p.add_argument("--output", default="deliverables/demo.mp4",type=Path)
    a=p.parse_args()
    cases=json.loads(a.cases.read_text())["cases"]
    with imageio.get_writer(a.output,fps=FPS,codec="libx264",quality=8,macro_block_size=16) as writer:
        title_card(writer,[(100,"HABITAT POINTNAV",22,TEAL),(155,"When does a detour help?",48,WHITE),
                           (253,"Four selected cases from 150 paired tasks",30,MUTED),
                           (347,"Goals reached   ·   baseline 111/150    recovery 145/150",26,WHITE)],4)
        for case in cases:
            render_case(writer,case,a.video_dir,a.trace_dir)
        title_card(writer,[(90,"ALL 150 PAIRED TASKS",22,TEAL),(147,"36 rescued   ·   2 regressions",44,WHITE),
                           (242,"109 reached the goal with both policies. Three failed with both.",24,MUTED),
                           (332,"Mean SPL rose from 0.727 to 0.867.",32,WHITE)],4)
