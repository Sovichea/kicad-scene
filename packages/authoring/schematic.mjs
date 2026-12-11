// Explicit 50 mil grid authoring primitives and deterministic local drawing helpers.
// Device definitions are taken from the caller's resolved KiCad library objects.
// Stock power geometry is projected from KiCad legacy power.lib at 4e17d7595f9691d45d97aea8ad64572652fb5bed (CC BY-SA).
import layoutContract from '../../src/kicad_scene/data/page_layouts.json' with { type: 'json' };
import {pointOnSegment as on,isOctilinear,interiorCrossing,segmentInRect} from './wire-geometry.mjs';
import {classNames,expectedNets,nativeNetSettings} from './net-classes.mjs';
import {autoFields,fitBlock,readabilityReport,placementConflicts,geometryBounds} from './composition.mjs';
export const {Sheet,uuidFactory,topNodes,tag,mm,pt,effect,Q,esc,paperSize,pageLayout,stockPower,projectFiles} = (function authoring(){
const DRAWING={default_wire_thickness:6,default_bus_thickness:12,default_junction_size:40};
const G=1.27,Q=JSON.stringify,mm=n=>String(Number((n*G).toFixed(6))),pt=p=>p.map(mm).join(" "),key=p=>p.join(","),eq=(a,b)=>key(a)===key(b),add=(a,b)=>[a[0]+b[0],a[1]+b[1]],rotate=(p,a)=>({0:p,90:[-p[1],p[0]],180:[-p[0],-p[1]],270:[p[1],-p[0]]})[a],esc=x=>String(x).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
const point=p=>{if(!Array.isArray(p)||p.length!==2||p.some(x=>!Number.isInteger(x)))throw Error("expected integer 50 mil grid point: "+p);return p.slice()};
// Notes share the fine text grid, but never enter the electrical graph.
const noteRows=n=>n.text.split("\n").map((text,i)=>({text,at:[n.at[0],n.at[1]+i*n.size/G*1.5]})).filter(r=>r.text.trim());
// Approximate text extent for page reservation and preview, not font-metric collision detection.
const noteBounds=n=>{const boxes=noteRows(n).map(r=>{const w=Array.from(r.text).length*n.size/G*.8,h=n.size/G;return [[r.at[0]-(n.anchor==="end"?w:n.anchor==="middle"?w/2:0),r.at[1]-h],[r.at[0]+(n.anchor==="start"?w:n.anchor==="middle"?w/2:0),r.at[1]+h]]});return [boxes.reduce((a,b)=>a.map((v,i)=>Math.min(v,b[0][i])),[Infinity,Infinity]),boxes.reduce((a,b)=>a.map((v,i)=>Math.max(v,b[1][i])),[-Infinity,-Infinity])]};
const effect=(size=1.27,justify="")=>`(effects (font (size ${size} ${size})) ${justify?`(justify ${justify})`:""})`;
const uuidFactory=()=>{let i=0;return()=>`c1310000-1234-4a00-9000-${(++i).toString(16).padStart(12,"0")}`};
const layouts=layoutContract.layouts,paperSize=Object.fromEntries(Object.entries(layouts).map(([name,layout])=>[name,layout.page.map(mm=>mm/G)]));
const pageLayout=paper=>{const raw=layouts[paper];if(!raw)throw Error("unknown paper "+paper);const box=(values,min)=>[min?Math.ceil(values[0]/G):Math.floor(values[0]/G),min?Math.ceil(values[1]/G):Math.floor(values[1]/G),min?Math.floor(values[2]/G):Math.ceil(values[2]/G),min?Math.floor(values[3]/G):Math.ceil(values[3]/G)],frame={a:box(raw.frame,true).slice(0,2),b:box(raw.frame,true).slice(2)},content={a:box(raw.content,true).slice(0,2),b:box(raw.content,true).slice(2)},titleBlock={a:box(raw.title_block,false).slice(0,2),b:box(raw.title_block,false).slice(2)},contains=(a,b)=>a[0]>=content.a[0]&&a[1]>=content.a[1]&&b[0]<=content.b[0]&&b[1]<=content.b[1],overlaps=(a,b,c,d)=>Math.min(b[0],d[0])>Math.max(a[0],c[0])&&Math.min(b[1],d[1])>Math.max(a[1],c[1]);return {paper,page:raw.page.map(mm=>mm/G),frame,content,titleBlock,contains,overlaps}};
function topNodes(s){let d=0,start=0,quoted=false,escape=false,out=[];for(let i=0;i<s.length;i++){let c=s[i];if(quoted){if(escape)escape=false;else if(c==="\\")escape=true;else if(c==='"')quoted=false;continue}if(c==='"'){quoted=true;continue}if(c==="("){d++;if(d===2)start=i}else if(c===")"){if(d===2)out.push(s.slice(start,i+1));d--}}if(d||quoted)throw Error("unbalanced S-expression");return out}
const tag=n=>n.match(/^\(\s*([^\s()]+)/)?.[1];
const stockPower=n=>{if(n==="PWR_FLAG")return `(symbol ${Q("power:PWR_FLAG")} (power global) (pin_names (offset 0) (hide yes)) (pin_numbers (hide yes)) (in_bom no) (on_board yes) (property "Reference" "#FLG" (at 0 1.905 0) (hide yes) ${effect()}) (property "Value" "PWR_FLAG" (at 0 3.81 0) ${effect()}) (property "Footprint" "" (at 0 0 0) (hide yes) ${effect()}) (property "Datasheet" "" (at 0 0 0) (hide yes) ${effect()}) (symbol ${Q("PWR_FLAG_0_0")} (pin power_out line (at 0 0 90) (length 0) (name "" ${effect()}) (number "1" ${effect()}))) (symbol ${Q("PWR_FLAG_0_1")} (polyline (pts (xy 0 0) (xy 0 1.27) (xy -1.016 1.905) (xy 0 2.54) (xy 1.016 1.905) (xy 0 1.27)) (stroke (width 0) (type default)) (fill (type none)))))`;if(!["GND","+5V","+3V3"].includes(n))throw Error("unsupported stock power rail "+n);let shape=n==="GND"?[[0,0],[0,-1],[1,-1],[0,-2],[-1,-1],[0,-1]]:[[-.6,1],[0,2],[.6,1]];const poly=ps=>`(polyline (pts ${ps.map(p=>`(xy ${pt(p)})`).join(" ")}) (stroke (width 0) (type default)) (fill (type none)))`;return `(symbol ${Q("power:"+n)} (power) (pin_names (offset 0) (hide yes)) (pin_numbers (hide yes)) (in_bom no) (on_board yes) (property "Reference" "#PWR" (at 0 0 0) (hide yes) ${effect()}) (property "Value" ${Q(n)} (at 0 ${n==="GND"?-3.81:3.556} 0) ${effect()}) (symbol ${Q(n+"_0_1")} ${poly(shape)} ${n==="GND"?"":poly([[0,0],[0,2]])}) (symbol ${Q(n+"_1_1")} (pin power_in line (at 0 0 ${n==="GND"?270:90}) (length 0) (hide yes) (name ${Q(n)} ${effect()}) (number "1" ${effect()}))))`};
class Sheet{
 constructor({id,title,paper="A4",parts,objects,definitions,rootId,sheetId,fileId,project,ports=[],uuid,powerReference,layout=null}){Object.assign(this,{id,title,paper,parts,objects,definitions,rootId,sheetId,fileId,project,uuid,powerReference,layout});this.ports=new Set(ports);this.symbols=new Map();this.segments=[];this.terminals=[];this.markers=[];this.blocks=[];this.notes=[];this.explicitJunctions=[];this.pins=[];this.ruleAreas=[];this.directives=[];}
 // Pure pose calculation: a rejected candidate never leaves partial pins behind.
 symbolPose(ref,x,y,angle=0,unit=1,{mirror=null,style=1}={}){
  if(![null,'x','y'].includes(mirror)||!Number.isInteger(style)||style<1)throw Error('unsupported mirror/style');
  if(![0,90,180,270].includes(angle))throw Error("rotation must be cardinal");
  const reflect=p=>mirror==='x'?[p[0],-p[1]]:mirror==='y'?[-p[0],p[1]]:p,id=ref+":"+unit;
  const c=this.parts.find(p=>p.ref===ref&&p.unit===unit);if(!c)throw Error("unknown "+id);
  const pos=point([x,y]),obj=this.objects[c.k],groups=obj.geometry.groups.filter(g=>[0,unit].includes(g.unit)&&[0,style].includes(g.style)),pins=new Map();
  for(const p of groups.flatMap(g=>g.pins)){
   const local=[p.at[0]/G,-p.at[1]/G].map(n=>{if(Math.abs(n-Math.round(n))>1e-6)throw Error("off-grid library pin");return Math.round(n)});
   const direction=({0:[-1,0],90:[0,1],180:[1,0],270:[0,-1]})[p.at[2]];
   if(!direction)throw Error('unsupported library pin direction '+p.at[2]);
   const at=add(pos,rotate(reflect(local),angle)),out=rotate(reflect(direction),angle);
   if(!(p.number in c.pins)||pins.has(p.number))throw Error("pin coverage "+id);
   pins.set(p.number,{id,number:p.number,at,out,net:c.pins[p.number],hidden:!!p.hidden,lengthMm:p.length_mm});
  }
  if(pins.size!==Object.keys(c.pins).length)throw Error("pin count "+id);
  return {id,c,obj,pos,angle,mirror,style,pins,fields:{}};
 }
 placeSymbol(ref,x,y,angle=0,unit=1,options={}){
  const id=ref+":"+unit;if(this.symbols.has(id))throw Error("duplicate "+id);
  const s=this.symbolPose(ref,x,y,angle,unit,options);this.symbols.set(id,s);this.pins.push(...s.pins.values());return this;
 }
 // A read-only record for agents; do not expose mutable internal points.
 pinGeometry(ref,n,unit=1){const p=this.pinRecord(ref,n,unit);return {reference:ref,unit,pin:p.number,at:p.at.slice(),outward:p.out.slice(),net:p.net,hidden:p.hidden,lengthMm:p.lengthMm};}
 // Place one unplaced part facing a fixed, already placed pin. The caller
 // chooses the pin identities and gap; the solver changes no net or pin map.
 placeFacing(from,to,{gap=2,mirror=null,style=1,angles=[0,90,180,270]}={}){
  if(!Array.isArray(from)||from.length<2||from.length>3||!Array.isArray(to)||to.length<2||to.length>3)throw Error('expected [reference,pin,unit?]');
  if(!Number.isInteger(gap)||gap<1||gap>32||!Array.isArray(angles)||!angles.length||angles.some(a=>![0,90,180,270].includes(a)))throw Error('invalid facing gap or angles');
  const a=this.pinRecord(...from),[ref,n,unit=1]=to;if(a.hidden||a.lengthMm===0)throw Error('facing requires a visible anchor pin');
  if(this.symbols.has(ref+':'+unit))throw Error('facing target already placed');
  const target=add(a.at,a.out.map(x=>x*gap)),L=this.layout||pageLayout(this.paper);
  for(const angle of angles){
   const p=this.symbolPose(ref,0,0,angle,unit,{mirror,style}).pins.get(String(n));
   if(!p)throw Error('unknown target pin');if(a.net===null||typeof a.net!=="string"||!a.net||p.net!==a.net)throw Error('placeFacing requires matching connected nets');
   if(p.hidden||p.lengthMm===0)throw Error('facing requires a visible target pin');
   if(!eq(p.out,a.out.map(x=>-x)))continue;
   const origin=target.map((v,i)=>v-p.at[i]),candidate=this.symbolPose(ref,...origin,angle,unit,{mirror,style});
   if([...candidate.pins.values()].some(q=>!L.contains(q.at,q.at)||this.pins.some(r=>eq(r.at,q.at)))||placementConflicts(this,candidate,L))continue;
   this.placeSymbol(ref,...origin,angle,unit,{mirror,style});return this;
  }
  throw Error('no facing orientation within constraints');
 }
 connectFacing(from,to){
  const a=this.pinRecord(...from),b=this.pinRecord(...to),d=b.at.map((v,i)=>v-a.at[i]);
  if(!eq(a.out,b.out.map(v=>-v))||!eq(d,a.out.map(v=>v*Math.abs(d[0]+d[1]))))throw Error('pins do not face one another');
  return this.connectPins(from,to);
 }
 autoFields(options={}){return autoFields(this,this.layout||pageLayout(this.paper),options)}
 readabilityReport(){return readabilityReport(this,this.layout||pageLayout(this.paper))}
 fitBlock(title,options={}){return fitBlock(this,title,this.layout||pageLayout(this.paper),options)}
 // Default finalization fills missing field pairs before structural validation.
 // Explicit fields and frame membership remain caller-owned. Review findings
 // are returned with the candidate; never silently waived or auto-accepted.
 finalizeComposition({fitBlocks=[],fields={}}={}){
  const fieldPlacement=this.autoFields(fields);if(fieldPlacement.unresolved.length)throw Error('unresolved field placement: '+JSON.stringify(fieldPlacement.unresolved));
  const fitted=fitBlocks.map(title=>this.fitBlock(title));
  const composition=this.compositionReport();return {fieldPlacement,fitted,...composition};
 }
 pin(ref,n,unit=1){let p=this.symbols.get(ref+":"+unit)?.pins.get(String(n));if(!p)throw Error("unknown pin "+ref+"."+n);return p.at.slice()}
 pinRecord(ref,n,unit=1){let p=this.symbols.get(ref+":"+unit)?.pins.get(String(n));if(!p)throw Error("unknown pin");return p}
 placeField(ref,name,p,anchor="middle",unit=1){if(!["Reference","Value"].includes(name)||!["start","middle","end"].includes(anchor))throw Error("unsupported field");let s=this.symbols.get(ref+":"+unit);if(!s)throw Error("unknown symbol");if(!Array.isArray(p)||p.length!==2||p.some(x=>!Number.isFinite(x)||!Number.isInteger(x*4)))throw Error("field coordinates must be on the 12.5 mil text grid");s.fields[name]={at:p.slice(),anchor};return this}
 fieldPair(ref,x,y,anchor="middle",unit=1){return this.placeField(ref,"Reference",[x,y],anchor,unit).placeField(ref,"Value",[x,y+2],anchor,unit)}
 connect(net,...points){if(typeof net!=="string"||!net||points.length<2)throw Error("invalid route");for(let i=1;i<points.length;i++){let a=point(points[i-1]),b=point(points[i]);if(eq(a,b))continue;if(!isOctilinear(a,b))throw Error(`${this.id} wire must be orthogonal or 45 degrees ${net}: ${a} -> ${b}`);this.segments.push({net,a,b})}return this}
 // One direct, aligned connection; explicit connect() remains available for bends/branches.
 connectPins(from,to){
  const resolve=p=>{if(!Array.isArray(p)||p.length<2||p.length>3)throw Error("expected [reference,pin,unit?]");return this.pinRecord(...p)};
  const a=resolve(from),b=resolve(to);
  if(a.net===null||typeof a.net!=="string"||!a.net||a.net!==b.net)throw Error("connectPins requires matching connected nets");
  if(eq(a.at,b.at))throw Error("connectPins requires distinct endpoints");
  if(a.at[0]!==b.at[0]&&a.at[1]!==b.at[1])throw Error("connectPins requires aligned endpoints; reposition symbols or use explicit connect");
  return this.connect(a.net,a.at,b.at);
 }
 label(net,p,side="R",kind="local"){if(!["L","R"].includes(side)||!["local","port","global"].includes(kind))throw Error("invalid label");if(kind==="port"&&!this.ports.has(net))throw Error("undeclared port "+net);this.terminals.push({net,at:point(p),side,kind});return this}
 powerSymbol(net,p){if(!["GND","+5V","+3V3"].includes(net))throw Error("unsupported power");this.terminals.push({net,at:point(p),kind:"power"});return this}
 powerFlag(net,p){if(typeof net!=="string"||!net)throw Error("invalid flag net");this.terminals.push({net,at:point(p),kind:"flag"});return this}
 noConnect(ref,n,unit=1){let p=this.pinRecord(ref,n,unit);if(p.net!==null)throw Error("NC on connected pin");if(!this.markers.some(a=>eq(a,p.at)))this.markers.push(p.at);return this}
 junction(net,p){this.explicitJunctions.push({net,at:point(p)});return this}
 // Coordinates are 50 mil grid points. The expected list is a design assertion,
 // not a net selection: actual intersection geometry determines membership.
 ruleArea({bounds,netClass,expected,at=null}) {
  if(!Array.isArray(bounds)||bounds.length!==2)throw Error("rule area bounds required");
  const a=point(bounds[0]),b=point(bounds[1]);
  if(a[0]>=b[0]||a[1]>=b[1])throw Error("invalid rule area bounds");
  const anchor=at===null?[Math.floor((a[0]+b[0])/2),a[1]]:point(at);
  if(anchor[1]!==a[1]||anchor[0]<a[0]||anchor[0]>b[0])throw Error("rule area directive must attach to top border");
  this.ruleAreas.push({a,b,anchor,classes:classNames(netClass),expected:expectedNets(expected)});
  return this;
 }
 netClassDirective(net,at,netClass) {
  this.directives.push({anchor:point(at),classes:classNames(netClass),expected:expectedNets(net)});
  return this;
 }
 classMembership() {
  const membership=new Map(),L=this.layout||pageLayout(this.paper);
  const check=(d,found)=>{
   const actual=[...found].filter(n=>n!==null).sort();
   if(JSON.stringify(actual)!==JSON.stringify(d.expected))throw Error(`${this.id}: net class membership mismatch: expected ${d.expected.join(", ")}, found ${actual.join(", ")}`);
   for(const n of actual){if(!membership.has(n))membership.set(n,new Set());for(const c of d.classes)membership.get(n).add(c)}
   const top=[d.anchor[0],d.anchor[1]-3-d.classes.length];
   if(!L.contains(top,d.anchor)||L.overlaps(top,[d.anchor[0]+1,d.anchor[1]],L.titleBlock.a,L.titleBlock.b))throw Error("directive outside schematic content");
  };
  for(const d of this.ruleAreas){
   if(!L.contains(d.a,d.b)||L.overlaps(d.a,d.b,L.titleBlock.a,L.titleBlock.b))throw Error("rule area outside schematic content");
   const inside=p=>p.every((v,i)=>v>=d.a[i]&&v<=d.b[i]);
   check(d,new Set([...this.edges.filter(e=>segmentInRect(e.a,e.b,d.a,d.b)).map(e=>e.net),...this.pins.filter(p=>inside(p.at)).map(p=>p.net),...this.terminals.filter(t=>inside(t.at)).map(t=>t.net)]));
  }
  for(const d of this.directives){
   // An interior crossing of unrelated nets must never receive a directive
   // intended for only one of them.
   check(d,new Set([...this.edges.filter(e=>on(d.anchor,e.a,e.b)).map(e=>e.net),...this.pins.filter(p=>eq(p.at,d.anchor)).map(p=>p.net),...this.terminals.filter(t=>eq(t.at,d.anchor)).map(t=>t.net)]));
   if(this.ruleAreas.some(r=>segmentInRect(d.anchor,d.anchor,r.a,r.b)&& (d.anchor[0]===r.a[0]||d.anchor[0]===r.b[0]||d.anchor[1]===r.a[1]||d.anchor[1]===r.b[1])))throw Error("direct net class directive overlaps a rule area border");
  }
  return Object.fromEntries([...membership.entries()].sort(([a],[b])=>a.localeCompare(b)).map(([n,cs])=>[n,[...cs].sort()]));
 }
 pinLabel(ref,n,kind="local",length=3,unit=1){let p=this.pinRecord(ref,n,unit);if(p.net===null)throw Error("label on NC");if(p.out[1])throw Error("pinLabel requires horizontal pin");let end=add(p.at,[p.out[0]*length,0]);return this.connect(p.net,p.at,end).label(p.net,end,p.out[0]<0?"L":"R",kind)}
 block(title,x1,y1,x2,y2,titleOffset=2){if(x2<=x1||y2<=y1)throw Error("invalid block");if(!Number.isInteger(titleOffset)||titleOffset<1)throw Error("invalid block title offset");this.blocks.push({title,a:point([x1,y1]),b:point([x2,y2]),titleOffset});return this}
 // First-line center on the 12.5 mil text grid; size is in millimetres.
 // Multiline notes become editable native text rows at matching preview positions.
 note(text,at,{size=1.27,anchor="start",block=null}={}){
  if(typeof text!=="string"||!text.trim())throw Error("nonempty note text required");
  text=text.replace(/\r\n?/g,"\n");
  if(/[\x00-\x09\x0b-\x1f\x7f]/.test(text))throw Error("unsupported control character in note");
  if(!Array.isArray(at)||at.length!==2||at.some(x=>!Number.isFinite(x)||!Number.isInteger(x*4)))throw Error("note coordinates must be on the 12.5 mil text grid");
  if(!Number.isFinite(size)||size<=0||!["start","middle","end"].includes(anchor))throw Error("invalid note size or anchor");
  if(block!==null&&(typeof block!=="string"||!block.trim()))throw Error("invalid note block title");
  this.notes.push({text,at:at.slice(),size,anchor,block});return this;
 }
 // Advisory geometry evidence: do not auto-move symbols or fail ERC for length.
 compositionReport(){
  this.validate();
  const graph=new Map(),pins=new Map(),terminals=new Set();
  const node=(net,p)=>JSON.stringify([net,p]),append=(map,k,v)=>{if(!map.has(k))map.set(k,[]);map.get(k).push(v)};
  for(const e of this.edges){const a=node(e.net,e.a),b=node(e.net,e.b),length=Math.hypot(e.b[0]-e.a[0],e.b[1]-e.a[1]);append(graph,a,{to:b,length});append(graph,b,{to:a,length})}
  for(const p of this.pins)if(p.net!==null)append(pins,node(p.net,p.at),p);
  for(const t of this.terminals)terminals.add(node(t.net,t.at));
  const paths=[],seen=new Set(),ref=p=>p.id+"."+p.number;
  for(const [start,ps] of pins){if(ps.length!==1||terminals.has(start)||graph.get(start)?.length!==1)continue;
   let prev=start,edge=graph.get(start)[0],end=edge.to,length=edge.length,steps=[start,end],visited=new Set(steps);
   while(!pins.has(end)&&!terminals.has(end)&&graph.get(end)?.length===2){const next=graph.get(end).find(e=>e.to!==prev);if(!next||visited.has(next.to))break;prev=end;end=next.to;length+=next.length;steps.push(end);visited.add(end)}
   const targets=pins.get(end);if(targets?.length!==1||terminals.has(end)||graph.get(end)?.length!==1||end===start||ps[0].id===targets[0].id)continue;
   const a=ps[0],b=targets[0],ids=[ref(a),ref(b)].sort(),k=JSON.stringify(ids);if(seen.has(k))continue;seen.add(k);
   const twoTerminal=this.symbols.get(a.id).pins.size===2&&this.symbols.get(b.id).pins.size===2;
   paths.push({net:a.net,pins:ids,lengthMm:Number((length*G).toFixed(6)),lengthGrid:length,segments:steps.length-1,twoTerminal,review:twoTerminal&&length>4});
  }
  paths.sort((a,b)=>b.lengthGrid-a.lengthGrid||a.pins.join().localeCompare(b.pins.join()));
  const assigned=this.notes.map(n=>{if(n.block!==null)return this.blocks.findIndex(b=>b.title===n.block);const [a,z]=noteBounds(n),matches=this.blocks.map((b,i)=>a.every((v,j)=>v>=b.a[j]&&z[j]<=b.b[j])?i:-1).filter(i=>i>=0);return matches.length===1?matches[0]:-1});
  const blocks=this.blocks.map((b,i)=>({title:b.title,noteCount:assigned.filter(j=>j===i).length}));
  return {totalWireLengthMm:Number((this.edges.reduce((sum,e)=>sum+Math.hypot(e.b[0]-e.a[0],e.b[1]-e.a[1]),0)*G).toFixed(6)),simplePaths:paths,longLocalPaths:paths.filter(p=>p.review),blocks,missingBlockNotes:blocks.filter(b=>!b.noteCount).map(b=>b.title),unassignedNotes:assigned.flatMap((i,j)=>i<0?[j]:[]),readability:this.readabilityReport()};
 }
 validate(){
  const fail=m=>{throw Error(this.id+": "+m)};if(this.symbols.size!==this.parts.length)fail("unplaced symbols");
  for(const s of this.symbols.values())if(!s.fields.Reference||!s.fields.Value)fail("missing fields "+s.id);
  const sites=new Map(),put=(n,p)=>{let k=key(p);if(sites.has(k)&&sites.get(k).net!==n)fail("short at "+k+" between "+n+" and "+sites.get(k).net);sites.set(k,{net:n,at:p})};
  for(const p of this.pins)put(p.net,p.at);
  for(const t of this.terminals)put(t.net,t.at);
  for(const s of this.segments){put(s.net,s.a);put(s.net,s.b)}
  for(const j of this.explicitJunctions)put(j.net,j.at);
  const edge=new Map(),adj=new Map(),node=(n,p)=>n+"|"+key(p),link=(n,a,b)=>{let ak=node(n,a),bk=node(n,b);if(!adj.has(ak))adj.set(ak,new Set());if(!adj.has(bk))adj.set(bk,new Set());adj.get(ak).add(bk);adj.get(bk).add(ak);edge.set(n+"|"+[key(a),key(b)].sort().join("|"),{net:n,a,b})};
  for(const s of this.segments){const pts=[];for(const p of sites.values())if(on(p.at,s.a,s.b)){if(p.net!==s.net)fail("wire touches different net at "+key(p.at)+" ("+s.net+" / "+p.net+")");pts.push(p.at)}pts.sort((a,b)=>a[0]-b[0]||a[1]-b[1]);for(let i=1;i<pts.length;i++)link(s.net,pts[i-1],pts[i])}
  this.edges=[...edge.values()];this.junctions=[];for(const [k,neighbors] of adj)if(neighbors.size>=3)this.junctions.push(k.split("|")[1].split(",").map(Number));
  for(const j of this.explicitJunctions)if(!this.junctions.some(p=>eq(p,j.at)))fail("junction without branch");
  for(const p of this.pins){let marked=this.markers.some(q=>eq(p.at,q));if(p.net===null){if(!marked)fail("missing NC "+p.id+"."+p.number);continue}if(marked||!adj.has(node(p.net,p.at)))fail("unconnected "+p.id+"."+p.number)}
  for(const t of this.terminals)if(!adj.has(node(t.net,t.at)))fail("floating label "+t.net);
  const visited=new Set(),islands=new Map(),pinNodes=new Set(this.pins.filter(p=>p.net!==null).map(p=>node(p.net,p.at)));
  for(const k of adj.keys()){if(visited.has(k))continue;let n=k.split("|")[0],stack=[k],group=new Set();while(stack.length){let a=stack.pop();if(group.has(a))continue;group.add(a);visited.add(a);stack.push(...adj.get(a))}if(![...group].some(a=>pinNodes.has(a)))fail("wire island without pin "+n);if(!islands.has(n))islands.set(n,[]);islands.get(n).push(group)}
  for(const [n,groups] of islands){let terminals=this.terminals.filter(t=>t.net===n&&t.kind!=="flag");if(groups.length>1||this.ports.has(n)||["GND","+5V","+3V3"].includes(n)){for(const group of groups)if(!terminals.some(t=>group.has(node(n,t.at))))fail("unlabelled island "+n)}
   if(this.ports.has(n)&&!terminals.some(t=>t.kind==="port"))fail("missing hierarchy port "+n);
   const scopes=new Set(terminals.filter(t=>t.kind!=="flag").map(t=>["global","power"].includes(t.kind)?"global":"sheet"));if(scopes.size>1)fail("mixed label scope "+n)}
  for(const t of this.terminals)if(t.kind==="port"&&!this.ports.has(t.net))fail("unexpected port");
  let crossings=0;for(let i=0;i<this.edges.length;i++)for(let j=0;j<i;j++){let a=this.edges[i],b=this.edges[j];if(a.net!==b.net&&interiorCrossing(a.a,a.b,b.a,b.b))crossings++}
  const L=this.layout||pageLayout(this.paper),inTitle=p=>p[0]>L.titleBlock.a[0]&&p[0]<L.titleBlock.b[0]&&p[1]>L.titleBlock.a[1]&&p[1]<L.titleBlock.b[1],wireTitle=(a,b)=>segmentInRect(a,b,L.titleBlock.a,L.titleBlock.b,{open:true});for(const b of this.blocks){if(!L.contains(b.a,b.b))fail("block outside page frame "+b.title);if(L.overlaps(b.a,b.b,L.titleBlock.a,L.titleBlock.b))fail("block overlaps title block "+b.title)}for(const n of this.notes){const [a,b]=noteBounds(n);if(!L.contains(a,b))fail("note outside page frame: "+n.text);if(L.overlaps(a,b,L.titleBlock.a,L.titleBlock.b))fail("note overlaps title block: "+n.text);if(n.block!==null&&this.blocks.filter(b=>b.title===n.block).length!==1)fail("unknown or ambiguous note block: "+n.block)}for(const p of sites.values()){if(!L.contains(p.at,p.at))fail("site outside page frame "+p.at);if(inTitle(p.at))fail("site overlaps title block "+p.at)}for(const s of this.segments){if(!L.contains(s.a,s.b))fail("wire outside page frame");if(wireTitle(s.a,s.b))fail("wire crosses title block")}for(const s of this.symbols.values())for(const [name,f] of Object.entries(s.fields)){if(!L.contains(f.at,f.at))fail("field outside page frame "+s.id+"."+name);if(inTitle(f.at))fail("field overlaps title block "+s.id+"."+name)}
  this.netClasses=this.classMembership();
  return {instances:this.symbols.size,physicalPins:this.pins.length,connected:this.pins.filter(p=>p.net!==null).length,nc:this.markers.length,wires:this.edges.length,junctions:this.junctions.length,powerSymbols:this.terminals.filter(t=>t.kind==="power").length,powerFlags:this.terminals.filter(t=>t.kind==="flag").length,localLabels:this.terminals.filter(t=>t.kind==="local").length,globalLabels:this.terminals.filter(t=>t.kind==="global").length,ports:this.terminals.filter(t=>t.kind==="port").length,crossings};
 }
 native({portDirections={}}={}){
  if(!portDirections||typeof portDirections!=="object"||Object.entries(portDirections).some(([n,d])=>!this.ports.has(n)||!["input","output","bidirectional","tri_state","passive"].includes(d)))throw Error("invalid hierarchy port directions");
  this.validate();let u=this.uuid,defs=[...new Set([...this.symbols.values()].map(s=>s.obj.id))].map(id=>{if(!this.definitions[id])throw Error("missing embedded symbol "+id);return this.definitions[id]});let powers=[...new Set(this.terminals.filter(t=>t.kind==="power").map(t=>t.net))];if(this.terminals.some(t=>t.kind==="flag"))powers.push("PWR_FLAG");defs.push(...powers.map(stockPower));
  let out=[`(kicad_sch (version 20260306) (generator "kicad_scene_author") (generator_version "0.1") (uuid ${Q(this.fileId??this.sheetId)}) (paper ${Q(this.paper)}) (title_block (title ${Q(this.title)}) (rev "PoC")) (lib_symbols ${defs.join("\n")})`];
  const prop=(n,v,p,anchor,hidden=false,angle=0)=>`(property ${Q(n)} ${Q(v)} (at ${pt(p)} ${angle}) ${hidden?"(hide yes)":""} ${effect(1.27,anchor==="start"?"left":anchor==="end"?"right":"")})`;
  const inst=(id,ref,unit)=>`(instances (project ${Q(this.project)} (path ${Q("/"+this.rootId+(this.sheetId?"/"+this.sheetId:""))} (reference ${Q(ref)}) (unit ${unit}))))`;
  for(const s of this.symbols.values()){const c=s.c;out.push(`(symbol (lib_id ${Q(s.obj.id)}) (at ${pt(s.pos)} ${(360-s.angle)%360}) (unit ${c.unit}) ${s.style!==1?`(body_style ${s.style})`:''} ${s.mirror?`(mirror ${s.mirror})`:''} (in_bom yes) (on_board yes) (dnp no) (uuid ${Q(u())}) ${prop("Reference",c.ref,s.fields.Reference.at,s.fields.Reference.anchor,false,s.angle%180===90?90:0)} ${prop("Value",c.value,s.fields.Value.at,s.fields.Value.anchor,false,s.angle%180===90?90:0)} ${prop("Footprint",c.footprint,s.pos,"middle",true)} ${prop("Datasheet","",s.pos,"middle",true)} ${[...s.pins.keys()].map(k=>`(pin ${Q(k)} (uuid ${Q(u())}))`).join(" ")} ${inst(s.obj.id,c.ref,c.unit)})`)}
  for(const s of this.edges)out.push(`(wire (pts (xy ${pt(s.a)}) (xy ${pt(s.b)})) (stroke (width 0) (type default)) (uuid ${Q(u())}))`);
  for(const p of this.junctions)out.push(`(junction (at ${pt(p)}) (diameter 0) (color 0 0 0 0) (uuid ${Q(u())}))`);
  for(const p of this.markers)out.push(`(no_connect (at ${pt(p)}) (uuid ${Q(u())}))`);
  for(const t of this.terminals){const a=pt(t.at),left=t.side==="L";if(t.kind==="power"){let ref=this.powerReference(),p=[t.at[0],t.at[1]+(t.net==="GND"?3:-3)];out.push(`(symbol (lib_id ${Q("power:"+t.net)}) (at ${a} 0) (unit 1) (in_bom no) (on_board yes) (dnp no) (uuid ${Q(u())}) ${prop("Reference",ref,t.at,"middle",true)} ${prop("Value",t.net,p,"middle")} ${prop("Footprint","",t.at,"middle",true)} ${prop("Datasheet","",t.at,"middle",true)} (pin "1" (uuid ${Q(u())})) ${inst("power:"+t.net,ref,1)})`)}
   else if(t.kind==="flag"){let ref=this.powerReference().replace("#PWR","#FLG"),p=[t.at[0],t.at[1]-3];out.push(`(symbol (lib_id ${Q("power:PWR_FLAG")}) (at ${a} 0) (unit 1) (in_bom no) (on_board yes) (dnp no) (uuid ${Q(u())}) ${prop("Reference",ref,t.at,"middle",true)} ${prop("Value","PWR_FLAG",p,"middle")} ${prop("Footprint","",t.at,"middle",true)} ${prop("Datasheet","",t.at,"middle",true)} (pin "1" (uuid ${Q(u())})) ${inst("power:PWR_FLAG",ref,1)})`)}
   else if(t.kind==="local")out.push(`(label ${Q(t.net)} (at ${a} 0) ${effect(1.0,left?"right bottom":"left bottom")} (uuid ${Q(u())}))`);
   else if(t.kind==="port")out.push(`(hierarchical_label ${Q(t.net)} (shape ${Object.hasOwn(portDirections,t.net)?portDirections[t.net]:"bidirectional"}) (at ${a} ${left?0:180}) ${effect(1.0,left?"right":"left")} (uuid ${Q(u())}))`);
   else out.push(`(global_label ${Q(t.net)} (shape passive) (at ${a} ${left?0:180}) ${effect(1.0,left?"right":"left")} (uuid ${Q(u())}) (property "Intersheetrefs" "\${INTERSHEET_REFS}" (at ${a} 0) (hide yes) ${effect(1)}))`)}
  const directive=d=>{
   const fields=d.classes.map((name,i)=>`(property "Net Class" ${Q(name)} (at ${pt([d.anchor[0]+.5,d.anchor[1]-2-i])} 0) ${effect(1.27,"left")})`).join(" ");
   return `(directive_label "" (shape round) (length ${mm(1.5)}) (at ${pt(d.anchor)} 90) (fields_autoplaced yes) ${effect()} ${fields} (uuid ${Q(u())}))`;
  };
  for(const d of this.ruleAreas){
   const corners=[d.a,[d.b[0],d.a[1]],d.b,[d.a[0],d.b[1]],d.a];
   out.push(`(rule_area (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no) (polyline (pts ${corners.map(p=>`(xy ${pt(p)})`).join(" ")}) (stroke (width 0) (type dash)) (fill (type none)) (uuid ${Q(u())})))`,directive(d));
  }
  for(const d of this.directives)out.push(directive(d));
  for(const b of this.blocks){out.push(`(rectangle (start ${pt(b.a)}) (end ${pt(b.b)}) (stroke (width 0.15) (type dash)) (fill (type none)) (uuid ${Q(u())}))`);out.push(`(text ${Q(b.title)} (at ${pt([b.a[0]+2,b.a[1]+b.titleOffset])} 0) ${effect(1.5,"left")} (uuid ${Q(u())}))`)}
  for(const n of this.notes)for(const r of noteRows(n))out.push(`(text ${Q(r.text)} (exclude_from_sim no) (at ${pt(r.at)} 0) ${effect(n.size,n.anchor==="start"?"left":n.anchor==="end"?"right":"")} (uuid ${Q(u())}))`);
  out.push("(embedded_fonts no))");return out.join("\n")+"\n"
 }
 svg(render,{crop="sheet",draft=false}={}){
  // Drafts are explicitly non-qualifying; they can show incomplete placement.
  if(!draft)this.validate();
  const edges=draft?this.segments:this.edges;
  // A preview may show branches before validation; never infer a junction
  // at a bare interior crossing, and never mark unlike-net branches joined.
  const draftSites=new Map(edges.flatMap(w=>[[key(w.a),w.a],[key(w.b),w.b]]));
  const draftJunctions=()=>[...draftSites.values()].filter(p=>{
   const incident=edges.filter(w=>on(p,w.a,w.b)),nets=new Set(incident.map(w=>w.net));
   const arms=new Set(incident.flatMap(w=>[w.a,w.b].filter(q=>!eq(p,q)).map(q=>{const d=q.map((v,i)=>v-p[i]);return key(d.map(Math.sign));})));
   return nets.size===1&&arms.size>=3;
  });
  const junctions=draft?[...new Map([...draftJunctions(),...this.explicitJunctions.map(j=>j.at)].map(p=>[key(p),p])).values()]:this.junctions;
  if(!["sheet","content"].includes(crop))throw Error("unknown schematic SVG crop");
  // Content crop preserves the actual drawing scale and native coordinates;
  // only the preview viewport/title are repositioned for readable review.
  const G=1.27,points=[...(crop==="sheet"?[[0,0],[5+this.title.length*2.5/G*.7,6]]:[]),...this.blocks.flatMap(b=>[b.a,b.b]),...this.pins.map(p=>p.at),...edges.flatMap(e=>[e.a,e.b])],renders=new Map();
  const textBounds=(p,text,size,anchor="middle")=>{let width=String(text).length*size/G*.8,height=size/G;points.push([p[0]-(anchor==="end"?width:anchor==="middle"?width/2:0),p[1]-height],[p[0]+(anchor==="start"?width:anchor==="middle"?width/2:0),p[1]+height])};
  for(const s of this.symbols.values()){const r=render(s.obj,{unit:s.c.unit,style:s.style,padding:0,showFields:false});renders.set(s.id,r);const [a,b,c,d]=r.bounds;for(const p of [[a,b],[a,d],[c,b],[c,d]]){let local=[p[0]/G*(s.mirror==="y"?-1:1),p[1]/G*(s.mirror==="x"?-1:1)];points.push(add(s.pos,rotate(local,s.angle)))}for(const [n,f] of Object.entries(s.fields))textBounds(f.at,n==="Reference"?s.c.ref:s.c.value,1.27,f.anchor)}
  for(const t of this.terminals){const [x,y]=t.at;points.push([x,y]);if(t.kind==="power"){textBounds([x,y+(t.net==="GND"?3:-3)],t.net,1.1);points.push([x-1,y-3],[x+1,y+3])}else {const d=t.side==="L"?-1:1;points.push([x+d*Math.max(3.2,t.net.length*.8+2.2),y-1],[x,y+1])}}
  for(const d of [...this.ruleAreas,...this.directives]){
   if(d.a)points.push(d.a,d.b);
   d.classes.forEach((name,i)=>textBounds([d.anchor[0]+.5,d.anchor[1]-2-i],name,1.27,"start"));
  }
  for(const n of this.notes)points.push(...noteBounds(n));
  for(const b of this.blocks)textBounds([b.a[0]+2,b.a[1]+b.titleOffset],b.title,1.5,"start");
  const measured=geometryBounds(this).bounds;if(measured)points.push(measured.slice(0,2),measured.slice(2));
  if(!points.length)points.push([0,0],[10,10]);
  const x0=Math.floor(Math.min(...points.map(p=>p[0])))-2,y0=Math.floor(Math.min(...points.map(p=>p[1])))-2;
  const minX=crop==="content"?x0:Math.min(0,x0),minY=crop==="content"?y0-6:Math.min(0,y0),titleAt=crop==="content"?[minX+2,minY+2]:[5,4],w=Math.max(Math.ceil(Math.max(...points.map(p=>p[0])))+4-minX,titleAt[0]-minX+Math.ceil((this.title.length+(draft?8:0))*2.5/G*.8)+2),h=Math.ceil(Math.max(...points.map(p=>p[1])))+4-minY;
  const txt=(p,s,size=1.27,anchor="middle",color="#243349",weight="400")=>`<text x="${mm(p[0])}" y="${mm(p[1])}" font-family="Arial,sans-serif" font-size="${size}" text-anchor="${anchor}" dominant-baseline="central" fill="${color}" font-weight="${weight}">${esc(s)}</text>`;
  const line=(a,b,width=DRAWING.default_wire_thickness*.0254,color="#087955")=>`<line x1="${mm(a[0])}" y1="${mm(a[1])}" x2="${mm(b[0])}" y2="${mm(b[1])}" stroke="${color}" stroke-width="${width}" stroke-linecap="round"/>`;
  let o=[`<svg xmlns="http://www.w3.org/2000/svg" viewBox="${mm(minX)} ${mm(minY)} ${mm(w)} ${mm(h)}" width="${w*8}" height="${h*8}"><rect x="${mm(minX)}" y="${mm(minY)}" width="${mm(w)}" height="${mm(h)}" fill="white"/>`,txt(titleAt,draft?this.title+" [draft]":this.title,2.5,"start","#12344c","600")];
  for(const b of this.blocks)o.push(`<rect x="${mm(b.a[0])}" y="${mm(b.a[1])}" width="${mm(b.b[0]-b.a[0])}" height="${mm(b.b[1]-b.a[1])}" fill="none" stroke="#9da8b0" stroke-width=".15" stroke-dasharray="1.5 1"/>`,txt([b.a[0]+2,b.a[1]+b.titleOffset],b.title,1.5,"start","#465969","600"));
  for(const d of this.ruleAreas)o.push(`<rect x="${mm(d.a[0])}" y="${mm(d.a[1])}" width="${mm(d.b[0]-d.a[0])}" height="${mm(d.b[1]-d.a[1])}" fill="none" stroke="#b45343" stroke-width=".1524" stroke-dasharray="1.5 1"/>`);
  for(const d of [...this.ruleAreas,...this.directives]){
   const [x,y]=d.anchor;
   o.push(line([x,y],[x,y-1.5],.1524,"#555"),`<circle cx="${mm(x)}" cy="${mm(y-1.5)}" r=".38" fill="white" stroke="#555" stroke-width=".1524"/>`);
   d.classes.forEach((name,i)=>o.push(txt([x+.5,y-2-i],name,1.27,"start","#7651a3")));
  }
  for(const s of edges)o.push(line(s.a,s.b));
  for(const s of this.symbols.values()){let r=renders.get(s.id),[a,b,c,d]=r.bounds;let nested=r.svg.replace(/<rect [^>]*fill="#ffffff"\/>/,"").replace("<svg ",`<svg x="${a}" y="${b}" width="${c-a}" height="${d-b}" `);
   if(s.angle||s.mirror)nested=nested.replace(/<text transform="translate\(([^)]*)\) rotate\((-?[\d.]+)\)" text-anchor="(start|end|middle)"/g,(all,t,angle,anchor)=>{if(!s.mirror){let total=((Number(angle)+s.angle)%360+360)%360;if(total>90&&total<=270)return `<text transform="translate(${t}) rotate(${Number(angle)+180})" text-anchor="${anchor==="start"?"end":anchor==="end"?"start":anchor}"`;return all}const sx=s.mirror==="y"?-1:1,sy=s.mirror==="x"?-1:1;const rad=Number(angle)*Math.PI/180;let screen=Math.atan2(sy*Math.sin(rad),sx*Math.cos(rad))*180/Math.PI+s.angle;let flip=((screen%360+360)%360)>90&&((screen%360+360)%360)<=270;return `<text transform="translate(${t}) scale(${sx} ${sy}) rotate(${screen-s.angle+(flip?180:0)})" text-anchor="${flip?(anchor==="start"?"end":anchor==="end"?"start":anchor):anchor}"`});
   o.push(`<g transform="translate(${mm(s.pos[0])} ${mm(s.pos[1])}) rotate(${s.angle})${s.mirror?` scale(${s.mirror==="y"?-1:1} ${s.mirror==="x"?-1:1})`:""}">${nested}</g>`);for(const [n,f] of Object.entries(s.fields))o.push(txt(f.at,n==="Reference"?s.c.ref:s.c.value,1.27,f.anchor))}
  for(const p of junctions)o.push(`<circle cx="${mm(p[0])}" cy="${mm(p[1])}" r="${DRAWING.default_junction_size*.0254/2}" fill="#087955"/>`);
  for(const p of this.markers){o.push(line(add(p,[-.45,-.45]),add(p,[.45,.45]),.19,"#1764a2"),line(add(p,[-.45,.45]),add(p,[.45,-.45]),.19,"#1764a2"))}
  for(const t of this.terminals){let [x,y]=t.at;if(t.kind==="power"){if(t.net==="GND"){o.push(line([x,y],[x,y+1]),`<path d="M ${mm(x-1)} ${mm(y+1)} L ${mm(x+1)} ${mm(y+1)} L ${mm(x)} ${mm(y+2)} Z" stroke="#873c25" stroke-width=".2" fill="none"/>`,txt([x,y+3],t.net,1.0,"middle","#873c25"))}else o.push(line([x,y],[x,y-2]),line([x-.6,y-1],[x,y-2]),line([x+.6,y-1],[x,y-2]),txt([x,y-3],t.net,1.1,"middle","#873c25"))}
   else if(t.kind==="flag")o.push(line([x,y],[x,y-1.5]),`<path d="M ${mm(x)} ${mm(y-1.5)} L ${mm(x-1)} ${mm(y-2.25)} L ${mm(x)} ${mm(y-3)} L ${mm(x+1)} ${mm(y-2.25)} Z" stroke="#873c25" stroke-width=".2" fill="none"/>`,txt([x,y-3.8],"PWR_FLAG",0.9,"middle","#873c25"));
   else if(t.kind==="local")o.push(txt([x+(t.side==="L"?-.2:.2),y-.8],t.net,1.12,t.side==="L"?"end":"start","#16584b"));else {const d=t.side==="L"?-1:1,w=Math.max(3.2,t.net.length*.59+2.2),h=.78,c=t.kind==="port"?"#7b425c":"#873c25",poly=[[x,y],[x+d*.8,y-h],[x+d*(w-.65),y-h],[x+d*w,y],[x+d*(w-.65),y+h],[x+d*.8,y+h]];o.push(`<polygon points="${poly.map(p=>p.map(mm).join(",")).join(" ")}" fill="white" stroke="${c}" stroke-width=".15"/>`,txt([x+d*w/2,y],t.net,1.0,"middle",c))}}
  for(const n of this.notes)for(const r of noteRows(n))o.push(txt(r.at,r.text,n.size,n.anchor,"#465969"));
  return o.join("\n")+"\n</svg>\n"
 }
}
const projectFiles=(files,project,{netClasses=null,netClassPatterns=[]}={})=>{
 const rootName=project+".kicad_sch",root=files[rootName];
 if(typeof root!=="string")throw Error("missing project root "+rootName);
 const embedded=new Map();
 for(const [name,text] of Object.entries(files)){
  if(!name.endsWith(".kicad_sch"))continue;
  const libNode=topNodes(text).find(n=>tag(n)==="lib_symbols");
  if(!libNode)continue;
  for(const d of topNodes(libNode)){
   if(tag(d)!=="symbol")continue;
   const id=d.match(/^\(symbol\s+"([^"]+)"/)?.[1];
   if(!id||!id.includes(":"))continue;
   const prior=embedded.get(id);
   if(prior&&prior!==d)throw Error("conflicting embedded symbol "+id);
   if(!prior)embedded.set(id,d);
  }
 }
 if(!embedded.size)throw Error("no embedded symbols for "+project);
 const byNick=new Map();
 for(const [id,d] of embedded){const i=id.indexOf(":"),nick=id.slice(0,i),name=id.slice(i+1);if(!/^[A-Za-z0-9_.-]+$/.test(nick)||!name)throw Error("unsupported library name "+id);if(!byNick.has(nick))byNick.set(nick,[]);byNick.get(nick).push([name,d])}
 const out={},nicks=[...byNick.keys()].sort();
 for(const nick of nicks){const symbols=byNick.get(nick).sort(([a],[b])=>a<b?-1:a>b?1:0).map(([name,d])=>d.replace(/^\(symbol\s+"[^"]*"/,`(symbol ${Q(name)}`));out[`libraries/symbols/${nick}.kicad_sym`]=`(kicad_symbol_lib (version 20231120) (generator "kicad_scene_author")\n${symbols.join("\n")}\n)\n`}
 out["sym-lib-table"]=`(sym_lib_table\n${nicks.map(n=>`  (lib (name ${Q(n)})(type "KiCad")(uri ${Q("${KIPRJMOD}/libraries/symbols/"+n+".kicad_sym")})(options "")(descr "Generated symbol cache"))`).join("\n")}\n)\n`;
 const rootUuid=root.match(/\(uuid "([^"]+)"\)/)?.[1];
 if(!rootUuid)throw Error("missing project root uuid");
 const usedClasses=new Set();
 for(const [name,text] of Object.entries(files))if(name.endsWith(".kicad_sch"))for(const n of topNodes(text))if(tag(n)==="directive_label"){
  for(const prop of topNodes(n))if(tag(prop)==="property"){
   const m=prop.match(/^\(property\s+"Net Class"\s+("(?:\\.|[^"\\])*")/);
   if(m)usedClasses.add(JSON.parse(m[1]));
  }
 }
 const settings=netClasses===null?null:nativeNetSettings(netClasses,netClassPatterns);
 if(usedClasses.size&&(!settings||[...usedClasses].some(name=>!settings.classes.some(c=>c.name===name))))throw Error("schematic directive refers to undefined net class");
 if(netClasses===null&&netClassPatterns.length)throw Error("net class patterns require definitions");
 out[project+".kicad_pro"]=JSON.stringify({...(settings?{net_settings:settings}:{}),meta:{filename:project+".kicad_pro",version:1},schematic:{drawing:{...DRAWING},top_level_sheets:[{filename:rootName,name:project,uuid:rootUuid}]},sheets:[],text_variables:{}},null,2)+"\n";
 return out
};
return {Sheet,uuidFactory,topNodes,tag,mm,pt,effect,Q,esc,paperSize,pageLayout,stockPower,projectFiles}
})();
