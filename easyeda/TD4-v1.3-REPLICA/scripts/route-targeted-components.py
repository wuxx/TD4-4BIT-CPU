from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent


def coordinate(pad: dict) -> str:
    return f"{pad['x']:.9g},{pad['y']:.9g}"


def main() -> None:
    parser = argparse.ArgumentParser(description="逐个尝试把网络的每个铜箔分量接入最大主干")
    parser.add_argument("net")
    parser.add_argument("--clearance", type=float, default=15.0)
    args = parser.parse_args()
    summary = subprocess.run([sys.executable, str(HERE / "summarize-net-components.py"), args.net], cwd=ROOT, text=True, capture_output=True, check=True)
    components = json.loads(summary.stdout)["components"]
    if len(components) < 2 or not components[0]["pads"]:
        raise SystemExit("网络没有可处理的多个含焊盘分量")
    goal = coordinate(components[0]["pads"][0])
    successes = 0
    for index, component in enumerate(components[1:], 1):
        if not component["pads"]:
            continue
        start = coordinate(component["pads"][0])
        command = [
            sys.executable, str(HERE / "route-net-sequence.py"), args.net,
            "--allow-equal-related", "--goal", goal, "--start", start,
            "--clearance", str(args.clearance),
        ]
        result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
        if result.returncode == 0:
            payload = json.loads(result.stdout.splitlines()[-1])
            successes += 1
            print(json.dumps({"index": index, "start": start, "ok": True, "after": payload.get("after", {}).get("Connection Error")}, ensure_ascii=False), flush=True)
        else:
            detail = result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "无可用路径或 DRC 回滚"
            print(json.dumps({"index": index, "start": start, "ok": False, "error": detail[:160]}, ensure_ascii=False), flush=True)
    print(json.dumps({"net": args.net, "goal": goal, "attempted": len(components) - 1, "successes": successes}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
