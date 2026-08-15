from __future__ import annotations

import json
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
from skimage.filters import sato
from skimage.morphology import skeletonize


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
    pads = payload["result"]
    if len(pads) != 825:
        raise RuntimeError(f"PCB 焊盘数量异常：{len(pads)}，预期 825")
    return pads


def ridge_response(
    image: np.ndarray, points: list[tuple[dict, float, float]]
) -> tuple[np.ndarray, np.ndarray]:
    pad_mask = np.zeros(image.shape[:2], dtype=np.uint8)
    for _, x, y in points:
        cv2.circle(pad_mask, (int(round(x)), int(round(y))), 17, 255, -1)
    cleaned = cv2.inpaint(image, pad_mask, 7, cv2.INPAINT_TELEA)
    lightness = cv2.cvtColor(cleaned, cv2.COLOR_BGR2LAB)[:, :, 0]
    normalized = cv2.normalize(lightness, None, 0.0, 1.0, cv2.NORM_MINMAX).astype(np.float32)
    ridge = sato(normalized, sigmas=(1, 2, 3), black_ridges=True)
    ridge = np.nan_to_num(ridge, nan=0.0, posinf=0.0, neginf=0.0)
    return ridge, cleaned


def pad_points(pads: list[dict]) -> list[tuple[dict, float, float]]:
    return [
        (
            pad,
            float(pad["x"]) / MIL_PER_MM * PIXELS_PER_MM,
            float(pad["y"]) / MIL_PER_MM * PIXELS_PER_MM,
        )
        for pad in pads
    ]


def labels_near_pad(
    labels: np.ndarray,
    areas: np.ndarray,
    x: float,
    y: float,
    inner_radius: float = 22.0,
    outer_radius: float = 26.0,
) -> list[int]:
    radius = int(np.ceil(outer_radius))
    left = max(0, int(round(x)) - radius)
    right = min(labels.shape[1], int(round(x)) + radius + 1)
    top = max(0, int(round(y)) - radius)
    bottom = min(labels.shape[0], int(round(y)) + radius + 1)
    crop = labels[top:bottom, left:right]
    yy, xx = np.ogrid[top:bottom, left:right]
    distance2 = (xx - x) ** 2 + (yy - y) ** 2
    narrow_band = (distance2 >= inner_radius**2) & (distance2 <= outer_radius**2)
    counts = Counter(int(value) for value in crop[narrow_band] if value and areas[int(value)] >= 10)
    # 焊盘金属环已在 Sato 计算前修补；这里只在修补边界附近寻找引出骨架。
    candidates = [label for label, count in counts.items() if count >= 2]
    candidates.sort(key=lambda label: counts[label], reverse=True)
    return candidates[:2]


def analyze(
    ridge: np.ndarray,
    points: list[tuple[dict, float, float]],
    percentile: int,
    close_size: int,
    keep_arrays: bool = False,
) -> tuple[dict, dict | None]:
    level = float(np.percentile(ridge, percentile))
    mask = ridge >= level
    if close_size > 1:
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (close_size, close_size))
        mask = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_CLOSE, kernel) != 0

    # 去掉焊盘主体，防止同一排焊盘的金属环在照片中被误识别为连续铜线。
    mask_u8 = mask.astype(np.uint8)
    for _, x, y in points:
        cv2.circle(mask_u8, (int(round(x)), int(round(y))), 22, 0, -1)
    mask_u8[:8, :] = 0
    mask_u8[-8:, :] = 0
    mask_u8[:, :8] = 0
    mask_u8[:, -8:] = 0

    skeleton = skeletonize(mask_u8 != 0)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(skeleton.astype(np.uint8), 8)
    areas = stats[:, cv2.CC_STAT_AREA]
    label_pads: dict[int, list[dict]] = defaultdict(list)
    for pad, x, y in points:
        for label in labels_near_pad(labels, areas, x, y):
            label_pads[label].append(pad)

    safe_labels: set[int] = set()
    conflict_labels: set[int] = set()
    single_pad_labels: set[int] = set()
    safe_nets: set[str] = set()
    conflict_examples = []
    for label, members in label_pads.items():
        unique_pads = {str(member["id"]): member for member in members}
        members = list(unique_pads.values())
        nets = sorted({str(member["net"]) for member in members if member.get("net")})
        if len(nets) > 1:
            conflict_labels.add(label)
            if len(conflict_examples) < 10:
                conflict_examples.append(
                    {
                        "label": label,
                        "pixels": int(areas[label]),
                        "nets": nets,
                        "padCount": len(members),
                    }
                )
        elif len(nets) == 1 and len(members) >= 2:
            safe_labels.add(label)
            safe_nets.add(nets[0])
        elif len(members) == 1:
            single_pad_labels.add(label)

    large_labels = {label for label in range(1, count) if areas[label] >= 10}
    report = {
        "percentile": percentile,
        "threshold": level,
        "closeSize": close_size,
        "skeletonPixels": int(skeleton.sum()),
        "components": count - 1,
        "largeComponents": len(large_labels),
        "componentsTouchingPads": len(label_pads),
        "safeComponents": len(safe_labels),
        "safeNets": len(safe_nets),
        "conflictComponents": len(conflict_labels),
        "singlePadComponents": len(single_pad_labels),
        "conflictExamples": conflict_examples,
    }
    arrays = None
    if keep_arrays:
        arrays = {
            "mask": mask_u8,
            "skeleton": skeleton,
            "labels": labels,
            "areas": areas,
            "safe": safe_labels,
            "conflict": conflict_labels,
            "single": single_pad_labels,
        }
    return report, arrays


def score(item: dict) -> tuple[float, int, int]:
    # 严格惩罚短路冲突；在零/低冲突候选中优先覆盖更多已知网络。
    quality = item["safeComponents"] + 2.0 * item["safeNets"] - 12.0 * item["conflictComponents"]
    return quality, item["safeNets"], -item["conflictComponents"]


def render_overlay(
    image: np.ndarray,
    arrays: dict,
    points: list[tuple[dict, float, float]],
    selected: dict,
) -> np.ndarray:
    overlay = image.copy()
    labels = arrays["labels"]
    color = np.zeros_like(image)
    safe_mask = np.isin(labels, list(arrays["safe"]))
    conflict_mask = np.isin(labels, list(arrays["conflict"]))
    single_mask = np.isin(labels, list(arrays["single"]))
    other_mask = arrays["skeleton"] & ~(safe_mask | conflict_mask | single_mask)
    color[other_mask] = (160, 160, 160)
    color[single_mask] = (255, 220, 0)
    color[safe_mask] = (20, 255, 20)
    color[conflict_mask] = (0, 0, 255)
    overlay = cv2.addWeighted(overlay, 0.62, color, 0.95, 0)
    # 骨架只有 1 px，放大到 3 px 便于人工复核。
    overlay[color.any(axis=2)] = cv2.dilate(color, np.ones((3, 3), np.uint8))[color.any(axis=2)]
    for pad, x, y in points:
        pad_color = (80, 180, 80) if pad.get("net") else (120, 120, 120)
        cv2.circle(overlay, (int(round(x)), int(round(y))), 7, pad_color, 1, cv2.LINE_AA)
    cv2.rectangle(overlay, (18, 16), (1120, 102), (0, 0, 0), -1)
    text = (
        f"bottom Sato p{selected['percentile']} close={selected['closeSize']} | "
        f"safe={selected['safeComponents']} nets={selected['safeNets']} "
        f"conflicts={selected['conflictComponents']}"
    )
    cv2.putText(overlay, text, (32, 70), cv2.FONT_HERSHEY_SIMPLEX, 1.05, (255, 255, 255), 2, cv2.LINE_AA)
    return overlay


def main() -> None:
    image_path = REFERENCE_DIR / "td4-bottom-registered.png"
    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError(f"无法读取：{image_path}")
    pads = fetch_pads()
    points = pad_points(pads)
    ridge, cleaned = ridge_response(image, points)

    sweep = []
    for percentile in (88, 90, 92, 94, 96, 98):
        for close_size in (1, 3, 5):
            item, _ = analyze(ridge, points, percentile, close_size)
            sweep.append(item)
    selected = max(sweep, key=score)
    selected_report, arrays = analyze(
        ridge,
        points,
        selected["percentile"],
        selected["closeSize"],
        keep_arrays=True,
    )
    assert arrays is not None
    overlay = render_overlay(image, arrays, points, selected_report)
    overlay_path = REFERENCE_DIR / "td4-bottom-ridge-skeleton-overlay.png"
    mask_path = REFERENCE_DIR / "td4-bottom-ridge-skeleton-mask.png"
    cleaned_path = REFERENCE_DIR / "td4-bottom-pads-inpainted.png"
    cv2.imwrite(str(overlay_path), overlay)
    cv2.imwrite(str(mask_path), arrays["skeleton"].astype(np.uint8) * 255)
    cv2.imwrite(str(cleaned_path), cleaned)

    report = {
        "source": str(image_path),
        "padCount": len(pads),
        "selected": selected_report,
        "sweep": sweep,
        "overlay": str(overlay_path),
        "note": "仅用于走线候选识别；未经逐网人工确认不得写入 PCB。",
    }
    report_path = REFERENCE_DIR / "bottom-ridge-skeleton-report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
