export function synthesize(source,plan){
 const q=JSON.stringify,num=x=>String(Math.round(x*1e6)/1e6),mm=x=>Number(num(Number(x)*.0254)),f=x=>num(mm(x)),rad=x=>x*Math.PI/180;
 const tx=l=>l.match(/"(?:\\.|[^"\\])*"|\S+/g)||[],dec=x=>x.startsWith('"')?JSON.parse(x):x;
 const effect=(z=1.0,j="")=>`(effects (font (size ${z} ${z})) ${j})`;
 const native=x=>"("+x.map(y=>Array.isArray(y)?native(y):String(y)).join(" ")+")";
 const e={I:"input",O:"output",B:"bidirectional",T:"tri_state",P:"passive",U:"unspecified",W:"power_in",w:"power_out",C:"open_collector",E:"open_emitter",N:"no_connect"},dir={R:0,U:90,L:180,D:270};
 const symbols={}, objects={}, libfiles={};let counter=0;const uid=()=>`c1300000-1234-4a00-9000-${(++counter).toString(16).padStart(12,"0")}`;
 const parse=s=>{const t=s.match(/"(?:\\.|[^"\\])*"|[()]|[^\s()"]+/g)||[];let i=0;function rec(){const a=t[i++];if(a!=="("){if(a===undefined||a===")")throw Error("malformed");return a.startsWith('"')?JSON.parse(a):a}const v=[];while(t[i]!==")"){if(i>=t.length)throw Error("unclosed");v.push(rec())}i++;return v}const r=rec();if(i!==t.length)throw Error("trailing tokens");return r};
 const all=(a,k)=>a.filter(x=>Array.isArray(x)&&x[0]===k),get=(a,k)=>all(a,k)[0];
 for(const [k,s] of Object.entries(source.symbols)){
  const name=s.id.split(":")[1], lines=s.legacy.split("\n"),h=tx(lines[0]),groups={},props=[],attr=[["pin_names",["offset",f(h[4])],...(h[5]==="N"?[["hide","yes"]]:[])],...(h[6]==="N"?[["pin_numbers",["hide","yes"]]]:[])];
  const group=(u,t)=>groups[u+":"+t]??={name:`${name}_${u}_${t}`,unit:+u,style:+t,unit_name:"",pins:[],graphics:[]};let draw=false;
  for(const line of lines){if(line==="DRAW"){draw=true;continue}if(line==="ENDDRAW"){draw=false;continue}const a=tx(line);if(!a.length)continue;
   if(/^F[0-3]$/.test(a[0])){const field=["Reference","Value","Footprint","Datasheet"][+a[0][1]];props.push(["property",field,field==="Value"?name:dec(a[1]),["at",f(a[2]),f(a[3]),a[5]==="V"?"90":"0"],...(a[6]==="I"?[["hide","yes"]]:[]),["effects",["font",["size",f(a[4]),f(a[4])]]]]);continue}
   if(!draw)continue;
   const pt=(t,x,y)=>[t,f(x),f(y)],stroke=w=>["stroke",["width",f(w)],["type","default"]],fill=z=>["fill",["type",z==="f"?"background":z==="F"?"outline":"none"]];let g,z;
   if(a[0]==="S"){g=group(a[5],a[6]);z=["rectangle",pt("start",a[1],a[2]),pt("end",a[3],a[4]),stroke(a[7]),fill(a[8])]}
   else if(a[0]==="P"){g=group(a[2],a[3]);let pts=[];for(let j=0;j<+a[1];j++)pts.push(pt("xy",a[5+j*2],a[6+j*2]));z=["polyline",["pts",...pts],stroke(a[4]),fill(a[5+2*+a[1]])]}
   else if(a[0]==="C"){g=group(a[4],a[5]);z=["circle",pt("center",a[1],a[2]),["radius",f(a[3])],stroke(a[6]),fill(a[7])]}
   else if(a[0]==="A"){g=group(a[6],a[7]);const mid=(+a[4]+ +a[5])/20;z=["arc",pt("start",a[10],a[11]),pt("mid",+a[1]+ +a[3]*Math.cos(rad(mid)),+a[2]+ +a[3]*Math.sin(rad(mid))),pt("end",a[12],a[13]),stroke(a[8]),fill(a[9])]}
   else if(a[0]==="X"){a[2]=s.pin_mapping?.[a[2]]??a[2];g=group(a[9],a[10]);const style=a[12]||"",styles={"":"line",I:"inverted",C:"clock",CI:"inverted_clock",IC:"inverted_clock"};if(!e[a[11]]||!(style.replace("N","") in styles))throw Error("unsupported pin "+line);g.pins.push({number:a[2],name:a[1]==="~"?"":a[1],electrical_type:e[a[11]],style:styles[style.replace("N","")],at:[mm(a[3]),mm(a[4]),dir[a[6]]],length_mm:mm(a[5]),hidden:style.includes("N"),attributes:[["name",a[1],["effects",["font",["size",f(a[8]),f(a[8])]]]],["number",a[2],["effects",["font",["size",f(a[7]),f(a[7])]]]]],alternates:[]});continue}
   else throw Error("unsupported legacy graphic "+line);g.graphics.push(z)
  }
  const geom={groups:Object.values(groups),properties:props,attributes:attr,pin_numbers:[...new Set(Object.values(groups).flatMap(g=>g.pins.map(p=>p.number)))]};
  const pin=p=>`(pin ${p.electrical_type} ${p.style} (at ${p.at.map(num).join(" ")}) (length ${num(p.length_mm)}) ${p.hidden?"(hide yes)":""} (name ${q(p.name)} ${native(p.attributes[0][2])}) (number ${q(p.number)} ${native(p.attributes[1][2])}))`;
  const def=id=>`(symbol ${q(id)} ${attr.map(native).join(" ")} (in_bom yes) (on_board yes) ${props.map(p=>`(property ${q(p[1])} ${q(p[2])} ${p.slice(3).map(native).join(" ")})`).join(" ")} ${geom.groups.map(g=>`(symbol ${q(g.name)} ${g.graphics.map(native).join(" ")} ${g.pins.map(pin).join(" ")})`).join("\n")})`;
  symbols[k]={definition:def(s.id),geometry:geom};(libfiles[s.id.split(":")[0]]??=[]).push(def(name));
  objects[k]={schema:"kicad-scene-library-object/1",kind:"symbol",id:s.id,library:s.id.split(":")[0],name,geometry:geom,metadata:{unit_count:+h[7],body_styles:[1],pin_count:geom.pin_numbers.length},coordinates:{units:"mm",space:"native symbol local, y up"}};
 }
 const root=uid(),sheetIds=Object.fromEntries(plan.sheets.map(s=>[s.id,uid()])),files={},views=[],netlist={},partPins={},expected=[];let ncCount=0,physicalPinCount=0;
 const grid=x=>Math.ceil(x/1.27)*1.27;
 for(const s of plan.sheets){let x=15.24,y=17.78,rowH=0;const placements=[],wire=[],label=[],nc=[],inst=[],used=new Set();
  for(const c of s.parts){const sym=symbols[c.k],obj=objects[c.k];used.add(c.k);const gs=sym.geometry.groups.filter(g=>[0,c.unit].includes(g.unit)&&[0,1].includes(g.style)),pins=gs.flatMap(g=>g.pins),keys=new Set(pins.map(p=>p.number));
   if(keys.size!==Object.keys(c.pins).length||[...keys].some(k=>!(k in c.pins)))throw Error("pin coverage "+c.ref+" unit "+c.unit);
   partPins[c.ref]??={k:c.k,footprint:c.footprint,pins:[]};if(partPins[c.ref].k!==c.k||partPins[c.ref].footprint!==c.footprint)throw Error("unit conflict");for(const k of keys){if(partPins[c.ref].pins.includes(k))throw Error("duplicate pin");partPins[c.ref].pins.push(k)}
   let box=[-2,-2,2,2];const grow=(a,b)=>box=[Math.min(box[0],a),Math.min(box[1],b),Math.max(box[2],a),Math.max(box[3],b)];
   for(const g of gs)for(const z of g.graphics){for(const a of z.slice(1))if(Array.isArray(a)&&["start","mid","end","center"].includes(a[0]))grow(+a[1],-a[2]);for(const a of get(z,"pts")?.slice(1)||[])grow(+a[1],-a[2]);if(z[0]==="circle"){const a=get(z,"center"),r=+get(z,"radius")[1];grow(+a[1]-r,-a[2]-r);grow(+a[1]+r,-a[2]+r)}}
   for(const p of pins){let a=p.at[0],b=-p.at[1],d=rad(p.at[2]),v=c.pins[p.number],len=v===null?0:5.08+String(v).length*.8+4;grow(a,b);grow(a-Math.cos(d)*len,b+Math.sin(d)*len)}
   let w=grid(Math.max(box[2]-box[0]+13,39,c.value.length*1.15+10)),height=grid(box[3]-box[1]+22);
   if(x+w>560&&x>15.24){x=15.24;y+=rowH;rowH=0}const cx=grid(x-box[0]+6.35),cy=grid(y-box[1]+7.62);x+=w;rowH=Math.max(rowH,height);
   const sid=uid(),at=`${num(cx)} ${num(cy)}`,titleY=num(cy+box[1]-3),valueY=num(cy+box[3]+3);
   inst.push(`(symbol (lib_id ${q(obj.id)}) (at ${at} 0) (unit ${c.unit}) (in_bom yes) (on_board yes) (dnp no) (uuid ${q(sid)}) (property "Reference" ${q(c.ref)} (at ${num(cx)} ${titleY} 0) ${effect(1.27)}) (property "Value" ${q(c.value)} (at ${num(cx)} ${valueY} 0) ${effect(1.0)}) (property "Footprint" ${q(c.footprint)} (at ${at} 0) (hide yes) ${effect()}) (property "Datasheet" "" (at ${at} 0) (hide yes) ${effect()}) ${[...keys].map(k=>`(pin ${q(k)} (uuid ${q(uid())}))`).join(" ")} (instances (project ${q(plan.name)} (path ${q("/"+root+"/"+sheetIds[s.id])} (reference ${q(c.ref)}) (unit ${c.unit})))))`);
   const endpoints=new Map(),display=[];
   for(const p of pins){physicalPinCount++;const net=c.pins[p.number],a=num(cx+p.at[0]),b=num(cy-p.at[1]),key=a+","+b;expected.push({sheet:s.id,ref:c.ref,pin:p.number,net,x:a,y:b});if(net!==null)(netlist[net]??=[]).push(c.ref+"."+p.number);else ncCount++;
    if(endpoints.has(key)){if(endpoints.get(key)!==net)throw Error("stacked pin conflicting nets");continue}endpoints.set(key,net);
    if(net===null){nc.push(`(no_connect (at ${a} ${b}) (uuid ${q(uid())}))`);display.push({x:+a,y:+b,nc:true});continue}
    const d=rad(p.at[2]),ex=num(+a-Math.cos(d)*5.08),ey=num(+b+Math.sin(d)*5.08),angle=({0:0,90:270,180:180,270:90})[p.at[2]];
    wire.push(`(wire (pts (xy ${a} ${b}) (xy ${ex} ${ey})) (stroke (width 0) (type default)) (uuid ${q(uid())}))`);
    label.push(`(global_label ${q(net)} (shape passive) (at ${ex} ${ey} ${angle}) ${effect(.9,"(justify left)")} (uuid ${q(uid())}) (property "Intersheetrefs" "\${INTERSHEET_REFS}" (at ${ex} ${ey} 0) (hide yes) ${effect(.9)}))`);display.push({x:+a,y:+b,ex:+ex,ey:+ey,net,direction:p.at[2]})
   }
   placements.push({k:c.k,ref:c.ref,unit:c.unit,value:c.value,x:cx,y:cy,box,display});
  }
  if(y+rowH>395)throw Error("sheet packing overflow "+s.id);
  files[s.id+".kicad_sch"]=`(kicad_sch (version 20260306) (generator "kicad_scene_experiment") (generator_version "0.1") (uuid ${q(uid())}) (paper "A2") (title_block (title ${q(s.title)}) (rev "PoC")) (lib_symbols ${[...used].map(k=>symbols[k].definition).join("\n")})\n${wire.join("\n")}\n${label.join("\n")}\n${nc.join("\n")}\n${inst.join("\n")}\n(embedded_fonts no))\n`;
  views.push({id:s.id,title:s.title,placed:placements,width:594,height:420});
 }
 const blocks=plan.sheets.map((s,i)=>{let x=25+(i%2)*130,y=30+Math.floor(i/2)*75;return `(sheet (at ${x} ${y}) (size 110 45) (stroke (width 0.254) (type default)) (fill (color 0 0 0 0.0000)) (uuid ${q(sheetIds[s.id])}) (property "Sheetname" ${q(s.title)} (at ${x} ${y-1.27} 0) ${effect(1.27,"(justify left bottom)")}) (property "Sheetfile" ${q(s.id+".kicad_sch")} (at ${x} ${y+46.27} 0) ${effect(1.27,"(justify left top)")}) (instances (project ${q(plan.name)} (path ${q("/"+root)} (page ${q(String(i+2))})))))`});
 files[plan.name+".kicad_sch"]=`(kicad_sch (version 20260306) (generator "kicad_scene_experiment") (generator_version "0.1") (uuid ${q(root)}) (paper "A4") (title_block (title "Uno-compatible circuit synthesis experiment") (rev "PoC")) (lib_symbols) ${blocks.join("\n")} (sheet_instances (path "/" (page "1"))) (embedded_fonts no))\n`;
 // independent parse of emitted native wire/label endpoints and all pin assignments.
 let connected=0,markers=0,stubs=0;const rootNode=parse(files[plan.name+".kicad_sch"]);if(all(rootNode,"sheet").length!==plan.sheets.length)throw Error("root count");
 for(const s of plan.sheets){const b=parse(files[s.id+".kicad_sch"]),labs=new Map(),wires=new Map(),ncs=new Set();if(all(b,"symbol").length!==s.parts.length)throw Error("instance count");for(const l of all(b,"global_label")){const a=get(l,"at");labs.set(a[1]+","+a[2],l[1])}for(const w of all(b,"wire")){const pts=get(w,"pts"),a=pts[1].slice(1).join(","),z=pts[2].slice(1).join(",");if(wires.has(a)||!labs.has(z))throw Error("invalid wire graph");wires.set(a,labs.get(z));stubs++}for(const v of all(b,"no_connect")){ncs.add(get(v,"at").slice(1).join(","));markers++}for(const p of expected.filter(p=>p.sheet===s.id)){const key=p.x+","+p.y;if(p.net===null){if(!ncs.has(key))throw Error("missing no connect")}else{if(wires.get(key)!==p.net)throw Error("label mismatch "+p.ref+"."+p.pin);connected++}}}
 const parity=[];for(const [k,f] of Object.entries(source.footprints)){const b=parse(f.text),pads=new Set(all(b,"pad").filter(p=>p[1]&&p[2]!=="np_thru_hole"&&get(p,"layers")?.slice(1).some(l=>l.endsWith(".Cu")||l==="*.Cu")).map(p=>p[1]));const c=Object.entries(partPins).find(([r,p])=>p.k===k),p=c[1].pins;parity.push({ref:c[0],symbol_pin_count:p.length,pad_count:pads.size,missing:p.filter(n=>!pads.has(n)),extra:[...pads].filter(n=>!p.includes(n))})}
 for(const [l,defs] of Object.entries(libfiles))files["input/symbols/"+l+".kicad_sym"]=`(kicad_symbol_lib (version 20231120) (generator "kicad_scene_experiment")\n${defs.join("\n")}\n)\n`;
 for(const f of Object.values(source.footprints))files["input/footprints/"+f.path]=f.text;
 return {files,objects,views,report:{status:"structural_pass_native_erc_pending",sheets:plan.sheets.length+1,physical_components:Object.keys(partPins).length,symbol_instances:plan.sheets.reduce((n,s)=>n+s.parts.length,0),library_symbols:Object.keys(symbols).length,pin_records:physicalPinCount,connected_pin_records:connected,explicit_nc_pin_records:ncCount,no_connect_markers:markers,wire_stubs:stubs,nets:Object.keys(netlist).length,singletons:Object.entries(netlist).filter(([k,v])=>v.length===1),mcu_footprint_parity:parity,netlist}};
}
