#!/usr/bin/env python3
"""从嘉立创 EDA epro2 备份中提取指定 UUID 的原始文档源码。"""

from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("document_uuid")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    with zipfile.ZipFile(args.archive) as archive:
        epru_names = [name for name in archive.namelist() if name.lower().endswith(".epru")]
        if len(epru_names) != 1:
            raise RuntimeError(f"预期一个 epru，实际为 {epru_names}")
        source = archive.read(epru_names[0]).decode("utf-8")

    lines = source.splitlines(keepends=True)
    start = None
    end = len(lines)
    for index, line in enumerate(lines):
        if not line.startswith('{"type":"DOCHEAD"'):
            continue
        parts = line.rstrip("\r\n").split("||", 1)
        if len(parts) != 2:
            continue
        properties = json.loads(parts[1].removesuffix("|"))
        if start is None and properties.get("uuid") == args.document_uuid:
            start = index
            continue
        if start is not None:
            end = index
            break

    if start is None:
        raise RuntimeError(f"备份中找不到文档 UUID：{args.document_uuid}")

    document_source = "".join(lines[start:end])
    if f'"uuid":"{args.document_uuid}"' not in document_source.splitlines()[0]:
        raise RuntimeError("提取结果首行 UUID 校验失败")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(document_source, encoding="utf-8", newline="")
    print(json.dumps({"output": str(args.output.resolve()), "bytes": len(document_source.encode("utf-8")), "lines": end - start}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
