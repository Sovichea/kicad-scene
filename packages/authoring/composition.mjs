// Deterministic local drawing assistance. All coordinates here use the Sheet
// 50 mil grid; text candidates use quarter-grid steps. The renderer supplies
// conservative primitive bounds; field/pin/label text uses measured KiCad
// stroke-font metrics. These envelopes are not exact stroke intersections. Electrical topology is never changed by these helpers.
import {measureSymbolGeometry} from '../renderer/dist/index.js';
import {nativeTextBounds} from './text-metrics.mjs';
import {pointOnSegment,segmentInRect,interiorCrossing} from './wire-geometry.mjs';

const G=1.27, snap=n=>Math.round(n*4)/4, eq=(a,b)=>a.every((v,i)=>v===b[i]),
    rot=(p,a)=>({0:p,90:[-p[1],p[0]],180:[-p[0],-p[1]],270:[p[1],-p[0]]})[a],
    dot=(a,b)=>a[0]*b[0]+a[1]*b[1], sub=(a,b)=>a.map((v,i)=>v-b[i]),
    bounds=ps=>[Math.min(...ps.map(p=>p[0])),Math.min(...ps.map(p=>p[1])),Math.max(...ps.map(p=>p[0])),Math.max(...ps.map(p=>p[1]))],
    union=bs=>bounds(bs.flatMap(b=>[b.slice(0,2),b.slice(2)])),
    expand=(b,n)=>[b[0]-n,b[1]-n,b[2]+n,b[3]+n],
    overlap=(a,b,eps=.025)=>Math.min(a[2],b[2])-Math.max(a[0],b[0])>eps&&Math.min(a[3],b[3])-Math.max(a[1],b[1])>eps,
    inside=(a,b)=>a[0]>=b[0]&&a[1]>=b[1]&&a[2]<=b[2]&&a[3]<=b[3],
    wireHits=(w,b)=>segmentInRect(w.a,w.b,b.slice(0,2),b.slice(2),{open:true});
const boxId=(kind,owner,box,extra={})=>({kind,owner,box,...extra});
function textBox(at,text,size=1.27,anchor='middle',options={}) {
 return nativeTextBounds(text,at.map(v=>v*G),{size,anchor,...options}).map(v=>v/G);
}
// Reproduce native field justification after the serializer's upright-field
// angle normalization. The preview and native text remain horizontally readable.
const nativeFieldAnchor=(s,anchor)=>[180,270].includes(s.angle)?(anchor==='start'?'end':anchor==='end'?'start':anchor):anchor;
const fieldBox=(s,at,text,anchor)=>union([textBox(at,text,1.27,anchor),textBox(at,text,1.27,nativeFieldAnchor(s,anchor))]);
const get=(nodes,k)=>nodes?.find(n=>Array.isArray(n)&&n[0]===k),flag=(nodes,k)=>{const n=get(nodes,k);return !!n&&!['no','false','0'].includes(String(n[1]));};
function pinTextItems(s){
 const attr=s.obj.geometry.attributes??[],names=get(attr,'pin_names'),numbers=get(attr,'pin_numbers'),offset=Number(get(names,'offset')?.[1]??.508)/G,items=[];
 const selected=s.obj.geometry.groups.filter(g=>[0,s.c.unit].includes(g.unit)&&[0,s.style].includes(g.style));
 for(const p of selected.flatMap(g=>g.pins)){
  const placed=s.pins.get(p.number);if(p.hidden||!placed||!p.length_mm)continue;
  const u=placed.out.map(x=>-x),start=placed.at,end=start.map((v,i)=>v+u[i]*p.length_mm/G),horizontal=u[0]!==0,angle=horizontal?0:90;
  const put=(kind,text,at,anchor)=>{
   const effects=get(get(p.attributes,kind),'effects'),font=get(effects,'font'),size=Number(get(font,'size')?.[1]??1.27);if(!text||size<=0||flag(effects,'hide'))return;
   items.push(boxId('pin-text',s.id,textBox(at,text,size,anchor,{angle,bold:flag(font,'bold'),italic:flag(font,'italic')}),{id:`${s.id}:pin:${p.number}:${kind}`,pin:p.number,text}));
  };
  if(!flag(names,'hide')&&p.name&&p.name!=='~')put('name',p.name,end.map((v,i)=>v+u[i]*offset),(horizontal?u[0]>0:u[1]>0)?'start':'end');
  if(!flag(numbers,'hide')){const font=get(get(get(p.attributes,'number'),'effects'),'font'),size=Number(get(font,'size')?.[1]??1.27),gap=size/G*.95,mid=start.map((v,i)=>(v+end[i])/2);put('number',p.number,[mid[0]-(horizontal?0:gap),mid[1]-(horizontal?gap:0)],'middle');}
 }
 return items;
}
function transformBox(b,s) {
 const transform=p=>rot([p[0]/G*(s.mirror==='y'?-1:1),p[1]/G*(s.mirror==='x'?-1:1)],s.angle).map((v,i)=>v+s.pos[i]);
 return bounds([[b[0],b[1]],[b[0],b[3]],[b[2],b[1]],[b[2],b[3]]].map(transform));
}
const measurementCache=new WeakMap();
function measure(s){
 let byUnit=measurementCache.get(s.obj);if(!byUnit){byUnit=new Map();measurementCache.set(s.obj,byUnit);}
 const key=`${s.c.unit}:${s.style}`;if(!byUnit.has(key))byUnit.set(key,measureSymbolGeometry(s.obj,{unit:s.c.unit,style:s.style}));
 return byUnit.get(key);
}
function physicalItems(s){
 const m=measure(s);return m.items.filter(q=>q.kind!=='text').map((q,i)=>boxId(q.kind,s.id,transformBox(q.bounds,s),{id:`${s.id}:${q.kind}:${i}`,pin:q.pin}));
}
export function placementConflicts(sheet,candidate,layout){
 const shapes=physicalItems(candidate),others=[...sheet.symbols.values()].flatMap(physicalItems);
 if(!shapes.some(q=>q.kind==='body'))return true;
 return shapes.some(q=>!pageOK(sheet,q.box,layout)||others.some(b=>overlap(q.box,b.box))||sheet.segments.some(w=>wireHits(w,q.box)));
}
function geometry(sheet,{titles=true}={}) {
 const items=[],warnings=[];
 for(const s of sheet.symbols.values()) {
  const m=measure(s);
  warnings.push(...m.warnings.map(reason=>({symbol:s.id,reason})));
  const shapes=physicalItems(s);
  // Overall body envelope helps placement; primitive envelopes are used
  // for line/body intersections. Neither includes the pin lines.
  items.push(...shapes);
  for(const [i,q] of m.items.entries())if(q.kind==='text'&&q.pin===undefined)items.push(boxId('pin-text',s.id,transformBox(q.bounds,s),{id:`${s.id}:graphic-text:${i}`,text:q.text}));
  items.push(...pinTextItems(s));
  if(!shapes.some(q=>q.kind==='body'))warnings.push({symbol:s.id,reason:'no visible body geometry'});
  for(const [name,f] of Object.entries(s.fields))items.push(boxId('field',s.id,fieldBox(s,f.at,name==='Reference'?s.c.ref:s.c.value,f.anchor),{id:`${s.id}:${name}`,text:name==='Reference'?s.c.ref:s.c.value}));
 }
 for(const [i,t] of sheet.terminals.entries()){
  const [x,y]=t.at,id=`terminal:${i}`,addText=(p,v,size,anchor)=>items.push(boxId('label',id,textBox(p,v,size,anchor),{id,text:v}));
  if(t.kind==='power'||t.kind==='flag'){
   const ground=t.kind==='power'&&t.net==='GND',flag=t.kind==='flag';
   items.push(boxId('terminal',id,ground?[x-1,y,x+1,y+2]:[x-1,y-(flag?3:2),x+1,y],{id,at:t.at,net:t.net,terminalKind:t.kind}));
   addText([x,y+(ground?3:flag?-3.8:-3)],flag?'PWR_FLAG':t.net,1.27,'middle');
  }else if(t.kind==='local')items.push(boxId('label',id,textBox(t.at,t.net,1,t.side==='L'?'end':'start',{mode:'label',vertical:'bottom'}),{id,text:t.net}));
  else {const d=t.side==='L'?-1:1,w=Math.max(3.2,t.net.length*.59+2.2);const box=textBox(t.at,t.net,1,d<0?'end':'start',{mode:'hier',axisOffset:1.15});items.push(boxId('terminal',id,union([[Math.min(x,x+d*w),y-.78,Math.max(x,x+d*w),y+.78],expand(box,.2)]),{id,at:t.at,net:t.net,terminalKind:t.kind}));items.push(boxId('label',id,box,{id,text:t.net}));}
 }
 for(const [i,n] of sheet.notes.entries())n.text.split('\n').forEach((t,j)=>{if(t.trim())items.push(boxId('note',`note:${i}`,textBox([n.at[0],n.at[1]+j*n.size/G*1.5],t,n.size,n.anchor,{mode:'free'}),{id:`note:${i}:${j}`,text:t,block:n.block}));});
 for(const [i,d] of [...sheet.ruleAreas,...sheet.directives].entries())d.classes.forEach((n,j)=>items.push(boxId('directive',`directive:${i}`,textBox([d.anchor[0]+.5,d.anchor[1]-2-j],n,1.27,'start'),{id:`directive:${i}:${j}`,text:n})));
 if(titles)for(const [i,b] of sheet.blocks.entries())items.push(boxId('title',`block:${i}`,textBox([b.a[0]+2,b.a[1]+b.titleOffset],b.title,1.5,'start',{mode:'free'}),{id:`block:${i}:title`,text:b.title}));
 for(const [i,p] of sheet.markers.entries())items.push(boxId('marker',`nc:${i}`,expand([...p,...p],.5),{id:`nc:${i}`}));
 const wires=sheet.segments.map((s,i)=>({...s,id:`wire:${i}`,box:expand(bounds([s.a,s.b]),.06)}));
 return {items,wires,warnings};
}
const serialName=n=>{const m=String(n).toUpperCase().match(/^(.*?)(?:^|[_/.-])(TXD?|RXD?)([0-9]*)(?=$|[_/.-])(.*)$/);return m?{role:m[2][0],family:m[1]+':'+m[3]+m[4]}:null;};
const serialPair=(a,b)=>{const x=serialName(a),y=serialName(b);return x&&y&&x.role!==y.role&&x.family===y.family;};
const diagonal=w=>w.a[0]!==w.b[0]&&w.a[1]!==w.b[1];
const short45=w=>Math.abs(w.b[0]-w.a[0])===Math.abs(w.b[1]-w.a[1])&&Math.abs(w.b[0]-w.a[0])<=4;
export function diagonalWiringFindings(sheet,wires=sheet.segments.map((w,i)=>({...w,id:`wire:${i}`}))){
 const result=[];
 const sites=[...sheet.pins.map(q=>q.at),...sheet.terminals.map(q=>q.at),...sheet.markers,...sheet.explicitJunctions.map(q=>q.at)];
 for(const w of wires.filter(diagonal)){
  const peers=wires.filter(v=>v!==w&&interiorCrossing(w.a,w.b,v.a,v.b));
  const v=peers[0],p=v&&interiorCrossing(w.a,w.b,v.a,v.b);
  const valid=short45(w)&&peers.length===1&&short45(v)&&eq(bounds([w.a,w.b]),bounds([v.a,v.b]))&&serialPair(w.net,v.net)&&
    !sites.some(q=>eq(q,p))&&!wires.some(q=>q!==w&&q!==v&&pointOnSegment(p,q.a,q.b));
  if(!valid)result.push({code:'DIAGONAL_WIRE',items:[w.id],net:w.net,bounds:bounds([w.a,w.b])});
 }
 return result;
}
function internalResistorValue(sheet,a,b){
 if(a.kind!=='field'||!a.id.endsWith(':Value')||a.owner!==b.owner||b.kind!=='body')return false;
 const s=sheet.symbols.get(a.owner);
 return s&&/(?:^|:)R(?:_Small)?$/.test(s.obj.id)&&[90,270].includes(s.angle)&&
   b.box[2]-b.box[0]>b.box[3]-b.box[1]&&inside(a.box,expand(b.box,-Math.max(0,(.157-.15)/G)));
}
const textKinds=new Set(['field','pin-text','note','label','title','directive']);
const borders=b=>[[b.a,[b.b[0],b.a[1]]],[[b.b[0],b.a[1]],b.b],[b.b,[b.a[0],b.b[1]]],[[b.a[0],b.b[1]],b.a]].map(([a,b])=>({a,b}));
const pageOK=(sheet,b,layout)=>layout.contains(b.slice(0,2),b.slice(2))&&!overlap(b,[...layout.titleBlock.a,...layout.titleBlock.b],0);

export function pinDirectionReport(sheet){
 const out=[];
 for(const p of sheet.pins){
  if(p.net===null||p.hidden||p.lengthMm===0)continue;
  const arms=sheet.segments.filter(w=>w.net===p.net&&pointOnSegment(p.at,w.a,w.b)).flatMap(w=>[w.a,w.b].filter(q=>!eq(q,p.at)).map(q=>sub(q,p.at)));
  if(!arms.length)continue; // connectivity validation independently detects this
  if(arms.some(v=>dot(v,p.out)<0))out.push({code:'PIN_BACKWARD',pin:`${p.id}.${p.number}`,at:p.at,outward:p.out,net:p.net});
  else if(!arms.some(v=>dot(v,p.out)>0&&dot(v,[-p.out[1],p.out[0]])===0))out.push({code:'PIN_NO_STRAIGHT_ESCAPE',pin:`${p.id}.${p.number}`,at:p.at,outward:p.out,net:p.net});
 }
 return out;
}

// Shared measured envelopes for planning, placement, and visual preflight.
export function geometryBounds(sheet){
 const {items,wires,warnings}=geometry(sheet);
 const boxes=[...items,...wires].map(x=>x.box).concat(sheet.blocks.map(b=>[...b.a,...b.b]),sheet.ruleAreas.map(b=>[...b.a,...b.b]));
 return {bounds:boxes.length?union(boxes):null,items:structuredClone(items),warnings:structuredClone(warnings)};
}
// Report-only. No automatic waivers or changes to electrical state.
export function readabilityReport(sheet,layout){
 const {items,wires,warnings}=geometry(sheet),findings=[],clearanceWarnings=[];
 const add=(code,a,b,extra={})=>findings.push({code,items:[a.id,b?.id].filter(Boolean),bounds:a.box,...extra});
 const texts=items.filter(a=>textKinds.has(a.kind));
 for(let i=0;i<texts.length;i++){
  const a=texts[i];
  for(const b of texts.slice(i+1)){
   if(a.kind==='pin-text'&&b.kind==='pin-text'&&a.owner===b.owner&&a.pin===b.pin)continue;
   if(overlap(a.box,b.box))add('TEXT_TEXT',a,b);
  }
  // Pin names within their own body are intentional; fields and notes are not.
  for(const b of items.filter(x=>['body','pin','terminal','marker'].includes(x.kind))){
   if(a.owner===b.owner&&((a.kind==='pin-text'&&b.kind==='body')||(a.kind==='pin-text'&&b.kind==='pin'&&a.pin===b.pin)||(a.kind==='label'&&b.kind==='terminal')))continue;
   if(internalResistorValue(sheet,a,b))continue;
   if(overlap(a.box,b.box))add('TEXT_GEOMETRY',a,b);
  }
  if(a.kind!=='pin-text')for(const w of wires)if(wireHits(w,a.box))add('TEXT_WIRE',a,w);
  for(const [i,b] of sheet.blocks.entries())if(borders(b).some(w=>wireHits(w,a.box)))add('TEXT_BLOCK_BORDER',a,{id:`block:${i}`});
  if(!pageOK(sheet,a.box,layout))add('TEXT_PAGE',a);
 }
 const bodies=items.filter(x=>x.kind==='body');
 for(let i=0;i<bodies.length;i++){
  const a=bodies[i];
  for(const b of bodies.slice(i+1))if(a.owner!==b.owner&&overlap(a.box,b.box))add('BODY_BODY',a,b);
  for(const w of wires)if(wireHits(w,a.box))add('WIRE_BODY',a,w);
 }
 // Terminals are visible graphics, not just electrically valid anchors.
 // Open-envelope intersection permits a wire to end at the anchor or run
 // along its boundary, but never through the interior (even on the same net).
 const terminals=items.filter(x=>x.kind==='terminal');
 const near=(a,b)=>Math.hypot(Math.max(a[0]-b[2],b[0]-a[2],0),Math.max(a[1]-b[3],b[1]-a[3],0));
 const clearance=(a,b,d=near(a.box,b.box),includeTouch=false)=>{
  if((includeTouch||d>0.025)&&d<1)clearanceWarnings.push({code:'VISUAL_CLEARANCE',items:[a.id,b.id],bounds:a.box,clearanceMm:Number((d*G).toFixed(3)),targetMm:G});
 };
 // Exact segment-to-rectangle distance, rather than the wire's bounding
 // box (which would falsely reject empty space beside a diagonal).
 const pointSegmentDistance=(p,w)=>{
  const v=sub(w.b,w.a),q=sub(p,w.a),n=dot(v,v);
  const t=n?Math.max(0,Math.min(1,dot(q,v)/n)):0;
  return Math.hypot(q[0]-t*v[0],q[1]-t*v[1]);
 };
 const wireDistance=(w,b)=>{
  if(segmentInRect(w.a,w.b,b.slice(0,2),b.slice(2)))return 0;
  const corners=[[b[0],b[1]],[b[0],b[3]],[b[2],b[1]],[b[2],b[3]]];
  const d=Math.min(near([...w.a,...w.a],b),near([...w.b,...w.b],b),...corners.map(p=>pointSegmentDistance(p,w)));
  return Math.max(0,d-.06); // 6 mil wire half-width, in 50 mil units
 };
 // Check the entire visible body against every nearby route, including its
 // own electrical nets and routes to another pin of the same component.
 // An actual zero-length pin contact is the only body/contact exception.
 for(const a of bodies)for(const w of wires){
  if(wireHits(w,a.box))continue; // existing blocking WIRE_BODY
  if(!segmentInRect(w.a,w.b,expand(a.box,1.06).slice(0,2),expand(a.box,1.06).slice(2)))continue;
  const contact=sheet.pins.some(p=>p.id===a.owner&&p.net===w.net&&!p.hidden&&p.lengthMm===0&&pointOnSegment(p.at,w.a,w.b)&&inside([...p.at,...p.at],a.box));
  // Native pin lengths can be shorter than one grid. Exempt only
  // the directly attached straight outward segment, never nearby same-net jogs.
  const escape=sheet.pins.some(p=>p.id===a.owner&&p.net===w.net&&!p.hidden&&p.lengthMm>0&&
   [w.a,w.b].some((q,i)=>eq(q,p.at)&&dot(sub([w.b,w.a][i],q),p.out)>0&&dot(sub([w.b,w.a][i],q),[-p.out[1],p.out[0]])===0));
  if(!contact&&!escape)clearance(a,w,wireDistance(w,a.box),true);
 }
 // Fields are visible parts of the connected symbol too; their net's
 // wiring must leave room for them. Ordinary net labels are excluded here
 // because their intentional placement immediately beside a wire is normal.
 for(const a of texts.filter(x=>x.kind==='field'))for(const w of wires){
  if(!wireHits(w,a.box)&&segmentInRect(w.a,w.b,expand(a.box,1.06).slice(0,2),expand(a.box,1.06).slice(2)))clearance(a,w,wireDistance(w,a.box),true);
 }
 for(let i=0;i<terminals.length;i++){
  const a=terminals[i];
  for(const b of terminals.slice(i+1)){
   if(overlap(a.box,b.box))add('TERMINAL_TERMINAL',a,b);
   else clearance(a,b);
  }
  for(const b of items.filter(x=>['body','pin','marker'].includes(x.kind))){
   if(overlap(a.box,b.box))add(b.kind==='body'?'TERMINAL_BODY':b.kind==='pin'?'TERMINAL_PIN':'TERMINAL_MARKER',a,b);
   else if(b.kind==='body')clearance(a,b);
  }
  for(const w of wires){
   if(wireHits(w,a.box))add('WIRE_TERMINAL',a,w,{terminalNet:a.net,wireNet:w.net});
   else if(!(w.net===a.net&&pointOnSegment(a.at,w.a,w.b))&&segmentInRect(w.a,w.b,expand(a.box,1.06).slice(0,2),expand(a.box,1.06).slice(2)))clearance(a,w,wireDistance(w,a.box),true);
  }
  for(const [j,b] of sheet.blocks.entries())if(borders(b).some(w=>wireHits(w,a.box)))add('TERMINAL_BLOCK_BORDER',a,{id:`block:${j}`});
  if(!pageOK(sheet,a.box,layout))add('TERMINAL_PAGE',a);
 }
 // The one-grid visual gap is a review target, not an electrical rule:
 // associated pins, fields and deliberate wire junctions may be closer.
 for(let i=0;i<bodies.length;i++)for(const b of bodies.slice(i+1))if(bodies[i].owner!==b.owner&&!overlap(bodies[i].box,b.box))clearance(bodies[i],b);
 const blocks=sheet.blocks.map((b,i)=>({id:`block:${i}`,title:b.title,box:[...b.a,...b.b]}));
 // Half-grid minimum around actual functional frames, including a field
 // wholly outside the frame of its component. Check even a single block.
 for(const [i,b] of sheet.blocks.entries()){
  const frame=blocks[i],edges=borders(b);
  for(const a of items){
   if(a.kind==='title'&&a.owner===frame.id)continue;
   if(edges.some(w=>wireHits(w,expand(a.box,.5))))add('BLOCK_CLEARANCE',a,frame);
  }
  for(const w of wires){
   if(edges.some(e=>segmentInRect(w.a,w.b,expand(bounds([e.a,e.b]),.5).slice(0,2),expand(bounds([e.a,e.b]),.5).slice(2))))add('WIRE_BLOCK_CLEARANCE',w,frame);
  }
  for(const a of bodies.filter(a=>inside(a.box,expand(frame.box,-.5)))){
   const own=bodies.filter(q=>q.owner===a.owner);
   if(!own.every(q=>inside(q.box,expand(frame.box,-.5))))continue;
   for(const f of texts.filter(t=>t.kind==='field'&&t.owner===a.owner))
    if(!inside(f.box,expand(frame.box,-.5))&&!findings.some(x=>x.code==='FIELD_OUTSIDE_BLOCK'&&x.items[0]===f.id&&x.items[1]===frame.id))add('FIELD_OUTSIDE_BLOCK',f,frame);
  }
 }
 for(let i=0;i<blocks.length;i++)for(const b of blocks.slice(i+1))if(overlap(blocks[i].box,b.box))add('BLOCK_OVERLAP',blocks[i],b);
 for(const f of pinDirectionReport(sheet))findings.push(f);
 findings.push(...diagonalWiringFindings(sheet,wires));
 return {schema:'kicad-scene-schematic-readability/1',sheet:sheet.id,units:'50 mil grid',status:findings.length||warnings.length||clearanceWarnings.length?'review':'clear-estimate',findings,warnings,clearanceWarnings,coverage:'primitive envelopes and measured native font metrics; native lint and rendered review required'};
}

// Try compact aligned reference/value pairs near the visible body, avoiding
// all currently placed geometry and wires. Explicit fields are never moved
// unless the caller requests overwrite. A failed search leaves the pair intact.
export function autoFields(sheet,layout,{refs=null,overwrite=false,maxOffset=8}={}){
 if(!Number.isInteger(maxOffset)||maxOffset<1||maxOffset>32)throw Error('maxOffset must be 1..32 grid units');
 const selected=refs===null?[...sheet.symbols.values()]:refs.map(ref=>{const id=Array.isArray(ref)?`${ref[0]}:${ref[1]??1}`:`${ref}:1`;const s=sheet.symbols.get(id);if(!s)throw Error('unknown symbol '+id);return s;});
 const placed=[],unresolved=[],preserved=[];
 for(const s of selected){
  if(!overwrite&&Object.keys(s.fields).length){preserved.push(s.id);if(!s.fields.Reference||!s.fields.Value)unresolved.push({symbol:s.id,reason:'partial explicit field pair; use overwrite or finish manually'});continue;}
  const {items,wires}=geometry(sheet),body=items.filter(x=>x.owner===s.id&&x.kind==='body');
  if(!body.length){unresolved.push({symbol:s.id,reason:'no visible body bounds'});continue;}
  const b=union(body.map(x=>x.box)),cx=(b[0]+b[2])/2,cy=(b[1]+b[3])/2;
  const preferred=b[2]-b[0]>=b[3]-b[1]?['top','bottom','right','left']:['right','left','top','bottom'];
  const blockers=items.filter(x=>!(x.owner===s.id&&x.kind==='field'));
  let found=null;
  search:for(let step=0;step<=maxOffset*4;step++)for(const side of preferred)for(const shift of [0,-.5,.5,-1,1,-2,2,-3,3]){
   const gap=.75+step/4;let x=cx,y=cy-.75,anchor='middle';
   if(side==='top') {y=b[1]-gap-1.5;x+=shift;}
   if(side==='bottom'){y=b[3]+gap;x+=shift;}
   if(side==='right'){x=b[2]+gap;y+=shift;anchor='start';}
   if(side==='left'){x=b[0]-gap;y+=shift;anchor='end';}
   const a=[snap(x),snap(y)],v=[snap(x),snap(y+1.5)];
   const boxes=[fieldBox(s,a,s.c.ref,anchor),fieldBox(s,v,s.c.value,anchor)];
   if(boxes.some(b=>!pageOK(sheet,b,layout)||blockers.some(q=>overlap(expand(b,.15),q.box))||wires.some(w=>wireHits(w,expand(b,.15)))||sheet.blocks.some(k=>borders(k).some(w=>wireHits(w,expand(b,.15))))))continue;
   found={a,v,anchor};break search;
  }
  if(!found){unresolved.push({symbol:s.id,reason:'no collision-free field pair within search radius'});continue;}
  sheet.placeField(s.c.ref,'Reference',found.a,found.anchor,s.c.unit).placeField(s.c.ref,'Value',found.v,found.anchor,s.c.unit);placed.push({symbol:s.id,reference:found.a,value:found.v,anchor:found.anchor});
 }
 return {placed,preserved,unresolved};
}

// Shrink a manually allocated block around its contained geometry. Crossing
// contents and explicit notes outside the old frame require manual resolution.
// Nothing moves except the frame and its title.
export function fitBlock(sheet,title,layout,{padding=2}={}){
 if(!Number.isInteger(padding)||padding<1||padding>16)throw Error('padding must be 1..16 grid units');
 const matches=sheet.blocks.filter(b=>b.title===title);if(matches.length!==1)throw Error('unknown or ambiguous block '+title);
 const b=matches[0],old=[...b.a,...b.b],{items,wires}=geometry(sheet,{titles:false});
 const all=[...items,...wires],members=all.filter(x=>inside(x.box,old));
 if(all.some(x=>!inside(x.box,old)&&overlap(x.box,old,0)))throw Error('block has crossing geometry; resolve before fitting '+title);
 if(items.some(x=>x.block===title&&!inside(x.box,old)))throw Error('assigned note outside block '+title);
 if(!members.length)throw Error('empty block '+title);
 const bb=union(members.map(x=>x.box)),a=[Math.floor(bb[0]-padding),Math.floor(bb[1]-padding-b.titleOffset-1)],end=[Math.ceil(bb[2]+padding),Math.ceil(bb[3]+padding)];
 end[0]=Math.max(end[0],Math.ceil(textBox([a[0]+2,a[1]+b.titleOffset],title,1.5,'start',{mode:'free'})[2]+padding));
 const next=[...a,...end];
 if(!pageOK(sheet,next,layout)||sheet.blocks.some(q=>q!==b&&overlap(next,[...q.a,...q.b],0))||all.some(q=>!members.includes(q)&&overlap(next,q.box,0)))throw Error('fitted frame conflicts with page, adjacent block or external geometry '+title);
 b.a=a;b.b=end;return {title,before:old,after:next,areaBefore:(old[2]-old[0])*(old[3]-old[1]),areaAfter:(end[0]-a[0])*(end[1]-a[1])};
}
