from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request


BRIDGE_URL = "http://127.0.0.1:34620/execute"
PCB_UUID = "ff6e3a59ded5c2d6"
BOARD_WIDTH = 5905.5118
BOARD_HEIGHT = 3937.0079
BOARD_CORNER_RADIUS = 59.0551


def main() -> None:
    parser = argparse.ArgumentParser(description="创建板内电源覆铜、重铺并以 DRC 门禁决定提交或回滚")
    parser.add_argument("net")
    parser.add_argument("layer", choices=["Top Layer", "Bottom Layer"])
    parser.add_argument("--margin", type=float, default=25.0)
    args = parser.parse_args()
    width = BOARD_WIDTH - 2 * args.margin
    height = BOARD_HEIGHT - 2 * args.margin
    round_radius = max(0.0, BOARD_CORNER_RADIUS - args.margin)
    name = f"{args.net}_{args.layer.replace(' ', '_').upper()}"
    code = f"""
const tab=await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
if(!tab) throw new Error('无法打开目标 PCB 文档');
await eda.dmt_EditorControl.activateDocument(tab);
const net={json.dumps(args.net)};
const layerName={json.dumps(args.layer)};
const pourName={json.dumps(name)};
const layers=(await eda.pcb_Layer.getAllLayers())||[];
const layer=layers.find(item=>item.name===layerName);
if(!layer) throw new Error(`找不到铜层：${{layerName}}`);
const existing=(await eda.pcb_PrimitivePour.getAll(net,layer.id))||[];
if(existing.some(item=>item.getState_PourName?.()===pourName)) throw new Error(`覆铜已存在：${{pourName}}`);
const polygon=eda.pcb_MathPolygon.createPolygon(['R',{args.margin},{args.margin},{width},{height},0,{round_radius}]);
if(!polygon) throw new Error('创建板框内矩形多边形失败');
const sourceBefore=await eda.sys_FileManager.getDocumentSource();
if(!sourceBefore) throw new Error('无法读取回滚源码');
const summarize=groups=>Object.fromEntries((groups||[]).map(group=>[group.name,Number(group.count??0)]));
const before=summarize(await eda.pcb_Drc.check(true,false,true));
let pourState=null;
try{{
  const pour=await eda.pcb_PrimitivePour.create(net,layer.id,polygon);
  if(!pour) throw new Error('创建覆铜边框失败');
  const appliedPour=await pour.done();
  if(!appliedPour) throw new Error('覆铜边框应用到画布失败');
  pourState={{fillMethod:appliedPour.getState_PourFillMethod(),net:appliedPour.getState_Net(),layer:appliedPour.getState_Layer(),polygon:appliedPour.getState_ComplexPolygon()?.getSource?.()}};
  const pourId=appliedPour.getState_PrimitiveId();
  if(!await eda.pcb_Document.save()) throw new Error('覆铜边框保存失败');
  const canvasPour=await eda.pcb_PrimitivePour.get(pourId);
  if(!canvasPour) throw new Error('无法从画布重新获取覆铜边框');
  const poured=await canvasPour.rebuildCopperRegion();
  if(!await eda.pcb_Document.save()) throw new Error('PCB 保存失败');
  const after=summarize(await eda.pcb_Drc.check(true,false,true));
  const groups=new Set([...Object.keys(before),...Object.keys(after)]);
  groups.delete('Connection Error');
  const accepted=(after['Connection Error']??0)<(before['Connection Error']??0)&&[...groups].every(name=>(after[name]??0)<=(before[name]??0));
  if(!accepted){{
    if(!await eda.sys_FileManager.setDocumentSource(sourceBefore)) throw new Error('覆铜 DRC 失败且自动回滚失败');
    await eda.pcb_Document.save();
    return {{accepted:false,rolledBack:true,net,layerName,pourName,poured:Boolean(poured),pourState,before,attemptedAfter:after}};
  }}
  return {{accepted:true,rolledBack:false,net,layerName,pourName,pourId:pour.primitiveId,poured:Boolean(poured),pourState,before,after}};
}}catch(error){{
  await eda.sys_FileManager.setDocumentSource(sourceBefore);
  await eda.pcb_Document.save();
  return {{accepted:false,rolledBack:true,net,layerName,pourName,pourState,error:String(error?.stack||error)}};
}}
"""
    request = urllib.request.Request(BRIDGE_URL, data=json.dumps({"code": code}).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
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
