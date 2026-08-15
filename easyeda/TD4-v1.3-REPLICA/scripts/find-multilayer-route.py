from __future__ import annotations

import argparse
import heapq
import json
import math
from pathlib import Path
import importlib.util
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


def simplify_points(points: list[tuple[int, int]]) -> list[tuple[int, int]]:
    return route.simplify(points)


def main() -> None:
    parser = argparse.ArgumentParser(description="在顶层/底层联合状态空间中寻找带过孔的安全候选路径")
    parser.add_argument("net", help="需要连接的网络")
    parser.add_argument("--start", help="指定孤立分量附近坐标 x,y；多孤立分量时用于选择目标")
    parser.add_argument("--goal", help="指定主网络分量附近坐标 x,y；初始焊盘权重相同时用于选择主干")
    parser.add_argument("--via-cost", type=float, default=40.0, help="一次换层的等效栅格代价")
    parser.add_argument("--clearance", type=float, default=None, help="规划器软件余量（mil）；真实接收标准仍由 DRC 决定")
    parser.add_argument("--avoid", action="append", default=[], help="双层禁行矩形 x1,y1,x2,y2（mil），可重复")
    args = parser.parse_args()
    if args.clearance is not None:
        route.CLEARANCE = args.clearance

    data = route.fetch_geometry()
    anchors, union, sizes = route.net_components(data, args.net)
    if len(sizes) < 2:
        raise RuntimeError(f"{args.net} 没有检测到两个以上铜箔连通分量")
    if args.goal:
        goal_x, goal_y = (float(value) for value in args.goal.split(",", 1))
        main_root = min(
            sizes,
            key=lambda root: min(
                math.hypot(anchor.x - goal_x, anchor.y - goal_y)
                for index, anchor in enumerate(anchors) if union.find(index) == root
            ),
        )
    else:
        main_root = max(sizes, key=sizes.get)
    if args.start:
        target_x, target_y = (float(value) for value in args.start.split(",", 1))
        small_root = min(
            (root for root in sizes if root != main_root),
            key=lambda root: min(
                math.hypot(anchor.x - target_x, anchor.y - target_y)
                for index, anchor in enumerate(anchors) if union.find(index) == root
            ),
        )
    else:
        small_root = min((root for root in sizes if root != main_root), key=lambda root: sizes[root])
    if small_root == main_root:
        raise RuntimeError("起点与目标已经属于同一连通分量")
    top = int(data["topLayer"])
    bottom = int(data["bottomLayer"])
    layer_ids = (top, bottom)
    layer_names = ("Top Layer", "Bottom Layer")
    blocked = [route.draw_obstacles(data, args.net, layer) for layer in layer_ids]
    height, width = blocked[0].shape
    cell_count = height * width

    starts: list[tuple[int, int, int]] = []
    goals: set[int] = set()
    goal_mask = np.ones((height, width), dtype=np.uint8)
    for index, anchor in enumerate(anchors):
        x, y = route.to_cell(anchor.x, anchor.y)
        if not (0 <= x < width and 0 <= y < height):
            continue
        root = union.find(index)
        for layer_index, layer_id in enumerate(layer_ids):
            if layer_id not in anchor.layers:
                continue
            state = layer_index * cell_count + y * width + x
            if root == small_root:
                if args.start and math.hypot(anchor.x - target_x, anchor.y - target_y) > 1.0:
                    continue
                starts.append((state, x, y))
            elif root == main_root:
                if args.goal and math.hypot(anchor.x - goal_x, anchor.y - goal_y) > 1.0:
                    continue
                goals.add(state)
                goal_mask[y, x] = 0
    if not starts or not goals:
        raise RuntimeError("起点或主网络锚点为空")

    # 允许路径从本网络的焊盘/铜线中心离开或进入；最终是否安全仍由真实 DRC 门禁裁决。
    for state, x, y in starts:
        cv2.circle(blocked[state // cell_count], (x, y), 1, 0, -1)
    for state in goals:
        layer_index = state // cell_count
        flat = state % cell_count
        cv2.circle(blocked[layer_index], (flat % width, flat // width), 1, 0, -1)
    # 用户指定的禁行区最后写入，避免被端点周围的放行圆覆盖。
    for raw in args.avoid:
        values = [float(value) for value in raw.split(",")]
        if len(values) != 4:
            raise RuntimeError(f"禁行矩形格式错误：{raw}")
        x1, y1 = route.to_cell(min(values[0], values[2]), min(values[1], values[3]))
        x2, y2 = route.to_cell(max(values[0], values[2]), max(values[1], values[3]))
        for image in blocked:
            cv2.rectangle(image, (x1, y1), (x2, y2), 1, -1)

    # 到任意主网络锚点的欧氏距离是可采纳启发式；忽略铜层只会低估实际代价。
    heuristic = cv2.distanceTransform(goal_mask, cv2.DIST_L2, 3)

    # 过孔直径取自实时 PCB 已存在的过孔，避免自行猜测工程规格。
    if not data["vias"]:
        raise RuntimeError("实时 PCB 中没有可用于继承尺寸的现有过孔")
    via_diameter = float(data["vias"][0].get("diameter") or 0.0)
    if via_diameter <= 0:
        raise RuntimeError("无法从实时 PCB 读取有效过孔直径")
    route_radius = route.ROUTE_WIDTH / 2 + route.CLEARANCE
    extra_radius = max(0, int(math.ceil((via_diameter / 2 + route.CLEARANCE - route_radius) / route.GRID)))
    kernel_size = 2 * extra_radius + 1
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel_size, kernel_size))
    via_blocked = [cv2.dilate(layer, kernel) if extra_radius else layer.copy() for layer in blocked]
    via_safe = (via_blocked[0] == 0) & (via_blocked[1] == 0)
    # 同网过孔不会出现在普通铜障碍图中，但钻孔之间仍受孔到孔间距约束。
    # 禁止在既有同网过孔附近重复打孔，同时保留精确中心用于直接复用。
    via_safe_image = via_safe.astype(np.uint8)
    same_net_vias = [item for item in data["vias"] if item.get("net") == args.net]
    same_net_through_pads = [
        item for item in data["pads"]
        if item.get("net") == args.net and item.get("hole")
    ]
    via_keepout_cells = int(math.ceil((via_diameter + route.CLEARANCE) / route.GRID))
    for item in same_net_vias:
        cell = route.to_cell(float(item["x"]), float(item["y"]))
        cv2.circle(via_safe_image, cell, via_keepout_cells, 0, -1)
    for item in same_net_through_pads:
        cell = route.to_cell(float(item["x"]), float(item["y"]))
        pad_values = item.get("pad") or []
        pad_radius = max((float(value) for value in pad_values[1:3]), default=60.0) / 2
        keepout = int(math.ceil((pad_radius + via_diameter / 2 + route.CLEARANCE) / route.GRID))
        cv2.circle(via_safe_image, cell, keepout, 0, -1)
    for item in [*same_net_vias, *same_net_through_pads]:
        x, y = route.to_cell(float(item["x"]), float(item["y"]))
        if 0 <= x < width and 0 <= y < height:
            via_safe_image[y, x] = 1
    via_safe = via_safe_image.astype(bool)

    distance = np.full(cell_count * 2, np.inf, dtype=np.float64)
    parent = np.full(cell_count * 2, -2, dtype=np.int64)
    queue: list[tuple[float, int]] = []
    for state, x, y in starts:
        distance[state] = 0.0
        parent[state] = -1
        heapq.heappush(queue, (float(heuristic[y, x]), state))

    moves = (
        (1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
        (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142),
    )
    found = -1
    visited = 0
    while queue:
        priority, state = heapq.heappop(queue)
        layer_index = state // cell_count
        flat = state % cell_count
        x, y = flat % width, flat // width
        expected = distance[state] + float(heuristic[y, x])
        if priority > expected + 1e-6:
            continue
        visited += 1
        if state in goals:
            found = state
            break
        current_distance = distance[state]
        layer_blocked = blocked[layer_index]
        for dx, dy, cost in moves:
            nx, ny = x + dx, y + dy
            if nx < 0 or nx >= width or ny < 0 or ny >= height or layer_blocked[ny, nx]:
                continue
            if dx and dy and (layer_blocked[y, nx] or layer_blocked[ny, x]):
                continue
            next_state = layer_index * cell_count + ny * width + nx
            candidate = current_distance + cost
            if candidate + 1e-9 >= distance[next_state]:
                continue
            distance[next_state] = candidate
            parent[next_state] = state
            heapq.heappush(queue, (candidate + float(heuristic[ny, nx]), next_state))
        if via_safe[y, x]:
            next_state = (1 - layer_index) * cell_count + flat
            candidate = current_distance + args.via_cost
            if candidate + 1e-9 < distance[next_state]:
                distance[next_state] = candidate
                parent[next_state] = state
                heapq.heappush(queue, (candidate + float(heuristic[y, x]), next_state))
    if found < 0:
        raise RuntimeError(f"{args.net} 在双层联合障碍图中仍未找到路径")

    states: list[int] = []
    current = found
    while current >= 0:
        states.append(current)
        current = int(parent[current])
    states.reverse()

    segments: list[dict] = []
    vias: list[list[float]] = []
    existing_net_transition_cells = {
        route.to_cell(float(item["x"]), float(item["y"]))
        for item in [*same_net_vias, *same_net_through_pads]
    }
    segment_layer = states[0] // cell_count
    segment_cells: list[tuple[int, int]] = []
    for index, state in enumerate(states):
        layer_index = state // cell_count
        flat = state % cell_count
        point = (flat % width, flat // width)
        if layer_index != segment_layer:
            previous = states[index - 1] % cell_count
            via_cell = (previous % width, previous // width)
            via_point = [round(via_cell[0] * route.GRID, 3), round(via_cell[1] * route.GRID, 3)]
            if via_cell not in existing_net_transition_cells:
                vias.append(via_point)
            if len(segment_cells) >= 2:
                simple = simplify_points(segment_cells)
                segments.append({
                    "layer": layer_names[segment_layer],
                    "points": [[round(x * route.GRID, 3), round(y * route.GRID, 3)] for x, y in simple],
                })
            segment_layer = layer_index
            segment_cells = [point]
        else:
            segment_cells.append(point)
    if len(segment_cells) >= 2:
        simple = simplify_points(segment_cells)
        segments.append({
            "layer": layer_names[segment_layer],
            "points": [[round(x * route.GRID, 3), round(y * route.GRID, 3)] for x, y in simple],
        })

    # 恢复真实起点/终点坐标，避免 5 mil 栅格取整导致未真正接触焊盘或走线。
    start_state = states[0]
    end_state = states[-1]
    start_anchor = next(
        anchor for index, anchor in enumerate(anchors)
        if union.find(index) == small_root
        and (start_state // cell_count) in [li for li, lid in enumerate(layer_ids) if lid in anchor.layers]
        and route.to_cell(anchor.x, anchor.y) == (start_state % cell_count % width, start_state % cell_count // width)
    )
    end_anchor = next(
        anchor for index, anchor in enumerate(anchors)
        if union.find(index) == main_root
        and (end_state // cell_count) in [li for li, lid in enumerate(layer_ids) if lid in anchor.layers]
        and route.to_cell(anchor.x, anchor.y) == (end_state % cell_count % width, end_state % cell_count // width)
    )
    segments[0]["points"][0] = [start_anchor.x, start_anchor.y]
    segments[-1]["points"][-1] = [end_anchor.x, end_anchor.y]

    print(json.dumps({
        "net": args.net,
        "componentSizes": sorted(sizes.values(), reverse=True),
        "visitedStates": visited,
        "cost": float(distance[found]),
        "viaDiameterFromLivePcb": via_diameter,
        "vias": vias,
        "segments": segments,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
