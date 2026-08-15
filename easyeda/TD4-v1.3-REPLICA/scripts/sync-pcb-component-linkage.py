from __future__ import annotations

import argparse
import json
from pathlib import Path
import urllib.request


BRIDGE_URL = "http://127.0.0.1:34620/execute"
PCB_UUID = "ff6e3a59ded5c2d6"


def main() -> None:
    parser = argparse.ArgumentParser(description="修复 TD4 PCB 元件与多页原理图的链接元数据")
    parser.add_argument("netlist", type=Path)
    args = parser.parse_args()
    netlist_text = args.netlist.resolve().read_text(encoding="utf-8")
    netlist = json.loads(netlist_text)
    linkage = {
        uid: {
            "Channel ID": component["props"].get("Channel ID", ""),
            "Reuse Block": component["props"].get("Reuse Block", ""),
            "Group ID": component["props"].get("Group ID", ""),
        }
        for uid, component in netlist.get("components", {}).items()
    }
    if len(linkage) != 198 or len({v["Channel ID"] for v in linkage.values()}) != 198:
        raise ValueError("拒绝修复：原理图链接元数据不是 198 个唯一元件通道")

    code = rf"""
const tab = await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
if (!tab) throw new Error('无法打开 TD4 PCB');
await eda.dmt_EditorControl.activateDocument(tab);
const sourceBefore = await eda.sys_FileManager.getDocumentSource();
if (!sourceBefore) throw new Error('无法取得 PCB 回滚源码');
const linkage = {json.dumps(linkage, ensure_ascii=False)};
const found = new Set();
let changed = 0;
const records = sourceBefore.split('\n').map(record => {{
  if (!record.startsWith('{{"type":"COMPONENT"')) return record;
  const separator = record.indexOf('||');
  if (separator < 0) return record;
  const head = JSON.parse(record.slice(0, separator));
  const bodyText = record.slice(separator + 2).replace(/\|\r?$/, '');
  const body = JSON.parse(bodyText);
  const uid = body.attrs?.['Unique ID'];
  if (!uid || !linkage[uid]) return record;
  if (found.has(uid)) throw new Error(`PCB 元件 Unique ID 重复：${{uid}}`);
  found.add(uid);
  const target = linkage[uid];
  body.attrs = {{...(body.attrs || {{}}), ...target}};
  if (bodyText !== JSON.stringify(body)) changed++;
  return `${{JSON.stringify(head)}}||${{JSON.stringify(body)}}|`;
}});
const missing = Object.keys(linkage).filter(uid => !found.has(uid));
if (found.size !== 198 || missing.length) throw new Error(JSON.stringify({{found:found.size,missing}}));
const linesBefore = ((await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || []).length;
const viasBefore = ((await eda.pcb_PrimitiveVia.getAllPrimitiveId()) || []).length;
try {{
  if (!await eda.sys_FileManager.setDocumentSource(records.join('\n'))) throw new Error('PCB 链接元数据写入失败');
  if (!await eda.pcb_Net.setNetlist('JLCEDA', {json.dumps(netlist_text, ensure_ascii=False)})) throw new Error('正式网表写入失败');
  if (!await eda.pcb_Document.save()) throw new Error('PCB 保存失败');
  const drc = await eda.pcb_Drc.check(true, false, true);
  const linesAfter = ((await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || []).length;
  const viasAfter = ((await eda.pcb_PrimitiveVia.getAllPrimitiveId()) || []).length;
  const badPhysical = drc.filter(group => group.name === 'Connection Error' || group.name === 'Clearance Error');
  if (badPhysical.length || linesAfter !== linesBefore || viasAfter !== viasBefore) {{
    await eda.sys_FileManager.setDocumentSource(sourceBefore);
    await eda.pcb_Document.save();
    throw new Error(JSON.stringify({{rolledBack:true,badPhysical,linesBefore,linesAfter,viasBefore,viasAfter}}));
  }}
  const componentNetlist = JSON.parse(await eda.pcb_Net.getNetlist('JLCEDA'));
  const channelIds = Object.values(componentNetlist.components || {{}}).map(c => c.props?.['Channel ID']).filter(Boolean);
  return {{changed,found:found.size,channelIds:channelIds.length,uniqueChannelIds:new Set(channelIds).size,lines:linesAfter,vias:viasAfter,drc:drc.map(group => ({{name:group.name,count:group.count}}))}};
}} catch (error) {{
  const current = await eda.sys_FileManager.getDocumentSource();
  if (current !== sourceBefore) {{
    await eda.sys_FileManager.setDocumentSource(sourceBefore);
    await eda.pcb_Document.save();
  }}
  throw error;
}}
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
