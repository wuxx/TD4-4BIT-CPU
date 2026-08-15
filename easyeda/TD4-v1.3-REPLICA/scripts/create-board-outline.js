const project = await eda.dmt_Project.getCurrentProjectInfo();
if (!project || project.uuid !== '4ee5c2f54e6432403456ec196d3925b274acc3ed82e8fce3172db9339995b5ce') throw new Error('当前打开的不是 TD4 PCB 工作副本');
const currentDocument = await eda.dmt_SelectControl.getCurrentDocumentInfo();
if (!currentDocument || currentDocument.uuid !== 'ff6e3a59ded5c2d6') {
  const tabId = await eda.dmt_EditorControl.openDocument('ff6e3a59ded5c2d6');
  await eda.dmt_EditorControl.activateDocument(tabId);
}
const source = await eda.sys_FileManager.getDocumentSource();
if (!source) throw new Error('无法读取 PCB 源码');
if (source.includes('td4_outline_main')) {
  return {created:false,reason:'板框已经存在',components:(await eda.pcb_PrimitiveComponent.getAll()).length};
}
const width = 150 / 25.4 * 1000;
const height = 100 / 25.4 * 1000;
const radius = 1.5 / 25.4 * 1000;
const path = [radius,0,'L',width-radius,0,'ARC',90,width,radius,'L',width,height-radius,'ARC',90,width-radius,height,'L',radius,height,'ARC',90,0,height-radius,'L',0,radius,'ARC',90,radius,0];
const sourceLines = source.split('\n');
const ticket = Math.max(...sourceLines.map(line=>Number(line.match(/"ticket":(\d+)/)?.[1] || 0))) + 1;
const record = `${JSON.stringify({type:'POLY',ticket,id:'td4_outline_main'})}||${JSON.stringify({partitionId:'',groupId:0,netName:'',layerId:11,width:3.937,path,locked:true,zIndex:1,polyType:'BOARD_OUTLINE'})}|`;
const insertAt = sourceLines.findIndex(line=>line.includes('"type":"SILK_OPTS"'));
if (insertAt < 0) throw new Error('找不到板框源码插入点');
sourceLines.splice(insertAt,0,record);
const setOk = await eda.sys_FileManager.setDocumentSource(sourceLines.join('\n'));
if (!setOk) throw new Error('板框源码写入失败');
const saveOk = await eda.pcb_Document.save();
const verifySource = await eda.sys_FileManager.getDocumentSource();
const components = await eda.pcb_PrimitiveComponent.getAll();
if (!saveOk || !verifySource.includes('td4_outline_main') || components.length !== 198) throw new Error(JSON.stringify({saveOk,outline:verifySource.includes('td4_outline_main'),components:components.length}));
return {created:true,saveOk,widthMil:width,heightMil:height,radiusMil:radius,widthMm:150,heightMm:100,radiusMm:1.5,components:components.length};
