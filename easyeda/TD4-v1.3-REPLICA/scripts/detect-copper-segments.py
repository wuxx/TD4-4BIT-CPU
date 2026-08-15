from __future__ import annotations

import json
import urllib.request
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
        "const components=await eda.pcb_PrimitiveComponent.getAll();"
        "const owners=new Map();"
        "for(const component of components||[]) for(const child of component.pads||[]) "
        "owners.set(String(component.primitiveId)+String(child.primitiveId),component.designator);"
        "return (pads||[]).map(p=>({id:p.primitiveId,x:p.x,y:p.y,net:p.net,"
        "designator:owners.get(String(p.primitiveId))||'',padNumber:p.padNumber}));"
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


def make_darkness(image: np.ndarray) -> np.ndarray:
    lightness = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)[:, :, 0]
    background = cv2.morphologyEx(
        lightness,
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25)),
    )
    return cv2.GaussianBlur(cv2.subtract(background, lightness), (3, 3), 0)


def detect(side: str, pads: list[dict]) -> dict:
    path = REFERENCE_DIR / f"td4-{side}-registered.png"
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError(f"无法读取：{path}")
    cv2.imwrite(str(REFERENCE_DIR / f"td4-{side}-rom-cell-detail.png"), image[0:760, 1080:1720])
    darkness = make_darkness(image)
    if side == "bottom":
        clock_crop = cv2.cvtColor(darkness[1420:2000, 0:950], cv2.COLOR_GRAY2BGR)
        for pad in pads:
            x = int(round(float(pad["x"]) / MIL_PER_MM * PIXELS_PER_MM))
            y = int(round(float(pad["y"]) / MIL_PER_MM * PIXELS_PER_MM))
            if not (0 <= x < 950 and 1420 <= y < 2000):
                continue
            local = (x, y - 1420)
            cv2.circle(clock_crop, local, 10, (0, 255, 255), 1, cv2.LINE_AA)
            label = f"{pad.get('designator', '')}.{pad.get('padNumber', '')}"
            cv2.putText(
                clock_crop,
                label,
                (local[0] + 7, local[1] - 7),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.35,
                (0, 255, 255),
                1,
                cv2.LINE_AA,
            )
        cv2.imwrite(
            str(REFERENCE_DIR / "td4-bottom-clock-reset-darkness.png"),
            clock_crop,
        )
    binary = np.where(darkness >= (19 if side == "bottom" else 17), 255, 0).astype(np.uint8)
    for pad in pads:
        x = float(pad["x"]) / MIL_PER_MM * PIXELS_PER_MM
        y = float(pad["y"]) / MIL_PER_MM * PIXELS_PER_MM
        cv2.circle(binary, (int(round(x)), int(round(y))), 14, 0, -1, cv2.LINE_AA)
    binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    lines = cv2.HoughLinesP(
        binary,
        rho=1,
        theta=np.pi / 720,
        threshold=32,
        minLineLength=28,
        maxLineGap=12,
    )
    accepted = []
    overlay = image.copy()
    if lines is not None:
        for item in lines[:, 0]:
            x1, y1, x2, y2 = map(int, item)
            angle = (np.degrees(np.arctan2(y2 - y1, x2 - x1)) + 180.0) % 180.0
            canonical = min(abs(angle - value) for value in (0.0, 45.0, 90.0, 135.0, 180.0))
            if canonical > 4.0:
                continue
            length = float(np.hypot(x2 - x1, y2 - y1))
            accepted.append([x1, y1, x2, y2, angle, length])
            cv2.line(overlay, (x1, y1), (x2, y2), (0, 0, 255), 1, cv2.LINE_AA)
    cv2.imwrite(str(REFERENCE_DIR / f"td4-{side}-hough-overlay.png"), overlay)
    return {
        "side": side,
        "segments": len(accepted),
        "minimumLengthPx": 28,
        "items": [
            {
                "x1Px": item[0],
                "y1Px": item[1],
                "x2Px": item[2],
                "y2Px": item[3],
                "angleDeg": item[4],
                "lengthPx": item[5],
            }
            for item in accepted
        ],
    }


def main() -> None:
    pads = fetch_pads()
    report = [detect(side, pads) for side in ("bottom", "top")]
    (REFERENCE_DIR / "hough-segments.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
