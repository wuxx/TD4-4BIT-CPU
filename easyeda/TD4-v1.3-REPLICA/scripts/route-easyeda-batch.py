from __future__ import annotations

import argparse
import json
import urllib.request


BRIDGE_URL = "http://127.0.0.1:34620/execute"
PCB_UUID = "ff6e3a59ded5c2d6"


def execute(code: str, timeout: int) -> dict:
    request = urllib.request.Request(
        BRIDGE_URL,
        data=json.dumps({"code": code}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.load(response)
    if not payload.get("success"):
        raise RuntimeError(payload.get("error", "嘉立创 EDA API 返回失败"))
    return payload["result"]


def main() -> None:
    parser = argparse.ArgumentParser(description="小批量自动布线，并在 DRC 退化时自动回滚")
    parser.add_argument("nets", nargs="+", help="需要布线的网络名")
    parser.add_argument("--timeout", type=int, default=45, help="请求超时秒数")
    parser.add_argument("--fast", action="store_true", help="使用嘉立创 EDA 的速度优先模式")
    args = parser.parse_args()
    nets_json = json.dumps(args.nets, ensure_ascii=False)
    optimization = (
        "optimization: EPCB_AutoRoutingOptimization.FASTER," if args.fast else ""
    )

    code = f"""
const tab = await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
await eda.dmt_EditorControl.activateDocument(tab);
const nets = {nets_json};
const sourceBefore = await eda.sys_FileManager.getDocumentSource();
const lineIdsBefore = new Set((await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || []);
const viaIdsBefore = new Set((await eda.pcb_PrimitiveVia.getAllPrimitiveId()) || []);
const drcBefore = await eda.pcb_Drc.check(true, false, true);
const summarizeDrc = groups => Object.fromEntries((groups || []).map(group => [
  group.name,
  Number(group.count ?? (group.errors || []).length ?? 0)
]));
const before = summarizeDrc(drcBefore);
let routingResult = null;
try {{
  routingResult = await eda.pcb_Document.autoRouting({{
    RoutingNets: nets,
    {optimization}
  }});
  const lineIdsAfter = (await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || [];
  const viaIdsAfter = (await eda.pcb_PrimitiveVia.getAllPrimitiveId()) || [];
  const newLineIds = lineIdsAfter.filter(id => !lineIdsBefore.has(id));
  const newViaIds = viaIdsAfter.filter(id => !viaIdsBefore.has(id));
  const drcAfter = await eda.pcb_Drc.check(true, false, true);
  const after = summarizeDrc(drcAfter);
  const connectionBefore = before['Connection Error'] ?? 0;
  const connectionAfter = after['Connection Error'] ?? 0;
  const clearanceBefore = before['Clearance Error'] ?? 0;
  const clearanceAfter = after['Clearance Error'] ?? 0;
  const nonConnectionGroups = new Set([
    ...Object.keys(before),
    ...Object.keys(after)
  ]);
  nonConnectionGroups.delete('Connection Error');
  const noOtherDrcRegression = [...nonConnectionGroups].every(name =>
    (after[name] ?? 0) <= (before[name] ?? 0)
  );
  const routingSucceeded = Boolean(routingResult?.success) &&
    Number(routingResult?.successNetsCount ?? 0) === nets.length &&
    Number(routingResult?.failedNets?.length ?? 0) === 0;
  const accepted = routingSucceeded &&
    connectionAfter < connectionBefore &&
    clearanceAfter <= clearanceBefore &&
    noOtherDrcRegression;
  if (!accepted) {{
    await eda.sys_FileManager.setDocumentSource(sourceBefore);
    await eda.pcb_Document.save();
    return {{
      accepted: false,
      rolledBack: true,
      nets,
      routingResult,
      before,
      attemptedAfter: after,
      attemptedNewLines: newLineIds.length,
      attemptedNewVias: newViaIds.length
    }};
  }}
  await eda.pcb_Document.save();
  return {{
    accepted: true,
    rolledBack: false,
    nets,
    routingResult,
    before,
    after,
    addedLines: newLineIds.length,
    addedVias: newViaIds.length,
    newLineIds: newLineIds.slice(0, 20),
    newViaIds: newViaIds.slice(0, 20)
  }};
}} catch (error) {{
  await eda.sys_FileManager.setDocumentSource(sourceBefore);
  await eda.pcb_Document.save();
  return {{
    accepted: false,
    rolledBack: true,
    nets,
    error: String(error?.stack || error)
  }};
}}
"""
    result = execute(code, args.timeout)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result.get("accepted"):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
