// Explicit, stale-safe native edit transactions; no file I/O or automatic rerouting.
import {topNodes,tag} from './schematic.mjs';
import {parse,verifyNative} from './verify.mjs';
export const {editNative,moveField,translateSymbol}=(function editorModule(topNodes,tag,parse,verifyNative){
 const get=(n,k)=>n.find(x=>Array.isArray(x)&&x[0]===k),uid=n=>get(parse(n),"uuid")?.[1];
 const approved=new Set(["symbol","wire","junction","no_connect","label","global_label","hierarchical_label","text","rectangle"]);
 function editNative(files,rootName,edits,intended,expectedNC){
  verifyNative(files,rootName,intended,expectedNC);
  const root=parse(files[rootName]),allowedFiles=new Set([rootName,...root.filter(n=>Array.isArray(n)&&n[0]==="sheet").map(n=>n.find(x=>Array.isArray(x)&&x[0]==="property"&&x[1]==="Sheetfile")?.[2])]);const changed={...files},seen=new Set();if(!edits.length)throw Error("empty edit transaction");
  for(const e of edits){if(!allowedFiles.has(e.file)||!Object.hasOwn(files,e.file)||!e.uuid||seen.has(e.file+"|"+e.uuid))throw Error("invalid/duplicate edit");seen.add(e.file+"|"+e.uuid);
   const old=topNodes(changed[e.file]).filter(n=>approved.has(tag(n))&&uid(n)===e.uuid);if(old.length!==1||old[0]!==e.before)throw Error("stale or missing edit "+e.uuid);
   if(typeof e.after!=="string"||tag(e.after)!==tag(old[0])||uid(e.after)!==e.uuid)throw Error("identity changed");
   if(tag(old[0])==="symbol"){let a=parse(old[0]),b=parse(e.after);const signature=n=>JSON.stringify(n.filter(x=>!Array.isArray(x)||!["at","mirror","property"].includes(x[0])));if(signature(a)!==signature(b))throw Error("symbol identity/definition/pin records changed");const properties=n=>n.filter(x=>Array.isArray(x)&&x[0]==="property");const propSignature=n=>JSON.stringify(properties(n).map(p=>p.filter(x=>!Array.isArray(x)||!["at","effects"].includes(x[0]))));if(propSignature(a)!==propSignature(b))throw Error("symbol property values changed");}
   changed[e.file]=changed[e.file].replace(old[0],e.after);
  }
  const report=verifyNative(changed,rootName,intended,expectedNC);return {files:changed,report,changedUuids:[...seen]};
 }
 function moveField(symbol,field,at){if(!Array.isArray(at)||at.length!==2||at.some(x=>!Number.isFinite(x)||!Number.isInteger(x*4)))throw Error("invalid field position");const old=topNodes(symbol).find(n=>tag(n)==="property"&&parse(n)[1]===field);if(!old)throw Error("missing field");const location=topNodes(old).find(n=>tag(n)==="at");if(!location)throw Error("missing field coordinates");const a=parse(location);const mm=x=>Number((x*1.27).toFixed(6));return symbol.replace(old,old.replace(location,`(at ${mm(at[0])} ${mm(at[1])} ${a[3]??0})`))}
 function translateSymbol(symbol,delta){if(tag(symbol)!=="symbol"||!Array.isArray(delta)||delta.length!==2||delta.some(x=>!Number.isInteger(x)))throw Error("invalid translation");const shift=n=>{const old=topNodes(n).find(x=>tag(x)==="at");if(!old)throw Error("missing native pose");const a=parse(old);const mm=(x,d)=>Number((Number(x)+d*1.27).toFixed(6));return n.replace(old,`(at ${mm(a[1],delta[0])} ${mm(a[2],delta[1])} ${a[3]??0})`)};let out=shift(symbol);for(const p of topNodes(symbol).filter(n=>tag(n)==="property"))out=out.replace(p,shift(p));return out}
 return {editNative,moveField,translateSymbol}
})(topNodes,tag,parse,verifyNative);
