from __future__ import annotations

import json
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np


ROOT = Path(__file__).resolve().parents[3]
REFERENCE_DIR = ROOT / "easyeda" / "TD4-v1.3-REPLICA" / "reference"
BRIDGE_URL = "http://127.0.0.1:34620/execute"
PCB_UUID = "ff6e3a59ded5c2d6"
MIL_PER_MM = 39.37007874
PIXELS_PER_MM = 20.0


def fetch_pads() -> list[dict]:
    code = (
        f"const tab=await eda.dmt_EditorControl.openDocument('{PCB_UUID}');"
        "await eda.dmt_EditorControl.activateDocument(tab);"
        "const pads=await eda.pcb_PrimitivePad.getAll();"
        "return (pads||[]).map(p=>({id:p.primitiveId,x:p.x,y:p.y,net:p.net,padNumber:p.padNumber}));"
    )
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
    return payload["result"]


def copper_mask(image: np.ndarray, threshold: int) -> np.ndarray:
    lightness = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)[:, :, 0]
    background = cv2.morphologyEx(
        lightness,
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25)),
    )
    darkness = cv2.GaussianBlur(cv2.subtract(background, lightness), (3, 3), 0)
    mask = np.where(darkness >= threshold, 255, 0).astype(np.uint8)
    return cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))


def labels_near_pad(labels: np.ndarray, x: float, y: float, areas: np.ndarray) -> list[int]:
    left = max(0, int(round(x)) - 32)
    top = max(0, int(round(y)) - 32)
    crop = labels[top : top + 65, left : left + 65]
    yy, xx = np.ogrid[: crop.shape[0], : crop.shape[1]]
    dx = xx + left - x
    dy = yy + top - y
    annulus = (dx * dx + dy * dy >= 13.0**2) & (dx * dx + dy * dy <= 29.0**2)
    candidates = crop[annulus]
    counts = Counter(int(v) for v in candidates if v and areas[int(v)] >= 12)
    return [label for label, pixels in counts.most_common(4) if pixels >= 2]


def analyze_side(name: str, pads: list[dict], threshold: int) -> dict:
    image_path = REFERENCE_DIR / f"td4-{name}-registered.png"
    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError(f"无法读取：{image_path}")
    mask = copper_mask(image, threshold)
    pad_points = []
    for pad in pads:
        x = float(pad["x"]) / MIL_PER_MM * PIXELS_PER_MM
        y = float(pad["y"]) / MIL_PER_MM * PIXELS_PER_MM
        pad_points.append((pad, x, y))
        cv2.circle(mask, (int(round(x)), int(round(y))), 15, 0, -1, cv2.LINE_AA)
    mask[:12, :] = 0
    mask[-12:, :] = 0
    mask[:, :12] = 0
    mask[:, -12:] = 0
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    areas = stats[:, cv2.CC_STAT_AREA]
    label_pads: dict[int, list[dict]] = defaultdict(list)
    unassigned = []
    for pad, x, y in pad_points:
        nearby_labels = labels_near_pad(labels, x, y, areas)
        if nearby_labels:
            for label in nearby_labels:
                label_pads[label].append(pad)
        else:
            unassigned.append(pad["id"])
    conflicts = []
    net_labels: dict[str, set[int]] = defaultdict(set)
    for label, members in label_pads.items():
        nets = sorted({p["net"] for p in members if p["net"]})
        for net in nets:
            net_labels[net].add(label)
        if len(nets) > 1:
            conflicts.append(
                {
                    "label": label,
                    "area": int(areas[label]),
                    "nets": nets,
                    "padCount": len(members),
                }
            )
    split_nets = [
        {"net": net, "labels": sorted(values)} for net, values in net_labels.items() if len(values) > 1
    ]
    color = np.zeros_like(image)
    rng = np.random.default_rng(20260809)
    palette = rng.integers(40, 255, size=(count, 3), dtype=np.uint8)
    palette[0] = 0
    color[:] = palette[labels]
    preview = cv2.addWeighted(image, 0.35, color, 0.65, 0)
    cv2.imwrite(str(REFERENCE_DIR / f"td4-{name}-copper-components.png"), preview)
    cv2.imwrite(str(REFERENCE_DIR / f"td4-{name}-copper-mask.png"), mask)
    return {
        "threshold": threshold,
        "connectedComponents": count - 1,
        "largeComponents": int(np.count_nonzero(areas[1:] >= 20)),
        "padsAssigned": len(pads) - len(unassigned),
        "padsUnassigned": len(unassigned),
        "labelsWithPads": len(label_pads),
        "conflictCount": len(conflicts),
        "splitNetCount": len(split_nets),
        "conflicts": conflicts[:12],
        "splitNets": split_nets[:12],
    }


def main() -> None:
    pads = fetch_pads()
    sweeps = {}
    for side in ("bottom", "top"):
        sweeps[side] = []
        for threshold in (14, 17, 20, 23, 26):
            item = analyze_side(side, pads, threshold)
            sweeps[side].append(item)
    report = {"padCount": len(pads), **sweeps}
    target = REFERENCE_DIR / "copper-connectivity-report.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
