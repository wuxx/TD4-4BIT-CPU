from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent


def main() -> None:
    parser = argparse.ArgumentParser(description="按连接错误计数筛选网络，并各执行一次安全双层布线")
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument("--min-count", type=int, default=2)
    parser.add_argument("--max-count", type=int, default=2)
    parser.add_argument("--exclude", action="append", default=[])
    parser.add_argument("--clearance", type=float, default=None)
    args = parser.parse_args()
    audit = subprocess.run([sys.executable, str(HERE / "audit-live-pcb.py")], cwd=ROOT, text=True, capture_output=True, check=True)
    data = json.loads(audit.stdout)
    nets = [
        item["name"] for item in data["connectionNets"]
        if args.min_count <= item["count"] <= args.max_count and item["name"] not in args.exclude
    ][:args.limit]
    successes = 0
    failures = 0
    for index, net in enumerate(nets, 1):
        command = [sys.executable, str(HERE / "route-next-component.py"), net]
        if args.clearance is not None:
            command.extend(["--clearance", str(args.clearance)])
        result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
        if result.returncode == 0:
            payload = json.loads(result.stdout)
            successes += 1
            print(json.dumps({"index": index, "net": net, "ok": True, "after": payload.get("after", {}).get("Connection Error")}, ensure_ascii=False), flush=True)
        else:
            failures += 1
            detail = result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "未知错误"
            print(json.dumps({"index": index, "net": net, "ok": False, "error": detail[:240]}, ensure_ascii=False), flush=True)
    print(json.dumps({"attempted": len(nets), "successes": successes, "failures": failures}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
