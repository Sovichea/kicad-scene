// Explicit 50 mil grid authoring primitives. No placement/routing optimizer.
// Device definitions are taken from the caller's resolved KiCad library objects.
// Stock power geometry is projected from KiCad legacy power.lib at 4e17d7595f9691d45d97aea8ad64572652fb5bed (CC BY-SA).
export const {Sheet,uuidFactory,topNodes,tag,mm,pt,effect,Q,esc,paperSize,stockPower} = (function authoring(){
const G=1.27,Q=JSON.stringify,mm=n=>String(Number((n*G).toFixed(6))),pt=p=>p.map(mm).join(" "),key=p=>p.join(","),eq=(a,b)=>key(a)===key(b),add=(a,b)=>[a[0]+b[0],a[1]+b[1]],rotate=(p,a)=>({0:p,90:[-p[1],p[0]],180:[-p[0],-p[1]],270:[p[1],-p[0]]})[a],on=(p,a,b)=>((a[0]===b[0]&&p[0]===a[0])||(a[1]===b[1]&&p[1]===a[1]))&&p.every((n,i)=>n>=Math.min(a[i],b[i])&&n<=Math.max(a[i],b[i])),esc=x=>String(x).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
const point=p=>{if(!Array.isArray(p)||p.length!==2||p.some(x=>!Number.isInteger(x)))throw Error("expected integer 50 mil grid point: "+p);return p.slice()};
const effect=(size=1.27,justify="")=>`(effects (font (size ${size} ${size})) ${justify?`(justify ${justify})`:""})`;
const uuidFactory=()=>{let i=0;return()=>`c1310000-1234-4a00-9000-${(++i).toString(16).padStart(12,"0")}`};
const paperSize={A4:[234,165],A3:[330,233]};
function topNodes(s){let d=0,start=0,quoted=false,escape=false,out=[];for(let i=0;i<s.length;i++){let c=s[i];if(quoted){if(escape)escape=false;else if(c==="\\")escape=true;else if(c==='"')quoted=false;continue}if(c==='"'){quoted=true;continue}if(c==="("){d++;if(d===2)start=i}else if(c===")"){if(d===2)out.push(s.slice(start,i+1));d--}}if(d||quoted)throw Error("unbalanced S-expression");return out}
const tag=n=>n.match(/^\(\s*([^\s()]+)/)?.[1];
const stockPower=n=>{if(!["GND","+5V","+3V3"].includes(n))throw Error("unsupported stock power rail "+n);let shape=n==="GND"?[[0,0],[0,-1],[1,-1],[0,-2],[-1,-1],[0,-1]]:[[-.6,1],[0,2],[.6,1]];const poly=ps=>`(polyline (pts ${ps.map(p=>`(xy ${pt(p)})`).join(" ")}) (stroke (width 0) (type default)) (fill (type none)))`;return `(symbol ${Q("power:"+n)} (power) (pin_names (offset 0) (hide yes)) (pin_numbers (hide yes)) (in_bom no) (on_board yes) (property "Reference" "#PWR" (at 0 0 0) (hide yes) ${effect()}) (property "Value" ${Q(n)} (at 0 ${n==="GND"?-3.81:3.556} 0) ${effect()}) (symbol ${Q(n+"_0_1")} ${poly(shape)} ${n==="GND"?"":poly([[0,0],[0,2]])}) (symbol ${Q(n+"_1_1")} (pin power_in line (at 0 0 ${n==="GND"?270:90}) (length 0) (hide yes) (name ${Q(n)} ${effect()}) (number "1" ${effect()}))))`};
class Sheet{
 constructor({id,title,paper="A4",parts,objects,definitions,rootId,sheetId,fileId,project,ports=[],uuid,powerReference}){Object.assign(this,{id,title,paper,parts,objects,definitions,rootId,sheetId,fileId,project,uuid,powerReference});this.ports=new Set(ports);this.symbols=new Map();this.segments=[];this.terminals=[];this.markers=[];this.blocks=[];this.explicitJunctions=[];this.pins=[];}
 placeSymbol(ref,x,y,angle=0,unit=1){let id=ref+":"+unit;if(this.symbols.has(id))throw Error("duplicate "+id);if(![0,90,180,270].includes(angle))throw Error("rotation must be cardinal");let c=this.parts.find(p=>p.ref===ref&&p.unit===unit);if(!c)throw Error("unknown "+id);const pos=point([x,y]),obj=this.objects[c.k],groups=obj.geometry.groups.filter(g=>[0,unit].includes(g.unit)&&[0,1].includes(g.style)),pins=new Map();for(const p of groups.flatMap(g=>g.pins)){let local=[p.at[0]/G,-p.at[1]/G].map(n=>{if(Math.abs(n-Math.round(n))>1e-6)throw Error("off-grid library pin");return Math.round(n)});let at=add(pos,rotate(local,angle)),out=rotate(({0:[-1,0],90:[0,1],180:[1,0],270:[0,-1]})[p.at[2]],angle);if(!(p.number in c.pins)||pins.has(p.number))throw Error("pin coverage "+id);let item={id,number:p.number,at,out,net:c.pins[p.number]};pins.set(p.number,item);this.pins.push(item)}if(pins.size!==Object.keys(c.pins).length)throw Error("pin count "+id);this.symbols.set(id,{id,c,obj,pos,angle,pins,fields:{}});return this}
 pin(ref,n,unit=1){let p=this.symbols.get(ref+":"+unit)?.pins.get(String(n));if(!p)throw Error("unknown pin "+ref+"."+n);return p.at.slice()}
 pinRecord(ref,n,unit=1){let p=this.symbols.get(ref+":"+unit)?.pins.get(String(n));if(!p)throw Error("unknown pin");return p}
 placeField(ref,name,p,anchor="middle",unit=1){if(!["Reference","Value"].includes(name)||!["start","middle","end"].includes(anchor))throw Error("unsupported field");let s=this.symbols.get(ref+":"+unit);if(!s)throw Error("unknown symbol");if(!Array.isArray(p)||p.length!==2||p.some(x=>!Number.isFinite(x)||!Number.isInteger(x*4)))throw Error("field coordinates must be on the 12.5 mil text grid");s.fields[name]={at:p.slice(),anchor};return this}
 fieldPair(ref,x,y,anchor="middle",unit=1){return this.placeField(ref,"Reference",[x,y],anchor,unit).placeField(ref,"Value",[x,y+2],anchor,unit)}
 connect(net,...points){if(typeof net!=="string"||!net||points.length<2)throw Error("invalid route");for(let i=1;i<points.length;i++){let a=point(points[i-1]),b=point(points[i]);if(eq(a,b))continue;if(a[0]!==b[0]&&a[1]!==b[1])throw Error(`${this.id} diagonal ${net}: ${a} -> ${b}`);this.segments.push({net,a,b})}return this}
 label(net,p,side="R",kind="local"){if(!["L","R"].includes(side)||!["local","port","global"].includes(kind))throw Error("invalid label");if(kind==="port"&&!this.ports.has(net))throw Error("undeclared port "+net);this.terminals.push({net,at:point(p),side,kind});return this}
 powerSymbol(net,p){if(!["GND","+5V","+3V3"].includes(net))throw Error("unsupported power");this.terminals.push({net,at:point(p),kind:"power"});return this}
 noConnect(ref,n,unit=1){let p=this.pinRecord(ref,n,unit);if(p.net!==null)throw Error("NC on connected pin");if(!this.markers.some(a=>eq(a,p.at)))this.markers.push(p.at);return this}
 junction(net,p){this.explicitJunctions.push({net,at:point(p)});return this}
 pinLabel(ref,n,kind="local",length=3,unit=1){let p=this.pinRecord(ref,n,unit);if(p.net===null)throw Error("label on NC");if(p.out[1])throw Error("pinLabel requires horizontal pin");let end=add(p.at,[p.out[0]*length,0]);return this.connect(p.net,p.at,end).label(p.net,end,p.out[0]<0?"L":"R",kind)}
 block(title,x1,y1,x2,y2){if(x2<=x1||y2<=y1)throw Error("invalid block");this.blocks.push({title,a:point([x1,y1]),b:point([x2,y2])});return this}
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
  for(const [n,groups] of islands){let terminals=this.terminals.filter(t=>t.net===n);if(groups.length>1||this.ports.has(n)||["GND","+5V","+3V3"].includes(n)){for(const group of groups)if(!terminals.some(t=>group.has(node(n,t.at))))fail("unlabelled island "+n)}
   if(this.ports.has(n)&&!terminals.some(t=>t.kind==="port"))fail("missing hierarchy port "+n);
   const scopes=new Set(terminals.map(t=>["global","power"].includes(t.kind)?"global":"sheet"));if(scopes.size>1)fail("mixed label scope "+n)}
  for(const t of this.terminals)if(t.kind==="port"&&!this.ports.has(t.net))fail("unexpected port");
  let crossings=0;for(let i=0;i<this.edges.length;i++)for(let j=0;j<i;j++){let a=this.edges[i],b=this.edges[j];if(a.net===b.net||(a.a[0]===a.b[0])===(b.a[0]===b.b[0]))continue;let v=a.a[0]===a.b[0]?a:b,h=v===a?b:a,p=[v.a[0],h.a[1]];if(on(p,v.a,v.b)&&on(p,h.a,h.b))crossings++}
  const [w,h]=paperSize[this.paper];for(const p of sites.values())if(p.at[0]<5||p.at[1]<5||p.at[0]>w-5||p.at[1]>h-5)fail("site outside sheet "+p.at);
  return {instances:this.symbols.size,physicalPins:this.pins.length,connected:this.pins.filter(p=>p.net!==null).length,nc:this.markers.length,wires:this.edges.length,junctions:this.junctions.length,powerSymbols:this.terminals.filter(t=>t.kind==="power").length,localLabels:this.terminals.filter(t=>t.kind==="local").length,globalLabels:this.terminals.filter(t=>t.kind==="global").length,ports:this.terminals.filter(t=>t.kind==="port").length,crossings};
 }
 native(){
  this.validate();let u=this.uuid,defs=[...new Set([...this.symbols.values()].map(s=>s.obj.id))].map(id=>{if(!this.definitions[id])throw Error("missing embedded symbol "+id);return this.definitions[id]});let powers=[...new Set(this.terminals.filter(t=>t.kind==="power").map(t=>t.net))];defs.push(...powers.map(stockPower));
  let out=[`(kicad_sch (version 20260306) (generator "kicad_scene_author") (generator_version "0.1") (uuid ${Q(this.fileId??this.sheetId)}) (paper ${Q(this.paper)}) (title_block (title ${Q(this.title)}) (rev "PoC")) (lib_symbols ${defs.join("\n")})`];
  const prop=(n,v,p,anchor,hidden=false,angle=0)=>`(property ${Q(n)} ${Q(v)} (at ${pt(p)} ${angle}) ${hidden?"(hide yes)":""} ${effect(1.27,anchor==="start"?"left":anchor==="end"?"right":"")})`;
  const inst=(id,ref,unit)=>`(instances (project ${Q(this.project)} (path ${Q("/"+this.rootId+"/"+this.sheetId)} (reference ${Q(ref)}) (unit ${unit}))))`;
  for(const s of this.symbols.values()){const c=s.c;out.push(`(symbol (lib_id ${Q(s.obj.id)}) (at ${pt(s.pos)} ${(360-s.angle)%360}) (unit ${c.unit}) (in_bom yes) (on_board yes) (dnp no) (uuid ${Q(u())}) ${prop("Reference",c.ref,s.fields.Reference.at,s.fields.Reference.anchor,false,s.angle%180===90?90:0)} ${prop("Value",c.value,s.fields.Value.at,s.fields.Value.anchor,false,s.angle%180===90?90:0)} ${prop("Footprint",c.footprint,s.pos,"middle",true)} ${prop("Datasheet","",s.pos,"middle",true)} ${[...s.pins.keys()].map(k=>`(pin ${Q(k)} (uuid ${Q(u())}))`).join(" ")} ${inst(s.obj.id,c.ref,c.unit)})`)}
  for(const s of this.edges)out.push(`(wire (pts (xy ${pt(s.a)}) (xy ${pt(s.b)})) (stroke (width 0) (type default)) (uuid ${Q(u())}))`);
  for(const p of this.junctions)out.push(`(junction (at ${pt(p)}) (diameter 0) (color 0 0 0 0) (uuid ${Q(u())}))`);
  for(const p of this.markers)out.push(`(no_connect (at ${pt(p)}) (uuid ${Q(u())}))`);
  for(const t of this.terminals){const a=pt(t.at),left=t.side==="L";if(t.kind==="power"){let ref=this.powerReference(),p=[t.at[0],t.at[1]+(t.net==="GND"?3:-3)];out.push(`(symbol (lib_id ${Q("power:"+t.net)}) (at ${a} 0) (unit 1) (in_bom no) (on_board yes) (dnp no) (uuid ${Q(u())}) ${prop("Reference",ref,t.at,"middle",true)} ${prop("Value",t.net,p,"middle")} ${prop("Footprint","",t.at,"middle",true)} ${prop("Datasheet","",t.at,"middle",true)} (pin "1" (uuid ${Q(u())})) ${inst("power:"+t.net,ref,1)})`)}
   else if(t.kind==="local")out.push(`(label ${Q(t.net)} (at ${a} 0) ${effect(1.0,left?"right bottom":"left bottom")} (uuid ${Q(u())}))`);
   else if(t.kind==="port")out.push(`(hierarchical_label ${Q(t.net)} (shape bidirectional) (at ${a} ${left?0:180}) ${effect(1.0,"left")} (uuid ${Q(u())}))`);
   else out.push(`(global_label ${Q(t.net)} (shape passive) (at ${a} ${left?0:180}) ${effect(1.0,"left")} (uuid ${Q(u())}) (property "Intersheetrefs" "\${INTERSHEET_REFS}" (at ${a} 0) (hide yes) ${effect(1)}))`)}
  for(const b of this.blocks){out.push(`(rectangle (start ${pt(b.a)}) (end ${pt(b.b)}) (stroke (width 0.15) (type dash)) (fill (type none)) (uuid ${Q(u())}))`);out.push(`(text ${Q(b.title)} (at ${pt([b.a[0]+2,b.a[1]+2])} 0) ${effect(1.5,"left")} (uuid ${Q(u())}))`)}
  out.push("(embedded_fonts no))");return out.join("\n")+"\n"
 }
 svg(render){this.validate();let points=this.blocks.flatMap(b=>[b.a,b.b]),w=Math.max(...points.map(p=>p[0]),...this.pins.map(p=>p.at[0]))+5,h=Math.max(...points.map(p=>p[1]),...this.pins.map(p=>p.at[1]))+5;
  const txt=(p,s,size=1.27,anchor="middle",color="#243349",weight="400")=>`<text x="${mm(p[0])}" y="${mm(p[1])}" font-family="Arial,sans-serif" font-size="${size}" text-anchor="${anchor}" dominant-baseline="central" fill="${color}" font-weight="${weight}">${esc(s)}</text>`;
  const line=(a,b,width=.22,color="#087955")=>`<line x1="${mm(a[0])}" y1="${mm(a[1])}" x2="${mm(b[0])}" y2="${mm(b[1])}" stroke="${color}" stroke-width="${width}" stroke-linecap="round"/>`;
  let o=[`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${mm(w)} ${mm(h)}" width="${w*8}" height="${h*8}"><rect width="100%" height="100%" fill="white"/>`,txt([5,4],this.title,2.5,"start","#12344c","600")];
  for(const b of this.blocks)o.push(`<rect x="${mm(b.a[0])}" y="${mm(b.a[1])}" width="${mm(b.b[0]-b.a[0])}" height="${mm(b.b[1]-b.a[1])}" fill="none" stroke="#9da8b0" stroke-width=".15" stroke-dasharray="1.5 1"/>`,txt([b.a[0]+2,b.a[1]+2],b.title,1.5,"start","#465969","600"));
  for(const s of this.edges)o.push(line(s.a,s.b));
  for(const s of this.symbols.values()){let r=render(s.obj,{unit:s.c.unit,style:1,padding:0,showFields:false}),[a,b,c,d]=r.bounds;let nested=r.svg.replace(/<rect [^>]*fill="#ffffff"\/>/,"").replace("<svg ",`<svg x="${a}" y="${b}" width="${c-a}" height="${d-b}" `);
   if(s.angle)nested=nested.replace(/<text transform="translate\(([^)]*)\) rotate\((-?[\d.]+)\)" text-anchor="(start|end|middle)"/g,(all,t,angle,anchor)=>{let total=((Number(angle)+s.angle)%360+360)%360;if(total>90&&total<=270)return `<text transform="translate(${t}) rotate(${Number(angle)+180})" text-anchor="${anchor==="start"?"end":anchor==="end"?"start":anchor}"`;return all});
   o.push(`<g transform="translate(${mm(s.pos[0])} ${mm(s.pos[1])}) rotate(${s.angle})">${nested}</g>`);for(const [n,f] of Object.entries(s.fields))o.push(txt(f.at,n==="Reference"?s.c.ref:s.c.value,1.27,f.anchor))}
  for(const p of this.junctions)o.push(`<circle cx="${mm(p[0])}" cy="${mm(p[1])}" r=".39" fill="#087955"/>`);
  for(const p of this.markers){o.push(line(add(p,[-.45,-.45]),add(p,[.45,.45]),.19,"#1764a2"),line(add(p,[-.45,.45]),add(p,[.45,-.45]),.19,"#1764a2"))}
  for(const t of this.terminals){let [x,y]=t.at;if(t.kind==="power"){if(t.net==="GND"){o.push(line([x,y],[x,y+1]),`<path d="M ${mm(x-1)} ${mm(y+1)} L ${mm(x+1)} ${mm(y+1)} L ${mm(x)} ${mm(y+2)} Z" stroke="#873c25" stroke-width=".2" fill="none"/>`,txt([x,y+3],t.net,1.0,"middle","#873c25"))}else o.push(line([x,y],[x,y-2]),line([x-.6,y-1],[x,y-2]),line([x+.6,y-1],[x,y-2]),txt([x,y-3],t.net,1.1,"middle","#873c25"))}
   else if(t.kind==="local")o.push(txt([x+(t.side==="L"?-.2:.2),y-.8],t.net,1.12,t.side==="L"?"end":"start","#16584b"));else {const d=t.side==="L"?-1:1,w=Math.max(3.2,t.net.length*.59+2.2),h=.78,c=t.kind==="port"?"#7b425c":"#873c25",poly=[[x,y],[x+d*.8,y-h],[x+d*(w-.65),y-h],[x+d*w,y],[x+d*(w-.65),y+h],[x+d*.8,y+h]];o.push(`<polygon points="${poly.map(p=>p.map(mm).join(",")).join(" ")}" fill="white" stroke="${c}" stroke-width=".15"/>`,txt([x+d*w/2,y],t.net,1.0,"middle",c))}}
  return o.join("\n")+"\n</svg>\n"
 }
}
return {Sheet,uuidFactory,topNodes,tag,mm,pt,effect,Q,esc,paperSize,stockPower}
})();
