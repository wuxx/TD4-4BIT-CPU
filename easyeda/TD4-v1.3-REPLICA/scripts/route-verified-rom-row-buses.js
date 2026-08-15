const PCB_UUID = 'ff6e3a59ded5c2d6';
let TOP_LAYER;
const SIGNAL_WIDTH_MIL = 10;
const SWITCHES = Array.from({ length: 16 }, (_, index) => `S${index + 1}`);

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
const components = await eda.pcb_PrimitiveComponent.getAll();
const existing = await eda.pcb_PrimitiveLine.getAll();
const padById = new Map((pads || []).map(pad => [String(pad.primitiveId), pad]));
const routes = [];

for (let index = 0; index < SWITCHES.length; index += 1) {
  const designator = SWITCHES[index];
  const component = (components || []).find(item => item.designator === designator);
  if (!component) throw new Error(`缺少 ROM 拨码开关 ${designator}`);
  const rowPads = [];
  for (let padNumber = 1; padNumber <= 8; padNumber += 1) {
    const child = (component.pads || []).find(item => Number(item.padNumber) === padNumber);
    if (!child) throw new Error(`${designator} 缺少 ${padNumber} 脚`);
    const pad = padById.get(String(component.primitiveId) + String(child.primitiveId));
    if (!pad) throw new Error(`${designator}.${padNumber} 无法映射到 PCB 焊盘`);
    rowPads.push(pad);
  }
  const expectedNet = `ROW${index}_N`;
  const nets = [...new Set(rowPads.map(pad => pad.net))];
  if (nets.length !== 1 || nets[0] !== expectedNet) {
    throw new Error(`${designator} 1-8 脚网络异常：${nets.join(',')}，预期 ${expectedNet}`);
  }
  const yValues = rowPads.map(pad => Number(pad.y));
  if (Math.max(...yValues) - Math.min(...yValues) > 0.05) {
    throw new Error(`${designator} 1-8 脚不共线`);
  }
  for (let position = 0; position < rowPads.length - 1; position += 1) {
    const fromPad = rowPads[position];
    const toPad = rowPads[position + 1];
    if (!close(Number(toPad.x) - Number(fromPad.x), 100.0)) {
      throw new Error(`${designator}.${position + 1}-${position + 2} 节距不是 100 mil`);
    }
    routes.push({
      key: `${expectedNet}:${designator}.${position + 1}-${designator}.${position + 2}`,
      net: expectedNet,
      from: [Number(fromPad.x), Number(fromPad.y)],
      to: [Number(toPad.x), Number(toPad.y)],
    });
  }
}

if (routes.length !== 112) throw new Error(`ROM 行母线段数异常：${routes.length}，预期 112`);
const created = [];
const skipped = [];
for (const route of routes) {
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
return {
  saveOk,
  validatedRoutes: routes.length,
  createdCount: created.length,
  skippedCount: skipped.length,
  created: created.slice(0, 8),
  totalLines: (finalLines || []).length,
};
