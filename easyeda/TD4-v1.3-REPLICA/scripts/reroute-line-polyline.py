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
    parser = argparse.ArgumentParser(description="把一条现有 PCB 直线原子替换为同层折线，并执行 DRC 回滚门禁")
    parser.add_argument("primitive_id", help="待替换直线的 primitiveId")
    parser.add_argument("points", help="替代折线坐标，格式 x,y;x,y;...")
    args = parser.parse_args()
    points = [parse_point(item) for item in args.points.split(";") if item]
    if len(points) < 3:
        raise SystemExit("替代折线至少需要三个点")

    code = f"""
const tab = await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
if (!tab) throw new Error('无法打开目标 PCB 文档');
await eda.dmt_EditorControl.activateDocument(tab);
const primitiveId = {json.dumps(args.primitive_id)};
const points = {json.dumps(points)};
const original = await eda.pcb_PrimitiveLine.get(primitiveId);
if (!original) throw new Error(`找不到待替换直线：${{primitiveId}}`);
const near = (a, b) => Math.abs(Number(a) - Number(b)) <= 0.2;
const forward = near(points[0][0], original.startX) && near(points[0][1], original.startY) &&
  near(points.at(-1)[0], original.endX) && near(points.at(-1)[1], original.endY);
const reverse = near(points[0][0], original.endX) && near(points[0][1], original.endY) &&
  near(points.at(-1)[0], original.startX) && near(points.at(-1)[1], original.startY);
if (!forward && !reverse) throw new Error('替代折线首尾没有匹配原直线端点');
const sourceBefore = await eda.sys_FileManager.getDocumentSource();
if (!sourceBefore) throw new Error('无法读取回滚源码');
const summarize = groups => Object.fromEntries((groups || []).map(group => [group.name, Number(group.count ?? 0)]));
const before = summarize(await eda.pcb_Drc.check(true, false, true));
const created = [];
try {{
  if (!await eda.pcb_PrimitiveLine.delete(primitiveId)) throw new Error('删除原直线失败');
  for (let index = 0; index < points.length - 1; index += 1) {{
    const from = points[index];
    const to = points[index + 1];
    const line = await eda.pcb_PrimitiveLine.create(
      original.net, original.layer, from[0], from[1], to[0], to[1], original.width, original.primitiveLock ?? false
    );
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
    return {{accepted: false, rolledBack: true, primitiveId, before, attemptedAfter: after, created}};
  }}
  return {{accepted: true, rolledBack: false, primitiveId, original: {{net: original.net, layer: original.layer, width: original.width}}, points, before, after, created}};
}} catch (error) {{
  await eda.sys_FileManager.setDocumentSource(sourceBefore);
  await eda.pcb_Document.save();
  return {{accepted: false, rolledBack: true, primitiveId, error: String(error?.stack || error)}};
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
