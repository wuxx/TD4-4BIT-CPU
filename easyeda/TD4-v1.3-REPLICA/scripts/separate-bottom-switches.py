from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request


BRIDGE_URL = "http://127.0.0.1:34620/execute"
PCB_UUID = "ff6e3a59ded5c2d6"


def main() -> None:
    parser = argparse.ArgumentParser(description="对称分离 S130/S132，消除封装槽区重叠")
    parser.add_argument("--delta", type=float, default=5.0, help="每个开关向外移动量，单位 mil")
    parser.add_argument("--keep-candidate", action="store_true", help="允许暂存仅有局部间距错误的候选，供后续精确修线")
    parser.add_argument("--max-connection-increase", type=int, default=0, help="候选允许的临时连接错误增量")
    args = parser.parse_args()
    if args.delta <= 0 or args.delta > 50:
        raise ValueError("delta 必须在 0 到 50 mil 之间")

    code = f"""
const tab=await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
await eda.dmt_EditorControl.activateDocument(tab);
const sourceBefore=await eda.sys_FileManager.getDocumentSource();
const drcBefore=await eda.pcb_Drc.check(true,false,true);
const delta={args.delta};
const offsets={{td4c_s130:-delta,td4c_s132:delta}};
let changedComponents=0;
let changedAttrs=0;
const records=sourceBefore.split('\\n').map(record=>{{
  const split=record.indexOf('||');
  if(split<0) return record;
  const head=JSON.parse(record.slice(0,split));
  const suffix=record.endsWith('|')?'|':'';
  const payload=JSON.parse(record.slice(split+2,record.length-suffix.length));
  if(head.type==='COMPONENT' && offsets[head.id]!==undefined){{
    payload.x=Number(payload.x)+offsets[head.id];
    changedComponents+=1;
    return `${{JSON.stringify(head)}}||${{JSON.stringify(payload)}}${{suffix}}`;
  }}
  if(head.type==='ATTR' && offsets[payload.parentId]!==undefined && payload.x!==null && payload.x!==undefined){{
    payload.x=Number(payload.x)+offsets[payload.parentId];
    changedAttrs+=1;
    return `${{JSON.stringify(head)}}||${{JSON.stringify(payload)}}${{suffix}}`;
  }}
  return record;
}});
if(changedComponents!==2) throw new Error(`目标开关组件数量异常：${{changedComponents}}`);
await eda.sys_FileManager.setDocumentSource(records.join('\\n'));
await eda.pcb_Document.save();
const drcAfter=await eda.pcb_Drc.check(true,false,true);
const summarize=groups=>Object.fromEntries((groups||[]).map(group=>[group.name,Number(group.count??0)]));
const before=summarize(drcBefore);
const after=summarize(drcAfter);
const keepCandidate={str(args.keep_candidate).lower()};
const maxConnectionIncrease={args.max_connection_increase};
const components=(await eda.pcb_PrimitiveComponent.getAll())||[];
const positions=components.filter(c=>c.designator==='S130'||c.designator==='S132').map(c=>({{designator:c.designator,x:c.x,y:c.y}}));
const accepted=(keepCandidate || (after['Clearance Error']??0)<(before['Clearance Error']??0)) &&
  (after['Connection Error']??0)<=(before['Connection Error']??0)+maxConnectionIncrease &&
  (after['Netlist Error']??0)<=(before['Netlist Error']??0);
if(!accepted){{
  await eda.sys_FileManager.setDocumentSource(sourceBefore);
  await eda.pcb_Document.save();
  return {{accepted:false,rolledBack:true,delta,changedComponents,changedAttrs,before,attemptedAfter:after,positions}};
}}
return {{accepted:true,rolledBack:false,delta,changedComponents,changedAttrs,before,after,positions}};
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
        raise RuntimeError(error.read().decode("utf-8", errors="replace")) from error
    if not payload.get("success"):
        raise RuntimeError(payload.get("error", "嘉立创 EDA API 返回失败"))
    print(json.dumps(payload["result"], ensure_ascii=False, indent=2))
    if not payload["result"].get("accepted"):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
