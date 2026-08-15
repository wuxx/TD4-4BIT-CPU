from __future__ import annotations

import argparse
import importlib.util
import json
import math
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("find_live_route", HERE / "find-live-route.py")
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("无法加载 find-live-route.py")
route = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = route
SPEC.loader.exec_module(route)


def main() -> None:
    parser = argparse.ArgumentParser(description="汇总指定网络的铜分量和焊盘成员")
    parser.add_argument("net")
    args = parser.parse_args()
    data = route.fetch_geometry()
    anchors, union, sizes = route.net_components(data, args.net)
    result = []
    member_groups = []
    for root, size in sorted(sizes.items(), key=lambda item: item[1], reverse=True):
        members = [anchor for index, anchor in enumerate(anchors) if union.find(index) == root]
        member_groups.append(members)
        result.append({
            "size": size,
            "anchors": len(members),
            "pads": [
                {"id": anchor.object_id, "x": anchor.x, "y": anchor.y}
                for anchor in members if anchor.kind == "pad"
            ],
            "vias": sum(anchor.kind == "via" for anchor in members),
        })
    nearest_pairs = []
    if len(member_groups) >= 2:
        pairs = sorted(
            (
                (math.hypot(left.x - right.x, left.y - right.y), right_group, left, right)
                for left in member_groups[0]
                for right_group, members in enumerate(member_groups[1:], start=1)
                for right in members
                if set(left.layers) & set(right.layers)
            ),
            key=lambda item: item[0],
        )
        nearest_pairs = [
            {
                "distance": distance,
                "leftComponent": 0,
                "rightComponent": right_group,
                "left": {"x": left.x, "y": left.y, "kind": left.kind, "id": left.object_id, "layers": left.layers},
                "right": {"x": right.x, "y": right.y, "kind": right.kind, "id": right.object_id, "layers": right.layers},
            }
            for distance, right_group, left, right in pairs[:20]
        ]
    print(json.dumps({"net": args.net, "components": result, "nearestPairs": nearest_pairs}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
