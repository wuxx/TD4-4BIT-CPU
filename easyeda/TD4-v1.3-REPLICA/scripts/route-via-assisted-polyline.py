from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request


BRIDGE_URL = "http://127.0.0.1:34620/execute"
PCB_UUID = "ff6e3a59ded5c2d6"


def parse_point(raw: str) -> list[float]:
    x_text, separator, y_text = raw.partition(",")
    if not separator:
        raise ValueError(f"坐标格式错误：{raw}")
    return [float(x_text), float(y_text)]


def main() -> None:
    parser = argparse.ArgumentParser(description="创建带过孔换层、DRC 门禁和整体回滚的折线")
    parser.add_argument("net", help="网络名")
    parser.add_argument("layer", choices=("Top Layer", "Bottom Layer"), help="走线铜层")
    parser.add_argument("--via", action="append", default=[], help="需要创建通孔的 x,y（mil），可重复")
    parser.add_argument("--width", type=float, default=10.0, help="线宽，单位 mil")
    parser.add_argument("points", nargs="+", help="按 x,y（mil）格式给出至少两个折点")
    args = parser.parse_args()

    points = [parse_point(raw) for raw in args.points]
    via_points = [parse_point(raw) for raw in args.via]
    if len(points) < 2:
        raise ValueError("至少需要两个折点")
    if not via_points:
        raise ValueError("过孔换层路径至少需要一个 --via 坐标")

    code = f"""
const tab = await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
if (!tab) throw new Error('无法打开目标 PCB 文档');
await eda.dmt_EditorControl.activateDocument(tab);
const net = {json.dumps(args.net, ensure_ascii=False)};
const layerName = {json.dumps(args.layer, ensure_ascii=False)};
const points = {json.dumps(points)};
const viaPoints = {json.dumps(via_points)};
const width = {args.width};
const layers = (await eda.pcb_Layer.getAllLayers()) || [];
const layerMatches = layers.filter(item => item.name === layerName);
if (layerMatches.length !== 1) throw new Error(`${{layerName}} 匹配到 ${{layerMatches.length}} 个图层`);
const layer = layerMatches[0].id;
const existingVias = (await eda.pcb_PrimitiveVia.getAll()) || [];
const viaType = existingVias.find(item => item.viaType !== undefined)?.viaType;
if (viaType === undefined) throw new Error('无法从现有通孔读取 EPCB_PrimitiveViaType 值');
const sourceBefore = await eda.sys_FileManager.getDocumentSource();
if (!sourceBefore) throw new Error('无法读取回滚源码');
const drcBefore = await eda.pcb_Drc.check(true, false, true);
const summarize = groups => Object.fromEntries((groups || []).map(group => [group.name, Number(group.count ?? 0)]));
const before = summarize(drcBefore);
const created = [];
try {{
  for (const point of viaPoints) {{
    const via = await eda.pcb_PrimitiveVia.create(
      net,
      point[0],
      point[1],
      12.0079,
      24.0157,
      viaType,
      null,
      null,
      false
    );
    if (!via) throw new Error(`过孔创建失败：${{point[0]}},${{point[1]}}`);
    created.push(via.primitiveId);
  }}
  for (let index = 0; index < points.length - 1; index += 1) {{
    const from = points[index];
    const to = points[index + 1];
    const line = await eda.pcb_PrimitiveLine.create(net, layer, from[0], from[1], to[0], to[1], width, false);
    if (!line) throw new Error(`第 ${{index + 1}} 段创建失败`);
    created.push(line.primitiveId);
  }}
  if (!await eda.pcb_Document.save()) throw new Error('PCB 保存失败');
  const drcAfter = await eda.pcb_Drc.check(true, false, true);
  const after = summarize(drcAfter);
  const relatedDrc = [];
  const collectRelated = node => {{
    if (!node || typeof node !== 'object') return;
    if (Array.isArray(node.objs) && node.objs.some(id => created.includes(id))) {{
      relatedDrc.push({{errorType: node.errorType, obj1: node.obj1, obj2: node.obj2, objs: node.objs, pos: node.pos}});
    }}
    for (const child of (node.list || [])) collectRelated(child);
  }};
  for (const group of (drcAfter || [])) collectRelated(group);
  const groups = new Set([...Object.keys(before), ...Object.keys(after)]);
  groups.delete('Connection Error');
  const accepted = (after['Connection Error'] ?? 0) < (before['Connection Error'] ?? 0) &&
    [...groups].every(name => (after[name] ?? 0) <= (before[name] ?? 0));
  if (!accepted) {{
    if (!await eda.sys_FileManager.setDocumentSource(sourceBefore)) throw new Error('DRC 失败且自动回滚失败');
    await eda.pcb_Document.save();
    return {{accepted: false, rolledBack: true, net, layerName, points, viaPoints, before, attemptedAfter: after, created, relatedDrc}};
  }}
  return {{accepted: true, rolledBack: false, net, layerName, points, viaPoints, before, after, created}};
}} catch (error) {{
  await eda.sys_FileManager.setDocumentSource(sourceBefore);
  await eda.pcb_Document.save();
  return {{accepted: false, rolledBack: true, net, layerName, points, viaPoints, error: String(error?.stack || error)}};
}}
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
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"嘉立创 EDA 桥接返回 HTTP {error.code}: {detail}") from error
    if not payload.get("success"):
        raise RuntimeError(payload.get("error", "嘉立创 EDA API 返回失败"))
    print(json.dumps(payload["result"], ensure_ascii=False, indent=2))
    if not payload["result"].get("accepted"):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
