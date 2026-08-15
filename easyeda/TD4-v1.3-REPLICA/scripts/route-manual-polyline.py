from __future__ import annotations

import argparse
import json
import urllib.request


BRIDGE_URL = "http://127.0.0.1:34620/execute"
PCB_UUID = "ff6e3a59ded5c2d6"


def main() -> None:
    parser = argparse.ArgumentParser(description="创建带 DRC 门禁和自动回滚的手工折线")
    parser.add_argument("net", help="网络名")
    parser.add_argument("layer", choices=("Top Layer", "Bottom Layer"), help="铜层名称")
    parser.add_argument("points", nargs="+", help="按 x,y（mil）格式给出至少两个折点")
    parser.add_argument("--width", type=float, default=10.0, help="线宽，单位 mil")
    args = parser.parse_args()

    points: list[list[float]] = []
    for raw in args.points:
        x_text, separator, y_text = raw.partition(",")
        if not separator:
            raise ValueError(f"坐标格式错误：{raw}")
        points.append([float(x_text), float(y_text)])
    if len(points) < 2:
        raise ValueError("至少需要两个折点")

    code = f"""
const tab = await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
await eda.dmt_EditorControl.activateDocument(tab);
const net = {json.dumps(args.net, ensure_ascii=False)};
const layerName = {json.dumps(args.layer, ensure_ascii=False)};
const points = {json.dumps(points)};
const width = {args.width};
const layers = await eda.pcb_Layer.getAllLayers();
const matches = (layers || []).filter(layer => layer.name === layerName);
if (matches.length !== 1) throw new Error(`${{layerName}} 匹配到 ${{matches.length}} 个图层`);
const layerId = matches[0].id;
const sourceBefore = await eda.sys_FileManager.getDocumentSource();
const drcBefore = await eda.pcb_Drc.check(true, false, true);
const summarize = groups => Object.fromEntries((groups || []).map(group => [group.name, Number(group.count ?? 0)]));
const before = summarize(drcBefore);
const created = [];
try {{
  for (let index = 0; index < points.length - 1; index += 1) {{
    const from = points[index];
    const to = points[index + 1];
    const line = await eda.pcb_PrimitiveLine.create(net, layerId, from[0], from[1], to[0], to[1], width, false);
    if (!line) throw new Error(`第 ${{index + 1}} 段创建失败`);
    created.push(line.primitiveId);
  }}
  await eda.pcb_Document.save();
  const drcAfter = await eda.pcb_Drc.check(true, false, true);
  const after = summarize(drcAfter);
  const relatedDrc = [];
  const collectRelated = node => {{
    if (!node || typeof node !== 'object') return;
    if (Array.isArray(node.objs) && node.objs.some(id => created.includes(id))) {{
      relatedDrc.push({{
        errorType: node.errorType,
        obj1: node.obj1,
        obj2: node.obj2,
        objs: node.objs,
        pos: node.pos
      }});
    }}
    for (const child of (node.list || [])) collectRelated(child);
  }};
  for (const group of (drcAfter || [])) collectRelated(group);
  const groups = new Set([...Object.keys(before), ...Object.keys(after)]);
  groups.delete('Connection Error');
  const accepted = (after['Connection Error'] ?? 0) < (before['Connection Error'] ?? 0) &&
    [...groups].every(name => (after[name] ?? 0) <= (before[name] ?? 0));
  if (!accepted) {{
    await eda.sys_FileManager.setDocumentSource(sourceBefore);
    await eda.pcb_Document.save();
    return {{accepted: false, rolledBack: true, net, layerName, points, before, attemptedAfter: after, created, relatedDrc}};
  }}
  await eda.pcb_Document.save();
  return {{accepted: true, rolledBack: false, net, layerName, points, before, after, created}};
}} catch (error) {{
  await eda.sys_FileManager.setDocumentSource(sourceBefore);
  await eda.pcb_Document.save();
  return {{accepted: false, rolledBack: true, net, layerName, points, error: String(error?.stack || error)}};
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
    if not payload["result"].get("accepted"):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
