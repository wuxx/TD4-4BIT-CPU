const PCB_UUID = 'ff6e3a59ded5c2d6';
let BOTTOM_LAYER;
const SIGNAL_WIDTH_MIL = 10;

const routes = [
  { key: 'GND:U3.7-U3.8', net: 'GND', from: [371.3, 758.0], to: [371.3, 858.0] },
  { key: 'GND:U4.7-U4.8', net: 'GND', from: [837.3, 758.0], to: [837.3, 858.0] },
  { key: 'GND:U5.7-U5.8', net: 'GND', from: [1306.3, 758.0], to: [1306.3, 858.0] },
  { key: 'GND:U9.7-U9.8', net: 'GND', from: [1306.3, 1628.0], to: [1306.3, 1728.0] },
  { key: 'VCC:U11.1-U11.2', net: 'VCC', from: [365.0, 2001.0], to: [365.0, 2101.0] },
  { key: 'VCC:U11.2-U11.3', net: 'VCC', from: [365.0, 2101.0], to: [365.0, 2201.0] },
  { key: 'GND:U13.19-U13.18', net: 'GND', from: [1849.7, 1210.0], to: [1849.7, 1310.0] },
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
const bottomLayer = (layers || []).filter(layer => layer.name === 'Bottom Layer');
if (bottomLayer.length !== 1) throw new Error(`Bottom Layer 匹配到 ${bottomLayer.length} 个图层`);
BOTTOM_LAYER = bottomLayer[0].id;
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
    if (line.net !== route.net || Number(line.layer) !== Number(BOTTOM_LAYER)) return false;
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
    BOTTOM_LAYER,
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
