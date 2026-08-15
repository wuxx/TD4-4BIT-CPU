from __future__ import annotations

import json
import urllib.request


BRIDGE_URL = "http://127.0.0.1:34620/execute"
PCB_UUID = "ff6e3a59ded5c2d6"


def main() -> None:
    code = f"""
const tab = await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
await eda.dmt_EditorControl.activateDocument(tab);
const drc = await eda.pcb_Drc.check(true, false, true);
const connection = drc.find((group) => group.name === 'Connection Error');
const details = [];
const collectDetails = (node) => {{
  if (!node || typeof node !== 'object') return;
  if (node.errorType && node.errorType !== 'Connection Error') {{
    details.push({{
      errorType: node.errorType,
      name: node.name,
      obj1: node.obj1,
      obj2: node.obj2,
      objs: node.objs,
      pos: node.pos
    }});
  }}
  for (const child of (node.list || [])) collectDetails(child);
}};
for (const group of drc) collectDetails(group);
return {{
  lines: ((await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || []).length,
  vias: ((await eda.pcb_PrimitiveVia.getAllPrimitiveId()) || []).length,
  pours: ((await eda.pcb_PrimitivePour.getAllPrimitiveId()) || []).length,
  poured: ((await eda.pcb_PrimitivePoured.getAllPrimitiveId()) || []).length,
  drc: drc.map((group) => ({{name: group.name, count: group.count}})),
  connectionNets: (connection?.list || [])
    .map((group) => ({{name: group.name, count: group.count}}))
    .sort((left, right) => right.count - left.count || left.name.localeCompare(right.name)),
  romColumns: (connection?.list || [])
    .filter((group) => group.name.startsWith('ROM_COL'))
    .map((group) => ({{name: group.name, count: group.count}})),
  details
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
