from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="输出指定网络的实时铜箔连通分量")
    parser.add_argument("net", help="网络名")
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
    result = []
    main_root = max(sizes, key=sizes.get)
    main_items = [anchor for index, anchor in enumerate(anchors) if union.find(index) == main_root]
    for root, size in sorted(sizes.items(), key=lambda item: item[1], reverse=True):
        items = [anchor for index, anchor in enumerate(anchors) if union.find(index) == root]
        nearest = []
        if root != main_root:
            nearest = sorted(
                (
                    {
                        "distance": math.hypot(item.x - target.x, item.y - target.y),
                        "from": {"id": item.object_id, "kind": item.kind, "x": item.x, "y": item.y, "layers": item.layers},
                        "to": {"id": target.object_id, "kind": target.kind, "x": target.x, "y": target.y, "layers": target.layers},
                    }
                    for item in items
                    for target in main_items
                ),
                key=lambda pair: pair["distance"],
            )[:16]
        result.append({
            "size": size,
            "anchorCount": len(items),
            "bbox": {
                "left": min(item.x for item in items),
                "right": max(item.x for item in items),
                "top": min(item.y for item in items),
                "bottom": max(item.y for item in items),
            },
            "padsAndVias": [
                {"id": item.object_id, "kind": item.kind, "x": item.x, "y": item.y, "layers": item.layers}
                for item in items if item.kind in ("pad", "via")
            ][:24],
            "sampleLineEndpoints": [
                {"id": item.object_id, "x": item.x, "y": item.y, "layers": item.layers}
                for item in items if item.kind == "line"
            ][:12],
            "nearestMainAnchors": nearest,
        })
    print(json.dumps({"net": args.net, "components": result}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
