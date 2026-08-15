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


def parse_segment(raw: str) -> dict[str, object]:
    layer, separator, point_text = raw.partition("|")
    if not separator or layer not in ("Top Layer", "Bottom Layer"):
        raise ValueError(f"线段格式错误：{raw}")
    points = [parse_point(item) for item in point_text.split(";") if item]
    if len(points) < 2:
        raise ValueError(f"每个铜层段至少需要两个折点：{raw}")
    return {"layerName": layer, "points": points}


def main() -> None:
    parser = argparse.ArgumentParser(description="原子创建多层折线和换层通孔，并执行 DRC 门禁")
    parser.add_argument("net", help="网络名")
    parser.add_argument("--via", action="append", default=[], help="通孔 x,y（mil），可重复")
    parser.add_argument("--segment", action="append", default=[], required=True, help="'Top Layer|x,y;x,y' 格式，可重复")
    parser.add_argument("--delete-line", action="append", default=[], help="创建新路径前临时拆除的旧走线 primitiveId，可重复；整次操作仍受 DRC 原子回滚保护")
    parser.add_argument("--width", type=float, default=10.0, help="线宽，单位 mil")
    parser.add_argument("--allow-equal-connection", action="store_true", help="允许连接错误不下降但也不增加，仅用于建立全孤立网络首段")
    parser.add_argument("--allow-equal-related", action="store_true", help="允许新对象暂作剩余飞线端点；仅用于几何已验证的中间连接")
    parser.add_argument("--max-connection-increase", type=int, default=0, help="受控拆线事务允许的临时连接错误增量；默认不允许退化")
    args = parser.parse_args()
    via_points = [parse_point(raw) for raw in args.via]
    segments = [parse_segment(raw) for raw in args.segment]
    delete_line_ids = args.delete_line

    code = f"""
const tab = await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
if (!tab) throw new Error('无法打开目标 PCB 文档');
await eda.dmt_EditorControl.activateDocument(tab);
const net = {json.dumps(args.net, ensure_ascii=False)};
const viaPoints = {json.dumps(via_points)};
const segments = {json.dumps(segments, ensure_ascii=False)};
const deleteLineIds = {json.dumps(delete_line_ids)};
const width = {args.width};
const allowEqualConnection = {str(args.allow_equal_connection).lower()};
const allowEqualRelated = {str(args.allow_equal_related).lower()};
const maxConnectionIncrease = {args.max_connection_increase};
const layers = (await eda.pcb_Layer.getAllLayers()) || [];
const layerByName = Object.fromEntries(layers.map(item => [item.name, item.id]));
for (const segment of segments) {{
  if (layerByName[segment.layerName] === undefined) throw new Error(`找不到铜层：${{segment.layerName}}`);
}}
const existingVias = (await eda.pcb_PrimitiveVia.getAll()) || [];
const viaTemplate = existingVias.find(item => item.viaType !== undefined && Number(item.holeDiameter) > 0 && Number(item.diameter) > 0);
if (!viaTemplate) throw new Error('无法从现有通孔读取类型和尺寸');
const viaType = viaTemplate.viaType;
const viaHoleDiameter = Number(viaTemplate.holeDiameter);
const viaDiameter = Number(viaTemplate.diameter);
const sourceBefore = await eda.sys_FileManager.getDocumentSource();
if (!sourceBefore) throw new Error('无法读取回滚源码');
const drcBefore = await eda.pcb_Drc.check(true, false, true);
const summarize = groups => Object.fromEntries((groups || []).map(group => [group.name, Number(group.count ?? 0)]));
const before = summarize(drcBefore);
const created = [];
try {{
  if (deleteLineIds.length && !await eda.pcb_PrimitiveLine.delete(deleteLineIds)) {{
    throw new Error(`旧走线拆除失败：${{deleteLineIds.join(',')}}`);
  }}
  for (const point of viaPoints) {{
    const via = await eda.pcb_PrimitiveVia.create(net, point[0], point[1], viaHoleDiameter, viaDiameter, viaType, null, null, false);
    if (!via) throw new Error(`过孔创建失败：${{point[0]}},${{point[1]}}`);
    created.push(via.primitiveId);
  }}
  for (const segment of segments) {{
    const layer = layerByName[segment.layerName];
    for (let index = 0; index < segment.points.length - 1; index += 1) {{
      const from = segment.points[index];
      const to = segment.points[index + 1];
      const line = await eda.pcb_PrimitiveLine.create(net, layer, from[0], from[1], to[0], to[1], width, false);
      if (!line) throw new Error(`${{segment.layerName}} 第 ${{index + 1}} 段创建失败`);
      created.push(line.primitiveId);
    }}
  }}
  if (!await eda.pcb_Document.save()) throw new Error('PCB 保存失败');
  const drcAfter = await eda.pcb_Drc.check(true, false, true);
  const after = summarize(drcAfter);
  const relatedDrc = [];
  const clearanceDrc = [];
  const collectRelated = node => {{
    if (!node || typeof node !== 'object') return;
    if (node.errorType === 'Clearance Error') {{
      clearanceDrc.push({{errorType: node.errorType, obj1: node.obj1, obj2: node.obj2, objs: node.objs, pos: node.pos}});
    }}
    if (Array.isArray(node.objs) && node.objs.some(id => created.includes(id))) {{
      relatedDrc.push({{errorType: node.errorType, obj1: node.obj1, obj2: node.obj2, objs: node.objs, pos: node.pos}});
    }}
    for (const child of (node.list || [])) collectRelated(child);
  }};
  for (const group of (drcAfter || [])) collectRelated(group);
  const groups = new Set([...Object.keys(before), ...Object.keys(after)]);
  groups.delete('Connection Error');
  const connectionAccepted = maxConnectionIncrease > 0
    ? (after['Connection Error'] ?? 0) <= (before['Connection Error'] ?? 0) + maxConnectionIncrease
    : (allowEqualConnection
      ? (after['Connection Error'] ?? 0) <= (before['Connection Error'] ?? 0)
      : (after['Connection Error'] ?? 0) < (before['Connection Error'] ?? 0));
  const createdConnectionError = relatedDrc.some(item => item.errorType === 'Connection Error');
  const equalConnection = (after['Connection Error'] ?? 0) === (before['Connection Error'] ?? 0);
  const accepted = connectionAccepted && !(allowEqualConnection && equalConnection && createdConnectionError && !allowEqualRelated) &&
    [...groups].every(name => (after[name] ?? 0) <= (before[name] ?? 0));
  if (!accepted) {{
    if (!await eda.sys_FileManager.setDocumentSource(sourceBefore)) throw new Error('DRC 失败且自动回滚失败');
    await eda.pcb_Document.save();
    return {{accepted: false, rolledBack: true, net, viaPoints, segments, deleteLineIds, before, attemptedAfter: after, created, relatedDrc, clearanceDrc}};
  }}
  return {{accepted: true, rolledBack: false, net, viaPoints, segments, deleteLineIds, before, after, created}};
}} catch (error) {{
  await eda.sys_FileManager.setDocumentSource(sourceBefore);
  await eda.pcb_Document.save();
  return {{accepted: false, rolledBack: true, net, viaPoints, segments, deleteLineIds, error: String(error?.stack || error)}};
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
