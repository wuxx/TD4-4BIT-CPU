from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent


def run(command: list[str]) -> tuple[int, str, str]:
    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
    return result.returncode, result.stdout, result.stderr


def main() -> None:
    parser = argparse.ArgumentParser(description="规划最小拆线候选并在同一 DRC 事务中应用")
    parser.add_argument("net")
    parser.add_argument("--start", required=True)
    parser.add_argument("--goal", required=True)
    parser.add_argument("--clearance", type=float, default=10.0)
    parser.add_argument("--allow-equal", action="store_true", help="允许把未连问题交换到被拆线路的网络")
    parser.add_argument("--no-vias", action="store_true")
    parser.add_argument("--max-connection-increase", type=int, default=0)
    args = parser.parse_args()

    plan_command = [
        sys.executable, str(HERE / "find-ripup-route.py"), args.net,
        "--start", args.start, "--goal", args.goal, "--clearance", str(args.clearance),
    ]
    if args.no_vias:
        plan_command.append("--no-vias")
    code, stdout, stderr = run(plan_command)
    if code:
        raise RuntimeError(f"规划失败\n{stdout}\n{stderr}")
    plan = json.loads(stdout)
    apply_command = [sys.executable, str(HERE / "route-multilayer-polyline.py"), args.net]
    if args.allow_equal:
        apply_command.extend(["--allow-equal-connection", "--allow-equal-related"])
    if args.max_connection_increase:
        apply_command.extend(["--max-connection-increase", str(args.max_connection_increase)])
    for primitive_id in plan["deleteLineIds"]:
        apply_command.extend(["--delete-line", primitive_id])
    for point in plan["vias"]:
        apply_command.extend(["--via", f"{point[0]},{point[1]}"])
    for segment in plan["segments"]:
        points = ";".join(f"{point[0]},{point[1]}" for point in segment["points"])
        apply_command.extend(["--segment", f"{segment['layer']}|{points}"])
    code, stdout, stderr = run(apply_command)
    payload = {
        "plan": {
            "net": plan["net"],
            "cost": plan["cost"],
            "deleteLineCount": plan["deleteLineCount"],
            "deleteLineNets": plan["deleteLineNets"],
            "vias": len(plan["vias"]),
            "segments": len(plan["segments"]),
        },
        "apply": json.loads(stdout) if stdout.strip() else {"stderr": stderr},
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    if code:
        raise SystemExit(code)


if __name__ == "__main__":
    main()
