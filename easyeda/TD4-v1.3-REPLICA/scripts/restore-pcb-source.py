from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request
from pathlib import Path


BRIDGE_URL = "http://127.0.0.1:34620/execute"
PROJECT_UUID = "4ee5c2f54e6432403456ec196d3925b274acc3ed82e8fce3172db9339995b5ce"
PCB_UUID = "ff6e3a59ded5c2d6"


def main() -> None:
    parser = argparse.ArgumentParser(description="从已校验的文档源码恢复嘉立创 EDA PCB")
    parser.add_argument("source", type=Path, help="由 snapshot-live-pcb-source.py 生成的恢复点")
    args = parser.parse_args()

    source_path = args.source.resolve()
    source = source_path.read_text(encoding="utf-8")
    first_line = source.splitlines()[0]
    if '"docType":"PCB"' not in first_line or f'"uuid":"{PCB_UUID}"' not in first_line:
        raise RuntimeError("恢复点不是目标 PCB，拒绝恢复")

    code = f"""
const currentProject = await eda.dmt_Project.getCurrentProjectInfo();
if (!currentProject || currentProject.uuid !== '{PROJECT_UUID}') {{
  if (!await eda.dmt_Project.openProject('{PROJECT_UUID}')) throw new Error('无法打开目标工程');
}}
const tab = await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
if (!tab) throw new Error('无法打开目标 PCB 文档');
await eda.dmt_EditorControl.activateDocument(tab);
await eda.sys_FileManager.setDocumentSource({json.dumps(source, ensure_ascii=False)});
await eda.pcb_Document.save();
const lines = (await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || [];
const vias = (await eda.pcb_PrimitiveVia.getAllPrimitiveId()) || [];
const drc = await eda.pcb_Drc.check(true, false, true);
return {{
  restored: true,
  lines: lines.length,
  vias: vias.length,
  drc: (drc || []).map(group => ({{name: group.name, count: group.count}}))
}};
"""
    request = urllib.request.Request(
        BRIDGE_URL,
        data=json.dumps({"code": code}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"嘉立创 EDA 桥接返回 HTTP {error.code}: {detail}") from error
    if not payload.get("success"):
        raise RuntimeError(payload.get("error", "嘉立创 EDA API 返回失败"))
    print(json.dumps({"source": str(source_path), **payload["result"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
