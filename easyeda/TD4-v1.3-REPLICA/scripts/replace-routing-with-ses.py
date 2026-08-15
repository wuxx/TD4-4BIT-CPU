from __future__ import annotations

import argparse
import base64
import json
import urllib.request
from pathlib import Path


BRIDGE_URL = "http://127.0.0.1:34620/execute"
PCB_UUID = "ff6e3a59ded5c2d6"


def main() -> None:
    parser = argparse.ArgumentParser(description="清除现有铜层布线并向嘉立创 EDA Pro 导入 SES")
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
const sourceBefore = await eda.sys_FileManager.getDocumentSource();
if (!sourceBefore) throw new Error('无法读取回滚源码');
const layers = (await eda.pcb_Layer.getAllLayers()) || [];
const copperIds = new Set(layers.filter(layer => layer.name === 'Top Layer' || layer.name === 'Bottom Layer').map(layer => layer.id));
const lines = (await eda.pcb_PrimitiveLine.getAll()) || [];
const copperLineIds = lines.filter(line => copperIds.has(line.layer) && line.net).map(line => line.primitiveId);
const viaIds = (await eda.pcb_PrimitiveVia.getAllPrimitiveId()) || [];
try {{
  if (copperLineIds.length && !await eda.pcb_PrimitiveLine.delete(copperLineIds)) throw new Error('删除旧铜层导线失败');
  if (viaIds.length && !await eda.pcb_PrimitiveVia.delete(viaIds)) throw new Error('删除旧过孔失败');
  const binary = atob('{encoded}');
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  const file = new File([bytes], '{source.name}', {{type: 'application/octet-stream'}});
  const imported = await eda.pcb_Document.importAutoRouteSesFile(file);
  if (!imported) throw new Error('嘉立创 EDA 拒绝导入 SES');
  if (!await eda.pcb_Document.save()) throw new Error('PCB 保存失败');
  const drc = await eda.pcb_Drc.check(true, false, true);
  return {{
    imported,
    deletedLines: copperLineIds.length,
    deletedVias: viaIds.length,
    lines: ((await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || []).length,
    vias: ((await eda.pcb_PrimitiveVia.getAllPrimitiveId()) || []).length,
    drc: drc.map(group => ({{name: group.name, count: group.count}}))
  }};
}} catch (error) {{
  await eda.sys_FileManager.setDocumentSource(sourceBefore);
  await eda.pcb_Document.save();
  throw error;
}}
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
