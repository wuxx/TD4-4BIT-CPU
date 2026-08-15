from __future__ import annotations

import argparse
import json
from pathlib import Path
import urllib.request


BRIDGE_URL = "http://127.0.0.1:34620/execute"
SCHEMATIC_UUID = "0d4c000000000001"
PCB_UUID = "ff6e3a59ded5c2d6"


def main() -> None:
    parser = argparse.ArgumentParser(description="用嘉立创内建比较器诊断原理图与 PCB 网表")
    parser.add_argument("netlist", type=Path)
    args = parser.parse_args()
    netlist = args.netlist.resolve().read_text(encoding="utf-8")
    code = f"""
const tab = await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
await eda.dmt_EditorControl.activateDocument(tab);
const pcbNetlist = await eda.pcb_Net.getNetlist('JLCEDA');
const referenceFile = new File([{json.dumps(netlist, ensure_ascii=False)}], 'TD4-physical.net', {{type:'application/json'}});
const pcbFile = new File([pcbNetlist], 'TD4-PCB.net', {{type:'application/json'}});
const summarize = value => ({{
  isArray: Array.isArray(value),
  length: value?.length,
  types: Array.isArray(value) ? value.reduce((out, item) => (out[item.type] = (out[item.type] || 0) + 1, out), {{}}) : null,
  nonemptyFirst: Array.isArray(value) ? value.filter(item => (item.net1 || item.netlist1Name || []).length).length : null,
  nonemptySecond: Array.isArray(value) ? value.filter(item => (item.net2 || item.netlist2Name || []).length).length : null,
  head: Array.isArray(value) ? value.slice(0, 3) : value,
}});
const results = {{}};
for (const [name, left, right] of [
  ['referenceFile_vs_pcbDocument', referenceFile, '{PCB_UUID}'],
  ['schematicDocument_vs_referenceFile', '{SCHEMATIC_UUID}', referenceFile],
  ['referenceFile_vs_pcbFile', referenceFile, pcbFile],
]) {{
  try {{ results[name] = summarize(await eda.sys_Tool.netlistComparison(left, right)); }}
  catch (error) {{ results[name] = {{error:String(error)}}; }}
}}
return {{referenceBytes:{len(netlist.encode('utf-8'))},pcbBytes:pcbNetlist.length,results}};
"""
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
    print(json.dumps(payload["result"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
