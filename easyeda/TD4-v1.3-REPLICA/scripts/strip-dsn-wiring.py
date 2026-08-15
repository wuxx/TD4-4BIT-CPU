from __future__ import annotations

import argparse
import re
from pathlib import Path


def find_form_end(text: str, start: int) -> int:
    depth = 0
    quoted = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
            continue
        if char == '"':
            quoted = True
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return index + 1
    raise RuntimeError("DSN wiring 表达式括号不完整")


def main() -> None:
    parser = argparse.ArgumentParser(description="清除 DSN 既有铜线，保留板框、器件、焊盘、网络与规则")
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--real-pads-only",
        action="store_true",
        help="从网络 pins 列表中移除嘉立创为旧过孔/线端点生成的虚拟 pin，只保留 td4c_ 真实焊盘",
    )
    args = parser.parse_args()
    source = args.input.resolve().read_text(encoding="utf-8")
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError(f"输出文件已存在，拒绝覆盖：{output}")
    marker = "\n  (wiring"
    start = source.find(marker)
    if start < 0:
        raise RuntimeError("DSN 中没有找到顶层 wiring 表达式")
    start += 1
    end = find_form_end(source, start)
    stripped = source[:start] + "(wiring)" + source[end:]
    pins_before = 0
    pins_after = 0
    if args.real_pads_only:
        def filter_pins(match: re.Match[str]) -> str:
            nonlocal pins_before, pins_after
            tokens = match.group(2).split()
            kept = [token for token in tokens if token.lstrip('"').startswith("u1-td4c_")]
            pins_before += len(tokens)
            pins_after += len(kept)
            if not kept:
                raise RuntimeError("网络被过滤为零个真实焊盘，拒绝生成 DSN")
            return match.group(1) + " ".join(kept) + match.group(3)

        stripped = re.sub(r"(?m)^(\s*\(pins\s+)([^\r\n()]+)(\)\s*)$", filter_pins, stripped)
        # PCB 共 825 个焊盘，其中 15 个无网络；DSN 的网络 pins 应包含其余 810 个。
        if pins_after != 810:
            raise RuntimeError(f"带网络的真实焊盘数应为 810，实际为 {pins_after}")
    if stripped.count("(") != stripped.count(")"):
        raise RuntimeError("清线后的 DSN 括号数量不平衡")
    output.write_text(stripped, encoding="utf-8", newline="\n")
    pin_info = f"；网络 pin：{pins_before} -> {pins_after}" if args.real_pads_only else ""
    print(f"已清除 wiring：{len(source)} -> {len(stripped)} 字符{pin_info}；输出 {output}")


if __name__ == "__main__":
    main()
