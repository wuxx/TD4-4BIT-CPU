from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request


BRIDGE_URL = "http://127.0.0.1:34620/execute"
PCB_UUID = "ff6e3a59ded5c2d6"


def main() -> None:
    parser = argparse.ArgumentParser(description="调用嘉立创 EDA 原生自动布线，并以 DRC 结果决定接受或回滚")
    parser.add_argument("nets", nargs="+", help="只处理这些网络的剩余飞线")
    parser.add_argument("--existing-mode", choices=("keep", "remove"), default="keep", help="保留现有走线，或对指定网络推倒重布")
    parser.add_argument("--timeout", type=float, default=600.0, help="桥接请求超时秒数")
    args = parser.parse_args()

    code = f"""
const tab = await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
if (!tab) throw new Error('无法打开目标 PCB 文档');
await eda.dmt_EditorControl.activateDocument(tab);
const nets = {json.dumps(args.nets, ensure_ascii=False)};
const sourceBefore = await eda.sys_FileManager.getDocumentSource();
if (!sourceBefore) throw new Error('无法读取自动布线前的 PCB 源码');
const summarize = groups => Object.fromEntries((groups || []).map(group => [group.name, Number(group.count ?? 0)]));
const drcBefore = await eda.pcb_Drc.check(true, false, true);
const before = summarize(drcBefore);
const layers = (await eda.pcb_Layer.getAllLayers()) || [];
const top = layers.find(layer => layer.name === 'Top Layer');
const bottom = layers.find(layer => layer.name === 'Bottom Layer');
if (!top || !bottom) throw new Error('找不到顶层或底层铜层');
try {{
  const result = await eda.pcb_Document.autoRouting({{
    RoutingNets: nets,
    nets,
    layers: [top.id, bottom.id],
    existingPrimitiveMode: {json.dumps(args.existing_mode)},
    cornerStyle: 0,
    optimization: 1,
  }});
  await eda.pcb_Document.save();
  const drcAfter = await eda.pcb_Drc.check(true, false, true);
  const after = summarize(drcAfter);
  const connectionImproved = (after['Connection Error'] ?? 0) < (before['Connection Error'] ?? 0);
  const nonConnectionNames = new Set([...Object.keys(before), ...Object.keys(after)]);
  nonConnectionNames.delete('Connection Error');
  const otherRulesClean = [...nonConnectionNames].every(name => (after[name] ?? 0) <= (before[name] ?? 0));
  const accepted = connectionImproved && otherRulesClean;
  if (!accepted) {{
    if (!await eda.sys_FileManager.setDocumentSource(sourceBefore)) throw new Error('自动布线未改善且回滚失败');
    await eda.pcb_Document.save();
    const rolledBackDrc = summarize(await eda.pcb_Drc.check(true, false, true));
    return {{accepted: false, rolledBack: true, nets, before, attemptedAfter: after, rolledBackDrc, autoRoutingResult: result}};
  }}
  return {{accepted: true, rolledBack: false, nets, before, after, autoRoutingResult: result}};
}} catch (error) {{
  await eda.sys_FileManager.setDocumentSource(sourceBefore);
  await eda.pcb_Document.save();
  return {{accepted: false, rolledBack: true, nets, before, error: String(error?.stack || error)}};
}}
"""
    request = urllib.request.Request(
        BRIDGE_URL,
        data=json.dumps({"code": code}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=args.timeout) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"嘉立创 EDA 桥接返回 HTTP {error.code}: {detail}") from error
    if not payload.get("success"):
        raise RuntimeError(payload.get("error", "嘉立创 EDA API 返回失败"))
    result = payload["result"]
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result.get("accepted"):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
