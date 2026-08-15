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


def detect(side: str, pad_points: np.ndarray) -> tuple[np.ndarray, list[tuple[float, float, float]]]:
    path = REFERENCE_DIR / f"td4-{side}-registered.png"
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 1.0)
    circles = cv2.HoughCircles(
        gray,
        cv2.HOUGH_GRADIENT,
        dp=1.0,
        minDist=13,
        param1=70,
        param2=13,
        minRadius=3,
        maxRadius=8,
    )
    accepted = []
    overlay = image.copy()
    if circles is not None:
        for x, y, radius in circles[0]:
            if np.min(np.hypot(pad_points[:, 0] - x, pad_points[:, 1] - y)) < 20.0:
                continue
            accepted.append((float(x), float(y), float(radius)))
            cv2.circle(overlay, (int(round(x)), int(round(y))), int(round(radius)) + 3, (0, 0, 255), 2)
    cv2.imwrite(str(REFERENCE_DIR / f"td4-{side}-via-candidates.png"), overlay)
    return image, accepted


def main() -> None:
    pads = fetch_pads()
    pad_points = np.float32(
        [
            [float(pad["x"]) / MIL_PER_MM * PIXELS_PER_MM, float(pad["y"]) / MIL_PER_MM * PIXELS_PER_MM]
            for pad in pads
        ]
    )
    _, top = detect("top", pad_points)
    _, bottom = detect("bottom", pad_points)
    matched = []
    for tx, ty, tr in top:
        candidates = sorted(bottom, key=lambda item: np.hypot(item[0] - tx, item[1] - ty))
        if candidates and np.hypot(candidates[0][0] - tx, candidates[0][1] - ty) <= 9.0:
            bx, by, br = candidates[0]
            matched.append(
                {
                    "xPx": (tx + bx) / 2.0,
                    "yPx": (ty + by) / 2.0,
                    "radiusPx": (tr + br) / 2.0,
                    "xMil": (tx + bx) / 2.0 / PIXELS_PER_MM * MIL_PER_MM,
                    "yMil": (ty + by) / 2.0 / PIXELS_PER_MM * MIL_PER_MM,
                }
            )
    report = {
        "topCandidates": [{"xPx": x, "yPx": y, "radiusPx": r} for x, y, r in top],
        "bottomCandidates": [{"xPx": x, "yPx": y, "radiusPx": r} for x, y, r in bottom],
        "matchedCandidates": matched,
    }
    (REFERENCE_DIR / "via-candidates.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({"top": len(top), "bottom": len(bottom), "matched": len(matched)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
