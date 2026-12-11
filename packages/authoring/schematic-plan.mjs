// Agent-facing planning API. One geometry model, no independent layout engine.
// All electrical positions and relative offsets use the 50 mil grid.
import {createHash} from 'node:crypto';
import {Sheet, pageLayout} from './schematic.mjs';
import {geometryBounds} from './composition.mjs';
import {renderLibraryObject} from '../renderer/dist/index.js';
import {pointOnSegment} from './wire-geometry.mjs';

const SCHEMA='kicad-scene-schematic-plan/1';
const copy=structuredClone;
const canonical=x=>Array.isArray(x)?x.map(canonical):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,canonical(x[k])])):x;
const digest=x=>createHash('sha256').update(JSON.stringify(canonical(x))??'undefined').digest('hex');
const id=p=>`${p.ref}:${p.unit}`;
const equal=(a,b)=>a[0]===b[0]&&a[1]===b[1];
const add=(a,b)=>a.map((v,i)=>v+b[i]);
const sub=(a,b)=>a.map((v,i)=>v-b[i]);
const mul=(a,n)=>a.map(v=>v*n);
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1];
const grid=p=>{if(!Array.isArray(p)||p.length!==2||p.some(v=>!Number.isInteger(v)))throw Error('expected integer 50 mil grid point');return p;};
const lookup=(s,ref,unit)=>{const item=s.symbols.get(`${ref}:${unit}`);if(!item)throw Error(`unknown placed symbol ${ref}:${unit}`);return item;};
const partDigest=(s,p)=>digest({part:p,object:s.objects[p.k],definition:s.definitions[s.objects[p.k]?.id]});
const directions={left:[-1,0],right:[1,0],up:[0,-1],down:[0,1]};
const findingSignature=f=>JSON.stringify([f.code,f.pin??null,(f.items??[]).filter(i=>!i.startsWith('wire:')).sort()]);
function introducesFindings(before,after){const counts=new Map();for(const f of before){const k=findingSignature(f);counts.set(k,(counts.get(k)??0)+1);}for(const f of after){const k=findingSignature(f),n=counts.get(k)??0;if(!n)return f;counts.set(k,n-1);}return null;}
const moveFields=(s,old,next)=>{for(const [name,f] of Object.entries(old.fields))s.placeField(old.c.ref,name,add(f.at,sub(next.pos,old.pos)),f.anchor,old.c.unit);};

export class SchematicPlan extends Sheet {
 constructor(options){
  if(typeof options.intentRevision!=='string'||!options.intentRevision||typeof options.catalogRevision!=='string'||!options.catalogRevision)throw Error('pinned intentRevision and catalogRevision required');
  super(options);this.intentRevision=options.intentRevision;this.catalogRevision=options.catalogRevision;
  if(new Set(this.parts.map(id)).size!==this.parts.length)throw Error('duplicate part unit');
  for(const p of this.parts)if(!this.objects[p.k]||!this.definitions[this.objects[p.k].id])throw Error(`unresolved catalog symbol ${id(p)}`);
 }
 _options(){return {id:this.id,title:this.title,paper:this.paper,parts:this.parts,objects:this.objects,definitions:this.definitions,rootId:this.rootId,sheetId:this.sheetId,fileId:this.fileId,project:this.project,ports:[...this.ports],uuid:this.uuid,powerReference:this.powerReference,layout:this.layout,intentRevision:this.intentRevision,catalogRevision:this.catalogRevision};}
 snapshot(){return copy({schema:SCHEMA,units:'50 mil grid',intentRevision:this.intentRevision,catalogRevision:this.catalogRevision,sheet:this.id,paper:this.paper,ports:[...this.ports].sort(),partDigests:Object.fromEntries(this.parts.map(p=>[id(p),partDigest(this,p)])),symbols:[...this.symbols.values()].map(s=>({ref:s.c.ref,unit:s.c.unit,at:s.pos,angle:s.angle,mirror:s.mirror,style:s.style,fields:s.fields})),segments:this.segments,terminals:this.terminals,markers:this.markers,blocks:this.blocks,notes:this.notes,junctions:this.explicitJunctions,ruleAreas:this.ruleAreas,directives:this.directives});}
 static fromSnapshot(options,record){
  const s=new SchematicPlan(options),expected=s.snapshot();
  for(const key of ['schema','units','intentRevision','catalogRevision','sheet','paper','ports','partDigests'])if(digest(record[key])!==digest(expected[key]))throw Error(`stale/incompatible plan ${key}`);
  s._append(record,[0,0]);return s;
 }
 _append(r,offset){
  const at=p=>add(p,offset);
  for(const p of r.symbols){this.placeSymbol(p.ref,...at(p.at),p.angle,p.unit,{mirror:p.mirror,style:p.style});for(const [name,f] of Object.entries(p.fields))this.placeField(p.ref,name,at(f.at),f.anchor,p.unit);}
  for(const w of r.segments)this.connect(w.net,at(w.a),at(w.b));
  for(const t of r.terminals){if(t.kind==='power')this.powerSymbol(t.net,at(t.at));else if(t.kind==='flag')this.powerFlag(t.net,at(t.at));else this.label(t.net,at(t.at),t.side,t.kind);}
  for(const p of r.markers){const pins=this.pins.filter(q=>equal(q.at,at(p))&&q.net===null);if(pins.length!==1)throw Error('ambiguous or invalid no-connect marker');const [ref,unit]=pins[0].id.split(':');this.noConnect(ref,pins[0].number,Number(unit));}
  for(const b of r.blocks)this.block(b.title,...at(b.a),...at(b.b),b.titleOffset);
  for(const n of r.notes)this.note(n.text,at(n.at),{size:n.size,anchor:n.anchor,block:n.block});
  for(const j of r.junctions)this.junction(j.net,at(j.at));
  for(const a of r.ruleAreas)this.ruleArea({bounds:[at(a.a),at(a.b)],netClass:a.classes,expected:a.expected,at:at(a.anchor)});
  for(const d of r.directives)this.netClassDirective(d.expected,at(d.anchor),d.classes);
 }
 _adopt(s){for(const k of ['symbols','pins','segments','terminals','markers','blocks','notes','explicitJunctions','ruleAreas','directives'])this[k]=s[k];delete this.edges;delete this.junctions;delete this.netClasses;return this;}
 // Independent block snapshots may contain a strict subset of the approved
 // sheet's parts. The lead owns the translation and interface integration.
 appendBlock(record,{offset=[0,0]}={}){
  grid(offset);const expected=this.snapshot();
  for(const k of ['schema','units','intentRevision','catalogRevision'])if(record[k]!==expected[k])throw Error(`incompatible block ${k}`);
  if(!record.partDigests||Object.entries(record.partDigests).some(([k,v])=>expected.partDigests[k]!==v)||record.symbols.some(s=>!Object.hasOwn(record.partDigests,id(s))))throw Error('block part identity mismatch');
  const candidate=SchematicPlan.fromSnapshot(this._options(),expected);candidate._append(record,offset);return this._adopt(candidate);
 }
 // Place an unplaced target with a requested pin endpoint relative to an
 // already placed anchor. No net selection or orientation is invented.
 alignPins(from,to,{direction='right',gap=2,angle=0,mirror=null,style=1}={}){
  if(!Object.hasOwn(directions,direction)||!Number.isInteger(gap)||gap<0)throw Error('invalid direction/gap');
  const a=this.pinRecord(...from),[ref,n,unit=1]=to,p=this.symbolPose(ref,0,0,angle,unit,{mirror,style}).pins.get(String(n));
  if(!p||a.hidden||p.hidden)throw Error('unknown/hidden pin');
  const pos=sub(add(a.at,mul(directions[direction],gap)),p.at);return this.placeSymbol(ref,...pos,angle,unit,{mirror,style});
 }
 placeRelative(ref,anchor,{offset,angle=0,unit=1,anchorUnit=1,mirror=null,style=1}={}){return this.placeSymbol(ref,...add(lookup(this,anchor,anchorUnit).pos,grid(offset)),angle,unit,{mirror,style});}
 // Stable anchored bank; the lead specifies poses and spacing, never nets.
 distribute(refs,{at,step,angle=0,unit=1}={}){
  grid(at);grid(step);if(!refs.length||new Set(refs).size!==refs.length||equal(step,[0,0]))throw Error('invalid bank');
  const c=SchematicPlan.fromSnapshot(this._options(),this.snapshot());refs.forEach((ref,i)=>c.placeSymbol(ref,...add(at,mul(step,i)),angle,unit));return this._adopt(c);
 }
 bounds(){return geometryBounds(this).bounds;}
 inspectGeometry(){const report=this.readabilityReport(),g=geometryBounds(this),layout=this.layout||pageLayout(this.paper);const missing=this.parts.filter(p=>!this.symbols.has(id(p))).map(id);const outOfPage=g.items.filter(q=>!layout.contains(q.box.slice(0,2),q.box.slice(2))||layout.overlaps(q.box.slice(0,2),q.box.slice(2),layout.titleBlock.a,layout.titleBlock.b)).map(q=>q.id);const missingFields=[...this.symbols.values()].flatMap(s=>['Reference','Value'].filter(n=>!s.fields[n]).map(n=>`${s.id}:${n}`));
  let electrical={status:'incomplete'};if(!missing.length&&!missingFields.length){try{this.validate();electrical={status:'validated-intent'};}catch(e){electrical={status:'review',reason:e.message};}}
  return {...report,status:missing.length||missingFields.length||outOfPage.length||electrical.status!=='validated-intent'?'review':report.status,planningOnly:true,bounds:g.bounds,unplaced:missing,outOfPage,missingFields,electrical};}
 renderSVG({crop='content',complete=false,diagnostics=false}={}){
  const svg=super.svg(renderLibraryObject,{crop,draft:!complete});if(!diagnostics)return svg;
  const findings=this.inspectGeometry().findings,boxes=geometryBounds(this).items,overlay=[];
  const outline=b=>{if(!Array.isArray(b)||b.length!==4||!b.every(Number.isFinite))return;const [x,y,w,h]=[b[0]*1.27,b[1]*1.27,Math.max(.4,(b[2]-b[0])*1.27),Math.max(.4,(b[3]-b[1])*1.27)];overlay.push(`<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="#dc2626" fill-opacity=".08" stroke="#dc2626" stroke-width=".18" stroke-dasharray=".8 .6"/>`);};
  for(const f of findings){if(f.bounds)outline(f.bounds);else if(f.at)outline([f.at[0]-.5,f.at[1]-.5,f.at[0]+.5,f.at[1]+.5]);for(const id of f.items??[]){const q=boxes.find(q=>q.id===id);if(q)outline(q.box);}}
  return svg.replace('</svg>\n',`<g id="planning-diagnostics" pointer-events="none">${overlay.join('')}</g></svg>\n`);
 }
 // No serialization until the caller explicitly materializes the reviewed
 // resolved model; fields and wire paths are not placed a second time.
 native(){throw Error('materialize the reviewed plan with toSheet() before native serialization');}
 toSheet(){const s=SchematicPlan.fromSnapshot(this._options(),this.snapshot());s.validate();const sheet=new Sheet(this._options());for(const k of ['symbols','pins','segments','terminals','markers','blocks','notes','explicitJunctions','ruleAreas','directives'])sheet[k]=s[k];sheet.validate();return sheet;}
 // Dry-run suggestions keep every label anchor and net unchanged. Only the
 // two orientations supported by the shared serializer are evaluated.
 suggestLabelOrientations(){
  const candidate=SchematicPlan.fromSnapshot(this._options(),this.snapshot()),changes=[];
  const score=()=>candidate.readabilityReport().findings.length;
  for(const [i,t] of candidate.terminals.entries())if(['local','global','port'].includes(t.kind)){const previous=candidate.readabilityReport().findings,before=previous.length,side=t.side;t.side=side==='L'?'R':'L';const after=score();if(after<before&&!introducesFindings(previous,candidate.readabilityReport().findings))changes.push({index:i,net:t.net,at:copy(t.at),from:side,to:t.side});else t.side=side;}
  return {changes,baseline:digest(this.snapshot()),findingsBefore:this.readabilityReport().findings.length,findingsAfter:score()};
 }
 applyLabelOrientations(proposal){if(proposal.baseline!==digest(this.snapshot()))throw Error('stale label orientation proposal');const actual=this.suggestLabelOrientations();if(digest(actual)!==digest(proposal))throw Error('modified label orientation proposal');for(const c of actual.changes)this.terminals[c.index].side=c.to;return this;}
 // Scoped connected move/rotate: complete local circuit, fixed stationary
 // nodes, single-arm pin connections. Fail closed for unsupported branches,
 // directives, coincident anchors, or any newly introduced blocking finding.
 move(ref,{dx=0,dy=0,angle,unit=1}={}){
  grid([dx,dy]);this.validate();const old=lookup(this,ref,unit),c=SchematicPlan.fromSnapshot(this._options(),this.snapshot());c.validate();
  const next=c.symbolPose(ref,...add(old.pos,[dx,dy]),angle??old.angle,unit,{mirror:old.mirror,style:old.style});
  const layout=this.layout||pageLayout(this.paper);if(!layout.contains(next.pos,next.pos)||[...next.pins.values()].some(q=>!layout.contains(q.at,q.at)))throw Error('connected move outside page');
  if(this.ruleAreas.length||this.directives.length)throw Error('connected move with net-class geometry unsupported');
  const mapped=new Map([...old.pins].map(([n,p])=>[p.at.join(','),{old:p,next:next.pins.get(n)}]));
  if(mapped.size!==old.pins.size||this.pins.some(p=>p.id!==old.id&&mapped.has(p.at.join(','))))throw Error('shared pin anchor; explicit route edit required');
  const edges=copy(c.edges),affected=new Map();
  for(const [key,m] of mapped){if(equal(m.old.at,m.next.at)&&equal(m.old.out,m.next.out))continue;
   if(this.explicitJunctions.some(j=>equal(j.at,m.old.at)))throw Error('shared junction anchor; explicit route edit required');
   const arms=edges.filter(w=>equal(w.a,m.old.at)||equal(w.b,m.old.at));
   if(m.old.net!==null&&arms.length!==1)throw Error('connected move requires a single wire arm per moved pin');
   if(arms.length){const w=arms[0];if(affected.has(w))throw Error('wire joins two moved pins');affected.set(w,m);}
  }
  c.symbols.set(old.id,next);c.pins=c.pins.filter(p=>p.id!==old.id).concat([...next.pins.values()]);moveFields(c,old,next);
  for(const t of c.terminals){const m=mapped.get(t.at.join(','));if(m)t.at=copy(m.next.at);}
  c.markers=c.markers.map(p=>copy(mapped.get(p.join(','))?.next.at??p));
  c.segments=edges.filter(w=>!affected.has(w));
  for(const [w,m] of affected){const far=equal(w.a,m.old.at)?w.b:w.a,p=m.next.at,out=m.next.out;
   if(equal(p,far))throw Error('move would collapse a wire onto a stationary anchor');
   const d=sub(far,p);if(dot(d,out)>0&&(d[0]===0||d[1]===0)&&dot(d,[-out[1],out[0]])===0){c.connect(w.net,p,far);continue;}
   const stub=add(p,out);const fixed=c.pins.find(q=>q.id!==old.id&&equal(q.at,far));const end=fixed?add(far,fixed.out):far;
   const elbow=out[0]?[end[0],stub[1]]:[stub[0],end[1]];c.connect(w.net,p,stub,elbow,end,far);
  }
  c.validate();const baseline=this.readabilityReport(),after=c.readabilityReport();
  // Wire IDs can change on splitting: compare exact finding code and non-wire
  // objects, allowing only previously present issues, not new collisions.
  const introduced=introducesFindings(baseline.findings,after.findings);if(introduced)throw Error(`connected move introduces ${introduced.code}; use explicit path refinement`);
  return this._adopt(c);
 }
 rotate(ref,angle,{unit=1}={}){return this.move(ref,{angle,unit});}
}
