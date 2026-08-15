from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="输出指定 PCB 坐标附近的焊盘、过孔和铜线")
    parser.add_argument("x", type=float)
    parser.add_argument("y", type=float)
    parser.add_argument("radius", type=float)
    args = parser.parse_args()

    module_path = Path(__file__).with_name("find-live-route.py")
    spec = importlib.util.spec_from_file_location("find_live_route", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("无法加载实时寻路模块")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    data = module.fetch_geometry()

    pads = [item for item in data["pads"] if math.hypot(float(item["x"]) - args.x, float(item["y"]) - args.y) <= args.radius]
    vias = [item for item in data["vias"] if math.hypot(float(item["x"]) - args.x, float(item["y"]) - args.y) <= args.radius]
    lines = [
        item for item in data["lines"]
        if module.point_segment_distance(
            (args.x, args.y),
            (float(item["startX"]), float(item["startY"])),
            (float(item["endX"]), float(item["endY"])),
        ) <= args.radius
    ]
    print(json.dumps({"pads": pads, "vias": vias, "lines": lines}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
