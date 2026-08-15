from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import urllib.request


BRIDGE_URL = "http://127.0.0.1:34620/execute"
PROJECT_UUID = "4ee5c2f54e6432403456ec196d3925b274acc3ed82e8fce3172db9339995b5ce"
PCB_UUID = "ff6e3a59ded5c2d6"
PROJECT_ROOT = Path(__file__).resolve().parents[1]


EXPORTS = {
    "gerber": "await eda.pcb_ManufactureData.getGerberFile('TD4-v1.3-REPLICA-Gerber', false, 'mm', {integerNumber:2, decimalNumber:6}, {metallicDrillingInformation:true, nonMetallicDrillingInformation:true, drillTable:true, flyingProbeTestingFile:false})",
    "bom": "await eda.pcb_ManufactureData.getBomFile('TD4-v1.3-REPLICA-BOM', 'csv')",
    "pick-and-place": "await eda.pcb_ManufactureData.getPickAndPlaceFile('TD4-v1.3-REPLICA-PickAndPlace', 'csv', 'mm')",
    "ipc-d-356a": "await eda.pcb_ManufactureData.getIpcD356AFile('TD4-v1.3-REPLICA-IPC-D-356A')",
    "pcb-info": "await eda.pcb_ManufactureData.getPcbInfoFile('TD4-v1.3-REPLICA-PCB-Info')",
    "pcb-netlist": "await eda.pcb_ManufactureData.getNetlistFile('TD4-v1.3-REPLICA-PCB-Netlist', 'JLCEDA')",
    "project-backup": f"await eda.sys_FileManager.getProjectFileByProjectUuid('{PROJECT_UUID}', 'TD4-v1.3-REPLICA-COMPLETE', undefined, 'epro2')",
}

EXTENSIONS = {
    "gerber": ".zip",
    "bom": ".csv",
    "pick-and-place": ".csv",
    "ipc-d-356a": ".356a",
    "pcb-info": ".txt",
    "pcb-netlist": ".enet",
    "project-backup": ".epro2",
}


def safe_name(name: str, fallback: str) -> str:
    cleaned = re.sub(r"[<>:\"/\\|?*]", "_", name).strip(" .")
    return cleaned or fallback


def request_file(expression: str) -> dict:
    code = f"""
const tab = await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
if (!tab) throw new Error('无法打开 TD4 PCB');
await eda.dmt_EditorControl.activateDocument(tab);
const file = {expression};
if (!file) return undefined;
const bytes = new Uint8Array(await file.arrayBuffer());
let binary = '';
const chunk = 0x8000;
for (let offset = 0; offset < bytes.length; offset += chunk) {{
  binary += String.fromCharCode(...bytes.subarray(offset, offset + chunk));
}}
return {{name:file.name, type:file.type, size:file.size, base64:btoa(binary)}};
"""
    request = urllib.request.Request(
        BRIDGE_URL,
        data=json.dumps({"code": code}, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if not payload.get("success"):
        raise RuntimeError(payload.get("error", "嘉立创 EDA API 返回失败"))
    result = payload.get("result")
    if not result:
        raise RuntimeError("嘉立创 EDA 未返回文件")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="导出 TD4 PCB 生产资料")
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "manufacturing")
    parser.add_argument("--only", choices=sorted(EXPORTS), action="append")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)

    selected = args.only or list(EXPORTS)
    manifest: list[dict] = []
    for key in selected:
        result = request_file(EXPORTS[key])
        data = base64.b64decode(result["base64"], validate=True)
        if len(data) != result["size"]:
            raise RuntimeError(f"{key} 文件长度校验失败：{len(data)} != {result['size']}")
        filename = safe_name(result.get("name", ""), key)
        extension = EXTENSIONS[key]
        if not filename.lower().endswith(extension):
            filename += extension
        path = output / filename
        path.write_bytes(data)
        manifest.append(
            {
                "kind": key,
                "file": path.name,
                "mimeType": result.get("type", ""),
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest().upper(),
            }
        )
        print(json.dumps(manifest[-1], ensure_ascii=False))

    manifest_path = output / "manifest.json"
    existing = []
    if manifest_path.exists():
        existing = json.loads(manifest_path.read_text(encoding="utf-8"))
    by_kind = {item["kind"]: item for item in existing}
    by_kind.update({item["kind"]: item for item in manifest})
    manifest_path.write_text(
        json.dumps(list(by_kind.values()), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"manifest": str(manifest_path), "files": len(manifest)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
