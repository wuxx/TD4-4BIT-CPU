const PCB_UUID = 'ff6e3a59ded5c2d6';
let TOP_LAYER;
const SIGNAL_WIDTH_MIL = 10;

const routes = [
  { key: 'RESET_MID:U2.4-U2.5', net: 'RESET_MID', from: [761.0, 3207.0], to: [861.0, 3207.0] },
  { key: 'OSC_MID:U2.10-U2.9', net: 'OSC_MID', from: [861.0, 3507.0], to: [961.0, 3507.0] },
  { key: 'OSC_MID:R5.2-R6.2', net: 'OSC_MID', from: [1692.8, 3504.0], to: [1692.8, 3613.0] },
  { key: 'D7:U11.10-U11.5', net: 'D7', from: [65.0, 2401.0], to: [365.0, 2401.0] },
  { key: 'D7:U11.5-U10.10', net: 'D7', from: [365.0, 2401.0], to: [531.0, 2401.0] },
  { key: 'D7:U10.10-U10.5', net: 'D7', from: [531.0, 2401.0], to: [831.0, 2401.0] },
  { key: 'VCC:S133.8-S133.7', net: 'VCC', from: [1408.0, 2715.0], to: [1508.0, 2715.0] },
  { key: 'VCC:S133.7-S133.6', net: 'VCC', from: [1508.0, 2715.0], to: [1608.0, 2715.0] },
  { key: 'VCC:S133.6-S133.5', net: 'VCC', from: [1608.0, 2715.0], to: [1708.0, 2715.0] },
];

function close(a, b, tolerance = 0.05) {
  return Math.abs(Number(a) - Number(b)) <= tolerance;
}

function samePoint(a, b) {
  return close(a[0], b[0]) && close(a[1], b[1]);
}

const tab = await eda.dmt_EditorControl.openDocument(PCB_UUID);
if (!tab) throw new Error('无法打开 TD4 PCB 文档');
await eda.dmt_EditorControl.activateDocument(tab);

const layers = await eda.pcb_Layer.getAllLayers();
const topLayer = (layers || []).filter(layer => layer.name === 'Top Layer');
if (topLayer.length !== 1) throw new Error(`Top Layer 匹配到 ${topLayer.length} 个图层`);
TOP_LAYER = topLayer[0].id;

const pads = await eda.pcb_PrimitivePad.getAll();
const existing = await eda.pcb_PrimitiveLine.getAll();
const created = [];
const skipped = [];

for (const route of routes) {
  for (const point of [route.from, route.to]) {
    const matches = (pads || []).filter(
      pad => pad.net === route.net && close(pad.x, point[0]) && close(pad.y, point[1]),
    );
    if (matches.length !== 1) {
      throw new Error(`${route.key} 端点 ${point.join(',')} 匹配到 ${matches.length} 个焊盘`);
    }
  }
  const duplicate = (existing || []).some(line => {
    if (line.net !== route.net || Number(line.layer) !== Number(TOP_LAYER)) return false;
    const from = [line.startX, line.startY];
    const to = [line.endX, line.endY];
    return (
      (samePoint(from, route.from) && samePoint(to, route.to)) ||
      (samePoint(from, route.to) && samePoint(to, route.from))
    );
  });
  if (duplicate) {
    skipped.push(route.key);
    continue;
  }
  const line = await eda.pcb_PrimitiveLine.create(
    route.net,
    TOP_LAYER,
    route.from[0],
    route.from[1],
    route.to[0],
    route.to[1],
    SIGNAL_WIDTH_MIL,
    false,
  );
  if (!line) throw new Error(`创建 ${route.key} 失败`);
  created.push({ key: route.key, primitiveId: line.primitiveId });
}

const saveOk = await eda.pcb_Document.save();
const finalLines = await eda.pcb_PrimitiveLine.getAll();
return { saveOk, created, skipped, totalLines: (finalLines || []).length };
