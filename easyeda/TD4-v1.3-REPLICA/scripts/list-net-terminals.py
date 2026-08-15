from __future__ import annotations

import argparse
import json
from pathlib import Path
import importlib.util
import sys


HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("find_live_route", HERE / "find-live-route.py")
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("无法加载 find-live-route.py")
route = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = route
SPEC.loader.exec_module(route)


def main() -> None:
    parser = argparse.ArgumentParser(description="列出实时 PCB 指定网络的焊盘和过孔端点")
    parser.add_argument("net")
    args = parser.parse_args()
    data = route.fetch_geometry()
    result = {
        "net": args.net,
        "pads": [
            {"id": item["id"], "x": item["x"], "y": item["y"]}
            for item in data["pads"] if item.get("net") == args.net
        ],
        "vias": [
            {"id": item["id"], "x": item["x"], "y": item["y"]}
            for item in data["vias"] if item.get("net") == args.net
        ],
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
