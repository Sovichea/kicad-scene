import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {synthesize} from './synthesize.mjs';
import {composeUno} from './compose.mjs';
import * as api from '../../../packages/authoring/schematic.mjs';
import {verifyNative} from '../../../packages/authoring/verify.mjs';
import {renderLibraryObject} from '../../../packages/renderer/dist/index.js';

const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url),'utf8'));
const sameText=(a,b)=>a.replace(/\r\n/g,'\n')===b.replace(/\r\n/g,'\n');
export function verifiedSchematic(){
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
 return out;
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const out=verifiedSchematic();
 const args=process.argv.slice(2);
 if(args.length){
  if(args.length!==2||args[0]!=='--output')throw Error('usage: node generate-schematic.mjs [--output <directory>]');
  for(const [name,data] of Object.entries(out.files)){
   const file=path.join(args[1],name);
   fs.mkdirSync(path.dirname(file),{recursive:true});
   fs.writeFileSync(file,data);
  }
 }
 console.log(JSON.stringify(out.report,null,2));
}
