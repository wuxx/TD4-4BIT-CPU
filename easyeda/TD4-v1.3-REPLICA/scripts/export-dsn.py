from __future__ import annotations

import argparse
import base64
import json
import urllib.request
from pathlib import Path


BRIDGE_URL = "http://127.0.0.1:34620/execute"
PCB_UUID = "ff6e3a59ded5c2d6"


def main() -> None:
    parser = argparse.ArgumentParser(description="从嘉立创 EDA Pro 导出 Specctra DSN")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError(f"输出文件已存在，拒绝覆盖：{output}")

    code = f"""
const tab = await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
await eda.dmt_EditorControl.activateDocument(tab);
const file = await eda.pcb_ManufactureData.getDsnFile('TD4-v1.3-replica');
if (!file) throw new Error('嘉立创 EDA 未生成 DSN 文件');
const bytes = new Uint8Array(await file.arrayBuffer());
let binary = '';
const chunk = 0x8000;
for (let offset = 0; offset < bytes.length; offset += chunk) {{
  binary += String.fromCharCode(...bytes.subarray(offset, offset + chunk));
}}
return {{name: file.name, type: file.type, size: bytes.length, base64: btoa(binary)}};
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
    result = payload.get("result", {})
    raw = base64.b64decode(result["base64"], validate=True)
    if len(raw) != result["size"] or not raw.lstrip().startswith(b"("):
        raise RuntimeError("DSN 数据校验失败")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(raw)
    print(json.dumps({"output": str(output), "bytes": len(raw)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
