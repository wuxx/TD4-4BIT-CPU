from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import cv2


ROOT = Path(__file__).resolve().parents[3]
REFERENCE_DIR = ROOT / "easyeda" / "TD4-v1.3-REPLICA" / "reference"
BRIDGE_URL = "http://127.0.0.1:34620/execute"
PCB_UUID = "ff6e3a59ded5c2d6"
MIL_PER_MM = 39.37007874
PIXELS_PER_MM = 20.0


def fetch_pad_map() -> list[dict]:
    code = f"""
const tab=await eda.dmt_EditorControl.openDocument('{PCB_UUID}');
await eda.dmt_EditorControl.activateDocument(tab);
const pads=await eda.pcb_PrimitivePad.getAll();
const components=await eda.pcb_PrimitiveComponent.getAll();
const owners=new Map();
for(const component of (components||[])){{
  for(const child of (component.pads||[])){{
    owners.set(String(component.primitiveId)+String(child.primitiveId), {{
      designator:component.designator,
      name:component.name,
      componentId:component.primitiveId,
      padNumber:String(child.padNumber)
    }});
  }}
}}
return (pads||[]).map(p=>{{
  const owner=owners.get(String(p.primitiveId))||{{}};
  return {{id:p.primitiveId,x:p.x,y:p.y,net:p.net,padNumber:p.padNumber,...owner}};
}});
"""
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
    missing = [pad for pad in pads if not pad.get("designator")]
    if missing:
        raise RuntimeError(f"有 {len(missing)} 个焊盘无法映射到器件")
    return pads


def draw_region(image, pads: list[dict], name: str, bounds: tuple[int, int, int, int]) -> None:
    left, top, right, bottom = bounds
    crop = image[top:bottom, left:right].copy()
    for pad in pads:
        x = int(round(float(pad["x"]) / MIL_PER_MM * PIXELS_PER_MM))
        y = int(round(float(pad["y"]) / MIL_PER_MM * PIXELS_PER_MM))
        if not (left <= x < right and top <= y < bottom):
            continue
        local = (x - left, y - top)
        cv2.circle(crop, local, 10, (0, 255, 255), 1, cv2.LINE_AA)
        label = f"{pad['designator']}.{pad['padNumber']}"
        cv2.putText(
            crop,
            label,
            (local[0] + 7, local[1] - 7),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.34,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )
    cv2.imwrite(str(REFERENCE_DIR / f"td4-bottom-pad-labels-{name}.png"), crop)


def main() -> None:
    pads = fetch_pad_map()
    payload = {
        "pcbUuid": PCB_UUID,
        "padCount": len(pads),
        "units": {"eda": "mil", "image": "px", "pixelsPerMm": PIXELS_PER_MM},
        "pads": sorted(pads, key=lambda pad: (pad["designator"], str(pad["padNumber"]))),
    }
    target = REFERENCE_DIR / "pcb-pad-map.json"
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    image_path = REFERENCE_DIR / "td4-bottom-registered.png"
    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError(f"无法读取：{image_path}")
    draw_region(image, pads, "logic-left", (0, 0, 1500, 2000))
    draw_region(image, pads, "rom-right", (1450, 0, 3000, 2000))
    draw_region(image, pads, "output-led-detail", (380, 860, 760, 1380))
    draw_region(image, pads, "clock-reset-detail", (0, 1420, 950, 2000))
    draw_region(image, pads, "address-bus-detail", (620, 100, 1100, 560))
    draw_region(image, pads, "rom-s1-detail", (1120, 190, 1630, 470))
    draw_region(image, pads, "rom-s5-detail", (1120, 650, 1630, 950))
    draw_region(image, pads, "input-switch-s133-detail", (650, 1160, 930, 1450))
    draw_region(image, pads, "logic-short-u3-u5", (120, 320, 760, 500))
    draw_region(image, pads, "logic-short-u9-u13", (430, 560, 1100, 1160))
    draw_region(image, pads, "register-horizontal-bus", (120, 40, 960, 390))
    draw_region(image, pads, "decoder-u10-u11-detail", (0, 1030, 520, 1370))
    top_path = REFERENCE_DIR / "td4-top-registered.png"
    top_image = cv2.imread(str(top_path), cv2.IMREAD_COLOR)
    if top_image is None:
        raise RuntimeError(f"无法读取：{top_path}")
    draw_region(top_image, pads, "top-output-led-detail", (380, 860, 760, 1380))
    draw_region(top_image, pads, "top-clock-reset-detail", (0, 1420, 950, 2000))
    draw_region(top_image, pads, "top-rom-s1-detail", (1120, 190, 1630, 470))
    draw_region(top_image, pads, "top-rom-s5-detail", (1120, 650, 1630, 950))
    draw_region(top_image, pads, "top-input-switch-s133-detail", (650, 1160, 930, 1450))
    draw_region(top_image, pads, "top-logic-short-u3-u5", (120, 320, 760, 500))
    draw_region(top_image, pads, "top-logic-short-u9-u13", (430, 560, 1100, 1160))
    draw_region(top_image, pads, "top-register-horizontal-bus", (120, 40, 960, 390))
    draw_region(top_image, pads, "top-decoder-u10-u11-detail", (0, 1030, 520, 1370))
    print(json.dumps({"padCount": len(pads), "map": str(target)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
