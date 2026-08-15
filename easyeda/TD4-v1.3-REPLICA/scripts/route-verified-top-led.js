const PCB_UUID = 'ff6e3a59ded5c2d6';
let TOP_LAYER;
const SIGNAL_WIDTH_MIL = 10;

const routes = [
  { key: 'OUT3_LED_A:R12.2-D129.1', net: 'OUT3_LED_A', from: [942.0, 2325.8], to: [945.0, 2471.0] },
  { key: 'OUT2_LED_A:R13.2-D130.1', net: 'OUT2_LED_A', from: [1049.0, 2325.8], to: [1049.0, 2471.0] },
  { key: 'OUT1_LED_A:R14.2-D131.1', net: 'OUT1_LED_A', from: [1153.0, 2325.8], to: [1153.0, 2471.0] },
  { key: 'OUT0_LED_A:R15.2-D132.1', net: 'OUT0_LED_A', from: [1260.0, 2325.8], to: [1257.0, 2471.0] },
  { key: 'GND:D129.2-D130.2', net: 'GND', from: [945.0, 2571.0], to: [1049.0, 2571.0] },
  { key: 'GND:D130.2-D131.2', net: 'GND', from: [1049.0, 2571.0], to: [1153.0, 2571.0] },
  { key: 'GND:D131.2-D132.2', net: 'GND', from: [1153.0, 2571.0], to: [1257.0, 2571.0] },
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
      throw new Error(`${route.net} 端点 ${point.join(',')} 匹配到 ${matches.length} 个焊盘`);
    }
  }

  const duplicate = (existing || []).some(line => {
    if (line.net !== route.net || Number(line.layer) !== Number(TOP_LAYER)) return false;
    const lineFrom = [line.startX, line.startY];
    const lineTo = [line.endX, line.endY];
    return (
      (samePoint(lineFrom, route.from) && samePoint(lineTo, route.to)) ||
      (samePoint(lineFrom, route.to) && samePoint(lineTo, route.from))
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
  if (!line) throw new Error(`创建 ${route.net} 顶层走线失败`);
  created.push({ key: route.key, net: route.net, primitiveId: line.primitiveId });
}

const saveOk = await eda.pcb_Document.save();
const finalLines = await eda.pcb_PrimitiveLine.getAll();
return {
  saveOk,
  created,
  skipped,
  totalLines: (finalLines || []).length,
  verifiedLedLines: (finalLines || []).filter(line => routes.some(route => route.net === line.net)).length,
};
