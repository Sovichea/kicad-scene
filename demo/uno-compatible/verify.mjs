import fs from 'node:fs';
import {synthesize} from './synthesize.mjs';
import {composeUno} from './compose.mjs';
import * as api from '../../packages/authoring/schematic.mjs';
import {verifyNative} from '../../packages/authoring/verify.mjs';
import {renderLibraryObject} from '../../packages/renderer/dist/index.js';

const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url),'utf8'));
const sameText=(a,b)=>a.replace(/\r\n/g,'\n')===b.replace(/\r\n/g,'\n');
const p=read('circuit-intent.json');
const base=synthesize(read('source-fixture.json'),p);
if(JSON.stringify(base.report)!==JSON.stringify(read('report.json')))throw Error('baseline intent changed');
for(const [n,d] of Object.entries(base.files))if(n.startsWith('input/')&&!sameText(fs.readFileSync(new URL(n,import.meta.url),'utf8'),d))throw Error('input changed '+n);
const out=composeUno(base,p,renderLibraryObject,api);
const ncs=p.sheets.flatMap(s=>s.parts.flatMap(c=>Object.entries(c.pins).filter(([_,v])=>v===null).map(([k])=>c.ref+'.'+k)));
const root=p.name+'.kicad_sch';
out.report.serializedConnectivity=verifyNative(out.files,root,base.report.netlist,ncs);
out.report.negativeTests={};
for(const [name,prefix] of [['removedWire','(wire '],['removedNoConnect','(no_connect ']]){
 const token=api.topNodes(out.files['power.kicad_sch']).find(x=>x.startsWith(prefix));
 if(!token)throw Error('missing test mutation '+name);
 let rejected=false;
 try{verifyNative({...out.files,'power.kicad_sch':out.files['power.kicad_sch'].replace(token,'')},root,base.report.netlist,ncs)}catch{rejected=true}
 if(!rejected)throw Error('accepted bad design '+name);
 out.report.negativeTests[name]='rejected';
}
out.files['composition-report.json']=JSON.stringify(out.report,null,2)+'\n';
for(const [n,d] of Object.entries(out.files)){
 const f=new URL(n.startsWith('input/') ? n : 'preview/'+n,import.meta.url);
 if(process.argv.includes('--write')){
  if(n.startsWith('input/')&&fs.existsSync(f)&&sameText(fs.readFileSync(f,'utf8'),d))continue;
  fs.mkdirSync(new URL('./',f),{recursive:true});fs.writeFileSync(f,d);
 }
 else if(!sameText(fs.readFileSync(f,'utf8'),d))throw Error('output changed '+n);
}
console.log(JSON.stringify(out.report,null,2));
