from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="查找指定坐标附近的主网络铜箔锚点")
    parser.add_argument("net")
    parser.add_argument("x", type=float)
    parser.add_argument("y", type=float)
    args = parser.parse_args()

    module_path = Path(__file__).with_name("find-live-route.py")
    spec = importlib.util.spec_from_file_location("find_live_route", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("无法加载实时寻路模块")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    data = module.fetch_geometry()
    anchors, union, sizes = module.net_components(data, args.net)
    main_root = max(sizes, key=sizes.get)
    items = [anchor for index, anchor in enumerate(anchors) if union.find(index) == main_root]
    nearest = sorted(items, key=lambda item: math.hypot(item.x - args.x, item.y - args.y))[:40]
    print(json.dumps([
        {
            "distance": math.hypot(item.x - args.x, item.y - args.y),
            "id": item.object_id,
            "kind": item.kind,
            "x": item.x,
            "y": item.y,
            "layers": item.layers,
        }
        for item in nearest
    ], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
