from __future__ import annotations

import argparse
import hashlib
import json
import urllib.request
from pathlib import Path


BRIDGE_URL = "http://127.0.0.1:34620/execute"
PCB_UUID = "ff6e3a59ded5c2d6"


def fetch_document_source() -> str:
    code = f"""
const tab = await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
await eda.dmt_EditorControl.activateDocument(tab);
const source = await eda.sys_FileManager.getDocumentSource();
return {{source}};
"""
    request = urllib.request.Request(
        BRIDGE_URL,
        data=json.dumps({"code": code}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if not payload.get("success"):
        raise RuntimeError(payload.get("error", "嘉立创 EDA API 返回失败"))
    source = payload.get("result", {}).get("source")
    if not isinstance(source, str) or not source:
        raise RuntimeError("嘉立创 EDA API 未返回有效的 PCB 文档源码")
    return source


def summarize(source: str) -> dict[str, int | str]:
    first_line = source.splitlines()[0]
    if '"docType":"PCB"' not in first_line or f'"uuid":"{PCB_UUID}"' not in first_line:
        raise RuntimeError("文档源码不是目标 PCB，拒绝保存恢复点")

    primitive_counts: dict[str, int] = {}
    for line in source.splitlines():
        head, separator, _ = line.partition("||")
        if not separator:
            continue
        try:
            metadata = json.loads(head)
        except json.JSONDecodeError:
            continue
        primitive_type = str(metadata.get("type", ""))
        primitive_counts[primitive_type] = primitive_counts.get(primitive_type, 0) + 1

    return {
        "bytes": len(source.encode("utf-8")),
        "lines": len(source.splitlines()),
        "sha256": hashlib.sha256(source.encode("utf-8")).hexdigest().upper(),
        "pcb_lines": primitive_counts.get("LINE", 0),
        "vias": primitive_counts.get("VIA", 0),
        "pads": primitive_counts.get("PAD", 0),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="保存当前嘉立创 EDA PCB 文档源码恢复点")
    parser.add_argument("output", type=Path, help="输出文件；为避免误覆盖，文件必须不存在")
    args = parser.parse_args()

    output = args.output.resolve()
    if output.exists():
        raise FileExistsError(f"恢复点已存在，拒绝覆盖：{output}")

    source = fetch_document_source()
    info = summarize(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(source, encoding="utf-8", newline="\n")
    print(json.dumps({"output": str(output), **info}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
