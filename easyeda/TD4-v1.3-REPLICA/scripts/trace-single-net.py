from __future__ import annotations

import heapq
import json
import sys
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
GRID = 4


def fetch_pads() -> list[dict]:
    code = (
        f"const tab=await eda.dmt_EditorControl.openDocument('{PCB_UUID}');"
        "await eda.dmt_EditorControl.activateDocument(tab);"
        "const pads=await eda.pcb_PrimitivePad.getAll();"
        "return (pads||[]).map(p=>({id:p.primitiveId,x:p.x,y:p.y,net:p.net}));"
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


def track_cost(image: np.ndarray, is_top: bool) -> np.ndarray:
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    lightness = lab[:, :, 0]
    background = cv2.morphologyEx(
        lightness,
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25)),
    )
    darkness = cv2.GaussianBlur(cv2.subtract(background, lightness), (3, 3), 0)
    darkness_small = cv2.resize(darkness, None, fx=1 / GRID, fy=1 / GRID, interpolation=cv2.INTER_AREA)
    cost = 1.0 + 10000.0 * np.exp(-darkness_small.astype(np.float32) / 4.0)
    if is_top:
        silk = np.where(lightness >= 165, 255, 0).astype(np.uint8)
        silk = cv2.dilate(silk, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17)))
        silk_small = cv2.resize(silk, None, fx=1 / GRID, fy=1 / GRID, interpolation=cv2.INTER_AREA)
        cost += np.where(silk_small >= 24, 20000.0, 0.0)
    return cost


def inpaint_pads(image: np.ndarray, pads: list[dict]) -> np.ndarray:
    mask = np.zeros(image.shape[:2], dtype=np.uint8)
    for pad in pads:
        x = float(pad["x"]) / MIL_PER_MM * PIXELS_PER_MM
        y = float(pad["y"]) / MIL_PER_MM * PIXELS_PER_MM
        cv2.circle(mask, (int(round(x)), int(round(y))), 17, 255, -1)
    return cv2.inpaint(image, mask, 7, cv2.INPAINT_TELEA)


def astar(costs: np.ndarray, start: tuple[int, int], goal: tuple[int, int], vias: set[tuple[int, int]]):
    layers, height, width = costs.shape
    total = layers * height * width
    distance = np.full(total, np.inf, dtype=np.float32)
    parent = np.full(total, -1, dtype=np.int32)

    def index(layer: int, y: int, x: int) -> int:
        return (layer * height + y) * width + x

    def decode(value: int) -> tuple[int, int, int]:
        x = value % width
        value //= width
        y = value % height
        return value // height, y, x

    queue = []
    for layer in range(layers):
        value = index(layer, start[1], start[0])
        distance[value] = 0.0
        heapq.heappush(queue, (0.0, value))
    goal_value = -1
    moves = ((1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
             (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142))
    while queue:
        priority, current = heapq.heappop(queue)
        layer, y, x = decode(current)
        heuristic = float(np.hypot(goal[0] - x, goal[1] - y))
        if priority > float(distance[current]) + heuristic + 1.0:
            continue
        if (x, y) == goal:
            goal_value = current
            break
        for dx, dy, length in moves:
            nx, ny = x + dx, y + dy
            if nx < 0 or nx >= width or ny < 0 or ny >= height:
                continue
            next_value = index(layer, ny, nx)
            step = length * float(costs[layer, ny, nx])
            candidate = float(distance[current]) + step
            if candidate < float(distance[next_value]):
                distance[next_value] = candidate
                parent[next_value] = current
                estimate = candidate + float(np.hypot(goal[0] - nx, goal[1] - ny))
                heapq.heappush(queue, (estimate, next_value))
        if (x, y) in vias or (x, y) == start:
            next_value = index(1 - layer, y, x)
            candidate = float(distance[current]) + 24.0
            if candidate < float(distance[next_value]):
                distance[next_value] = candidate
                parent[next_value] = current
                estimate = candidate + float(np.hypot(goal[0] - x, goal[1] - y))
                heapq.heappush(queue, (estimate, next_value))
    if goal_value < 0:
        raise RuntimeError("未找到照片铜箔路径")
    path = []
    current = goal_value
    while current >= 0:
        path.append(decode(current))
        current = int(parent[current])
    return path[::-1], float(distance[goal_value])


def main() -> None:
    net = sys.argv[1] if len(sys.argv) > 1 else "CELL_0_0"
    pads = fetch_pads()
    endpoints = [pad for pad in pads if pad["net"] == net]
    if len(endpoints) != 2:
        raise RuntimeError(f"{net} 不是恰好两个焊盘的网络：{len(endpoints)}")
    points = [
        (float(pad["x"]) / MIL_PER_MM * PIXELS_PER_MM, float(pad["y"]) / MIL_PER_MM * PIXELS_PER_MM)
        for pad in endpoints
    ]
    margin = int(sys.argv[2]) if len(sys.argv) > 2 else 180
    if margin < 40 or margin > 620:
        raise RuntimeError(f"搜索边距超出允许范围 40..620 px：{margin}")
    left = max(0, int(min(point[0] for point in points) - margin))
    right = min(3000, int(max(point[0] for point in points) + margin))
    top = max(0, int(min(point[1] for point in points) - margin))
    bottom = min(2000, int(max(point[1] for point in points) + margin))
    raw_images = [
        cv2.imread(str(REFERENCE_DIR / "td4-top-registered.png"), cv2.IMREAD_COLOR),
        cv2.imread(str(REFERENCE_DIR / "td4-bottom-registered.png"), cv2.IMREAD_COLOR),
    ]
    images = [inpaint_pads(image, pads) for image in raw_images]
    crops = [image[top:bottom, left:right].copy() for image in raw_images]
    cleaned_crops = [image[top:bottom, left:right].copy() for image in images]
    costs = np.stack([track_cost(cleaned_crops[0], True), track_cost(cleaned_crops[1], False)])
    for pad in pads:
        if pad in endpoints:
            continue
        px = int(round((float(pad["x"]) / MIL_PER_MM * PIXELS_PER_MM - left) / GRID))
        py = int(round((float(pad["y"]) / MIL_PER_MM * PIXELS_PER_MM - top) / GRID))
        if 0 <= px < costs.shape[2] and 0 <= py < costs.shape[1]:
            cv2.circle(costs[0], (px, py), 7, 100000.0, -1)
            cv2.circle(costs[1], (px, py), 7, 100000.0, -1)
    via_data = json.loads((REFERENCE_DIR / "via-candidates.json").read_text(encoding="utf-8"))
    vias = set()
    for item in via_data["bottomCandidates"]:
        x = int(round((float(item["xPx"]) - left) / GRID))
        y = int(round((float(item["yPx"]) - top) / GRID))
        if 0 <= x < costs.shape[2] and 0 <= y < costs.shape[1]:
            vias.add((x, y))
    start = (int(round((points[0][0] - left) / GRID)), int(round((points[0][1] - top) / GRID)))
    goal = (int(round((points[1][0] - left) / GRID)), int(round((points[1][1] - top) / GRID)))
    path, score = astar(costs, start, goal, vias)
    layer_switches = 0
    for index in range(1, len(path)):
        layer_a, y_a, x_a = path[index - 1]
        layer_b, y_b, x_b = path[index]
        if layer_a != layer_b:
            layer_switches += 1
            continue
        color = (0, 0, 255) if layer_a == 0 else (255, 0, 255)
        point_a = (x_a * GRID, y_a * GRID)
        point_b = (x_b * GRID, y_b * GRID)
        cv2.line(crops[layer_a], point_a, point_b, color, 2, cv2.LINE_AA)
    for layer, side in enumerate(("top", "bottom")):
        cv2.imwrite(str(REFERENCE_DIR / f"trace-{net}-{side}.png"), crops[layer])
    report = {
        "net": net,
        "score": score,
        "nodes": len(path),
        "layerSwitches": layer_switches,
        "searchMarginPx": margin,
        "crop": [left, top, right, bottom],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
