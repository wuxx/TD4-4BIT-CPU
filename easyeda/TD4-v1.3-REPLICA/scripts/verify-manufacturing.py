from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import re
import zipfile


PCB_UUID = "ff6e3a59ded5c2d6"
REQUIRED_KINDS = {
    "gerber",
    "bom",
    "pick-and-place",
    "ipc-d-356a",
    "pcb-info",
    "pcb-netlist",
    "project-backup",
}
REQUIRED_GERBER = {
    "Gerber_TopLayer.GTL",
    "Gerber_BottomLayer.GBL",
    "Gerber_TopSilkscreenLayer.GTO",
    "Gerber_BottomSilkscreenLayer.GBO",
    "Gerber_TopSolderMaskLayer.GTS",
    "Gerber_BottomSolderMaskLayer.GBS",
    "Gerber_BoardOutlineLayer.GKO",
    "Drill_PTH_Through.DRL",
    "Drill_NPTH_Through.DRL",
    "Drill_PTH_Through_Via.DRL",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def read_tsv(path: Path) -> list[dict[str, str]]:
    prefix = path.read_bytes()[:2]
    encoding = "utf-16" if prefix in {b"\xff\xfe", b"\xfe\xff"} else "utf-8-sig"
    with path.open("r", encoding=encoding, newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def extract_pcb_source(project_backup: Path) -> str:
    with zipfile.ZipFile(project_backup) as archive:
        epru = [name for name in archive.namelist() if name.lower().endswith(".epru")]
        if len(epru) != 1:
            raise ValueError(f"工程备份中的 EPRU 数量异常：{epru}")
        source = archive.read(epru[0]).decode("utf-8")
    lines = source.splitlines(keepends=True)
    start = None
    for index, line in enumerate(lines):
        if not line.startswith('{"type":"DOCHEAD"') or "||" not in line:
            continue
        properties = json.loads(line.rstrip("\r\n").split("||", 1)[1].removesuffix("|"))
        if properties.get("uuid") == PCB_UUID:
            start = index
            break
    if start is None:
        raise ValueError(f"工程备份中找不到 PCB 文档：{PCB_UUID}")
    end = next(
        (
            index
            for index in range(start + 1, len(lines))
            if lines[index].startswith('{"type":"DOCHEAD"}')
        ),
        len(lines),
    )
    return "".join(lines[start:end])


def source_type_counts(source: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for line in source.splitlines():
        separator = line.find("||")
        if separator < 0:
            continue
        try:
            record_type = json.loads(line[:separator]).get("type")
        except json.JSONDecodeError:
            continue
        if record_type:
            counts[record_type] = counts.get(record_type, 0) + 1
    return counts


def main() -> None:
    root = Path("easyeda/TD4-v1.3-REPLICA/manufacturing").resolve()
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    files = {item["kind"]: root / item["file"] for item in manifest}
    checks: dict[str, object] = {}

    checks["manifestKinds"] = sorted(files)
    checks["manifestComplete"] = set(files) == REQUIRED_KINDS
    checks["fileIntegrity"] = {
        item["kind"]: {
            "exists": files[item["kind"]].is_file(),
            "bytes": files[item["kind"]].stat().st_size,
            "sizeMatches": files[item["kind"]].stat().st_size == item["bytes"],
            "sha256Matches": sha256(files[item["kind"]]) == item["sha256"],
        }
        for item in manifest
    }

    with zipfile.ZipFile(files["gerber"]) as archive:
        bad_member = archive.testzip()
        names = set(archive.namelist())
        sizes = {info.filename: info.file_size for info in archive.infolist()}
    checks["gerber"] = {
        "zipValid": bad_member is None,
        "members": sorted(names),
        "requiredPresent": sorted(REQUIRED_GERBER).copy(),
        "requiredComplete": REQUIRED_GERBER <= names,
        "requiredNonEmpty": all(sizes.get(name, 0) > 0 for name in REQUIRED_GERBER),
    }

    bom_rows = read_tsv(files["bom"])
    bom_designators = [
        designator.strip()
        for row in bom_rows
        for designator in row["Designator"].split(",")
        if designator.strip()
    ]
    checks["bom"] = {
        "groups": len(bom_rows),
        "designators": len(bom_designators),
        "uniqueDesignators": len(set(bom_designators)),
        "complete": len(bom_designators) == len(set(bom_designators)) == 198,
    }

    pnp_rows = read_tsv(files["pick-and-place"])
    pnp_designators = [row["Designator"].strip('"') for row in pnp_rows]
    checks["pickAndPlace"] = {
        "rows": len(pnp_rows),
        "uniqueDesignators": len(set(pnp_designators)),
        "allTop": all(row["Layer"].strip('"') == "T" for row in pnp_rows),
        "complete": len(pnp_rows) == len(set(pnp_designators)) == 198,
    }

    ipc_lines = files["ipc-d-356a"].read_text(encoding="utf-8").splitlines()
    ipc_through = sum(line.startswith("317") for line in ipc_lines)
    ipc_smd = sum(line.startswith("327") for line in ipc_lines)
    checks["ipcD356A"] = {
        "throughAndViaRecords": ipc_through,
        "smdRecords": ipc_smd,
        "totalRecords": ipc_through + ipc_smd,
        "complete": ipc_through == 962 and ipc_smd == 5 and ipc_through + ipc_smd == 825 + 142,
    }

    pcb_netlist = json.loads(files["pcb-netlist"].read_text(encoding="utf-8"))
    components = pcb_netlist.get("components", {})
    pins = [pin for component in components.values() for pin in component.get("pinInfoMap", {}).values()]
    connected = [pin for pin in pins if pin.get("net")]
    checks["pcbNetlist"] = {
        "components": len(components),
        "pins": len(pins),
        "connectedPins": len(connected),
        "noConnectPins": len(pins) - len(connected),
        "nets": len({pin["net"] for pin in connected}),
        "complete": (len(components), len(pins), len(connected), len(pins) - len(connected), len({pin["net"] for pin in connected})) == (198, 825, 810, 15, 222),
    }

    info = files["pcb-info"].read_text(encoding="utf-8")
    checks["pcbInfo"] = {
        "board150x100mm": "5905.5mil x 3937mil" in info,
        "twoCopperLayers": "铜箔层 2" in info,
        "components198": "总计 198,顶层 198,底层 0" in info,
        "pads825": "焊盘: \t\t总计 825" in info,
        "nets222Unrouted0": "网络: \t\t总计 222, 未布线 0" in info,
        "vias142": "过孔: \t\t总计 142" in info,
        "cutouts6": "挖槽区域: \t\t6" in info,
    }
    checks["pcbInfo"]["complete"] = all(checks["pcbInfo"].values())

    with zipfile.ZipFile(files["project-backup"]) as archive:
        backup_bad_member = archive.testzip()
        backup_members = archive.namelist()
    pcb_source = extract_pcb_source(files["project-backup"])
    type_counts = source_type_counts(pcb_source)
    checks["projectBackup"] = {
        "zipValid": backup_bad_member is None,
        "hasProjectMetadata": "project2.json" in backup_members,
        "hasEpru": len([name for name in backup_members if name.lower().endswith(".epru")]) == 1,
        "pcbSourceLines": len(pcb_source.splitlines()),
        "components": type_counts.get("COMPONENT", 0),
        "tracks": type_counts.get("LINE", 0),
        "vias": type_counts.get("VIA", 0),
        "complete": backup_bad_member is None and type_counts.get("COMPONENT", 0) == 198 and type_counts.get("LINE", 0) == 2625 and type_counts.get("VIA", 0) == 142,
    }

    all_pass = (
        checks["manifestComplete"]
        and all(item["exists"] and item["sizeMatches"] and item["sha256Matches"] for item in checks["fileIntegrity"].values())
        and checks["gerber"]["requiredComplete"]
        and checks["gerber"]["requiredNonEmpty"]
        and checks["bom"]["complete"]
        and checks["pickAndPlace"]["complete"]
        and checks["ipcD356A"]["complete"]
        and checks["pcbNetlist"]["complete"]
        and checks["pcbInfo"]["complete"]
        and checks["projectBackup"]["complete"]
    )
    report = {"status": "PASS" if all_pass else "FAIL", "checks": checks}
    (root / "verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = f"""# TD4 v1.3 生产资料验证报告

- 结论：**{report['status']}**
- 板尺寸：150 × 100 mm（导出信息 5905.5 × 3937 mil）
- 双层铜：是
- 元件：198；焊盘：825；网络：222；未布线：0；过孔：142；挖槽区域：6
- Gerber：顶/底铜、顶/底阻焊、顶/底丝印、板框、PTH、NPTH、过孔钻孔文件齐全且非空
- BOM：{checks['bom']['designators']} 个唯一位号
- 坐标文件：{checks['pickAndPlace']['rows']} 个唯一位号，全部位于顶层
- IPC-D-356A：{checks['ipcD356A']['totalRecords']} 条焊盘/过孔测试记录
- 工程备份：ZIP 可读，PCB 源码含 {checks['projectBackup']['tracks']} 条走线、{checks['projectBackup']['vias']} 个过孔

详细机器可读结果见 `verification.json`。
"""
    (root / "verification.md").write_text(markdown, encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not all_pass:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
