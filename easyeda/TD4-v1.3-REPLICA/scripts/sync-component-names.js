const project = await eda.dmt_Project.getCurrentProjectInfo();
if (!project || project.uuid !== '4ee5c2f54e6432403456ec196d3925b274acc3ed82e8fce3172db9339995b5ce') throw new Error('当前打开的不是 TD4 PCB 工作副本');
const pageUuids = ['0d4d000000000001','768d3245afd23516','b67571e577b0b27e','03e52a697087e3b6','31e1443b8d6c42b6'];
const names = {};
for (const pageUuid of pageUuids) {
  const tabId = await eda.dmt_EditorControl.openDocument(pageUuid);
  await eda.dmt_EditorControl.activateDocument(tabId);
  const components = await eda.sch_PrimitiveComponent.getAll();
  for (const component of components || []) {
    if (component.componentType === 'part' && component.addIntoPcb) names[component.designator] = component.name;
  }
}
if (Object.keys(names).length !== 198) throw new Error(`原理图器件名称数量错误：${Object.keys(names).length}`);
const pcbTabId = await eda.dmt_EditorControl.openDocument('ff6e3a59ded5c2d6');
await eda.dmt_EditorControl.activateDocument(pcbTabId);
const components = await eda.pcb_PrimitiveComponent.getAll();
let updated = 0;
for (const component of components) {
  if (!(component.designator in names)) throw new Error(`PCB 出现未知位号：${component.designator}`);
  if (component.name === names[component.designator]) continue;
  const result = await eda.pcb_PrimitiveComponent.modify(component.primitiveId,{name:names[component.designator]});
  if (!result) throw new Error(`器件名称更新失败：${component.designator}`);
  updated++;
}
const saveOk = updated ? await eda.pcb_Document.save() : true;
const verify = await eda.pcb_PrimitiveComponent.getAll();
const mismatch = verify.filter(v=>v.name!==names[v.designator]).map(v=>({designator:v.designator,pcb:v.name,schematic:names[v.designator]}));
if (!saveOk || mismatch.length) throw new Error(JSON.stringify({saveOk,mismatch}));
return {saveOk,components:verify.length,updated,mismatch:0,sample:verify.filter(v=>['U3','S1','D1','R1','J1'].includes(v.designator)).map(v=>({designator:v.designator,name:v.name}))};
