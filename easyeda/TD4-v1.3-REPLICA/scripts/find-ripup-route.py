from __future__ import annotations

import argparse
import heapq
import importlib.util
import json
import math
from pathlib import Path
import sys

import cv2
import numpy as np


HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("find_live_route", HERE / "find-live-route.py")
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("无法加载 find-live-route.py")
route = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = route
SPEC.loader.exec_module(route)


def select_component(anchors, union, sizes, raw: str, excluded: int | None = None) -> int:
    x, y = (float(value) for value in raw.split(",", 1))
    choices = [root for root in sizes if root != excluded]
    return min(
        choices,
        key=lambda root: min(
            math.hypot(anchor.x - x, anchor.y - y)
            for index, anchor in enumerate(anchors)
            if union.find(index) == root
        ),
    )


def build_maps(data: dict, net: str, layer: int, clearance: float) -> tuple[np.ndarray, np.ndarray]:
    width = int(math.ceil(route.BOARD_WIDTH / route.GRID)) + 1
    height = int(math.ceil(route.BOARD_HEIGHT / route.GRID)) + 1
    hard = np.zeros((height, width), dtype=np.uint8)
    soft = np.zeros((height, width), dtype=np.uint8)
    route_radius = route.ROUTE_WIDTH / 2 + clearance

    for pad in data["pads"]:
        if pad.get("net") == net:
            continue
        pad_layer = int(pad["layer"])
        if pad_layer in (int(data["topLayer"]), int(data["bottomLayer"])) and pad_layer != layer:
            continue
        dimensions = pad.get("pad") or []
        # 多加一个栅格补偿圆到折线的离散化误差；旧走线仍按请求余量计价，
        # 因此不会无谓增加需要拆除的线段数量。
        pad_width = float(dimensions[1]) if len(dimensions) >= 3 else 70.0
        pad_height = float(dimensions[2]) if len(dimensions) >= 3 else 70.0
        copper_radius = math.hypot(pad_width, pad_height) / 2 if dimensions and dimensions[0] == "RECT" else max(pad_width, pad_height) / 2
        radius = copper_radius + route_radius + route.GRID
        cv2.circle(hard, route.to_cell(float(pad["x"]), float(pad["y"])), int(math.ceil(radius / route.GRID)), 1, -1)

    for via in data["vias"]:
        if via.get("net") == net:
            continue
        radius = float(via.get("diameter") or 24.0) / 2 + route_radius
        cv2.circle(hard, route.to_cell(float(via["x"]), float(via["y"])), int(math.ceil(radius / route.GRID)), 1, -1)

    for line in data["lines"]:
        if line.get("net") == net or int(line["layer"]) != layer:
            continue
        diameter = float(line.get("width") or 10.0) + 2 * route_radius
        cv2.line(
            soft,
            route.to_cell(float(line["startX"]), float(line["startY"])),
            route.to_cell(float(line["endX"]), float(line["endY"])),
            1,
            max(1, int(math.ceil(diameter / route.GRID))),
        )

    for component in data.get("components", []):
        for offset_x in (-295.275, 295.275):
            cv2.circle(
                hard,
                route.to_cell(float(component["x"]) + offset_x, float(component["y"])),
                int(math.ceil(80.0 / route.GRID)),
                1,
                -1,
            )

    margin = int(math.ceil(25.0 / route.GRID))
    hard[:margin, :] = 1
    hard[:, :margin] = 1
    hard[max(0, int(math.floor(route.BOARD_HEIGHT / route.GRID)) - margin + 1):, :] = 1
    hard[:, max(0, int(math.floor(route.BOARD_WIDTH / route.GRID)) - margin + 1):] = 1
    return hard, soft


def main() -> None:
    parser = argparse.ArgumentParser(description="寻找允许最少量旧走线让路的双层候选路径")
    parser.add_argument("net")
    parser.add_argument("--start", required=True)
    parser.add_argument("--goal", required=True)
    parser.add_argument("--clearance", type=float, default=10.0)
    parser.add_argument("--ripup-cost", type=float, default=5000.0)
    parser.add_argument("--via-cost", type=float, default=40.0)
    parser.add_argument("--no-vias", action="store_true", help="只在单一铜层寻找让路路径")
    args = parser.parse_args()

    data = route.fetch_geometry()
    anchors, union, sizes = route.net_components(data, args.net)
    if len(sizes) < 2:
        raise RuntimeError(f"{args.net} 没有两个以上连通分量")
    goal_root = select_component(anchors, union, sizes, args.goal)
    start_root = select_component(anchors, union, sizes, args.start, goal_root)
    top, bottom = int(data["topLayer"]), int(data["bottomLayer"])
    layer_ids = (top, bottom)
    layer_names = ("Top Layer", "Bottom Layer")
    maps = [build_maps(data, args.net, layer, args.clearance) for layer in layer_ids]
    hard = [item[0] for item in maps]
    soft = [item[1] for item in maps]
    height, width = hard[0].shape
    # 过孔外径大于走线宽度，换层点必须额外避让焊盘、孔和两层旧线。
    # 这里按实时工程常用 24 mil 过孔相对 10 mil 走线的半径差扩大 2 个 5 mil 栅格；
    # 最终仍由嘉立创真实 DRC 作接收门禁。
    via_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    via_hard = [cv2.dilate(item, via_kernel) for item in hard]
    via_soft = [cv2.dilate(item, via_kernel) for item in soft]
    via_safe_image = ((via_hard[0] == 0) & (via_hard[1] == 0) &
                      (via_soft[0] == 0) & (via_soft[1] == 0)).astype(np.uint8)
    existing_transition_cells: set[tuple[int, int]] = set()
    live_via_diameter = max((float(item.get("diameter") or 0.0) for item in data["vias"]), default=24.0)
    for item in data["vias"]:
        if item.get("net") != args.net:
            continue
        cell = route.to_cell(float(item["x"]), float(item["y"]))
        existing_transition_cells.add(cell)
        keepout = int(math.ceil((live_via_diameter + args.clearance) / route.GRID))
        cv2.circle(via_safe_image, cell, keepout, 0, -1)
    for item in data["pads"]:
        if item.get("net") != args.net or not item.get("hole"):
            continue
        cell = route.to_cell(float(item["x"]), float(item["y"]))
        existing_transition_cells.add(cell)
        dimensions = item.get("pad") or []
        pad_width = float(dimensions[1]) if len(dimensions) >= 3 else 70.0
        pad_height = float(dimensions[2]) if len(dimensions) >= 3 else 70.0
        pad_radius = math.hypot(pad_width, pad_height) / 2 if dimensions and dimensions[0] == "RECT" else max(pad_width, pad_height) / 2
        keepout = int(math.ceil((pad_radius + live_via_diameter / 2 + args.clearance) / route.GRID))
        cv2.circle(via_safe_image, cell, keepout, 0, -1)
    for x, y in existing_transition_cells:
        if 0 <= x < width and 0 <= y < height and not via_hard[0][y, x] and not via_hard[1][y, x]:
            via_safe_image[y, x] = 1
    cell_count = height * width

    starts: list[int] = []
    goals: set[int] = set()
    goal_mask = np.ones((height, width), dtype=np.uint8)
    start_xy = tuple(float(value) for value in args.start.split(",", 1))
    goal_xy = tuple(float(value) for value in args.goal.split(",", 1))
    for index, anchor in enumerate(anchors):
        root = union.find(index)
        x, y = route.to_cell(anchor.x, anchor.y)
        if not (0 <= x < width and 0 <= y < height):
            continue
        for layer_index, layer_id in enumerate(layer_ids):
            if layer_id not in anchor.layers:
                continue
            state = layer_index * cell_count + y * width + x
            if root == start_root and math.hypot(anchor.x - start_xy[0], anchor.y - start_xy[1]) <= 1.0:
                starts.append(state)
                cv2.circle(hard[layer_index], (x, y), 1, 0, -1)
            elif root == goal_root and math.hypot(anchor.x - goal_xy[0], anchor.y - goal_xy[1]) <= 1.0:
                goals.add(state)
                goal_mask[y, x] = 0
                cv2.circle(hard[layer_index], (x, y), 1, 0, -1)
    if not starts or not goals:
        raise RuntimeError("指定坐标没有命中起点或终点锚点")

    heuristic = cv2.distanceTransform(goal_mask, cv2.DIST_L2, 3)
    distance = np.full(cell_count * 2, np.inf, dtype=np.float64)
    parent = np.full(cell_count * 2, -2, dtype=np.int64)
    queue: list[tuple[float, int]] = []
    for state in starts:
        flat = state % cell_count
        x, y = flat % width, flat // width
        distance[state] = 0.0
        parent[state] = -1
        heapq.heappush(queue, (float(heuristic[y, x]), state))

    moves = ((1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
             (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142))
    found = -1
    while queue:
        priority, state = heapq.heappop(queue)
        layer_index = state // cell_count
        flat = state % cell_count
        x, y = flat % width, flat // width
        if priority > distance[state] + float(heuristic[y, x]) + 1e-6:
            continue
        if state in goals:
            found = state
            break
        for dx, dy, step in moves:
            nx, ny = x + dx, y + dy
            if not (0 <= nx < width and 0 <= ny < height) or hard[layer_index][ny, nx]:
                continue
            if dx and dy and (hard[layer_index][y, nx] or hard[layer_index][ny, x]):
                continue
            penalty = args.ripup_cost if soft[layer_index][ny, nx] else 0.0
            candidate = distance[state] + step + penalty
            next_state = layer_index * cell_count + ny * width + nx
            if candidate + 1e-9 < distance[next_state]:
                distance[next_state] = candidate
                parent[next_state] = state
                heapq.heappush(queue, (candidate + float(heuristic[ny, nx]), next_state))
        if not args.no_vias and via_safe_image[y, x]:
            other = (1 - layer_index) * cell_count + flat
            penalty = args.ripup_cost * (int(soft[0][y, x]) + int(soft[1][y, x]))
            candidate = distance[state] + args.via_cost + penalty
            if candidate + 1e-9 < distance[other]:
                distance[other] = candidate
                parent[other] = state
                heapq.heappush(queue, (candidate + float(heuristic[y, x]), other))
    if found < 0:
        raise RuntimeError(f"{args.net} 即使允许旧线让路仍无路径；阻塞来自焊盘/孔或板框")

    states: list[int] = []
    current = found
    while current >= 0:
        states.append(current)
        current = int(parent[current])
    states.reverse()
    segments: list[dict] = []
    vias: list[list[float]] = []
    segment_layer = states[0] // cell_count
    segment_cells: list[tuple[int, int]] = []
    for index, state in enumerate(states):
        layer_index = state // cell_count
        flat = state % cell_count
        point = (flat % width, flat // width)
        if layer_index != segment_layer:
            previous_flat = states[index - 1] % cell_count
            via_cell = (previous_flat % width, previous_flat // width)
            if via_cell not in existing_transition_cells:
                vias.append([round(via_cell[0] * route.GRID, 3), round(via_cell[1] * route.GRID, 3)])
            if len(segment_cells) >= 2:
                simple = route.simplify(segment_cells)
                segments.append({"layer": layer_names[segment_layer], "cells": segment_cells,
                                 "points": [[x * route.GRID, y * route.GRID] for x, y in simple]})
            segment_layer = layer_index
            segment_cells = [point]
        else:
            segment_cells.append(point)
    if len(segment_cells) >= 2:
        simple = route.simplify(segment_cells)
        segments.append({"layer": layer_names[segment_layer], "cells": segment_cells,
                         "points": [[x * route.GRID, y * route.GRID] for x, y in simple]})
    segments[0]["points"][0] = [start_xy[0], start_xy[1]]
    segments[-1]["points"][-1] = [goal_xy[0], goal_xy[1]]

    touched: dict[str, str] = {}
    for line in data["lines"]:
        if line.get("net") == args.net:
            continue
        for segment in segments:
            if int(line["layer"]) != layer_ids[layer_names.index(segment["layer"])]:
                continue
            threshold = (float(line.get("width") or 10.0) / 2 + route.ROUTE_WIDTH / 2 + args.clearance) / route.GRID
            a = route.to_cell(float(line["startX"]), float(line["startY"]))
            b = route.to_cell(float(line["endX"]), float(line["endY"]))
            if any(route.point_segment_distance(cell, a, b) <= threshold for cell in segment["cells"]):
                touched[str(line["id"])] = str(line.get("net") or "")
                break
    for segment in segments:
        segment.pop("cells", None)

    print(json.dumps({
        "net": args.net,
        "cost": float(distance[found]),
        "vias": vias,
        "segments": segments,
        "deleteLineIds": list(touched),
        "deleteLineNets": sorted(set(touched.values())),
        "deleteLineCount": len(touched),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
