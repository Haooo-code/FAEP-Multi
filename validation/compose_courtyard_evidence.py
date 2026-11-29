import json
import math
import re
import subprocess
import sys
from pathlib import Path


root = Path(sys.argv[1]).resolve()
raw = root / "courtyard_10_markers.mp4"
case = root / "courtyard_natural"
result = json.loads((case / "result.json").read_text())
epoch = float((root / "video_start_epoch.txt").read_text())
log = (case / "roslaunch.log").read_text(errors="replace")
trigger = float(re.search(r"\[(\d+\.\d+)\]: \[coord\] start signal received", log)[1])
duration = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
    "format=duration", "-of", "csv=p=0", str(raw)], text=True))
events = sorted((json.loads(line) for line in (root / "marker_events.jsonl").read_text().splitlines()),
                key=lambda e: e["time"])
events = [e for e in events if e["time"] >= trigger]
confirmed = [e for e in events if e.get("state") == 3 and not e["reason"].startswith("search ended")]
assert len(confirmed) == len(result["confirmations"]), "确认消息与仿真记录不一致"

# 用最后确认的位置归并同一区域观测，事件时间、报告机号和确认方式保留原消息。
tracks = [{"point": e["xyz"], "confirm": e, "observations": []} for e in confirmed]
for event in (e for e in events if e["kind"] == "detection"):
    active = [track for track in tracks
              if track["confirm"] is None or event["time"] <= track["confirm"]["time"]]
    nearest = min(active, key=lambda t: math.dist(t["point"], event["xyz"]), default=None)
    if nearest is None or math.dist(nearest["point"], event["xyz"]) > 0.60:
        if any(math.dist(t["point"], event["xyz"]) <= 0.60 for t in tracks):
            continue
        nearest = {"point": event["xyz"], "confirm": None, "observations": []}
        tracks.append(nearest)
    nearest["observations"].append(event)

timeline = []
def add(time, title, detail, color, confirmed_delta=0):
    timeline.append((time, title, detail, color, confirmed_delta))

def coords(event):
    return "位置 " + " / ".join(f"{x:.1f}" for x in event["xyz"]) + " m"

green = r"{\c&H9BE8AC&}"
blue = r"{\c&HFFC990&}"
orange = r"{\c&H87D6FF&}"
white = r"{\c&HF3F5F6&}"
methods = {"multi-frame confirmation": "单机多帧确认",
           "sustained marker evidence": "连续观测确认",
           "cross-view confirmation": "多机交叉确认"}
add(trigger, "启动协同搜索", "三架无人机进入任务", blue)
tracks.sort(key=lambda t: (t["observations"] or [t["confirm"]])[0]["time"])
for i, track in enumerate(tracks, 1):
    label = f"候选 {i:02d}"
    obs, confirmation = track["observations"], track["confirm"]
    if obs:
        first = obs[0]
        add(first["time"], f"{label} · 发现", f"{first['drone']} 号机  |  {coords(first)}", orange)
        distinct = next((e for e in obs[1:] if e["time"] - first["time"] >= 0.18), None)
        if distinct is not None:
            add(distinct["time"], f"{label} · 观测累计",
                f"{distinct['drone']} 号机  |  再次报告此区域", blue)
    if confirmation is not None:
        add(confirmation["time"], f"{label} · 已确认",
            f"{confirmation['drone']} 号机报告  |  {methods.get(confirmation['reason'], '协调器确认')}",
            green, 1)

halt = trigger + result["halt"]
add(halt, "协调器发出 HALT",
    "达成预设标记数" if result["reason"] == "expected marker count reached" else "任务结束",
    green if result["matched"] == 10 else orange)
if result["finish_after_halt"]:
    add(trigger + max(result["finish_after_halt"].values()), "无人机收尾",
        f"{len(result['finish_after_halt'])} 架机进入 FINISH", green)
timeline.sort(key=lambda e: e[0])

ass_header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1760
PlayResY: 720
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Panel,Noto Sans CJK SC,22,&H00F3F5F6,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
def stamp(sec):
    ticks = round(max(0, sec) * 100)
    minute, remainder = divmod(ticks, 6000)
    return f"{minute // 60}:{minute % 60:02d}:{remainder // 100:02d}.{remainder % 100:02d}"

lines = []
def line(a, b, x, y, value):
    if stamp(b) != stamp(a):
        lines.append(f"Dialogue: 0,{stamp(a)},{stamp(b)},Panel,,0,0,0,,"
                     + r"{\pos(" + f"{x},{y}" + ")}" + value)

line(0, duration, 1310, 32, r"{\fs31\b1}自然庭院 · 搜索事件")
line(0, duration, 1310, 674, r"{\fs16\c&HBBC2C9&}同轮 ROS 消息 · 候选按位置归并")
shown = []
count = 0
previous = 0.0
for at, title, detail, color, delta in timeline + [(epoch + duration, "", "", "", 0)]:
    now = min(duration, max(0, at - epoch))
    line(previous, now, 1310, 84, r"{\fs24\c&H9BE8AC&}" + f"已确认  {count} / {len(result['truth'])}")
    if not shown:
        line(previous, now, 1310, 150, "等待仿真触发")
    for row, (seen, heading, body, tint) in enumerate(reversed(shown[-5:])):
        y = 143 + row * 100
        line(previous, now, 1310, y, tint + r"{\b1}" + heading)
        line(previous, now, 1310, y + 33, r"{\fs18}" + white + f"{max(0, seen - trigger):06.2f} s  |  {body}")
    shown.append((at, title, detail, color))
    count += delta
    previous = now

ass = root / "courtyard_evidence.ass"
ass.write_text(ass_header + "\n".join(lines) + "\n", encoding="utf-8")
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", raw.name, "-vf",
                f"pad=1760:720:0:0:0x172333,subtitles={ass.name}",
                "-c:v", "libx264", "-threads", "4", "-preset", "fast", "-crf", "19",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", "courtyard_10_evidence.mp4"],
               cwd=root, check=True)
print(f"{len(confirmed)} confirmations, {len(timeline)} events")
