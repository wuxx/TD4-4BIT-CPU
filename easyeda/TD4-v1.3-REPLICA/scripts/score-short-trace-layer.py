from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np


ROOT = Path(__file__).resolve().parents[3]
REFERENCE_DIR = ROOT / "easyeda" / "TD4-v1.3-REPLICA" / "reference"
MIL_PER_MM = 39.37007874
PIXELS_PER_MM = 20.0
PX_PER_MIL = PIXELS_PER_MM / MIL_PER_MM

CANDIDATES = [
    {"key": "known-top RESET_MID U2.4-U2.5", "from": [761, 3207], "to": [861, 3207]},
    {"key": "known-top OSC_MID U2.10-U2.9", "from": [861, 3507], "to": [961, 3507]},
    {"key": "known-bottom GND U3.7-U3.8", "from": [371.3, 758], "to": [371.3, 858]},
    {"key": "known-bottom GND U4.7-U4.8", "from": [837.3, 758], "to": [837.3, 858]},
    {"key": "unknown VCC U11.1-U11.2", "from": [365, 2001], "to": [365, 2101]},
    {"key": "unknown VCC U11.2-U11.3", "from": [365, 2101], "to": [365, 2201]},
    {"key": "unknown GND U13.18-U13.19", "from": [1849.7, 1310], "to": [1849.7, 1210]},
    {"key": "unknown OSC_MID R5.2-R6.2", "from": [1692.8, 3504], "to": [1692.8, 3613]},
    {"key": "unknown D7 U10.10-U11.5", "from": [531, 2401], "to": [365, 2401]},
]


def region_score(lightness: np.ndarray, start: list[float], end: list[float]) -> dict:
    x1, y1 = np.array(start, dtype=np.float64) * PX_PER_MIL
    x2, y2 = np.array(end, dtype=np.float64) * PX_PER_MIL
    if abs(x2 - x1) >= abs(y2 - y1):
        left = int(round(min(x1, x2))) + 17
        right = int(round(max(x1, x2))) - 17
        y = int(round((y1 + y2) / 2))
        center = lightness[y - 2 : y + 3, left:right]
        flank_a = lightness[y - 13 : y - 8, left:right]
        flank_b = lightness[y + 9 : y + 14, left:right]
    else:
        top = int(round(min(y1, y2))) + 17
        bottom = int(round(max(y1, y2))) - 17
        x = int(round((x1 + x2) / 2))
        center = lightness[top:bottom, x - 2 : x + 3]
        flank_a = lightness[top:bottom, x - 13 : x - 8]
        flank_b = lightness[top:bottom, x + 9 : x + 14]
    if center.size == 0 or flank_a.size == 0 or flank_b.size == 0:
        raise RuntimeError("短线取样区域为空")
    center_mean = float(center.mean())
    flank_mean = float(np.concatenate([flank_a.ravel(), flank_b.ravel()]).mean())
    return {
        "centerL": round(center_mean, 3),
        "flankL": round(flank_mean, 3),
        "darknessScore": round(flank_mean - center_mean, 3),
    }


def main() -> None:
    images = {}
    for side in ("top", "bottom"):
        path = REFERENCE_DIR / f"td4-{side}-registered.png"
        image = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if image is None:
            raise RuntimeError(f"无法读取：{path}")
        images[side] = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)[:, :, 0]
    report = []
    for candidate in CANDIDATES:
        top = region_score(images["top"], candidate["from"], candidate["to"])
        bottom = region_score(images["bottom"], candidate["from"], candidate["to"])
        report.append(
            {
                **candidate,
                "top": top,
                "bottom": bottom,
                "bottomMinusTopScore": round(bottom["darknessScore"] - top["darknessScore"], 3),
            }
        )
    target = REFERENCE_DIR / "short-trace-layer-scores.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
