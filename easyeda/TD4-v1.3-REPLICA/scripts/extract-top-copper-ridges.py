from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import cv2
import numpy as np
from skimage.filters import sato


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
        "return (pads||[]).map(p=>({x:p.x,y:p.y}));"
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


def main() -> None:
    source = REFERENCE_DIR / "td4-top-registered.png"
    image = cv2.imread(str(source), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError(f"无法读取：{source}")
    pads = fetch_pads()

    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    saturation = hsv[:, :, 1]
    value = hsv[:, :, 2]
    # 顶层丝印在照片中为高亮低饱和度；绿色阻焊层饱和度明显更高。
    silk = ((saturation < 92) & (value > 105)).astype(np.uint8) * 255
    silk = cv2.morphologyEx(silk, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    silk = cv2.dilate(silk, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))

    excluded = silk.copy()
    for pad in pads:
        x = int(round(float(pad["x"]) / MIL_PER_MM * PIXELS_PER_MM))
        y = int(round(float(pad["y"]) / MIL_PER_MM * PIXELS_PER_MM))
        cv2.circle(excluded, (x, y), 18, 255, -1)
    cleaned = cv2.inpaint(image, excluded, 7, cv2.INPAINT_TELEA)
    lightness = cv2.cvtColor(cleaned, cv2.COLOR_BGR2LAB)[:, :, 0]
    lightness = cv2.bilateralFilter(lightness, 7, 24, 24)
    normalized = cv2.normalize(lightness, None, 0.0, 1.0, cv2.NORM_MINMAX).astype(np.float32)
    ridge = sato(normalized, sigmas=(1, 2, 3, 4), black_ridges=True)
    ridge = np.nan_to_num(ridge, nan=0.0, posinf=0.0, neginf=0.0)
    ridge_exclusion = cv2.dilate(
        excluded,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13)),
    )
    ridge[ridge_exclusion != 0] = 0.0

    cv2.imwrite(str(REFERENCE_DIR / "td4-top-silkscreen-mask.png"), silk)
    cv2.imwrite(str(REFERENCE_DIR / "td4-top-silkscreen-inpainted.png"), cleaned)
    ridge_u8 = cv2.normalize(ridge, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    cv2.imwrite(str(REFERENCE_DIR / "td4-top-copper-ridge-clean.png"), ridge_u8)

    panels = []
    for percentile in (86, 90, 93, 95, 97, 98):
        level = float(np.percentile(ridge[ridge > 0], percentile))
        mask = ridge >= level
        color = np.zeros_like(image)
        color[mask] = (0, 0, 255)
        overlay = cv2.addWeighted(image, 0.72, color, 0.95, 0)
        cv2.rectangle(overlay, (15, 15), (460, 72), (0, 0, 0), -1)
        cv2.putText(
            overlay,
            f"top copper percentile={percentile}",
            (28, 55),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )
        panels.append(cv2.resize(overlay, (1500, 1000), interpolation=cv2.INTER_AREA))
    montage = np.vstack([np.hstack(panels[:3]), np.hstack(panels[3:])])
    cv2.imwrite(str(REFERENCE_DIR / "td4-top-copper-ridge-clean-montage.png"), montage)
    print(json.dumps({"padCount": len(pads), "source": str(source)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
