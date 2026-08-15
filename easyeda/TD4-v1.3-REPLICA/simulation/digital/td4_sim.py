#!/usr/bin/env python3
"""TD4 4 位 CPU 的指令级、逐时钟数字仿真器。"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path


SIMPLE_OPCODES = {
    "MOV A, B": 0x10,
    "IN A": 0x20,
    "MOV B, A": 0x40,
    "IN B": 0x60,
    "OUT B": 0x90,
}
IMMEDIATE_OPCODES = {
    "ADD A": 0x00,
    "MOV A": 0x30,
    "ADD B": 0x50,
    "MOV B": 0x70,
    "OUT": 0xB0,
    "JZ": 0xE0,
    "JMP": 0xF0,
}


@dataclass
class State:
    a: int = 0
    b: int = 0
    out: int = 0
    pc: int = 0
    carry: bool = False
    cycle: int = 0


def _nibble(value: int) -> int:
    return value & 0xF


def assemble_line(line: str) -> int | None:
    source = line.strip().upper()
    if not source or source.startswith("#"):
        return None
    source = re.sub(r"\s+", " ", source)
    source = re.sub(r"\s*,\s*", ", ", source)
    if source in SIMPLE_OPCODES:
        return SIMPLE_OPCODES[source]
    match = re.fullmatch(r"(ADD A|MOV A|ADD B|MOV B|OUT|JZ|JMP)(?:,)? (0X[0-9A-F])", source)
    if not match:
        raise ValueError(f"无法识别指令：{line.rstrip()}")
    mnemonic, immediate = match.groups()
    return IMMEDIATE_OPCODES[mnemonic] | int(immediate, 16)


def assemble(path: Path) -> list[int]:
    program: list[int] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        try:
            encoded = assemble_line(line)
        except ValueError as error:
            raise ValueError(f"{path}:{line_number}: {error}") from error
        if encoded is not None:
            program.append(encoded)
    if len(program) > 16:
        raise ValueError(f"TD4 ROM 只有 16 字，程序包含 {len(program)} 条指令")
    return program


def disassemble(instruction: int) -> str:
    opcode = instruction >> 4
    immediate = instruction & 0xF
    names = {
        0x0: f"ADD A, 0x{immediate:X}",
        0x1: "MOV A, B",
        0x2: "IN A",
        0x3: f"MOV A, 0x{immediate:X}",
        0x4: "MOV B, A",
        0x5: f"ADD B, 0x{immediate:X}",
        0x6: "IN B",
        0x7: f"MOV B, 0x{immediate:X}",
        0x9: "OUT B",
        0xB: f"OUT 0x{immediate:X}",
        0xE: f"JZ 0x{immediate:X}",
        0xF: f"JMP 0x{immediate:X}",
    }
    if opcode not in names:
        raise ValueError(f"未定义操作码：0x{instruction:02X}")
    return names[opcode]


def step(program: list[int], state: State, input_value: int) -> dict[str, object]:
    if not 0 <= input_value <= 0xF:
        raise ValueError("输入必须在 0x0 到 0xF 之间")
    if state.pc >= len(program):
        raise RuntimeError(f"PC=0x{state.pc:X} 指向未编程的 ROM 地址")

    instruction = program[state.pc]
    opcode = instruction >> 4
    immediate = instruction & 0xF
    mnemonic = disassemble(instruction)
    before = asdict(state)
    old_carry = state.carry
    next_pc = _nibble(state.pc + 1)
    result = 0
    next_carry = False
    output_event: int | None = None

    if opcode == 0x0:
        result = state.a + immediate
        state.a = _nibble(result)
        next_carry = result > 0xF
    elif opcode == 0x1:
        state.a = state.b
    elif opcode == 0x2:
        state.a = input_value
    elif opcode == 0x3:
        state.a = immediate
    elif opcode == 0x4:
        state.b = state.a
    elif opcode == 0x5:
        result = state.b + immediate
        state.b = _nibble(result)
        next_carry = result > 0xF
    elif opcode == 0x6:
        state.b = input_value
    elif opcode == 0x7:
        state.b = immediate
    elif opcode == 0x9:
        state.out = state.b
        output_event = state.out
    elif opcode == 0xB:
        state.out = immediate
        output_event = state.out
    elif opcode == 0xE:
        # 原工程名称为 JZ，实际硬件条件是 C=L，即“无进位时跳转”。
        if not old_carry:
            next_pc = immediate
    elif opcode == 0xF:
        next_pc = immediate
    else:
        raise ValueError(f"未定义操作码：0x{instruction:02X}")

    state.pc = next_pc
    state.carry = next_carry
    state.cycle += 1
    return {
        "cycle": before["cycle"],
        "pc": before["pc"],
        "instruction": f"0x{instruction:02X}",
        "mnemonic": mnemonic,
        "input": input_value,
        "before": before,
        "after": asdict(state),
        "outputEvent": output_event,
    }


def run(program: list[int], input_value: int, cycles: int) -> list[dict[str, object]]:
    state = State()
    trace: list[dict[str, object]] = []
    for _ in range(cycles):
        trace.append(step(program, state, input_value))
    return trace


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--input", type=lambda value: int(value, 0), default=0)
    parser.add_argument("--cycles", type=int, default=32)
    parser.add_argument("--trace-json", type=Path)
    args = parser.parse_args()

    program = assemble(args.source)
    trace = run(program, args.input, args.cycles)
    outputs = [item["outputEvent"] for item in trace if item["outputEvent"] is not None]
    result = {
        "source": str(args.source.resolve()),
        "program": [f"0x{value:02X}" for value in program],
        "input": args.input,
        "cycles": args.cycles,
        "outputs": outputs,
        "trace": trace,
    }
    if args.trace_json:
        args.trace_json.parent.mkdir(parents=True, exist_ok=True)
        args.trace_json.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("程序：", " ".join(result["program"]))
    print("输出：", " ".join(f"{value:X}" for value in outputs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
