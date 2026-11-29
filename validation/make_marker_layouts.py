#!/usr/bin/env python3
import json
import math
import random
from collections import deque

import numpy as np

from validate_markers import ROOT, SCENES


def build_layout(scene, fixture):
    xmin, xmax, ymin, ymax, starts, base_markers = fixture
    with (ROOT / "maps" / f"{scene}.pcd").open() as handle:
        for line in handle:
            if line.strip() == "DATA ascii":
                break
        else:
            raise ValueError(f"{scene} 不支持此点云格式")
        cloud = np.loadtxt(handle)
    obstacles = cloud[(cloud[:, 2] > 0.6) & (cloud[:, 2] < 1.4), :2]
    xs = np.arange(xmin + 0.65, xmax - 0.64, 0.5)
    ys = np.arange(ymin + 0.65, ymax - 0.64, 0.5)
    clear = {}
    for i, x in enumerate(xs):
        local = obstacles[np.abs(obstacles[:, 0] - x) < 0.55]
        for j, y in enumerate(ys):
            if not np.any((local[:, 0] - x) ** 2 + (local[:, 1] - y) ** 2 < 0.55 ** 2):
                clear[i, j] = (round(float(x), 2), round(float(y), 2), 1.0)

    # 只取与至少一个起点连通的网格，并把新增标记分散在场景中。
    queue = deque(min(clear, key=lambda cell: math.dist(clear[cell][:2], starts[i:i + 2]))
                  for i in (0, 2, 4))
    reachable = set(queue)
    while queue:
        x, y = queue.popleft()
        for cell in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if cell in clear and cell not in reachable:
                reachable.add(cell)
                queue.append(cell)

    marks = list(base_markers)
    available = [clear[cell] for cell in sorted(reachable)
                 if all(math.dist(clear[cell][:2], starts[i:i + 2]) > 1.0 for i in (0, 2, 4))]
    # 打散距离并列的点，避免按网格顺序把新增标记堆到地图边缘。
    random.Random(20261128).shuffle(available)
    while len(marks) < 15:
        chosen = max(available, key=lambda point: min(4.5, *(math.dist(point, mark) for mark in marks)))
        if min(math.dist(chosen, mark) for mark in marks) < 1.4:
            raise ValueError(f"{scene} 无法布置相距至少 1.4 米的新增标记")
        marks.append(chosen)
        available.remove(chosen)
    return marks


if __name__ == "__main__":
    layouts = {scene: build_layout(scene, fixture) for scene, fixture in SCENES.items()}
    (ROOT / "marker_layouts.json").write_text(json.dumps(layouts, indent=2) + "\n", encoding="utf-8")
    for scene, markers in layouts.items():
        print(scene, len(markers), markers)
