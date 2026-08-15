from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path


def parse_point(raw: str) -> tuple[float, float]:
    x_text, separator, y_text = raw.partition(",")
    if not separator:
        raise ValueError(f"坐标格式错误：{raw}")
    return float(x_text), float(y_text)


def main() -> None:
    parser = argparse.ArgumentParser(description="在指定铜层的两个坐标间生成实时避障折线")
    parser.add_argument("net", help="网络名")
    parser.add_argument("layer", choices=("Top Layer", "Bottom Layer"), help="铜层")
    parser.add_argument("start", help="起点 x,y（mil）")
    parser.add_argument("goal", help="终点 x,y（mil）")
    args = parser.parse_args()

    module_path = Path(__file__).with_name("find-live-route.py")
    spec = importlib.util.spec_from_file_location("find_live_route", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("无法加载实时寻路模块")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    data = module.fetch_geometry()
    layer = int(data["topLayer"] if args.layer == "Top Layer" else data["bottomLayer"])
    start = parse_point(args.start)
    goal = parse_point(args.goal)
    blocked = module.draw_obstacles(data, args.net, layer)
    path = module.simplify(module.astar(blocked, module.to_cell(*start), module.to_cell(*goal)))
    points = [[round(x * module.GRID, 3), round(y * module.GRID, 3)] for x, y in path]
    points[0] = list(start)
    points[-1] = list(goal)
    print(json.dumps({"net": args.net, "layer": args.layer, "points": points}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
