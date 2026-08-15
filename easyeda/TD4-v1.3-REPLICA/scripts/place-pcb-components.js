const targetProjectUuid = '4ee5c2f54e6432403456ec196d3925b274acc3ed82e8fce3172db9339995b5ce';
const pcbUuid = 'ff6e3a59ded5c2d6';
const pageUuids = ['0d4d000000000001', '768d3245afd23516', 'b67571e577b0b27e', '03e52a697087e3b6', '31e1443b8d6c42b6'];
const project = await eda.dmt_Project.getCurrentProjectInfo();
if (!project || project.uuid !== targetProjectUuid) throw new Error('当前打开的不是 TD4 PCB 工作副本');
const placements = {};
const put = (designator, px, py, rotation = 0) => {
  if (placements[designator]) throw new Error(`重复坐标：${designator}`);
  placements[designator] = { px, py, rotation };
};
[['U3',140.5,202.5],['U4',315.5,202.5],['U5',491.5,202.5],['U6',666.5,202.5],['U7',140.5,528.5],['U8',315.5,528.5],['U9',491.5,528.5],['U1',666.5,528.5],['U11',140.5,874.5],['U10',315.5,874.5],['U13',812.5,484.5],['U12',812.5,929]].forEach(v=>put(v[0],v[1],v[2],90));
put('U2',345.5,1270.5,0);
const romSwitchX = [1076.5,1417.5,1758.5,2099];
const romSwitchY = [260.5,596.5,933,1269.5];
for (let row=0; row<4; row++) for (let col=0; col<4; col++) put(`S${row*4+col+1}`,romSwitchX[col],romSwitchY[row],90);
const diodeX = [945.5,983.5,1020.5,1058.5,1095.5,1133.5,1170.5,1208,1286.5,1323.5,1361.5,1398.5,1436.5,1473.5,1511.5,1548.5,1627.5,1664.5,1702.5,1739.5,1776.5,1814.5,1851.5,1889.5,1967.5,2005.5,2042.5,2080.5,2117.5,2155.5,2192.5,2230.5];
const diodeY = [102.5,439,775.5,1112];
for (let row=0; row<4; row++) for (let col=0; col<32; col++) put(`D${row*32+col+1}`,diodeX[col],diodeY[row],90);
[['R21',1547.5,1405],['R20',1547.5,1441.5],['R23',1748,1403.5],['R22',1748,1441.5],['R25',1948.5,1402],['R24',1948.5,1441.5],['R27',2149,1403.5],['R26',2149,1441.5]].forEach(v=>put(v[0],v[1],v[2],0));
[['R3',298.5,1125.5],['R1',298.5,1161.5],['C1',422,1144],['R7',621.5,1160.5],['R2',619.5,1201.5],['R10',619.5,1242.5],['R11',619.5,1284.5],['R5',619.5,1325.5],['R6',619.5,1366.5],['R4',298.5,1366.5],['R8',298.5,1404.5],['R9',298.5,1441.5],['C2',425,1399],['C3',496,1399]].forEach(v=>put(v[0],v[1],v[2],0));
put('S129',138.5,1161.5,0);
put('J1',138.5,1284.5,90);
put('S131',138.5,1404.5,0);
put('P0',836.5,1331,90);
put('S130',643.5,1501.5,0);
put('S132',880.5,1501.5,0);
[['R12',413.5,808.5],['R13',453.5,808.5],['R14',492.5,808.5],['R15',532.5,808.5],['R19',581.5,808.5],['R18',624.5,808.5],['R17',667.5,808.5],['R16',711.5,808.5]].forEach(v=>put(v[0],v[1],v[2],90));
[['D129',414.5,957],['D130',453.5,957],['D131',492.5,957],['D132',531.5,957]].forEach(v=>put(v[0],v[1],v[2],90));
put('S133',644.5,973.5,0);
const parts = [];
for (const pageUuid of pageUuids) {
  const tabId = await eda.dmt_EditorControl.openDocument(pageUuid);
  await eda.dmt_EditorControl.activateDocument(tabId);
  const components = await eda.sch_PrimitiveComponent.getAll();
  for (const item of components || []) {
    if (item.componentType !== 'part' || !item.addIntoPcb) continue;
    parts.push({
      designator: item.designator,
      name: item.name,
      uniqueId: item.uniqueId,
      deviceUuid: item.component?.uuid,
      footprintUuid: item.footprint?.uuid
    });
  }
}
const duplicateDesignators = parts.map(v=>v.designator).filter((v,i,a)=>a.indexOf(v)!==i);
const missingPlacement = parts.filter(v=>!placements[v.designator]).map(v=>v.designator);
const extraPlacement = Object.keys(placements).filter(v=>!parts.some(p=>p.designator===v));
if (parts.length !== 198 || Object.keys(placements).length !== 198 || duplicateDesignators.length || missingPlacement.length || extraPlacement.length) {
  throw new Error(JSON.stringify({parts:parts.length,placements:Object.keys(placements).length,duplicateDesignators,missingPlacement,extraPlacement}));
}
const footprintMeta = {
  ea9d49dc5f048f94:['e55','e56'],
  bb741b0f0047bddc:['e66','e67'],
  '3dba991d7f483579':['e55','e56'],
  '26e124dc615fe4c5':['e37','e38'],
  bd090601a73bba38:['e66','e67'],
  '11778ceeac4bec2b':['e71','e72'],
  '3d2a70ae6234adc5':['e83','e84'],
  bd0d94ca124680fd:['e57','e58'],
  '454512335451a9b7':['e11','e12'],
  a53951c251f21fd5:['e13','e14'],
  '4c0fa8f148fc6090':['e66','e67'],
  df4ce9e590ec0253:['e60','e61'],
  '97115b365574dfd1':['e12','e13'],
  e8f7015757fa2c80:['e24','e25'],
  '25134a4def98e0dc':['e7','e8'],
  e2ddd45ee95a1106:['e36','e37'],
  c5631c7de737e952:['e11','e12'],
  '1e5cb2999dd89405':['e4','e3']
};
const footprintPads = {
  ea9d49dc5f048f94:[['e39','1'],['e40','2'],['e41','7'],['e42','8'],['e43','3'],['e44','4'],['e45','6'],['e46','5'],['e47','9'],['e48','10'],['e49','11'],['e50','12'],['e51','13'],['e52','14'],['e53','15'],['e54','16']],
  bb741b0f0047bddc:[['e52','1'],['e53','2'],['e54','3'],['e55','4'],['e56','5'],['e57','6'],['e58','7'],['e59','14'],['e60','13'],['e61','12'],['e62','11'],['e63','10'],['e64','9'],['e65','8']],
  '3dba991d7f483579':[['e39','1'],['e40','2'],['e41','7'],['e42','8'],['e43','3'],['e44','4'],['e45','6'],['e46','5'],['e47','9'],['e48','10'],['e49','11'],['e50','12'],['e51','13'],['e52','14'],['e53','15'],['e54','16']],
  '26e124dc615fe4c5':[['e21','16'],['e22','15'],['e23','14'],['e24','13'],['e25','12'],['e26','11'],['e27','10'],['e28','9'],['e29','5'],['e30','6'],['e31','4'],['e32','3'],['e33','8'],['e34','7'],['e35','2'],['e36','1']],
  bd090601a73bba38:[['e52','8'],['e53','9'],['e54','10'],['e55','11'],['e56','12'],['e57','13'],['e58','14'],['e59','7'],['e60','6'],['e61','5'],['e62','4'],['e63','3'],['e64','2'],['e65','1']],
  '11778ceeac4bec2b':[['e51','1'],['e52','20'],['e53','2'],['e54','19'],['e55','3'],['e56','18'],['e57','4'],['e58','17'],['e59','5'],['e60','16'],['e61','6'],['e62','15'],['e63','7'],['e64','14'],['e65','8'],['e66','13'],['e67','9'],['e68','12'],['e69','10'],['e70','11']],
  '3d2a70ae6234adc5':[['e59','1'],['e60','24'],['e61','2'],['e62','23'],['e63','3'],['e64','22'],['e65','4'],['e66','21'],['e67','5'],['e68','20'],['e69','6'],['e70','19'],['e71','7'],['e72','18'],['e73','8'],['e74','17'],['e75','9'],['e76','16'],['e77','10'],['e78','15'],['e79','11'],['e80','14'],['e81','12'],['e82','13']],
  bd0d94ca124680fd:[['e41','1'],['e42','2'],['e43','3'],['e44','4'],['e45','5'],['e46','6'],['e47','7'],['e48','8'],['e49','9'],['e50','10'],['e51','11'],['e52','12'],['e53','13'],['e54','14'],['e55','15'],['e56','16']],
  '454512335451a9b7':[['e9','1'],['e10','2']],
  a53951c251f21fd5:[['e11','1'],['e12','2']],
  '4c0fa8f148fc6090':[['e52','8'],['e53','9'],['e54','10'],['e55','11'],['e56','12'],['e57','13'],['e58','14'],['e59','7'],['e60','6'],['e61','5'],['e62','4'],['e63','3'],['e64','2'],['e65','1']],
  df4ce9e590ec0253:[['e48','1'],['e49','2'],['e50','3'],['e51','4'],['e52','5'],['e56','7'],['e57','8'],['e58','9'],['e59','6']],
  '97115b365574dfd1':[['e10','1'],['e11','2']],
  e8f7015757fa2c80:[['e20','1'],['e21','2'],['e22','3'],['e23','4']],
  '25134a4def98e0dc':[['e5','2'],['e6','1']],
  e2ddd45ee95a1106:[['e33','1'],['e34','2'],['e35','3']],
  c5631c7de737e952:[['e9','1'],['e10','2']],
  '1e5cb2999dd89405':[['e25','1'],['e26','2'],['e27','3'],['e28','4'],['e29','5'],['e30','6'],['e31','7'],['e32','8']]
};
const unresolvedFootprints = [...new Set(parts.filter(v=>!footprintMeta[v.footprintUuid] || !footprintPads[v.footprintUuid]).map(v=>v.footprintUuid))];
if (unresolvedFootprints.length) throw new Error(`未识别封装：${unresolvedFootprints.join(',')}`);
const injectionParts = parts.slice(0, 198);
const pxToMilX = px => Math.round((px-60)*150/2215*39.37007874);
const pxToMilY = py => Math.round((py-12)*100/1476*39.37007874);
const pcbTabId = await eda.dmt_EditorControl.openDocument(pcbUuid);
await eda.dmt_EditorControl.activateDocument(pcbTabId);
const existingComponents = await eda.pcb_PrimitiveComponent.getAll();
if (existingComponents.length) {
  const deleteOk = await eda.pcb_PrimitiveComponent.delete(existingComponents.map(v=>v.primitiveId));
  if (!deleteOk) throw new Error('清理旧的 PCB 器件失败');
  const cleanSaveOk = await eda.pcb_Document.save();
  if (!cleanSaveOk) throw new Error('清理后的 PCB 保存失败');
}
const source = await eda.sys_FileManager.getDocumentSource();
if (!source) throw new Error('无法读取 PCB 源码');
const sourceLines = source.split('\n').filter(line=>!line.includes('td4c_'));
let ticket = Math.max(...sourceLines.map(line=>Number(line.match(/"ticket":(\d+)/)?.[1] || 0))) + 1;
const records = [];
for (const part of injectionParts) {
  const placement = placements[part.designator];
  const x = pxToMilX(placement.px);
  const y = pxToMilY(placement.py);
  const angle = placement.rotation;
  const componentId = `td4c_${part.designator.toLowerCase()}`;
  const ids = footprintMeta[part.footprintUuid];
  records.push(`${JSON.stringify({type:'COMPONENT',ticket:ticket++,id:componentId})}||${JSON.stringify({partitionId:'',groupId:0,layerId:1,x,y,angle,attrs:{'Unique ID':part.uniqueId,'Reuse Block':'','Group ID':'','Channel ID':''},locked:false,zIndex:-1})}|`);
  records.push(`${JSON.stringify({type:'ATTR',ticket:ticket++,id:`${componentId}-${ids[0]}`})}||${JSON.stringify({partitionId:'',groupID:0,parentId:componentId,layerId:3,x:null,y:null,key:'Footprint',value:part.footprintUuid,keyVisible:false,valueVisible:false,fontFamily:'default',fontSize:45,strokeWidth:6,bold:0,italic:0,origin:'LEFT_BOTTOM',angle,reverse:false,expansion:0,mirror:false,locked:false,zIndex:Number(ids[0].slice(1)),specialColor:null})}|`);
  records.push(`${JSON.stringify({type:'ATTR',ticket:ticket++,id:`${componentId}-${ids[1]}`})}||${JSON.stringify({partitionId:'',groupID:0,parentId:componentId,layerId:3,x,y:y-68,key:'Designator',value:part.designator,keyVisible:false,valueVisible:true,fontFamily:'default',fontSize:30,strokeWidth:5,bold:0,italic:0,origin:'CENTER_BOTTOM',angle,reverse:false,expansion:0,mirror:false,locked:false,zIndex:Number(ids[1].slice(1)),specialColor:null})}|`);
  records.push(`${JSON.stringify({type:'ATTR',ticket:ticket++,id:`${componentId}-e0`})}||${JSON.stringify({partitionId:'',groupID:0,parentId:componentId,layerId:3,x:null,y:null,key:'Device',value:part.deviceUuid,keyVisible:false,valueVisible:false,fontFamily:'default',fontSize:45,strokeWidth:6,bold:0,italic:0,origin:'LEFT_BOTTOM',angle,reverse:false,expansion:0,mirror:false,locked:false,zIndex:-1,specialColor:null})}|`);
}
const insertAt = sourceLines.findIndex(line=>line.includes('"type":"SILK_OPTS"'));
if (insertAt < 0) throw new Error('找不到 PCB 源码插入点');
sourceLines.splice(insertAt,0,...records);
const setOk = await eda.sys_FileManager.setDocumentSource(sourceLines.join('\n'));
if (!setOk) throw new Error('PCB 源码写入失败');
let pcbComponents = await eda.pcb_PrimitiveComponent.getAll();
if (pcbComponents.length !== injectionParts.length) throw new Error(`PCB 器件回读数量错误：${pcbComponents.length}`);
const designators = pcbComponents.map(v=>v.designator);
const pcbMissing = injectionParts.filter(v=>!designators.includes(v.designator)).map(v=>v.designator);
const pcbDuplicate = designators.filter((v,i,a)=>a.indexOf(v)!==i);
const saveOk = await eda.pcb_Document.save();
if (!saveOk || pcbMissing.length || pcbDuplicate.length) throw new Error(JSON.stringify({saveOk,pcbMissing,pcbDuplicate}));
const sampleDesignators = ['U3','U13','S1','D1','D128','U2','J1','S133'];
return {
  project: project.friendlyName,
  setOk,
  saveOk,
  schematicParts: parts.length,
  pcbComponents: pcbComponents.length,
  uniqueIds: new Set(pcbComponents.map(v=>v.uniqueId)).size,
  footprintKinds: new Set(parts.map(v=>v.footprintUuid)).size,
  sample: pcbComponents.filter(v=>sampleDesignators.includes(v.designator)).map(v=>({designator:v.designator,name:v.name,uniqueId:v.uniqueId,x:v.x,y:v.y,rotation:v.rotation,primitiveId:v.primitiveId}))
};
