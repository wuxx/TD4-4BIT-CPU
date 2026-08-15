from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve().parent


def run_json(command: list[str]) -> dict:
    result = subprocess.run(command, cwd=HERE.parent.parent.parent, text=True, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(f"命令失败（{result.returncode}）：{' '.join(command)}\n{result.stdout}\n{result.stderr}")
    return json.loads(result.stdout)


def point_text(point: list[float]) -> str:
    return f"{point[0]:.9g},{point[1]:.9g}"


def main() -> None:
    parser = argparse.ArgumentParser(description="按坐标顺序把孤立焊盘逐个并入指定网络主干")
    parser.add_argument("net", help="网络名")
    parser.add_argument("--goal", required=True, help="已连接主干上的坐标 x,y")
    parser.add_argument("--start", action="append", default=[], required=True, help="待并入焊盘坐标 x,y，可重复")
    parser.add_argument("--allow-equal-related", action="store_true", help="允许新对象暂作剩余飞线端点")
    parser.add_argument("--avoid", action="append", default=[], help="传给双层规划器的禁行矩形")
    parser.add_argument("--clearance", type=float, default=None, help="传给双层规划器的软件余量")
    args = parser.parse_args()

    for index, start in enumerate(args.start, 1):
        print(f"[{index}/{len(args.start)}] 规划 {args.net}: {start} -> {args.goal}", flush=True)
        plan_command = [
            sys.executable, str(HERE / "find-multilayer-route.py"), args.net,
            "--start", start, "--goal", args.goal,
        ]
        for avoid in args.avoid:
            plan_command.extend(["--avoid", avoid])
        if args.clearance is not None:
            plan_command.extend(["--clearance", str(args.clearance)])
        plan = run_json(plan_command)
        command = [
            sys.executable, str(HERE / "route-multilayer-polyline.py"), args.net,
            "--allow-equal-connection",
        ]
        if args.allow_equal_related:
            command.append("--allow-equal-related")
        for via in plan["vias"]:
            command.extend(["--via", point_text(via)])
        for segment in plan["segments"]:
            points = ";".join(point_text(point) for point in segment["points"])
            command.extend(["--segment", f"{segment['layer']}|{points}"])
        applied = run_json(command)
        print(json.dumps({
            "index": index,
            "start": start,
            "vias": len(plan["vias"]),
            "segments": len(plan["segments"]),
            "before": applied.get("before"),
            "after": applied.get("after"),
        }, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
