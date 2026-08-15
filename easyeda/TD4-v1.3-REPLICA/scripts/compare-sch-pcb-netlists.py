#!/usr/bin/env python3
"""比较嘉立创原理图网表与当前 PCB 焊盘网表。"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def normalize(value: Any) -> str:
    return "" if value is None else str(value).strip()


def build_schematic_map(data: dict[str, Any]) -> tuple[dict[str, str], list[str]]:
    result: dict[str, str] = {}
    duplicates: list[str] = []
    for component in data.get("components", {}).values():
        designator = normalize(component.get("props", {}).get("Designator"))
        for pin in component.get("pinInfoMap", {}).values():
            key = f"{designator}.{normalize(pin.get('number'))}"
            if key in result:
                duplicates.append(key)
            result[key] = normalize(pin.get("net"))
    return result, sorted(set(duplicates))


def build_pcb_map(data: dict[str, Any]) -> tuple[dict[str, str], list[str]]:
    result: dict[str, str] = {}
    duplicates: list[str] = []
    for pad in data.get("pads", []):
        key = f"{normalize(pad.get('designator'))}.{normalize(pad.get('padNumber'))}"
        if key in result:
            duplicates.append(key)
        result[key] = normalize(pad.get("net"))
    return result, sorted(set(duplicates))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--schematic", type=Path, required=True)
    parser.add_argument("--pcb", type=Path, required=True)
    parser.add_argument("--json", type=Path, required=True)
    parser.add_argument("--markdown", type=Path, required=True)
    args = parser.parse_args()

    schematic_data = load_json(args.schematic)
    pcb_data = load_json(args.pcb)
    schematic, schematic_duplicates = build_schematic_map(schematic_data)
    pcb, pcb_duplicates = build_pcb_map(pcb_data)

    schematic_keys = set(schematic)
    pcb_keys = set(pcb)
    missing_on_pcb = sorted(schematic_keys - pcb_keys)
    extra_on_pcb = sorted(pcb_keys - schematic_keys)
    mismatches = [
        {"pin": key, "schematicNet": schematic[key], "pcbNet": pcb[key]}
        for key in sorted(schematic_keys & pcb_keys)
        if schematic[key] != pcb[key]
    ]
    connected_schematic = sum(bool(net) for net in schematic.values())
    connected_pcb = sum(bool(net) for net in pcb.values())
    passed = not any(
        (schematic_duplicates, pcb_duplicates, missing_on_pcb, extra_on_pcb, mismatches)
    )

    report = {
        "result": "PASS" if passed else "FAIL",
        "inputs": {
            "schematic": str(args.schematic.resolve()),
            "schematicSha256": sha256(args.schematic),
            "pcb": str(args.pcb.resolve()),
            "pcbSha256": sha256(args.pcb),
        },
        "counts": {
            "schematicPins": len(schematic),
            "pcbPads": len(pcb),
            "schematicConnectedPins": connected_schematic,
            "pcbConnectedPads": connected_pcb,
            "schematicNoConnectPins": len(schematic) - connected_schematic,
            "pcbNoConnectPads": len(pcb) - connected_pcb,
            "netMismatches": len(mismatches),
        },
        "schematicDuplicatePins": schematic_duplicates,
        "pcbDuplicatePads": pcb_duplicates,
        "missingOnPcb": missing_on_pcb,
        "extraOnPcb": extra_on_pcb,
        "netMismatches": mismatches,
    }

    args.json.parent.mkdir(parents=True, exist_ok=True)
    args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    markdown = [
        "# 原理图与 PCB 网表一致性报告",
        "",
        f"**结果：{report['result']}**",
        "",
        "| 项目 | 原理图 | PCB |",
        "|---|---:|---:|",
        f"| 引脚/焊盘总数 | {len(schematic)} | {len(pcb)} |",
        f"| 已分配网络 | {connected_schematic} | {connected_pcb} |",
        f"| 未连接 | {len(schematic) - connected_schematic} | {len(pcb) - connected_pcb} |",
        "",
        f"网络名不一致：{len(mismatches)}；PCB 缺失：{len(missing_on_pcb)}；PCB 多出：{len(extra_on_pcb)}。",
        "",
        "该报告只证明焊盘网络分配与原理图一致，不代表铜线已经全部连通，也不替代 PCB DRC。",
    ]
    if mismatches:
        markdown.extend(["", "## 网络名不一致", ""])
        markdown.extend(
            f"- `{item['pin']}`：原理图 `{item['schematicNet']}`，PCB `{item['pcbNet']}`"
            for item in mismatches
        )
    args.markdown.write_text("\n".join(markdown) + "\n", encoding="utf-8")

    print(json.dumps(report["counts"], ensure_ascii=False))
    print(report["result"])
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
