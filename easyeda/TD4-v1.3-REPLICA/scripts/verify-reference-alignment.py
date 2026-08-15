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
        "return (pads||[]).map(p=>({id:p.primitiveId,x:p.x,y:p.y,net:p.net,padNumber:p.padNumber}));"
    )
    body = json.dumps({"code": code}).encode("utf-8")
    request = urllib.request.Request(
        BRIDGE_URL,
        data=body,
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


def annulus_score(gray: np.ndarray, x: int, y: int) -> float:
    patch = gray[y - 10 : y + 11, x - 10 : x + 11]
    yy, xx = np.ogrid[-10:11, -10:11]
    radius = np.sqrt(xx * xx + yy * yy)
    center = patch[radius <= 3.0].mean()
    ring = patch[(radius >= 5.0) & (radius <= 8.5)].mean()
    return float(ring - center)


def locate_hole(gray: np.ndarray, expected_x: float, expected_y: float) -> tuple[float, float, float]:
    base_x = int(round(expected_x))
    base_y = int(round(expected_y))
    best = (-1e9, float(base_x), float(base_y))
    for dy in range(-13, 14):
        y = base_y + dy
        if y < 11 or y >= gray.shape[0] - 11:
            continue
        for dx in range(-13, 14):
            x = base_x + dx
            if x < 11 or x >= gray.shape[1] - 11:
                continue
            score = annulus_score(gray, x, y)
            if score > best[0]:
                best = (score, float(x), float(y))
    return best[1], best[2], best[0]


def measure(image: np.ndarray, pads: list[dict], search_limit: float = 13.0) -> list[dict]:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    measurements = []
    for pad in pads:
        expected_x = float(pad["x"]) / MIL_PER_MM * PIXELS_PER_MM
        expected_y = float(pad["y"]) / MIL_PER_MM * PIXELS_PER_MM
        found_x, found_y, score = locate_hole(gray, expected_x, expected_y)
        distance = float(np.hypot(found_x - expected_x, found_y - expected_y))
        measurements.append(
            {
                "id": pad["id"],
                "expected": [expected_x, expected_y],
                "found": [found_x, found_y],
                "offset": [found_x - expected_x, found_y - expected_y],
                "distance": distance,
                "score": score,
            }
        )
    return measurements


def summarize(measurements: list[dict], distance_limit: float) -> dict:
    accepted = [m for m in measurements if m["distance"] <= distance_limit and m["score"] >= 15.0]
    distances = np.array([m["distance"] for m in accepted], dtype=np.float64)
    offsets = np.array([m["offset"] for m in accepted], dtype=np.float64)
    return {
        "total": len(measurements),
        "accepted": len(accepted),
        "acceptanceRatio": len(accepted) / len(measurements),
        "medianOffsetPx": np.median(offsets, axis=0).tolist() if len(offsets) else None,
        "medianErrorPx": float(np.median(distances)) if len(distances) else None,
        "p95ErrorPx": float(np.percentile(distances, 95)) if len(distances) else None,
        "maxAcceptedErrorPx": float(distances.max()) if len(distances) else None,
    }


def draw_overlay(image: np.ndarray, measurements: list[dict], distance_limit: float) -> np.ndarray:
    overlay = image.copy()
    for item in measurements:
        expected_x, expected_y = item["expected"]
        distance = item["distance"]
        score = item["score"]
        color = (40, 220, 40) if distance <= distance_limit and score >= 15.0 else (0, 0, 255)
        cv2.drawMarker(
            overlay,
            (int(round(expected_x)), int(round(expected_y))),
            color,
            cv2.MARKER_CROSS,
            12,
            1,
            cv2.LINE_AA,
        )
    return overlay


def verify_one(name: str, pads: list[dict]) -> dict:
    image_path = REFERENCE_DIR / f"td4-{name}-rectified.png"
    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError(f"无法读取：{image_path}")
    initial_measurements = measure(image, pads)
    initial_summary = summarize(initial_measurements, 13.0)
    registration_steps = []
    registered = image.copy()
    for iteration in range(3):
        measurements = measure(registered, pads)
        candidates = [m for m in measurements if m["distance"] <= 13.0 and m["score"] >= 15.0]
        if len(candidates) < 20:
            raise RuntimeError(f"{name} 第 {iteration + 1} 次配准控制点不足：{len(candidates)}")
        source = np.float32([m["found"] for m in candidates])
        target = np.float32([m["expected"] for m in candidates])
        homography, inlier_mask = cv2.findHomography(source, target, cv2.RANSAC, 2.5)
        if homography is None:
            raise RuntimeError(f"{name} 第 {iteration + 1} 次配准无法求得单应矩阵")
        registered = cv2.warpPerspective(
            registered,
            homography,
            (registered.shape[1], registered.shape[0]),
            flags=cv2.INTER_CUBIC,
        )
        registration_steps.append(
            {
                "iteration": iteration + 1,
                "candidateCount": len(candidates),
                "inlierCount": int(inlier_mask.sum()),
                "homography": homography.tolist(),
            }
        )
    registered_path = REFERENCE_DIR / f"td4-{name}-registered.png"
    cv2.imwrite(str(registered_path), registered)
    final_measurements = measure(registered, pads)
    final_summary = summarize(final_measurements, 8.0)
    overlay_path = REFERENCE_DIR / f"td4-{name}-alignment-overlay.png"
    cv2.imwrite(str(overlay_path), draw_overlay(registered, final_measurements, 8.0))
    return {
        "image": str(image_path),
        "registeredImage": str(registered_path),
        "overlay": str(overlay_path),
        "initial": initial_summary,
        "registrationSteps": registration_steps,
        "final": final_summary,
    }


def main() -> None:
    pads = fetch_pads()
    report = {
        "board": {"widthMm": 150, "heightMm": 100, "pixelsPerMm": PIXELS_PER_MM},
        "pcbPadCount": len(pads),
        "top": verify_one("top", pads),
        "bottom": verify_one("bottom", pads),
    }
    report_path = REFERENCE_DIR / "alignment-report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
