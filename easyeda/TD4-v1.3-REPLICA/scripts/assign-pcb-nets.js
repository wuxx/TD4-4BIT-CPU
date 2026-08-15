const project = await eda.dmt_Project.getCurrentProjectInfo();
if (!project || project.uuid !== '4ee5c2f54e6432403456ec196d3925b274acc3ed82e8fce3172db9339995b5ce') throw new Error('当前打开的不是 TD4 PCB 工作副本');
const pageUuids = ['0d4d000000000001','768d3245afd23516','b67571e577b0b27e','03e52a697087e3b6','31e1443b8d6c42b6'];
const pinMap = {};
const conflicts = [];
const missing = [];
const tolerance = 1e-5;
const pointOnSegment = (x,y,x1,y1,x2,y2) => Math.abs((x-x1)*(y2-y1)-(y-y1)*(x2-x1)) < tolerance && x >= Math.min(x1,x2)-tolerance && x <= Math.max(x1,x2)+tolerance && y >= Math.min(y1,y2)-tolerance && y <= Math.max(y1,y2)+tolerance;
for (const pageUuid of pageUuids) {
  const tabId = await eda.dmt_EditorControl.openDocument(pageUuid);
  await eda.dmt_EditorControl.activateDocument(tabId);
  const components = await eda.sch_PrimitiveComponent.getAll();
  const parts = components.filter(v=>v.componentType==='part' && v.addIntoPcb);
  const wires = await eda.sch_PrimitiveWire.getAll();
  for (const component of parts) {
    const pins = await component.getAllPins();
    for (const pin of pins || []) {
      const nets = new Set();
      for (const wire of wires) {
        const groups = Array.isArray(wire.line?.[0]) ? wire.line : [wire.line];
        for (const line of groups) {
          for (let i=0; i+3<line.length; i+=2) {
            if (pointOnSegment(pin.x,pin.y,line[i],line[i+1],line[i+2],line[i+3]) && wire.net) nets.add(wire.net);
          }
        }
      }
      const key = `${component.designator}.${pin.pinNumber}`;
      const values = [...nets];
      if (values.length === 1) pinMap[key] = values[0];
      else if (values.length > 1) conflicts.push({pageUuid,key,nets:values});
      else if (pin.noConnected) pinMap[key] = '';
      else missing.push({pageUuid,key,x:pin.x,y:pin.y});
    }
  }
}
const assignedPins = Object.values(pinMap).filter(Boolean).length;
const ncPins = Object.values(pinMap).filter(v=>!v).length;
const netNames = [...new Set(Object.values(pinMap).filter(Boolean))].sort();
if (Object.keys(pinMap).length !== 825 || assignedPins !== 810 || ncPins !== 15 || netNames.length !== 222 || conflicts.length || missing.length) {
  throw new Error(JSON.stringify({pins:Object.keys(pinMap).length,assignedPins,ncPins,nets:netNames.length,conflicts,missing}));
}
const pcbTabId = await eda.dmt_EditorControl.openDocument('ff6e3a59ded5c2d6');
await eda.dmt_EditorControl.activateDocument(pcbTabId);
const componentsBefore = await eda.pcb_PrimitiveComponent.getAll();
const placementBefore = Object.fromEntries(componentsBefore.map(v=>[v.designator,{x:v.x,y:v.y,rotation:v.rotation}]));
let source = await eda.sys_FileManager.getDocumentSource();
if (!source) throw new Error('无法读取 PCB 源码');
let sourceLines = source.split('\n').map(line=>line.replace(/\r$/,''));
let ticket = Math.max(...sourceLines.map(line=>Number(line.match(/"ticket":(\d+)/)?.[1] || 0))) + 1;
const existingNets = new Set();
for (const line of sourceLines) {
  if (!line.startsWith('{"type":"NET"')) continue;
  const separator = line.indexOf('||');
  const head = JSON.parse(line.slice(0,separator));
  const netId = JSON.parse(head.id);
  existingNets.add(netId[1]);
}
const netRecords = [];
for (const name of netNames) {
  if (existingNets.has(name)) continue;
  const head = {type:'NET',ticket:ticket++,id:JSON.stringify(['NET',name])};
  const body = {netType:null,specialColor:null,retLine:true,differentialName:null,isPositiveNet:false,equalLengthGroupName:null};
  netRecords.push(`${JSON.stringify(head)}||${JSON.stringify(body)}|`);
}
const ruleAt = sourceLines.findIndex(line=>line.includes('"type":"RULE_TEMPLATE"'));
if (ruleAt < 0) throw new Error('找不到网络源码插入点');
sourceLines.splice(ruleAt,0,...netRecords);
const netSetOk = netRecords.length ? await eda.sys_FileManager.setDocumentSource(sourceLines.join('\n')) : true;
if (!netSetOk) throw new Error('PCB 网络定义写入失败');
const netSaveOk = netRecords.length ? await eda.pcb_Document.save() : true;
if (!netSaveOk) throw new Error('PCB 网络定义保存失败');
let pcbPads = 0;
let pcbAssigned = 0;
let pcbNc = 0;
const pcbMissing = [];
let padUpdates = 0;
for (const component of componentsBefore) {
  const pads = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(component.primitiveId);
  for (const pad of pads || []) {
    const key = `${component.designator}.${pad.padNumber}`;
    if (!(key in pinMap)) {
      pcbMissing.push(key);
      continue;
    }
    const targetNet = pinMap[key];
    pcbPads++;
    if (targetNet) pcbAssigned++; else pcbNc++;
    if ((pad.net || '') === targetNet) continue;
    const asyncPad = pad.toAsync();
    asyncPad.setState_Net(targetNet);
    await asyncPad.done();
    padUpdates++;
  }
}
if (pcbPads !== 825 || pcbAssigned !== 810 || pcbNc !== 15 || pcbMissing.length) throw new Error(JSON.stringify({pcbPads,pcbAssigned,pcbNc,pcbMissing}));
const setOk = true;
const saveOk = padUpdates ? await eda.pcb_Document.save() : true;
const componentsAfter = await eda.pcb_PrimitiveComponent.getAll();
const moved = componentsAfter.filter(v=>placementBefore[v.designator] && (placementBefore[v.designator].x!==v.x || placementBefore[v.designator].y!==v.y || placementBefore[v.designator].rotation!==v.rotation)).map(v=>v.designator);
const verifiedNets = await eda.pcb_Net.getAllNetsName();
const verifySource = await eda.sys_FileManager.getDocumentSource();
const verifiedAssigned = (verifySource.match(/"padNet":"(?!")/g)||[]).length;
if (!saveOk || componentsAfter.length!==198 || moved.length || verifiedNets.length!==222 || verifiedAssigned!==810) throw new Error(JSON.stringify({saveOk,components:componentsAfter.length,moved,nets:verifiedNets.length,assigned:verifiedAssigned}));
return {netSetOk,netSaveOk,setOk,saveOk,padUpdates,components:componentsAfter.length,pads:pcbPads,assigned:pcbAssigned,nc:pcbNc,nets:verifiedNets.length,moved:moved.length,netSample:verifiedNets.slice(0,20)};
