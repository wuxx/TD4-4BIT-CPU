from __future__ import annotations

import json
import urllib.error
import urllib.request


BRIDGE_URL = "http://127.0.0.1:34620/execute"
PCB_UUID = "ff6e3a59ded5c2d6"
TARGET_Y_MIL = 3839.0


def main() -> None:
    code = f"""
const tab=await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
if(!tab) throw new Error('无法打开目标 PCB 文档');
await eda.dmt_EditorControl.activateDocument(tab);
const sourceBefore=await eda.sys_FileManager.getDocumentSource();
const lineCountBefore=((await eda.pcb_PrimitiveLine.getAllPrimitiveId())||[]).length;
const drcBefore=await eda.pcb_Drc.check(true,false,true);
const targetIds=new Set(['td4c_s130','td4c_s132']);
const targetY={TARGET_Y_MIL};
let changedComponents=0;
let changedAttrs=0;
const lines=sourceBefore.split('\\n').map(record=>{{
  const split=record.indexOf('||');
  if(split<0) return record;
  const head=JSON.parse(record.slice(0,split));
  const suffix=record.endsWith('|')?'|':'';
  const payloadText=record.slice(split+2,record.length-suffix.length);
  const payload=JSON.parse(payloadText);
  if(head.type==='COMPONENT' && targetIds.has(head.id)){{
    payload.y=targetY;
    changedComponents+=1;
    return `${{JSON.stringify(head)}}||${{JSON.stringify(payload)}}${{suffix}}`;
  }}
  if(head.type==='ATTR' && targetIds.has(payload.parentId) && payload.y!==null && payload.y!==undefined){{
    payload.y=Number(payload.y)+(targetY-3973.0);
    changedAttrs+=1;
    return `${{JSON.stringify(head)}}||${{JSON.stringify(payload)}}${{suffix}}`;
  }}
  return record;
}});
if(changedComponents!==2) throw new Error(`开关组件记录数量异常：${{changedComponents}}`);
await eda.sys_FileManager.setDocumentSource(lines.join('\\n'));
await eda.pcb_Document.save();
const components=(await eda.pcb_PrimitiveComponent.getAll())||[];
const pads=(await eda.pcb_PrimitivePad.getAll())||[];
const lineCountAfter=((await eda.pcb_PrimitiveLine.getAllPrimitiveId())||[]).length;
const movedPads=pads.filter(p=>String(p.primitiveId).startsWith('td4c_s130')||String(p.primitiveId).startsWith('td4c_s132')).map(p=>({{id:p.primitiveId,x:p.x,y:p.y,net:p.net}}));
const drcAfter=await eda.pcb_Drc.check(true,false,true);
const summarize=groups=>Object.fromEntries((groups||[]).map(g=>[g.name,g.count]));
const before=summarize(drcBefore);
const after=summarize(drcAfter);
const valid=components.length===198 && lineCountAfter===lineCountBefore &&
  movedPads.filter(p=>Math.abs(Number(p.y)-targetY)<0.05).length===6 &&
  (after['Clearance Error']??0)<(before['Clearance Error']??0) &&
  (after['Connection Error']??0)<=(before['Connection Error']??0) &&
  (after['Netlist Error']??0)<=(before['Netlist Error']??0);
if(!valid){{
  await eda.sys_FileManager.setDocumentSource(sourceBefore);
  await eda.pcb_Document.save();
  return {{accepted:false,rolledBack:true,changedComponents,changedAttrs,lineCountBefore,lineCountAfter,before,attemptedAfter:after,movedPads}};
}}
return {{accepted:true,rolledBack:false,targetY,changedComponents,changedAttrs,lineCount:lineCountAfter,before,after,movedPads}};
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
