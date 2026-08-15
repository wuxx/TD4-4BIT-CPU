from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request


BRIDGE_URL = "http://127.0.0.1:34620/execute"
PCB_UUID = "ff6e3a59ded5c2d6"


def main() -> None:
    parser = argparse.ArgumentParser(description="原子删除指定走线；任一 DRC 计数增加则恢复整板源码")
    parser.add_argument("primitive_ids", help="逗号分隔的走线 primitiveId")
    parser.add_argument("--allow-connection-increase", action="store_true", help="允许连接错误增加；仅可在已有源码恢复点时用于受控重布线")
    args = parser.parse_args()
    primitive_ids = [item for item in args.primitive_ids.split(",") if item]
    code = f"""
const tab=await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
if(!tab) throw new Error('无法打开目标 PCB 文档');
await eda.dmt_EditorControl.activateDocument(tab);
const ids={json.dumps(primitive_ids)};
const sourceBefore=await eda.sys_FileManager.getDocumentSource();
if(!sourceBefore) throw new Error('无法读取回滚源码');
const summarize=groups=>Object.fromEntries((groups||[]).map(group=>[group.name,Number(group.count??0)]));
const before=summarize(await eda.pcb_Drc.check(true,false,true));
try{{
  for(const id of ids){{
    if(!await eda.pcb_PrimitiveLine.get(id)) throw new Error(`找不到待删除走线：${{id}}`);
    if(!await eda.pcb_PrimitiveLine.delete(id)) throw new Error(`删除走线失败：${{id}}`);
  }}
  if(!await eda.pcb_Document.save()) throw new Error('PCB 保存失败');
  const after=summarize(await eda.pcb_Drc.check(true,false,true));
  const groups=new Set([...Object.keys(before),...Object.keys(after)]);
  const allowConnectionIncrease={str(args.allow_connection_increase).lower()};
  const accepted=[...groups].every(name=>name==='Connection Error'&&allowConnectionIncrease?true:(after[name]??0)<=(before[name]??0));
  if(!accepted){{
    if(!await eda.sys_FileManager.setDocumentSource(sourceBefore)) throw new Error('DRC 失败且自动回滚失败');
    await eda.pcb_Document.save();
    return {{accepted:false,rolledBack:true,ids,before,attemptedAfter:after}};
  }}
  return {{accepted:true,rolledBack:false,ids,before,after}};
}}catch(error){{
  await eda.sys_FileManager.setDocumentSource(sourceBefore);
  await eda.pcb_Document.save();
  return {{accepted:false,rolledBack:true,ids,error:String(error?.stack||error)}};
}}
"""
    request = urllib.request.Request(BRIDGE_URL, data=json.dumps({"code": code}).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"嘉立创 EDA 桥接返回 HTTP {error.code}: {detail}") from error
    if not payload.get("success"):
        raise RuntimeError(payload.get("error", "嘉立创 EDA API 返回失败"))
    print(json.dumps(payload["result"], ensure_ascii=False, indent=2))
    if not payload["result"].get("accepted"):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
