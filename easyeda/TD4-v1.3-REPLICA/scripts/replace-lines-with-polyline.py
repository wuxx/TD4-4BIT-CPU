from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request


BRIDGE_URL = "http://127.0.0.1:34620/execute"
PCB_UUID = "ff6e3a59ded5c2d6"


def point(raw: str) -> list[float]:
    left, separator, right = raw.partition(",")
    if not separator:
        raise ValueError(f"坐标格式错误：{raw}")
    return [float(left), float(right)]


def main() -> None:
    parser = argparse.ArgumentParser(description="原子删除多条同网同层走线并用一条折线替换，执行 DRC 回滚门禁")
    parser.add_argument("primitive_ids", help="逗号分隔的待替换走线 primitiveId")
    parser.add_argument("points", help="替代折线坐标，格式 x,y;x,y;...")
    args = parser.parse_args()
    primitive_ids = [item for item in args.primitive_ids.split(",") if item]
    points = [point(item) for item in args.points.split(";") if item]
    if not primitive_ids or len(points) < 2:
        raise SystemExit("至少需要一条原走线和两个折线点")

    code = f"""
const tab = await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
if (!tab) throw new Error('无法打开目标 PCB 文档');
await eda.dmt_EditorControl.activateDocument(tab);
const primitiveIds = {json.dumps(primitive_ids)};
const points = {json.dumps(points)};
const originals = [];
for (const id of primitiveIds) {{
  const line = await eda.pcb_PrimitiveLine.get(id);
  if (!line) throw new Error(`找不到待替换直线：${{id}}`);
  originals.push(line);
}}
const first = originals[0];
if (originals.some(line => String(line.net) !== String(first.net) || Number(line.layer) !== Number(first.layer) || Math.abs(Number(line.width) - Number(first.width)) > 0.01)) {{
  throw new Error('待替换走线必须属于同一网络、铜层且线宽一致');
}}
const sourceBefore = await eda.sys_FileManager.getDocumentSource();
if (!sourceBefore) throw new Error('无法读取回滚源码');
const summarize = groups => Object.fromEntries((groups || []).map(group => [group.name, Number(group.count ?? 0)]));
const before = summarize(await eda.pcb_Drc.check(true, false, true));
const created = [];
try {{
  for (const id of primitiveIds) {{
    if (!await eda.pcb_PrimitiveLine.delete(id)) throw new Error(`删除原直线失败：${{id}}`);
  }}
  for (let index = 0; index < points.length - 1; index += 1) {{
    const from = points[index], to = points[index + 1];
    const line = await eda.pcb_PrimitiveLine.create(first.net, first.layer, from[0], from[1], to[0], to[1], first.width, first.primitiveLock ?? false);
    if (!line) throw new Error(`替代折线第 ${{index + 1}} 段创建失败`);
    created.push(line.primitiveId);
  }}
  if (!await eda.pcb_Document.save()) throw new Error('PCB 保存失败');
  const after = summarize(await eda.pcb_Drc.check(true, false, true));
  const groups = new Set([...Object.keys(before), ...Object.keys(after)]);
  const accepted = [...groups].every(name => (after[name] ?? 0) <= (before[name] ?? 0));
  if (!accepted) {{
    if (!await eda.sys_FileManager.setDocumentSource(sourceBefore)) throw new Error('DRC 失败且自动回滚失败');
    await eda.pcb_Document.save();
    return {{accepted:false, rolledBack:true, primitiveIds, before, attemptedAfter:after, created}};
  }}
  return {{accepted:true, rolledBack:false, primitiveIds, original:{{net:first.net,layer:first.layer,width:first.width}}, points, before, after, created}};
}} catch (error) {{
  await eda.sys_FileManager.setDocumentSource(sourceBefore);
  await eda.pcb_Document.save();
  return {{accepted:false, rolledBack:true, primitiveIds, error:String(error?.stack || error)}};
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
