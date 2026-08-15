#!/usr/bin/env python3
"""一键运行 TD4 原理图/PCB、数字功能与 RC 时序验证。"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPLICA = HERE.parent


def run(*arguments: str) -> None:
    print("\n>", sys.executable, *arguments)
    subprocess.run([sys.executable, *arguments], check=True, cwd=REPLICA.parents[1])


def main() -> int:
    run(
        str(REPLICA / "scripts" / "compare-sch-pcb-netlists.py"),
        "--schematic", str(HERE / "TD4-physical.net"),
        "--pcb", str(REPLICA / "reference" / "pcb-pad-map.json"),
        "--json", str(HERE / "reports" / "netlist-equivalence.json"),
        "--markdown", str(HERE / "reports" / "netlist-equivalence.md"),
    )
    run(str(HERE / "digital" / "run_verification.py"))
    run(
        str(HERE / "timing" / "td4_timing_model.py"),
        "--netlist", str(HERE / "TD4-physical.net"),
        "--report-json", str(HERE / "reports" / "timing-verification.json"),
        "--report-markdown", str(HERE / "reports" / "timing-verification.md"),
        "--waveform-csv", str(HERE / "reports" / "oscillator-waveforms.csv"),
    )
    run(str(REPLICA / "scripts" / "verify-manufacturing.py"))
    print("\n全部自动验证通过：网表等价、数字功能、RC 时序和生产文件均通过。首板仍须按上电检查表实测。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
