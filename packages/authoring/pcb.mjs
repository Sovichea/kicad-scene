// Explicit, SVG-first PCB composition. Millimetres, y down, clockwise rotation.
// Adapter to pcb-geometry/1, not a router or native board writer.
const finite=n=>{if(typeof n!=='number'||!Number.isFinite(n))throw Error('invalid geometry');return n};
const point=p=>{if(!Array.isArray(p)||p.length!==2)throw Error('invalid point');return p.map(finite)};
const pos=n=>{if(finite(n)<=0)throw Error('nonpositive dimension');return n};
const round=n=>Number(n.toFixed(6));
const rotate=(p,a)=>({0:p,90:[-p[1],p[0]],180:[-p[0],-p[1]],270:[p[1],-p[0]]})[a];
const move=(p,o,a)=>rotate(point(p),a).map((v,i)=>round(v+o[i]));
const bounds=points=>[Math.min(...points.map(p=>p[0])),Math.min(...points.map(p=>p[1])),Math.max(...points.map(p=>p[0])),Math.max(...points.map(p=>p[1]))];
const rectangle=b=>{if(!Array.isArray(b)||b.length!==4||b.some(n=>!Number.isFinite(n))||b[0]>=b[2]||b[1]>=b[3])throw Error('invalid rectangle');return {kind:'rect',bounds:b.slice()}};
const corners=b=>[[b[0],b[1]],[b[2],b[1]],[b[2],b[3]],[b[0],b[3]]];
const get=(node,key)=>node.find(v=>Array.isArray(v)&&v[0]===key);
const copperLayers=(layers,physical)=>physical.filter(l=>layers.includes(l)||layers.includes('*.Cu')||layers.includes('F&B.Cu')&&['F.Cu','B.Cu'].includes(l));
const nodePoint=(n,k)=>{const a=get(n,k);if(!a)throw Error('missing '+k);return [Number(a[1]),Number(a[2])].map(finite)};
const shapeBounds=s=>s.kind==='circle'?[s.at[0]-s.diameter/2,s.at[1]-s.diameter/2,s.at[0]+s.diameter/2,s.at[1]+s.diameter/2]:s.bounds;
function arcExtrema(node){
 const start=nodePoint(node,'start'),mid=nodePoint(node,'mid'),end=nodePoint(node,'end');
 const [ux,uy]=mid.map((v,i)=>v-start[i]),[vx,vy]=end.map((v,i)=>v-start[i]);
 const determinant=2*(ux*vy-uy*vx);
 if(Math.abs(determinant)<1e-10)throw Error('degenerate courtyard arc');
 const u2=ux*ux+uy*uy,v2=vx*vx+vy*vy;
 const x=start[0]+(vy*u2-uy*v2)/determinant;
 const y=start[1]+(ux*v2-vx*u2)/determinant;
 const radius=Math.hypot(start[0]-x,start[1]-y);
 const angle=([px,py])=>Math.atan2(py-y,px-x);
 const turn=2*Math.PI,normalize=a=>(a%turn+turn)%turn;
 const first=angle(start),last=angle(end);
 const forward=normalize(angle(mid)-first)<=normalize(last-first);
 const from=forward?first:last,to=forward?last:first;
 const points=[start,mid,end];
 for(const [at,point] of [[0,[x+radius,y]],[Math.PI/2,[x,y+radius]],[Math.PI,[x-radius,y]],[3*Math.PI/2,[x,y-radius]]]){
  if(normalize(at-from)<=normalize(to-from)+1e-10)points.push(point);
 }
 return points;
}
function courtyard(object){
 const ps=[],circles=[];
 for(const n of object.geometry.graphics){
  if(get(n,'layer')?.[1]!=='F.CrtYd')continue;
  if(['fp_line','fp_rect'].includes(n[0]))ps.push(nodePoint(n,'start'),nodePoint(n,'end'));
  else if(n[0]==='fp_arc')ps.push(...arcExtrema(n));
  else if(n[0]==='fp_circle'){
   const at=nodePoint(n,'center'),end=nodePoint(n,'end'),diameter=pos(2*Math.hypot(end[0]-at[0],end[1]-at[1]));
   circles.push({kind:'circle',at,diameter});
  }else throw Error('unsupported courtyard primitive '+n[0]);
 }
 if(!ps.length&&circles.length===1)return circles[0];
 for(const c of circles)ps.push(...corners(shapeBounds(c)));
 if(!ps.length)throw Error('missing courtyard '+object.id);
 return rectangle(bounds(ps));
}
function padShape(p,at,angle){
 const [w,h]=p.size_mm.map(pos);
 if(p.shape==='circle'){if(w!==h)throw Error('noncircular circle');return {kind:'circle',at,diameter:w}}
 if(!['rect','roundrect','oval'].includes(p.shape))throw Error('unsupported pad shape '+p.shape);
 const a=((angle-Number(p.at[2]||0))%360+360)%360;
 if(![0,90,180,270].includes(a))throw Error('unsupported pad rotation');
 return rectangle(bounds(corners([-w/2,-h/2,w/2,h/2]).map(q=>move(q,at,a))));
}
export class Board{
 constructor({title,outline,layers=['F.Cu','In1.Cu','In2.Cu','B.Cu'],nets,rules,catalogId,packageId,constraints=null,keepouts=[]}){
  if(!Array.isArray(nets)||new Set(nets).size!==nets.length||nets.some(n=>typeof n!=='string'||!n))throw Error('invalid nets');
  if(!Array.isArray(layers)||new Set(layers).size!==layers.length||layers[0]!=='F.Cu'||layers.at(-1)!=='B.Cu'||layers.some(l=>typeof l!=='string'||!l.endsWith('.Cu')))throw Error('invalid layer stack');
  this.title=title;this.objects=new Map();this.constraints=constraints;
  this.model={schema:'pcb-geometry/1',units:'mm',source_revision:packageId,catalog_id:catalogId,constraints_fingerprint:constraints?.fingerprint??null,outline:rectangle(outline),layers:[...layers],nets:[...nets],rules,parts:[],pads:[],tracks:[],vias:[],regions:[],keepouts:[...keepouts]};
 }
 constraintFor(layer){
  if(!this.constraints)return null;
  const a=this.constraints.authoring||{},c=a.layers?.[layer];
  if(c)return c;
  if(layer==='F.Cu'||layer==='B.Cu')return a.layers?.['F.Cu']||null;
  return a.layers?.[Object.keys(a.layers).find(k=>k!=='F.Cu'&&k!=='B.Cu')]||null;
 }
 _checkBox(box,label){
  if(!this.constraints)return;
  const b=this.model.outline.bounds;
  if(box[0]<b[0]||box[1]<b[1]||box[2]>b[2]||box[3]>b[3])throw Error('outside board outline '+label);
  for(const k of this.model.keepouts){
   const kb=k.shape?.bounds;if(!kb)continue;if(box[0]<kb[2]&&box[2]>kb[0]&&box[1]<kb[3]&&box[3]>kb[1])throw Error('keepout overlap '+label+' '+k.id);
  }
 }
 place(part,object,at,angle=0,{fixed=false,referenceAt=null}={}){
  at=point(at);if(![0,90,180,270].includes(angle)||this.objects.has(part.ref))throw Error('invalid or duplicate placement '+part.ref);
  if(object.schema!=='kicad-scene-library-object/1'||object.kind!=='footprint'||object.id!==part.footprint)throw Error('footprint identity mismatch '+part.ref);
  const local=courtyard(object);
  const env=local.kind==='circle'?{...local,at:move(local.at,at,angle)}:rectangle(bounds(corners(local.bounds).map(p=>move(p,at,angle))));
  const envBounds=shapeBounds(env);
  this._checkBox(envBounds,'placement '+part.ref);
  const pnums=new Set(object.geometry.pads.filter(p=>p.number&&p.type!=='np_thru_hole'&&copperLayers(p.layers,this.model.layers).length).map(p=>p.number));
  if(Object.keys(part.pins).some(n=>!pnums.has(n))||[...pnums].some(n=>!(n in part.pins)))throw Error('pin/pad number mismatch '+part.ref);
  const pads=[];
  for(const [i,p] of object.geometry.pads.entries()){
   const ls=copperLayers(p.layers,this.model.layers);if(!ls.length)continue;
   if(!['smd','thru_hole','np_thru_hole'].includes(p.type))throw Error('unsupported pad type '+p.type);
   const net=p.type==='np_thru_hole'||!p.number?null:part.pins[p.number];if(net!==null&&!this.model.nets.includes(net))throw Error('unknown pad net '+net);
   const center=move(p.at.slice(0,2),at,angle);
   const drill=p.drill||[];
   if(!Array.isArray(drill)||drill.some(x=>typeof x==='object')||(p.geometry_options||[]).some(x=>Array.isArray(x)&&x[0]==='offset'))throw Error('unsupported offset drill geometry '+part.ref);
   let dia=0,slot=null;
   if(drill[0]==='oval'){
    if(drill.length!==3)throw Error('invalid slot geometry '+part.ref);
    const size_mm=drill.slice(1).map(v=>pos(Number(v)));
    dia=Math.min(...size_mm);
    // Internal angles are clockwise on the board; KiCad footprint pad
    // angles are counterclockwise relative to the footprint.
    slot={size_mm,angle_deg:((angle-Number(p.at[2]||0))%360+360)%360};
   }else{
    if(drill.length>1)throw Error('unsupported drill geometry '+part.ref);
    dia=drill.length?pos(Number(drill[0])):0;
   }
   if((p.type==='thru_hole'||p.type==='np_thru_hole')!==Boolean(dia))throw Error('drill/type mismatch '+part.ref);
   if(p.type==='smd'&&ls.length!==1)throw Error('multilayer SMD pad unsupported');
   const margin=get(p.geometry_options||[],'solder_mask_margin')??get(object.geometry.attributes||[],'solder_mask_margin');
   const mask=p.layers.filter(l=>l==='F.Mask'||l==='B.Mask');
   if(p.layers.includes('*.Mask'))mask.push('F.Mask','B.Mask');
   pads.push({id:part.ref+':'+p.number+':'+i,part:part.ref,pin:p.number,at:center,net,shape:padShape(p,center,angle),drill_mm:dia,...(slot?{drill_slot:slot}:{}),plated:p.type==='thru_hole',layers:ls,
    ...(margin?{mask_margin_mm:finite(Number(margin[1]))}:{}),
    ...(mask.length?{mask_layers:[...new Set(mask)]}:{}),pad_type:p.type});
  }
  const record={id:part.ref,origin:at,angle,fixed:!!fixed,sheet_instance:'/',envelope:env,footprint:object.id,value:part.value,reference_at:referenceAt?point(referenceAt):[at[0],round(envBounds[1]-.8)],pins:{...part.pins},footprint_native:object.native?.text||null,footprint_sha256:object.native?.sha256||null,footprint_source:object.native?.source||null,catalog_id:this.model.catalog_id};
  this.model.parts.push(record);this.model.pads.push(...pads);this.objects.set(part.ref,object);return this;
 }
 pad(ref,pin){const p=this.model.pads.filter(p=>p.part===ref&&p.pin===String(pin)&&p.layers.includes('F.Cu'));if(p.length!==1)throw Error('ambiguous/missing physical pad '+ref+'.'+pin);return p[0].at.slice()}
 track(net,layer,width,...points){if(!this.model.nets.includes(net)||!this.model.layers.includes(layer)||points.length<2)throw Error('invalid track');pos(width);const c=this.constraintFor(layer);if(c?.min_track_width!=null&&width<c.min_track_width-1e-9)throw Error(`track width ${width} below ${c.min_track_width} on ${layer}`);const ps=points.map(point);for(let i=1;i<ps.length;i++){if(ps[i].every((x,j)=>x===ps[i-1][j]))continue;this.model.tracks.push({id:'t'+this.model.tracks.length,net,layer,a:ps[i-1],b:ps[i],width_mm:width})}return this}
 via(net,at,diameter=.6,drill=.3){if(!this.model.nets.includes(net)||pos(diameter)<=pos(drill))throw Error('invalid via');const c=this.constraints?.authoring?.via;if(c?.min_diameter!=null&&diameter<c.min_diameter-1e-9)throw Error(`via diameter ${diameter} below ${c.min_diameter}`);if(c?.min_drill!=null&&drill<c.min_drill-1e-9)throw Error(`via drill ${drill} below ${c.min_drill}`);if(c?.min_ring!=null&&(diameter-drill)/2<c.min_ring-1e-9)throw Error(`via annular ring ${(diameter-drill)/2} below ${c.min_ring}`);this.model.vias.push({id:'v'+this.model.vias.length,net,at:point(at),diameter_mm:diameter,drill_mm:drill,layers:[...this.model.layers]});return this}
 region(net,layer,outer,holes=[]){if(!this.model.nets.includes(net)||!this.model.layers.includes(layer))throw Error('invalid region');const rings=[outer,...holes].map(r=>{if(r.length<3)throw Error('invalid ring');return r.map(point)});this.model.regions.push({id:'z'+this.model.regions.length,net,layer,shape:{kind:'polygon',outer:rings[0],holes:rings.slice(1)}});return this}
}
// Adapt the audited model to scene/2. Pads are conservative copper envelopes.
export function boardToScene(model,objects,title='PCB'){
 if(model.schema!=='pcb-geometry/1')throw Error('invalid geometry schema');
 const items=[],doc='board';
 const add=(uid,kind,layer,box,prims=[],meta={},attrs={})=>items.push({uid,kind,doc,layer,box,prims,meta,...attrs});
 const shape=s=>s.kind==='rect'?{pts:corners(s.bounds),box:s.bounds}:s.kind==='circle'?{pts:Array.from({length:64},(_,i)=>[round(s.at[0]+s.diameter/2*Math.cos(i*Math.PI/32)),round(s.at[1]+s.diameter/2*Math.sin(i*Math.PI/32))]),box:[s.at[0]-s.diameter/2,s.at[1]-s.diameter/2,s.at[0]+s.diameter/2,s.at[1]+s.diameter/2]}:{pts:s.outer,box:bounds(s.outer)};
 const poly=s=>({t:'p',pts:shape(s).pts,c:true,w:0});
 const box=model.outline.bounds;
 add('outline','outline','Edge.Cuts',box,[{...poly(model.outline),w:.12}]);
 for(const z of model.regions)add(z.id,'zone',z.layer,shape(z.shape).box,[poly(z.shape)],{explicit_copper:true,rings:[z.shape.outer,...z.shape.holes]},{net:z.net});
 for(const t of model.tracks){const b=bounds([t.a,t.b]).map((v,i)=>v+(i<2?-1:1)*t.width_mm/2);add(t.id,'track',t.layer,b,[{t:'s',a:t.a,b:t.b,w:t.width_mm}],{},{net:t.net})}
 for(const p of model.pads)add(p.id,'pad',p.layers.join(','),shape(p.shape).box,[poly(p.shape)],{center:p.at,drill:p.drill_mm,...(p.drill_slot?{drill_slot:p.drill_slot}:{} )},{ref:p.part,pin:p.pin,net:p.net,parent:p.part});
 for(const v of model.vias){const s={kind:'circle',at:v.at,diameter:v.diameter_mm};add(v.id,'via',v.layers.join(','),shape(s).box,[poly(s)],{at:v.at,drill:v.drill_mm,size:v.diameter_mm,layers:v.layers},{net:v.net})}
 for(const part of model.parts){
  const object=objects.get(part.id);if(!object||object.id!==part.footprint)throw Error('missing footprint preview '+part.id);
  add(part.id,'footprint','F.SilkS',shapeBounds(part.envelope),[],{origin:part.origin,angle:part.angle,library_graphics:object.geometry.graphics,lib_id:object.id},{ref:part.id});
  const [x,y]=part.reference_at;add(part.id+':ref','text','F.SilkS',[x-1.5,y-.6,x+1.5,y+.6],[],{anchor:[x,y],hjust:'center'},{text:part.id,size:.9,ref:part.id,parent:part.id});
 }
 for(const [i,legend] of (model.silkscreen||[]).entries()){
  const [x,y]=legend.at,size=legend.size_mm??1,w=legend.text.length*size;
  add('legend:'+i,'text','F.SilkS',[x-w/2,y-size/2,x+w/2,y+size/2],[],{anchor:[x,y],hjust:'center'},{text:legend.text,size});
 }
 return {schema:'kicad-scene/2',project:title,docs:[{name:doc,kind:'board',paper:[0,0],items,meta:{outline:box,preview:'conservative copper model'}}],findings:[],errors:[]};
}
