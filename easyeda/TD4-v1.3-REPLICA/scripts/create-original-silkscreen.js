const targetProjectUuid = '4ee5c2f54e6432403456ec196d3925b274acc3ed82e8fce3172db9339995b5ce';
const pcbUuid = 'ff6e3a59ded5c2d6';
const project = await eda.dmt_Project.getCurrentProjectInfo();
if (!project || project.uuid !== targetProjectUuid) throw new Error('当前打开的不是 TD4 PCB 工作副本');
const current = await eda.dmt_SelectControl.getCurrentDocumentInfo();
if (!current || current.uuid !== pcbUuid) {
  const tabId = await eda.dmt_EditorControl.openDocument(pcbUuid);
  await eda.dmt_EditorControl.activateDocument(tabId);
}
const components = await eda.pcb_PrimitiveComponent.getAll();
if ((components || []).length !== 198) throw new Error(`PCB 元件数量异常：${components?.length}`);
const byDesignator = Object.fromEntries(components.map(component => [component.designator, component]));
const existing = await eda.pcb_PrimitiveString.getAll(3);
if (existing?.length && !await eda.pcb_PrimitiveString.delete(existing)) throw new Error('无法清理旧的独立顶层丝印文本');
const labels = [];
const add = (text, x, y, fontSize = 52, rotation = 0, alignMode = 5) => labels.push({text,x,y,fontSize,rotation,alignMode});
const at = (designator, text, dx, dy, fontSize = 52, rotation = 0, alignMode = 5) => {
  const component = byDesignator[designator];
  if (!component) throw new Error(`找不到元件：${designator}`);
  add(text, component.x + dx, component.y + dy, fontSize, rotation, alignMode);
};
at('U3','A',0,-330,64);
at('U4','B',0,-330,64);
at('U5','OUT',0,-330,60);
at('U6','PC',0,-330,64);
at('U5','Reg',-250,-75,48,90);
at('U7','Data Sel',115,0,48,90);
at('U9','ALU',115,0,52,90);
at('U10','Instr Decoder',-120,0,43,90);
at('U13','ROM Ctrl',0,-285,52);
at('S133','IO',0,-260,52);
at('U2','CLK & Reset',310,-250,52);
for (let address = 0; address < 16; address++) at(`S${address + 1}`, address.toString(16), -245, 255, 52);
at('S130','normal',0,-120,40);
at('S132','manual',0,-120,40);
at('R6','1HZ',125,0,38);
at('R5','10HZ',-125,0,38);
at('P0','GND',-90,-75,38);
at('P0','5V',90,-75,38);
add('MUSE LAB',1800,3660,42,0,5);
add('TD4',1800,3745,52,0,5);
add('Ver 1.3',1800,3825,42,0,5);
add('github.com/wuxx/TD4-4BIT-CPU',3220,3805,42,0,5);
add('313245W-Y5-180224',2950,3900,32,0,5);
const created = [];
for (const label of labels) {
  const item = await eda.pcb_PrimitiveString.create(3,label.x,label.y,label.text,'default',label.fontSize,5,label.alignMode,label.rotation,false,0,false,true);
  if (!item) throw new Error(`丝印创建失败：${label.text}`);
  created.push(item);
}
const saveOk = await eda.pcb_Document.save();
const verify = await eda.pcb_PrimitiveString.getAll(3);
if (!saveOk || verify.length !== labels.length) throw new Error(JSON.stringify({saveOk,expected:labels.length,actual:verify.length}));
return {saveOk,created:created.length,texts:verify.map(item=>item.text),components:components.length};
