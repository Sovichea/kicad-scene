// V12 experimental native template adapter. Node.js 18+, no npm dependencies.
export function exportNative(source,plan,sourceBlob){
  const need=(v,m)=>{if(!v)throw new Error(m)};
  const finite=v=>typeof v==="number"&&Number.isFinite(v);
  const pt=p=>Array.isArray(p)&&p.length===2&&p.every(finite);
  const num=v=>{need(finite(v),"nonfinite value");return String(Math.round(v*1e6)/1e6)};
  const q=JSON.stringify;
  const val=v=>typeof v==="string"&&v.startsWith('"')?JSON.parse(v):v;
  const tag=x=>Array.isArray(x)?x[0]:null;
  const all=(x,k)=>x.filter(y=>tag(y)===k);
  const get=(x,k)=>all(x,k)[0];
  const sv=(x,k)=>val(get(x,k)?.[1]);
  const eq=(a,b)=>q(a)===q(b);
  const cp=x=>JSON.parse(q(x));
  const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
  function parse(s){
    const t=s.match(/"(?:\\.|[^"\\])*"|[()]|[^\s()"]+/g)||[];let i=0;
    function read(){const x=t[i++];need(x!==undefined&&x!==")","malformed s-expression");if(x!=="(")return x;let a=[];while(t[i]!==")"){need(i<t.length,"unterminated s-expression");a.push(read())}i++;return a}
    const a=read();need(i===t.length&&Array.isArray(a),"trailing content");return a
  }
  function render(x,d=0){if(!Array.isArray(x))return x;if(!x.some(Array.isArray))return "("+x.join(" ")+")";return "("+x.map((a,i)=>Array.isArray(a)?"\n"+"  ".repeat(d+1)+render(a,d+1):(i?" ":"")+a).join("")+"\n"+"  ".repeat(d)+")"}
  const ref=f=>val(all(f,"property").find(p=>val(p[1])==="Reference")?.[2]);
  const at=f=>get(f,"at")?.slice(1,3).map(Number);
  const angle=f=>{const a=get(f,"at")?.[3];return a!==undefined&&Number.isFinite(Number(a))?Number(a):0};
  function rotate(f,delta){if(!delta)return;let a=get(f,"at");need(a&&a.length>=3,"missing positioned object pose");let v=num(((angle(f)+delta)%360+360)%360);if(a.length>3&&Number.isFinite(Number(a[3])))a[3]=v;else a.splice(3,0,v)}
  function world(p,f){let [x,y]=at(p),[u,v]=at(f),a=angle(f)*Math.PI/180;return [u+x*Math.cos(a)+y*Math.sin(a),v-x*Math.sin(a)+y*Math.cos(a)]}
  need(plan?.schema==="native-pcb-patch/1"&&sourceBlob===plan.source_blob,"source fingerprint mismatch");
  for(const k of ["layers","nets","parts","tracks","vias","power_regions","ground_zones"])need(Array.isArray(plan[k]),"missing "+k);
  const b=parse(source),orig=cp(b);
  need(b[0]==="kicad_pcb"&&sv(b,"version")==="20260206","unsupported native format");
  const layers=get(b,"layers").slice(1).map(x=>val(x[1])).filter(l=>l.endsWith(".Cu"));
  need(eq(layers,plan.layers),"layer stack mismatch");
  const nets=new Set(plan.nets),ls=new Set(layers),seenNets=new Set();
  need(nets.size===plan.nets.length&&plan.nets.every(n=>typeof n==="string"&&n),"invalid net identity");
  const fs=all(b,"footprint"),map=new Map(fs.map(f=>[ref(f),f]));
  need(fs.length===map.size&&fs.length===plan.parts.length&&new Set(plan.parts.map(p=>p[0])).size===fs.length,"footprint membership mismatch");
  const edges=b.filter(n=>tag(n)?.startsWith("gr_")&&sv(n,"layer")==="Edge.Cuts");
  need(edges.length===1&&tag(edges[0])==="gr_rect","unsupported board outline");
  const a=get(edges[0],"start").slice(1).map(Number),z=get(edges[0],"end").slice(1).map(Number);
  need(eq([Math.min(a[0],z[0]),Math.min(a[1],z[1]),Math.max(a[0],z[0]),Math.max(a[1],z[1])],plan.board_bounds),"outline mismatch");
  let pads=0,moved=0,maxError=0,nativeLocked=0,metaProperties=0;
  const fixedRefs=[],poses=[];
  for(const [r,xy,turn,fixed,expected] of plan.parts){
    const f=map.get(r);need(f&&pt(xy)&&Number.isInteger(turn)&&turn>=0&&turn<=3&&typeof fixed==="boolean"&&Array.isArray(expected),"invalid pose "+r);
    need(sv(f,"layer")==="F.Cu","unsupported back-side template "+r);
    const before=at(f),oldAngle=angle(f),d=turn*90,locked=!!get(f,"locked")&&sv(f,"locked")!=="no";
    if(locked)nativeLocked++;
    if(fixed)fixedRefs.push(r);
    need(!locked||fixed,"native lock removed");
    if(fixed||locked)need(d===0&&dist(before,xy)<1e-8,"fixed component moved "+r);
    if(dist(before,xy)>1e-8||d){need(!all(f,"zone").length,"movable embedded zone unsupported");moved++}
    const aa=get(f,"at");aa[1]=num(xy[0]);aa[2]=num(xy[1]);rotate(f,d);
    for(const k of ["pad","fp_text","property"])for(const p of all(f,k)){
      if(k==="property"&&!get(p,"at")){metaProperties++;continue}
      rotate(p,d)
    }
    const ps=all(f,"pad");need(ps.length===expected.length,"pad count mismatch "+r);
    for(let i=0;i<ps.length;i++){
      let p=ps[i],e=expected[i],n=sv(p,"net")||"";
      need(val(p[1])===e[0]||val(p[1])===""&&e[0]==="_","pad identity mismatch "+r);
      need(n===e[3]&&(!n||nets.has(n)),"pad net mismatch "+r);
      if(n)seenNets.add(n);
      let error=dist(world(p,f),[e[1],e[2]]);need(finite(error)&&error<=.002,"pad position mismatch "+r+" "+error);
      maxError=Math.max(error,maxError);pads++
    }
    poses.push({ref:r,before:[...before,oldAngle],after:[...at(f),angle(f)],fixed})
  }
  need([...nets].every(n=>seenNets.has(n)),"unmapped net");
  const replace=n=>["segment","arc","via"].includes(tag(n))||tag(n)==="zone"&&!get(n,"keepout")&&!get(n,"rule_area");
  const removed=b.filter(replace),deleted=new Set(removed.map(n=>sv(n,"uuid")));
  need(!deleted.has(undefined)&&deleted.size===removed.length,"invalid old UUID");
  let removedGroups=0;
  const out=b.filter(n=>!replace(n)).filter(n=>{
    if(tag(n)!=="group")return true;
    const m=get(n,"members");need(m,"unsupported group");
    m.splice(1,m.length-1,...m.slice(1).filter(x=>!deleted.has(val(x))));
    if(m.length===1){removedGroups++;return false}return true
  });
  function ids(n,out){if(!Array.isArray(n))return;if(n[0]==="uuid")out.push(val(n[1]));n.forEach(x=>ids(x,out))}
  const oldIds=[];ids(orig,oldIds);const used=new Set(oldIds);let ix=1;
  function uuid(){for(;;){let u="b4500012-1a2b-4c3d-8e4f-"+(ix++).toString(16).padStart(12,"0");if(!used.has(u)){used.add(u);return ["uuid",q(u)]}}}
  const added=[];
  for(const [n,l,a,b,w] of plan.tracks){
    need(nets.has(n)&&ls.has(l)&&pt(a)&&pt(b)&&dist(a,b)>1e-8&&finite(w)&&w>0,"invalid segment");
    added.push(["segment",["start",...a.map(num)],["end",...b.map(num)],["width",num(w)],["layer",q(l)],["net",q(n)],uuid()])
  }
  for(const [n,a,s,d] of plan.vias){
    need(nets.has(n)&&pt(a)&&finite(s)&&finite(d)&&s>d&&d>0,"invalid via");
    added.push(["via",["at",...a.map(num)],["size",num(s)],["drill",num(d)],["layers",q(layers[0]),q(layers.at(-1))],["net",q(n)],uuid()])
  }
  let duplicateVerticesRemoved=0;
  function zone([n,l,ring],i,power){
    need(nets.has(n)&&ls.has(l)&&Array.isArray(ring)&&ring.length>=3&&ring.every(pt),"invalid region");
    let pts=[];
    for(const p of ring.map(a=>a.map(num))){if(pts.length&&eq(p,pts.at(-1))){duplicateVerticesRemoved++;continue}pts.push(p)}
    if(pts.length&&eq(pts[0],pts.at(-1)))pts.pop();
    need(pts.length>=3&&new Set(pts.map(a=>a.join(","))).size===pts.length,"invalid rounded zone vertices");
    let area=0;for(let j=0;j<pts.length;j++){let a=pts[j].map(Number),b=pts[(j+1)%pts.length].map(Number);area+=a[0]*b[1]-a[1]*b[0]}
    need(Math.abs(area)>1e-8,"zero area zone");
    // Source project defaults; native fill is deliberately absent.
    return ["zone",["net",q(n)],["layer",q(l)],uuid(),["name",q(`V12 ${power?"power":"reference"} ${i+1} ${n}`)],["hatch","edge","0.5"],...(power?[["priority","1"]]:[]),["connect_pads","yes",["clearance","0.2"]],["min_thickness","0.16"],["fill",["thermal_gap","0.25"],["thermal_bridge_width","0.3"],["island_removal_mode","0"]],["polygon",["pts",...pts.map(a=>["xy",...a])]]]
  }
  added.push(...plan.power_regions.map((x,i)=>zone(x,i,true)),...plan.ground_zones.map((x,i)=>zone(x,i,false)));
  if(get(out,"generator"))get(out,"generator")[1]=q("kicad_scene_experiment");
  if(get(out,"generator_version"))get(out,"generator_version")[1]=q("0.1");
  let end=out.findIndex(x=>tag(x)==="embedded_fonts");out.splice(end<0?out.length:end,0,...added);
  const output=render(out)+"\n",back=parse(output);
  need(eq(out,back),"serialization round-trip mismatch");
  function stripAllowed(f){let a=cp(f);get(a,"at").splice(1);for(const k of ["pad","property","fp_text"])for(const p of all(a,k)){let t=get(p,"at");if(t&&t.length>3&&Number.isFinite(Number(t[3])))t.splice(3,1)}return a}
  const old=all(orig,"footprint"),fresh=all(back,"footprint");
  need(old.length===fresh.length,"footprints lost");
  for(let i=0;i<old.length;i++)need(eq(stripAllowed(old[i]),stripAllowed(fresh[i])),"unexpected footprint mutation "+ref(old[i]));
  for(const k of ["general","layers","setup","gr_rect","gr_text"])need(eq(all(orig,k),all(back,k)),"native board metadata changed "+k);
  need(all(back,"segment").length===plan.tracks.length&&all(back,"via").length===plan.vias.length,"route count mismatch");
  const bz=all(back,"zone").filter(n=>!get(n,"keepout")&&!get(n,"rule_area"));
  need(bz.length===plan.power_regions.length+plan.ground_zones.length&&bz.every(n=>!get(n,"filled_polygon")),"stale or missing zones");
  const newIds=[];ids(back,newIds);need(new Set(newIds).size===newIds.length,"duplicate UUID");
  return {output,report:{schema:"native-pcb-export-report/1",status:"structural_roundtrip_passed_native_verification_pending",source_revision:plan.source_revision,source_blob:sourceBlob,candidate_sha256:plan.candidate_sha256,native_format:sv(back,"version"),footprints:fresh.length,pad_records:pads,named_nets:seenNets.size,changed_poses:moved,fixed_anchors:fixedRefs,native_locked_footprints:nativeLocked,preserved_unpositioned_properties:metaProperties,max_pad_center_error_mm:maxError,tracks:plan.tracks.length,vias:plan.vias.length,power_zone_outlines:plan.power_regions.length,reference_zone_outlines:plan.ground_zones.length,duplicate_rounded_adjacent_vertices_removed:duplicateVerticesRemoved,removed_old_segments:removed.filter(n=>tag(n)==="segment").length,removed_old_vias:removed.filter(n=>tag(n)==="via").length,removed_old_zones:removed.filter(n=>tag(n)==="zone").length,removed_empty_groups:removedGroups,preserved_native_footprint_data_except_poses_and_text_pad_angles:true,serialized_ast_roundtrip:true,unique_uuid_count:newIds.length,poses,pending:["Native KiCad 10 open/load","Refill zones and compare actual copper","Native DRC, unconnected and schematic parity against source project","Silk/text and fabrication/assembly review","Agent-side electrical and EMC review"],limits:["Front-side templates, source format 20260206 named nets, rectangular outline, through vias and hole-free zone outlines only.","Zone cutouts and ground fills delegated to native refill; no filled-polygon parity claimed.","Native zone defaults: 0.2 mm clearance, 0.16 mm minimum thickness; actual copper may change on refill.","Structural roundtrip is not KiCad import or DRC."]}}
}

import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [input, intent, output, report] = process.argv.slice(2);
  if (!input || !intent || !output || !report || process.argv.length !== 6) throw new Error('Usage: node native_export.mjs source.kicad_pcb plan.json output.kicad_pcb report.json');
  if (fs.existsSync(output) || fs.existsSync(report) || output === report) throw new Error('Refusing overwrite');
  const data=fs.readFileSync(input);
  const sha=createHash('sha1').update('blob '+data.length+'\0').update(data).digest('hex');
  const result=exportNative(data.toString('utf8'),JSON.parse(fs.readFileSync(intent,'utf8')),sha);
  fs.writeFileSync(output,result.output,{flag:'wx'});
  fs.writeFileSync(report,JSON.stringify(result.report,null,2)+'\n',{flag:'wx'});
}
