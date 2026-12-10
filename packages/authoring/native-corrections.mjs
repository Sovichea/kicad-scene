// Reconcile finalized native corrections into the original compose workflow.
// Keep exact native node text (including unsupported properties) and reuse
// unchanged baseline nodes. A stale compose baseline fails closed.
import {createHash} from 'node:crypto';
import {topNodes} from './schematic.mjs';
import {parse,verifyNative} from './verify.mjs';
const hash=s=>createHash('sha256').update(s,'utf8').digest('hex');
const names=files=>Object.keys(files).filter(n=>n.endsWith('.kicad_sch')).sort();
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const schema='kicad-scene-compose-corrections/1';

export function captureNativeCorrections(baseline,finalized,root,intended,expectedNC=[]){
 const files=names(baseline);
 if(!files.includes(root)||!same(files,names(finalized)))throw Error('native hierarchy file inventory changed; reconcile functional composition first');
 verifyNative(baseline,root,intended,expectedNC);
 verifyNative(finalized,root,intended,expectedNC);
 const sheets={};
 for(const name of files){
  const old=baseline[name],next=finalized[name];
  if(parse(old)[0]!=='kicad_sch'||parse(next)[0]!=='kicad_sch')throw Error('invalid schematic '+name);
  const nodes=topNodes(old),byHash=new Map(nodes.map(n=>[hash(n),n])),chunks=[];
  let cursor=0;
  for(const n of topNodes(next)){
   const at=next.indexOf(n,cursor);
   if(at<cursor)throw Error('cannot locate finalized node');
   if(at>cursor)chunks.push({text:next.slice(cursor,at)});
   const id=hash(n);
   chunks.push(byHash.has(id)?{node:id}:{text:n});
   cursor=at+n.length;
  }
  if(cursor<next.length)chunks.push({text:next.slice(cursor)});
  sheets[name]={baseline:hash(old),finalized:hash(next),chunks};
 }
 const correction={schema,root,sheets};
 replayNativeCorrections(baseline,correction,intended,expectedNC);
 return correction;
}

export function replayNativeCorrections(baseline,correction,intended,expectedNC=[]){
 if(correction?.schema!==schema||!same(names(baseline),Object.keys(correction.sheets).sort()))throw Error('invalid correction record or hierarchy changed');
 const root=correction.root;
 verifyNative(baseline,root,intended,expectedNC);
 // The authoring SVG and composition report no longer describe native
 // adjustments. Never publish them as finalized render evidence.
 const files=Object.fromEntries(Object.entries(baseline).filter(([n])=>!n.startsWith('render/')&&n!=='composition-report.json'));
 for(const [name,record] of Object.entries(correction.sheets)){
  const old=baseline[name];
  if(hash(old)!==record.baseline)throw Error('stale compose baseline: '+name);
  const nodes=new Map(topNodes(old).map(n=>[hash(n),n]));
  const next=record.chunks.map(c=>{
   if(typeof c.text==='string'&&!Object.hasOwn(c,'node'))return c.text;
   if(typeof c.node==='string'&&nodes.has(c.node)&&!Object.hasOwn(c,'text'))return nodes.get(c.node);
   throw Error('invalid correction chunk: '+name);
  }).join('');
  if(hash(next)!==record.finalized)throw Error('correction replay hash mismatch: '+name);
  files[name]=next;
 }
 const report=verifyNative(files,root,intended,expectedNC);
 return {files,report};
}
