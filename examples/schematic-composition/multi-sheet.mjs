// A runnable small multi-sheet signal chain, using only public interfaces.
// This is an authoring benchmark, not an electrical design recommendation.
import {Sheet,uuidFactory} from '../../packages/authoring/schematic.mjs';
import {composeHierarchy} from '../../packages/authoring/hierarchy.mjs';
import {openLibraryCatalog} from '../../packages/authoring/catalog-access.mjs';
import {mkdir,writeFile,readFile} from 'node:fs/promises';
import {dirname,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';

export async function buildFixture(catalog,{positions=null,overview={at:[22,95],lines:['Three-stage signal chain','100R input series resistor; 1k conditioning stage']},outputRow=null}={}){
 const objects={},definitions={};
 for(const [key,id] of Object.entries({r:'Device:R',j:'Connector_Generic:Conn_01x06'})){const entry=await catalog.symbol(id);objects[key]=entry.object;definitions[id]=entry.definition;}
 const uuid=uuidFactory(),rootId=uuid(),project='multi-sheet',refPin=(ref,k,value,pins)=>({ref,k,unit:1,value,footprint:k==='r'?'Resistor_SMD:R_0603_1608Metric':'Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical',pins});
 const connector=(ref,net)=>refPin(ref,'j','Header',{1:net,2:'GND',3:null,4:null,5:null,6:null});
 let powerCount=0;
 const sheet=(id,title,parts,ports)=>new Sheet({id,title,parts,ports,objects,definitions,rootId,sheetId:uuid(),fileId:uuid(),project,uuid,powerReference:()=>`#PWR${String(++powerCount).padStart(4,"0")}`});
 function finish(s,title,note,at){
  s.block(title,15,15,100,75).note(note,at,{block:title});
  s.finalizeComposition({fitBlocks:[title]});return s;
 }
 const input=sheet('input','Input interface',[connector('J1','RAW'),refPin('R1','r','100R',{1:'RAW',2:'SIGNAL'})],['SIGNAL']);
 input.placeSymbol('J1',35,38,0,1,{mirror:'y'}).placeFacing(['J1',1],['R1',1],{gap:2}).connectFacing(['J1',1],['R1',1]);
 input.pinLabel('R1',2,'port',3);const g1=input.pinGeometry('J1',2),g1end=g1.at.map((v,i)=>v+3*g1.outward[i]);const flagAt=[g1end[0]+8*g1.outward[0],g1end[1]+7],groundAt=[g1end[0],flagAt[1]];input.connect('GND',g1.at,g1end,groundAt,flagAt).powerSymbol('GND',groundAt).powerFlag('GND',flagAt);for(let p=3;p<=6;p++)input.noConnect('J1',p);
 finish(input,'Input interface','R1 is in series with SIGNAL.\nExternal source supplies GND.',[25,49]);
 const signal=sheet('signal','Signal conditioning',[refPin('R2','r','1k',{1:'IN',2:'OUT'})],['IN','OUT']);
 signal.placeSymbol('R2',40,37,270).pinLabel('R2',1,'port',3).pinLabel('R2',2,'port',3);
 finish(signal,'Signal conditioning','Series stage; no filter response claimed.',[25,43]);
 const output=sheet('output','Output interface',[connector('J2','SIGNAL')],['SIGNAL']);
 output.placeSymbol('J2',45,38).pinLabel('J2',1,'port',3);const g2=output.pinGeometry('J2',2),g2end=g2.at.map((v,i)=>v+3*g2.outward[i]);output.connect('GND',g2.at,g2end).powerSymbol('GND',g2end);for(let p=3;p<=6;p++)output.noConnect('J2',p);
 finish(output,'Output interface','Signal and return to external load.',[25,49]);
 return composeHierarchy({project,rootId,uuid,title:'Multi-sheet signal chain',overview,children:[{sheet:input,at:positions?.[0]??null,ports:{SIGNAL:{net:'SIG_A',direction:'output'}}},{sheet:signal,at:positions?.[1]??null,ports:{IN:{net:'SIG_A',direction:'input'},OUT:{net:'SIG_B',direction:'output'}}},{sheet:output,at:positions?.[2]??null,ports:{SIGNAL:{net:'SIG_B',direction:'input',row:outputRow}}}],intended:{RAW:['J1.1','R1.1'],SIG_A:['R1.2','R2.1'],SIG_B:['R2.2','J2.1'],GND:['J1.2','J2.2']},expectedNC:['J1','J2'].flatMap(ref=>[3,4,5,6].map(pin=>`${ref}.${pin}`))});
}
if(process.argv[1]&&import.meta.url===pathToFileURL(resolve(process.argv[1])).href){
 const output=resolve(process.argv[2]||'outputs/multi-sheet'),catalog=await openLibraryCatalog(),result=await buildFixture(catalog);
 for(const [name,content] of Object.entries(result.files)){const path=resolve(output,name);await mkdir(dirname(path),{recursive:true});await writeFile(path,content,{flag:'wx'});}
 await writeFile(resolve(output,'schematic-references.json'),await readFile(new URL('./reference-record.json',import.meta.url)),{flag:'wx'});
 console.log(JSON.stringify({output,report:result.report},null,2));
}
