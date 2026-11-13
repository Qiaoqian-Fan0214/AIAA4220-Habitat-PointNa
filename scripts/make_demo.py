"""Compose a 48-second side-by-side demonstration from real rerendered runs.

Each of four post-hoc cases occupies 12 seconds. The two full rollouts are
independently time-compressed to show their ending, explicitly labeled.
"""
import argparse
import hashlib
import json
from pathlib import Path

import imageio.v2 as imageio
import numpy as np
from PIL import Image, ImageDraw, ImageFont

p = argparse.ArgumentParser()
p.add_argument("--cases", required=True)
p.add_argument("--video-dir", default="results/videos")
p.add_argument("--output", default="deliverables/demo.mp4")
a = p.parse_args()
payload = json.loads(Path(a.cases).read_text())
cases = payload["cases"] if isinstance(payload, dict) else payload
target = Path(a.output)
target.parent.mkdir(parents=True, exist_ok=True)
font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
font = ImageFont.truetype(font_path, 22) if Path(font_path).exists() else ImageFont.load_default()
small = ImageFont.truetype(font_path, 16) if Path(font_path).exists() else font
fps, seconds = 24, 12
with imageio.get_writer(target, fps=fps, codec="libx264", quality=8, macro_block_size=16) as writer:
    for i, case in enumerate(cases[:4]):
        episode_key = case.get("key", case.get("episode_key"))
        if episode_key is None:
            episode_key = case["scene_id"] + "::" + str(case["episode_id"])
        token = hashlib.sha256(episode_key.encode()).hexdigest()[:16]
        streams = {}
        for method in ("baseline", "recovery"):
            with imageio.get_reader(Path(a.video_dir) / f"{method}_{token}.mp4") as reader:
                streams[method] = [frame for frame in reader]
        for t in range(fps * seconds):
            canvas = Image.new("RGB", (1024, 480), "#111827")
            draw = ImageDraw.Draw(canvas)
            draw.text((20, 12), f"Case {i+1}   {case.get('category', case.get('label', 'PointNav'))}", font=font, fill="white")
            for col, method in enumerate(("baseline", "recovery")):
                frames = streams[method]
                # Spend final two seconds holding the result. The full rollout
                # is compressed into the first ten seconds of each segment.
                progress = min(1.0, t / (fps * (seconds - 2)))
                idx = min(len(frames) - 1, int(progress * (len(frames) - 1)))
                canvas.paste(Image.fromarray(frames[idx]).resize((512, 384)), (col * 512, 48))
            for col, method in enumerate(("baseline", "recovery")):
                result = case[method]
                label = (f"{method.title()}  Success {int(result['success'])}  "
                         f"SPL {float(result['spl']):.3f}  {int(result['action_count'])} actions")
                draw.text((20 + col * 512, 443), label, font=small,
                          fill="#B8C6D8" if method == "baseline" else "#65D6C7")
            draw.text((670, 14), "Full runs time-compressed", font=small, fill="#CED4DF")
            writer.append_data(np.asarray(canvas))
print(target)
