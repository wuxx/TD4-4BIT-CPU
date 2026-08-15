from __future__ import annotations

import argparse
import heapq
import json
import math
import urllib.request
from dataclasses import dataclass

import cv2
import numpy as np


BRIDGE_URL = "http://127.0.0.1:34620/execute"
PCB_UUID = "ff6e3a59ded5c2d6"
BOARD_WIDTH = 5905.5118
BOARD_HEIGHT = 3937.0079
GRID = 5.0
CLEARANCE = 15.0
ROUTE_WIDTH = 10.0


class UnionFind:
    def __init__(self, size: int) -> None:
        self.parent = list(range(size))
        self.weight = [1] * size

    def find(self, value: int) -> int:
        while self.parent[value] != value:
            self.parent[value] = self.parent[self.parent[value]]
            value = self.parent[value]
        return value

    def union(self, left: int, right: int) -> None:
        left = self.find(left)
        right = self.find(right)
        if left == right:
            return
        if self.weight[left] < self.weight[right]:
            left, right = right, left
        self.parent[right] = left
        self.weight[left] += self.weight[right]


@dataclass(frozen=True)
class Anchor:
    x: float
    y: float
    layers: tuple[int, ...]
    object_id: str
    kind: str


def bridge(code: str) -> dict:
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


def fetch_geometry() -> dict:
    return bridge(
        """
const tab=await eda.dmt_EditorControl.openDocument('ff6e3a59ded5c2d6');
if(!tab) throw new Error('无法打开目标 PCB 文档');
await eda.dmt_EditorControl.activateDocument(tab);
const layers=(await eda.pcb_Layer.getAllLayers())||[];
const top=layers.find(layer=>layer.name==='Top Layer');
const bottom=layers.find(layer=>layer.name==='Bottom Layer');
if(!top||!bottom) throw new Error('缺少顶层或底层');
const pads=(await eda.pcb_PrimitivePad.getAll())||[];
const lines=(await eda.pcb_PrimitiveLine.getAll())||[];
const vias=(await eda.pcb_PrimitiveVia.getAll())||[];
const components=(await eda.pcb_PrimitiveComponent.getAll())||[];
return {
  topLayer:top.id,
  bottomLayer:bottom.id,
  pads:pads.map(p=>({id:p.primitiveId,net:p.net,layer:p.layer,x:p.x,y:p.y,pad:p.pad,hole:p.hole,rotation:p.rotation})),
  lines:lines.map(l=>({id:l.primitiveId,net:l.net,layer:l.layer,startX:l.startX,startY:l.startY,endX:l.endX,endY:l.endY,width:l.width})),
  vias:vias.map(v=>({id:v.primitiveId,net:v.net,x:v.x,y:v.y,diameter:v.diameter,holeDiameter:v.holeDiameter})),
  components:components.filter(c=>c.designator==='S130'||c.designator==='S132').map(c=>({designator:c.designator,x:c.x,y:c.y}))
};
"""
    )


def point_segment_distance(point: tuple[float, float], start: tuple[float, float], end: tuple[float, float]) -> float:
    px, py = point
    ax, ay = start
    bx, by = end
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    ratio = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + ratio * dx), py - (ay + ratio * dy))


def segment_intersects(a1, a2, b1, b2, tolerance: float = 0.2) -> bool:
    def orientation(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    values = (orientation(a1, a2, b1), orientation(a1, a2, b2), orientation(b1, b2, a1), orientation(b1, b2, a2))
    if values[0] * values[1] < 0 and values[2] * values[3] < 0:
        return True
    return any(
        point_segment_distance(point, start, end) <= tolerance
        for point, start, end in ((a1, b1, b2), (a2, b1, b2), (b1, a1, a2), (b2, a1, a2))
    )


def net_components(data: dict, net: str) -> tuple[list[Anchor], UnionFind, dict[int, int]]:
    top = int(data["topLayer"])
    bottom = int(data["bottomLayer"])
    anchors: list[Anchor] = []
    line_pairs: list[tuple[int, int, dict]] = []

    for line in (item for item in data["lines"] if item.get("net") == net):
        layer = int(line["layer"])
        left = len(anchors)
        anchors.append(Anchor(float(line["startX"]), float(line["startY"]), (layer,), str(line["id"]), "line"))
        right = len(anchors)
        anchors.append(Anchor(float(line["endX"]), float(line["endY"]), (layer,), str(line["id"]), "line"))
        line_pairs.append((left, right, line))

    for pad in (item for item in data["pads"] if item.get("net") == net):
        layer = int(pad["layer"])
        pad_layers = (top, bottom) if layer not in (top, bottom) else (layer,)
        anchors.append(Anchor(float(pad["x"]), float(pad["y"]), pad_layers, str(pad["id"]), "pad"))

    for via in (item for item in data["vias"] if item.get("net") == net):
        anchors.append(Anchor(float(via["x"]), float(via["y"]), (top, bottom), str(via["id"]), "via"))

    union = UnionFind(len(anchors))
    for left, right, _ in line_pairs:
        union.union(left, right)

    buckets: dict[tuple[int, int, int], list[int]] = {}
    for index, anchor in enumerate(anchors):
        for layer in anchor.layers:
            key = (layer, round(anchor.x * 2), round(anchor.y * 2))
            for other in buckets.get(key, []):
                union.union(index, other)
            buckets.setdefault(key, []).append(index)

    for index, anchor in enumerate(anchors):
        if anchor.kind not in ("pad", "via"):
            continue
        radius = 35.0 if anchor.kind == "pad" else 14.0
        for left, right, line in line_pairs:
            if int(line["layer"]) not in anchor.layers:
                continue
            if point_segment_distance(
                (anchor.x, anchor.y),
                (float(line["startX"]), float(line["startY"])),
                (float(line["endX"]), float(line["endY"])),
            ) <= radius:
                union.union(index, left)

    for first in range(len(line_pairs)):
        left_a, _, line_a = line_pairs[first]
        for second in range(first + 1, len(line_pairs)):
            left_b, _, line_b = line_pairs[second]
            if int(line_a["layer"]) != int(line_b["layer"]):
                continue
            if segment_intersects(
                (float(line_a["startX"]), float(line_a["startY"])),
                (float(line_a["endX"]), float(line_a["endY"])),
                (float(line_b["startX"]), float(line_b["startY"])),
                (float(line_b["endX"]), float(line_b["endY"])),
            ):
                union.union(left_a, left_b)

    component_sizes: dict[int, int] = {}
    for index, anchor in enumerate(anchors):
        root = union.find(index)
        component_sizes[root] = component_sizes.get(root, 0) + (8 if anchor.kind == "pad" else 1)
    return anchors, union, component_sizes


def to_cell(x: float, y: float) -> tuple[int, int]:
    return int(round(x / GRID)), int(round(y / GRID))


def draw_obstacles(data: dict, net: str, layer: int) -> np.ndarray:
    all_x = [float(item["x"]) for item in data["pads"]] + [float(item["x"]) for item in data["vias"]]
    all_y = [float(item["y"]) for item in data["pads"]] + [float(item["y"]) for item in data["vias"]]
    width = int(math.ceil(max(BOARD_WIDTH, max(all_x, default=0.0) + 100.0) / GRID)) + 1
    height = int(math.ceil(max(BOARD_HEIGHT, max(all_y, default=0.0) + 100.0) / GRID)) + 1
    blocked = np.zeros((height, width), dtype=np.uint8)
    route_radius = ROUTE_WIDTH / 2 + CLEARANCE
    # 给通孔焊盘和过孔留出比规则下限更保守的绕障余量，避免 5 mil
    # 栅格取整后在斜线终点附近擦碰相邻焊盘。
    pad_route_radius = route_radius

    for pad in data["pads"]:
        if pad.get("net") == net:
            continue
        pad_layer = int(pad["layer"])
        if pad_layer in (int(data["topLayer"]), int(data["bottomLayer"])) and pad_layer != layer:
            continue
        dimensions = pad.get("pad") or []
        radius = (max(float(value) for value in dimensions[1:3]) / 2 if len(dimensions) >= 3 else 35.0) + pad_route_radius
        cv2.circle(blocked, to_cell(float(pad["x"]), float(pad["y"])), int(math.ceil(radius / GRID)), 1, -1)

    for via in data["vias"]:
        if via.get("net") == net:
            continue
        radius = float(via.get("diameter") or 24) / 2 + pad_route_radius
        cv2.circle(blocked, to_cell(float(via["x"]), float(via["y"])), int(math.ceil(radius / GRID)), 1, -1)

    for line in data["lines"]:
        if line.get("net") == net or int(line["layer"]) != layer:
            continue
        diameter = float(line.get("width") or 10) + 2 * route_radius
        cv2.line(
            blocked,
            to_cell(float(line["startX"]), float(line["startY"])),
            to_cell(float(line["endX"]), float(line["endY"])),
            1,
            max(1, int(math.ceil(diameter / GRID))),
        )

    # SS12F15G5 两个机械长槽是贯穿板的非铜障碍；其中心距来自当前已校正封装。
    for component in data.get("components", []):
        for offset_x in (-295.275, 295.275):
            cv2.circle(
                blocked,
                to_cell(float(component["x"]) + offset_x, float(component["y"])),
                int(math.ceil(80.0 / GRID)),
                1,
                -1,
            )

    margin = int(math.ceil(25.0 / GRID))
    # 障碍图为容纳板外封装会比实际板框更大；必须按真实板框尺寸封死
    # 右侧和下侧板外区域，不能只封图像自身的外缘。
    board_right = int(math.floor(BOARD_WIDTH / GRID))
    board_bottom = int(math.floor(BOARD_HEIGHT / GRID))
    blocked[:margin, :] = 1
    blocked[:, :margin] = 1
    blocked[max(0, board_bottom - margin + 1):, :] = 1
    blocked[:, max(0, board_right - margin + 1):] = 1
    return blocked


def astar(blocked: np.ndarray, start: tuple[int, int], goal: tuple[int, int]) -> list[tuple[int, int]]:
    height, width = blocked.shape
    blocked = blocked.copy()
    for point in (start, goal):
        cv2.circle(blocked, point, 8, 0, -1)
    start_index = start[1] * width + start[0]
    goal_index = goal[1] * width + goal[0]
    distance = {start_index: 0.0}
    parent: dict[int, int] = {}
    queue = [(math.hypot(goal[0] - start[0], goal[1] - start[1]), start_index)]
    moves = ((1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
             (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142))
    while queue:
        _, current = heapq.heappop(queue)
        if current == goal_index:
            break
        x, y = current % width, current // width
        current_distance = distance[current]
        for dx, dy, cost in moves:
            nx, ny = x + dx, y + dy
            if nx < 0 or nx >= width or ny < 0 or ny >= height or blocked[ny, nx]:
                continue
            if dx and dy and (blocked[y, nx] or blocked[ny, x]):
                continue
            next_index = ny * width + nx
            candidate = current_distance + cost
            if candidate >= distance.get(next_index, math.inf):
                continue
            distance[next_index] = candidate
            parent[next_index] = current
            priority = candidate + math.hypot(goal[0] - nx, goal[1] - ny)
            heapq.heappush(queue, (priority, next_index))
    if goal_index not in distance:
        raise RuntimeError("实时铜箔障碍图中没有找到路径")
    path = []
    current = goal_index
    while True:
        path.append((current % width, current // width))
        if current == start_index:
            break
        current = parent[current]
    return path[::-1]


def simplify(path: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if len(path) <= 2:
        return path
    result = [path[0]]
    previous_direction = None
    for index in range(1, len(path)):
        direction = (path[index][0] - path[index - 1][0], path[index][1] - path[index - 1][1])
        if previous_direction is not None and direction != previous_direction:
            result.append(path[index - 1])
        previous_direction = direction
    result.append(path[-1])
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="从实时 PCB 铜箔生成无碰撞候选折线")
    parser.add_argument("net", help="需要补线的网络")
    parser.add_argument(
        "--via-assisted",
        action="store_true",
        help="允许在端点增加通孔并切换到另一铜层寻路",
    )
    args = parser.parse_args()
    data = fetch_geometry()
    anchors, union, sizes = net_components(data, args.net)
    if len(sizes) < 2:
        raise RuntimeError(f"{args.net} 没有检测到两个以上铜箔连通分量")
    main_root = max(sizes, key=sizes.get)
    roots = sorted((root for root in sizes if root != main_root), key=lambda root: sizes[root])
    top = int(data["topLayer"])
    bottom = int(data["bottomLayer"])
    candidates = []
    for small_root in roots:
        small = [(index, item) for index, item in enumerate(anchors) if union.find(index) == small_root]
        large = [(index, item) for index, item in enumerate(anchors) if union.find(index) == main_root]
        for layer, layer_name in ((top, "Top Layer"), (bottom, "Bottom Layer")):
            if args.via_assisted:
                pairs = [
                    (math.hypot(a.x - b.x, a.y - b.y), a, b)
                    for _, a in small
                    for _, b in large
                    if layer not in a.layers or layer not in b.layers
                ]
            else:
                pairs = [
                    (math.hypot(a.x - b.x, a.y - b.y), a, b)
                    for _, a in small if layer in a.layers
                    for _, b in large if layer in b.layers
                ]
            pair_limit = 256 if args.via_assisted else 64
            for _, start_anchor, goal_anchor in sorted(pairs, key=lambda item: item[0])[:pair_limit]:
                blocked = draw_obstacles(data, args.net, layer)
                start = to_cell(start_anchor.x, start_anchor.y)
                goal = to_cell(goal_anchor.x, goal_anchor.y)
                try:
                    path = simplify(astar(blocked, start, goal))
                except RuntimeError:
                    continue
                points = [[round(x * GRID, 3), round(y * GRID, 3)] for x, y in path]
                points[0] = [start_anchor.x, start_anchor.y]
                points[-1] = [goal_anchor.x, goal_anchor.y]
                via_points = []
                if layer not in start_anchor.layers:
                    via_points.append(points[0])
                if layer not in goal_anchor.layers:
                    via_points.append(points[-1])
                candidates.append({
                    "layer": layer_name,
                    "smallComponentSize": sizes[small_root],
                    "start": {"id": start_anchor.object_id, "kind": start_anchor.kind, "point": points[0]},
                    "goal": {"id": goal_anchor.object_id, "kind": goal_anchor.kind, "point": points[-1]},
                    "viaPoints": via_points,
                    "lengthCells": len(path),
                    "points": points,
                })
        if candidates:
            break
    if not candidates:
        raise RuntimeError(f"{args.net} 的连通分量之间没有找到可行候选路径")
    candidates.sort(key=lambda item: (len(item["viaPoints"]), len(item["points"]), item["lengthCells"]))
    print(json.dumps({
        "net": args.net,
        "componentSizes": sorted(sizes.values(), reverse=True),
        "candidate": candidates[0],
        "alternatives": candidates[1:4],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
