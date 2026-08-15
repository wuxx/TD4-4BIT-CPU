from __future__ import annotations

import argparse
import json
from pathlib import Path
import urllib.request


BRIDGE_URL = "http://127.0.0.1:34620/execute"
PCB_UUID = "ff6e3a59ded5c2d6"


def post(code: str) -> dict:
    request = urllib.request.Request(
        BRIDGE_URL,
        data=json.dumps({"code": code}, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if not payload.get("success"):
        raise RuntimeError(payload.get("error", "嘉立创 EDA API 返回失败"))
    return payload["result"]


def validate_netlist(netlist: str) -> dict[str, int]:
    parsed = json.loads(netlist)
    components = parsed.get("components", {})
    pins = [
        pin
        for component in components.values()
        for pin in component.get("pinInfoMap", {}).values()
    ]
    connected = [pin for pin in pins if pin.get("net")]
    nets = {pin["net"] for pin in connected}
    designators = {
        component.get("props", {}).get("Designator") for component in components.values()
    }
    expected = {
        "components": 198,
        "designators": 198,
        "pins": 825,
        "connected": 810,
        "noConnect": 15,
        "nets": 222,
    }
    actual = {
        "components": len(components),
        "designators": len(designators - {None}),
        "pins": len(pins),
        "connected": len(connected),
        "noConnect": len(pins) - len(connected),
        "nets": len(nets),
    }
    if actual != expected:
        raise ValueError(f"拒绝同步：网表统计不符合 TD4 物理设计：{actual}")
    return actual


def main() -> None:
    parser = argparse.ArgumentParser(description="同步 TD4 原理图正式网表到嘉立创 PCB")
    parser.add_argument("netlist", type=Path)
    args = parser.parse_args()
    netlist = args.netlist.resolve().read_text(encoding="utf-8")
    expected = validate_netlist(netlist)

    code = f"""
const tab = await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
if (!tab) throw new Error('无法打开 TD4 PCB');
await eda.dmt_EditorControl.activateDocument(tab);
const sourceBefore = await eda.sys_FileManager.getDocumentSource();
if (!sourceBefore) throw new Error('无法取得 PCB 回滚源码');
const linesBefore = (await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || [];
const viasBefore = (await eda.pcb_PrimitiveVia.getAllPrimitiveId()) || [];
try {{
  const setOk = await eda.pcb_Net.setNetlist('JLCEDA', {json.dumps(netlist, ensure_ascii=False)});
  if (!setOk) throw new Error('pcb_Net.setNetlist 返回 false');
  const saveOk = await eda.pcb_Document.save();
  if (!saveOk) throw new Error('PCB 保存失败');
  const drc = await eda.pcb_Drc.check(true, false, true);
  const badPhysical = drc.filter(group => group.name === 'Connection Error' || group.name === 'Clearance Error');
  const linesAfter = (await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || [];
  const viasAfter = (await eda.pcb_PrimitiveVia.getAllPrimitiveId()) || [];
  if (badPhysical.length || linesAfter.length !== linesBefore.length || viasAfter.length !== viasBefore.length) {{
    await eda.sys_FileManager.setDocumentSource(sourceBefore);
    await eda.pcb_Document.save();
    throw new Error(JSON.stringify({{rolledBack:true,badPhysical,linesBefore:linesBefore.length,linesAfter:linesAfter.length,viasBefore:viasBefore.length,viasAfter:viasAfter.length}}));
  }}
  return {{setOk,saveOk,lines:linesAfter.length,vias:viasAfter.length,drc:drc.map(group => ({{name:group.name,count:group.count}}))}};
}} catch (error) {{
  const current = await eda.sys_FileManager.getDocumentSource();
  if (current !== sourceBefore) {{
    await eda.sys_FileManager.setDocumentSource(sourceBefore);
    await eda.pcb_Document.save();
  }}
  throw error;
}}
"""
    result = post(code)
    print(json.dumps({"netlist": str(args.netlist.resolve()), "expected": expected, **result}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
