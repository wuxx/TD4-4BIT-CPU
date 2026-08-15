from __future__ import annotations

import argparse
import base64
import json
import urllib.request
from pathlib import Path


BRIDGE_URL = "http://127.0.0.1:34620/execute"
PCB_UUID = "ff6e3a59ded5c2d6"


def main() -> None:
    parser = argparse.ArgumentParser(description="向嘉立创 EDA Pro 导入 Specctra SES")
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    source = args.input.resolve()
    raw = source.read_bytes()
    if not raw.lstrip().startswith(b"("):
        raise RuntimeError("输入文件不像有效的 Specctra SES")
    encoded = base64.b64encode(raw).decode("ascii")

    code = f"""
const tab = await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
await eda.dmt_EditorControl.activateDocument(tab);
const binary = atob('{encoded}');
const bytes = new Uint8Array(binary.length);
for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
const file = new File([bytes], '{source.name}', {{type: 'application/octet-stream'}});
const imported = await eda.pcb_Document.importAutoRouteSesFile(file);
if (!imported) throw new Error('嘉立创 EDA 拒绝导入 SES');
const drc = await eda.pcb_Drc.check(true, false, true);
return {{
  imported,
  lines: ((await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || []).length,
  vias: ((await eda.pcb_PrimitiveVia.getAllPrimitiveId()) || []).length,
  drc: drc.map((group) => ({{name: group.name, count: group.count}}))
}};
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
    print(json.dumps(payload["result"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
