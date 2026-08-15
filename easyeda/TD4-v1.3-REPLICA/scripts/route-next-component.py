from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent


def run_json(command: list[str]) -> dict:
    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(f"命令失败（{result.returncode}）：{' '.join(command)}\n{result.stdout}\n{result.stderr}")
    return json.loads(result.stdout)


def point_text(point: list[float]) -> str:
    return f"{point[0]:.9g},{point[1]:.9g}"


def main() -> None:
    parser = argparse.ArgumentParser(description="自动把指定网络的最小孤立铜箔分量接入最大主干")
    parser.add_argument("net")
    parser.add_argument("--clearance", type=float, default=None)
    parser.add_argument("--avoid", action="append", default=[], help="传给双层规划器的禁行矩形")
    args = parser.parse_args()
    plan_command = [sys.executable, str(HERE / "find-multilayer-route.py"), args.net]
    if args.clearance is not None:
        plan_command.extend(["--clearance", str(args.clearance)])
    for rectangle in args.avoid:
        plan_command.extend(["--avoid", rectangle])
    plan = run_json(plan_command)
    command = [sys.executable, str(HERE / "route-multilayer-polyline.py"), args.net, "--allow-equal-related"]
    for via in plan["vias"]:
        command.extend(["--via", point_text(via)])
    for segment in plan["segments"]:
        points = ";".join(point_text(point) for point in segment["points"])
        command.extend(["--segment", f"{segment['layer']}|{points}"])
    applied = run_json(command)
    print(json.dumps({
        "net": args.net,
        "vias": len(plan["vias"]),
        "segments": len(plan["segments"]),
        "before": applied.get("before"),
        "after": applied.get("after"),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
