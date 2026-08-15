#!/usr/bin/env python3
"""运行仓库内六个 TD4 程序的自动验收。"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from td4_sim import State, assemble, run, step


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
TESTS = REPO / "software" / "test"
REPORTS = HERE.parent / "reports"


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def outputs(trace: list[dict[str, object]]) -> list[int]:
    return [int(item["outputEvent"]) for item in trace if item["outputEvent"] is not None]


def check(name: str, actual: object, expected: object, cases: list[dict[str, object]]) -> None:
    passed = actual == expected
    cases.append({"name": name, "result": "PASS" if passed else "FAIL", "expected": expected, "actual": actual})


def main() -> int:
    cases: list[dict[str, object]] = []
    sources: dict[str, dict[str, object]] = {}

    programs = {}
    for path in sorted(TESTS.glob("test_*.s")):
        program = assemble(path)
        programs[path.stem] = program
        sources[path.name] = {"sha256": file_sha256(path), "program": [f"0x{value:02X}" for value in program]}

    check(
        "test_0_output：16 次 LED 输出",
        outputs(run(programs["test_0_output"], 0, 16)),
        [1, 2, 4, 8] * 4,
        cases,
    )
    check(
        "test_1_jmp：顺序执行并跳回 0",
        outputs(run(programs["test_1_jmp"], 0, 16))[:12],
        [1, 2, 4] * 4,
        cases,
    )

    for input_value in (0x0, 0x5, 0xF):
        actual = outputs(run(programs["test_2_input"], input_value, 20))[:6]
        expected = [((input_value + offset) & 0xF) for offset in range(1, 7)]
        check(f"test_2_input：输入 0x{input_value:X}", actual, expected, cases)

    check(
        "test_3_alu：1+F 产生进位并禁止 JZ",
        outputs(run(programs["test_3_alu"], 0, 17))[:10],
        [0xF, 1, 2, 4, 8, 1, 2, 4, 8, 1],
        cases,
    )

    for input_value in (0x0, 0x5, 0xF):
        actual = outputs(run(programs["test_4_a"], input_value, 24))[:5]
        expected = [((input_value + offset) & 0xF) for offset in range(1, 6)]
        check(f"test_4_a：输入 0x{input_value:X}", actual, expected, cases)

    for input_value in range(16):
        actual = outputs(run(programs["test_5_invert"], input_value, 128))
        check(f"test_5_invert：输入 0x{input_value:X}", actual, [0xF - input_value], cases)

    branch_program = [0xE9]
    no_carry_state = State(carry=False)
    step(branch_program, no_carry_state, 0)
    check("JZ 条件：无进位时跳转", no_carry_state.pc, 9, cases)
    carry_state = State(carry=True)
    step(branch_program, carry_state, 0)
    check("JZ 条件：有进位时顺序执行", carry_state.pc, 1, cases)

    wrap_state = State(pc=15)
    wrap_program = [0xB0] * 16
    step(wrap_program, wrap_state, 0)
    check("程序计数器 0xF→0x0 回绕", wrap_state.pc, 0, cases)

    failed = [case for case in cases if case["result"] != "PASS"]
    report = {
        "result": "PASS" if not failed else "FAIL",
        "simulator": str((HERE / "td4_sim.py").resolve()),
        "simulatorSha256": file_sha256(HERE / "td4_sim.py"),
        "sources": sources,
        "summary": {"total": len(cases), "passed": len(cases) - len(failed), "failed": len(failed)},
        "cases": cases,
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "digital-verification.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    markdown = [
        "# TD4 数字功能仿真报告",
        "",
        f"**结果：{report['result']}（{report['summary']['passed']}/{report['summary']['total']}）**",
        "",
        "本测试按逐时钟语义执行仓库中的六个汇编程序，并覆盖全部 16 种输入、进位条件跳转和 PC 回绕。原工程把条件指令命名为 `JZ`，但电路真值表实际是 `C=L` 时跳转，即无进位跳转。",
        "",
        "| 测试 | 结果 |",
        "|---|---|",
    ]
    markdown.extend(f"| {case['name']} | {case['result']} |" for case in cases)
    (REPORTS / "digital-verification.md").write_text("\n".join(markdown) + "\n", encoding="utf-8")

    print(json.dumps(report["summary"], ensure_ascii=False))
    print(report["result"])
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
