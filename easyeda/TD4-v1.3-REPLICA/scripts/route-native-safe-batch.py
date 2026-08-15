from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent


def main() -> None:
    parser = argparse.ArgumentParser(description="对剩余网络逐个执行嘉立创原生自动布线与 DRC 回滚门禁")
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--exclude", action="append", default=[])
    args = parser.parse_args()
    audit = subprocess.run([sys.executable, str(HERE / "audit-live-pcb.py")], cwd=ROOT, text=True, capture_output=True, check=True)
    data = json.loads(audit.stdout)
    nets = [item["name"] for item in data["connectionNets"] if item["name"] not in args.exclude][:args.limit]
    successes = 0
    for index, net in enumerate(nets, 1):
        result = subprocess.run([sys.executable, str(HERE / "route-easyeda-batch.py"), net, "--timeout", "60"], cwd=ROOT, text=True, capture_output=True)
        if result.returncode == 0:
            payload = json.loads(result.stdout)
            successes += 1
            print(json.dumps({"index": index, "net": net, "ok": True, "after": payload.get("after", {}).get("Connection Error")}, ensure_ascii=False), flush=True)
        else:
            print(json.dumps({"index": index, "net": net, "ok": False}, ensure_ascii=False), flush=True)
    print(json.dumps({"attempted": len(nets), "successes": successes}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
