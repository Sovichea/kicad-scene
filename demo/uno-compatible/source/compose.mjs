// Human-directed schematic composition using resolved library pins.
export function composeUno(base,plan,render,api){
 const {Sheet,uuidFactory,topNodes,tag,mm,pt,effect,Q,esc}=api;
 const u=uuidFactory(),rootId=u(),project=plan.name,sheetIds=Object.fromEntries(plan.sheets.map(s=>[s.id,u()])),rails=new Set(["GND","+5V","+3V3"]),netSheets=new Map(),definitions={},O=[2,2],off=p=>[p[0]+O[0],p[1]+O[1]];let pr=0;
 for(const s of plan.sheets){for(const c of s.parts)for(const net of Object.values(c.pins))if(net!==null){if(!netSheets.has(net))netSheets.set(net,new Set());netSheets.get(net).add(s.id)}
 const libs=topNodes(base.files[s.id+".kicad_sch"]).find(n=>tag(n)==="lib_symbols");for(const d of topNodes(libs)){const id=d.match(/^\(symbol "([^"]+)"/)?.[1];if(id)definitions[id]=d}}
 // The original library definitions remain unchanged in the fixture. For generic
 // connectors only, show pin numbers instead of redundant Pin_N names.
 const objects={...base.objects};for(const k of ["icsp","h6","h8","h10"]){const o=base.objects[k],g=o.geometry;const attributes=g.attributes.filter(n=>!["pin_names","pin_numbers"].includes(n[0])).concat([["pin_names",["offset","1.016"],["hide","yes"]]]);objects[k]={...o,geometry:{...g,attributes}};let d=definitions[o.id];for(const n of topNodes(d).filter(n=>["pin_names","pin_numbers"].includes(tag(n))))d=d.replace(n,"");definitions[o.id]=d.replace(/^(\(symbol "[^"]+")/,"$1 (pin_names (offset 1.016) (hide yes))");}
 // Dense MCU and USB connector pin labels need a smaller font to stay clear.
 const shrinkPins=d=>d.replace(/\((name|number) ([^()]*) \(effects \(font \(size 1\.27 1\.27\)\)\)\)/g,(m,k,v)=>`(${k} ${v} (effects (font (size 1 1))))`);
 for(const id of ["MCU_Microchip_ATmega:ATmega328P-P","MCU_Microchip_ATmega:ATmega16U2-M","Connector:USB_B"])if(definitions[id])definitions[id]=shrinkPins(definitions[id]);
 const cross=id=>[...netSheets].filter(([n,s])=>!rails.has(n)&&s.size>1&&s.has(id)).map(([n])=>n);
 const sh=id=>{const s=plan.sheets.find(s=>s.id===id);return new Sheet({id,title:s.title,paper:id==="usb"?"A3":"A4",parts:s.parts,objects,definitions,rootId,sheetId:sheetIds[id],fileId:u(),project,ports:cross(id),uuid:u,powerReference:()=>"#PWR"+String(++pr).padStart(4,"0")})};
 // All distances below are integer 50 mil grid units. The agent explicitly owns
 // the circuit composition. Only coordinate transforms and serialization are automated.
 function tools(s){
  const p=(ref,n,unit=1)=>{const q=s.pin(ref,n,unit);return [q[0]-O[0],q[1]-O[1]]},w=(net,...points)=>s.connect(net,...points.map(off)),l=(net,at,side="R",kind="local")=>s.label(net,off(at),side,kind),v=(net,at)=>s.powerSymbol(net,off(at)),flag=(net,at)=>s.powerFlag(net,off(at)),nc=(ref,n,unit=1)=>s.noConnect(ref,n,unit),pl=(ref,n,kind="local",len=3,unit=1)=>s.pinLabel(ref,n,kind,len,unit);
  const put=(ref,x,y,a=0,style="top",unit=1)=>{const X=x+O[0],Y=y+O[1];s.placeSymbol(ref,X,Y,a,unit);if(style==="right")s.fieldPair(ref,X+(a?7:4),Y-1,a?"middle":"start",unit);else if(style==="left")s.fieldPair(ref,X-4,Y-1,"end",unit);else if(style==="bottom")s.fieldPair(ref,X,Y+4,"middle",unit);else if(Array.isArray(style))s.fieldPair(ref,style[0]+O[0],style[1]+O[1],style[2]||"middle",unit);else s.fieldPair(ref,X,Y-6,"middle",unit)};
  const port=(net,at,side="R")=>l(net,at,side,"port"),gl=(net,at,side="R")=>l(net,at,side,"global"),B=(title,x1,y1,x2,y2,to=2)=>s.block(title,x1+O[0],y1+O[1],x2+O[0],y2+O[1],to);
  return {p,w,l,v,flag,nc,pl,put,port,gl,B}
 }
 const fields=(s,rows)=>{for(const [ref,x,y,anchor,unit=1] of rows){s.placeField(ref,'Reference',[x+O[0],y+O[1]],anchor,unit);s.placeField(ref,'Value',[x+O[0],y+O[1]+1.5],anchor,unit)}};
 const sheets=[];
 {
 const s=sh("power"),{p,w,l,v,flag,nc,pl,put,port,B}=tools(s);
 B("DC input / 5 V regulator",10,10,82,43);B("3.3 V regulator",87,10,146,43);B("Automatic USB / VIN selection",10,48,82,87);B("Comparator supply",87,48,116,87);B("Power indicator",121,48,146,87);
 put("J1",17,23,0,[17,16]);put("D1",30,21,180,[30,15]);put("U3",49,21,0,[49,15]);put("C1",38,30,0,"right");put("C2",61,30,0,"right");put("C3",72,30,0,"right");
 w("PWRIN",p("J1",1),p("D1",2));w("VIN",p("D1",1),[38,21],p("U3",3));w("VIN",[38,21],p("C1",1));w("VIN",[38,21],[38,17],[40,17]);port("VIN",[40,17]);flag("VIN",[38,18]);
 w("+5V",p("U3",2),[61,21],[72,21],[78,21]);w("+5V",[61,21],p("C2",1));w("+5V",[72,21],p("C3",1));v("+5V",[78,21]);
 w("GND",p("J1",2),[25,25],[25,32]);v("GND",[25,32]);nc("J1",3);
 w("GND",p("C1",2),[38,36],[49,36],[61,36],[72,36],p("C3",2));w("GND",p("U3",1),[49,36]);w("GND",p("C2",2),[61,36]);v("GND",[49,36]);
 put("U4",111,23,0,[111,15]);put("C4",129,30,0,"right");put("C15",93,30,0,"right");
 w("+5V",[93,21],[100,21],p("U4",1));w("+5V",[93,21],p("C15",1));w("+5V",[100,21],[100,23],p("U4",3));v("+5V",[93,21]);nc("U4",4);
 w("+3V3",p("U4",5),[129,21],[140,21]);w("+3V3",[129,21],p("C4",1));v("+3V3",[140,21]);
 w("GND",p("U4",2),[111,36],[129,36],p("C4",2));w("GND",p("C15",2),[93,36],[111,36]);v("GND",[111,36]);
 put("R1",20,59,0,"right");put("R2",20,73,0,"right");put("U5",42,66,0,[42,58]);put("Q1",60,66,0,[66,64,"start"]);
 w("VIN",p("R1",1),[20,54],[16,54]);l("VIN",[16,54],"L");
 w("VIN_DIV",p("R1",2),[20,64],p("R2",1));w("VIN_DIV",[20,64],p("U5",3));w("GND",p("R2",2),[20,80]);v("GND",[20,80]);
 w("+3V3",p("U5",2),[32,68],[32,74],[35,74]);v("+3V3",[35,74]);
 w("USB_GATE",p("U5",1),p("Q1",1));
 w("USBVCC",p("Q1",3),[62,55],[65,55]);port("USBVCC",[65,55],"R");w("USBVCC",[62,60],[58,60]);flag("USBVCC",[58,60]);
 w("+5V",p("Q1",2),[62,76],[73,76]);v("+5V",[73,76]);
 put("U5",97,66,0,[98,64,"start"],3);put("C5",108,66,0,"right");
 w("+5V",p("U5",8,3),[95,56],[108,56],p("C5",1));v("+5V",[101,56]);
 w("GND",p("U5",4,3),[95,76],[108,76],p("C5",2));v("GND",[101,76]);
 put("R3",132,60,0,"right");put("D2",132,70,270,"right");w("+5V",p("R3",1),[132,54]);v("+5V",[132,54]);w("PWR_LED_A",p("R3",2),p("D2",2));w("GND",p("D2",1),[132,78]);v("GND",[132,78]);

 // Reference/value pairs follow the actual body outlines, not symbol origins.
 for(const [ref,x,y,anchor,unit] of [["J1",17,17.5,"middle",1],["D1",30,17,"middle",1],["U3",49,17,"middle",1],["C1",40.5,29.25,"start",1],["C2",63.5,29.25,"start",1],["C3",74.5,29.25,"start",1],["U4",111,17,"middle",1],["C4",131.5,29.25,"start",1],["C15",95.5,29.25,"start",1],["R1",22,58.25,"start",1],["R2",22,72.25,"start",1],["U5",42,59.5,"middle",1],["Q1",64.5,65.25,"start",1],["U5",97,65.25,"start",3],["C5",110.5,65.25,"start",1],["R3",134,59.25,"start",1],["D2",130,69.25,"end",1]]){
  s.placeField(ref,"Reference",[x+O[0],y+O[1]],anchor,unit);
  s.placeField(ref,"Value",[x+O[0],y+O[1]+1.5],anchor,unit);
 }
 sheets.push(s);
 }
 {
 const s=sh("mcu"),{p,w,l,v,nc,pl,put,port,gl,B}=tools(s);
 B("ATmega328P and bypass",10,10,80,89,1);B("16 MHz resonator",82,19,110,52);B("Reset circuit",82,52,141,83);
 put("U1",50,50,0,[54,78,"start"]);put("C7",20,19,0,"right");put("C8",30,19,0,"right");put("C9",30,36,0,"right");put("J2",25,67,0,[25,60]);
 w("+5V",p("C7",1),[20,14],[30,14],[50,14],[52,14],p("U1",20));w("+5V",[30,14],p("C8",1));w("+5V",[50,14],p("U1",7));v("+5V",[40,14]);
 w("GND",p("C7",2),[20,24],[30,24],p("C8",2));v("GND",[25,24]);
 w("AREF",p("U1",21),[30,26],p("C9",1));w("AREF",[30,26],[23,26]);port("AREF",[23,26],"L");w("GND",p("C9",2),[30,41]);v("GND",[30,41]);
 w("GND",p("U1",8),[50,83]);v("GND",[50,83]);
 put("Y1",94,38,0,[94,33]);put("R4",94,26,270,[94,22]);
 w("XTAL1",p("U1",9),[86,38],p("Y1",1));w("XTAL1",[86,38],[86,26],p("R4",1));
 w("XTAL2",p("U1",10),[82,40],[82,49],[102,49],[102,38],p("Y1",3));w("XTAL2",[102,38],[102,26],p("R4",2));
 w("GND",p("Y1",2),[94,44]);v("GND",[94,44]);
 put("R5",104,59,0,"right");put("D3",115,59,90,"right");put("C6",92,67,270);put("SW1",128,67,0,[128,62]);
 w("RESET",p("U1",1),[98,56],[98,67],p("C6",2));w("RESET",[98,67],[104,67],[115,67],p("SW1",1));w("RESET",p("R5",2),[104,67]);w("RESET",p("D3",2),[115,67]);w("RESET",[98,67],[98,74],[101,74]);port("RESET",[101,74]);
 w("+5V",p("R5",1),[104,53],[115,53],p("D3",1));w("+5V",[115,53],[121,53]);v("+5V",[121,53]);
 w("DTR",p("C6",1),[86,67]);port("DTR",[86,67],"L");
 w("GND",p("SW1",2),[135,67],[135,73]);v("GND",[135,73]);
 for(const n of [14,15,16,17,18,19,23,24,25,26,27,28,2,3,4,5,6,11,12,13])pl("U1",n,"port",2);
 for(const n of [1,3,4,5])pl("J2",n,"local",2);
 for(const n of [2,6]){const a=p("J2",n),b=[a[0]+2,a[1]];w(n===2?"+5V":"GND",a,b);gl(n===2?"+5V":"GND",b)}
 fields(s,[["U1",52,79,"start"],["C7",22.5,18.25,"start"],["C8",32.5,18.25,"start"],["C9",32.5,35.25,"start"],["J2",25,60.75,"middle"],["Y1",94,33.5,"middle"],["R4",94,22.25,"middle"],["R5",106,58.25,"start"],["D3",117,58.25,"start"],["C6",92,63,"middle"],["SW1",128,62,"middle"]]);
 sheets.push(s);
 }
 {
 const s=sh("usb"),{p,w,l,v,nc,pl,put,port,gl,B}=tools(s);
 B("USB-to-UART controller",10,10,118,91);B("Activity LEDs",120,68,149,99);
 put("U2",83,55,0,[85,83,"start"]);put("J3",16,45,0,[16,37]);put("F1",26,30,180,"right");put("R7",45,45,270);put("R6",45,47,270,"bottom");
 w("VBUS",p("J3",1),[26,41],p("F1",1));
 w("USBVCC",p("F1",2),[26,25],[23,25]);l("USBVCC",[23,25],"L");
 w("USB_DP",p("J3",3),p("R7",1));w("U_DP",p("R7",2),p("U2",29));
 w("USB_DM",p("J3",2),p("R6",1));w("U_DM",p("R6",2),p("U2",30));
 w("GND",p("J3",4),[16,55],[14,55],p("J3","SH"));v("GND",[15,55]);
 put("Y2",42,31,0,[42,26]);put("R8",42,22,270,[42,17]);put("C10",32,36,0,"left");put("C11",52,36,0,"right");
 w("USB_XTAL1",p("Y2",1),[32,31],[32,22],p("R8",1));w("USB_XTAL1",[32,31],p("C10",1));w("USB_XTAL1",[32,22],[32,16],[60,16],[60,37],p("U2",1));
 w("USB_XTAL2",p("Y2",2),[52,31],[52,22],p("R8",2));w("USB_XTAL2",[52,31],p("C11",1));w("USB_XTAL2",[52,31],[56,31],[56,41],p("U2",2));
 w("GND",p("C10",2),[32,41],[52,41],p("C11",2));v("GND",[35,41]);
 put("R9",65,20,0,"right");put("C12",60,56,0,"left");put("C13",99,21,0,"right");put("C14",112,21,0,"right");
 w("USB_RESET",p("R9",2),[65,33],p("U2",24));l("USB_RESET",[65,26],"R");w("+5V",p("R9",1),[65,14]);v("+5V",[65,14]);
 w("UCAP",p("U2",27),[60,51],p("C12",1));w("GND",p("C12",2),[60,61]);v("GND",[60,61]);
 w("+5V",p("U2",4),[83,24],[85,24],p("U2",32));w("+5V",[85,24],[85,14],[99,14],p("C13",1));v("+5V",[92,14]);w("GND",p("C13",2),[99,26]);v("GND",[99,26]);
 w("USBVCC",p("U2",31),[81,22],[76,22]);port("USBVCC",[76,22],"L");w("USBVCC",p("C14",1),[112,13],[109,13]);l("USBVCC",[109,13],"L");w("GND",p("C14",2),[112,26]);v("GND",[112,26]);
 w("GND",p("U2",3),[83,86],[81,86],p("U2",28));v("GND",[82,86]);
 put("R12",109,63,270);put("R11",109,69,270,"bottom");
 w("USB_UART_RX",p("U2",8),[101,67],[101,63],p("R12",1));w("USB_UART_TX",p("U2",9),p("R11",1));pl("R12",2,"port",1);pl("R11",2,"port",1);
 put("R13",125,77,0,"right");put("D6",125,85,270,"right");put("R14",139,77,0,"right");put("D7",139,85,270,"right");
 w("+5V",p("R13",1),[125,72],[139,72],p("R14",1));v("+5V",[138,72]);
 w("RX_LED_A",p("R13",2),p("D6",2));w("TX_LED_A",p("R14",2),p("D7",2));
 w("RX_LED_CTL",p("U2",10),[119,71],[119,90],[125,90],p("D6",1));w("TX_LED_CTL",p("U2",11),[115,73],[115,94],[139,94],p("D7",1));
 put("R10",106,87,0,"right");w("DTR",p("U2",13),[106,77],p("R10",1));w("DTR",[106,81],[102,81]);port("DTR",[102,81],"L");w("GND",p("R10",2),[106,92]);v("GND",[106,92]);
 put("J4",30,73,0,[30,66]);for(const n of [1,3,4,5])pl("J4",n,"local",2);for(const n of [2,6]){const a=p("J4",n),b=[a[0]+2,a[1]];w(n===2?"+5V":"GND",a,b);gl(n===2?"+5V":"GND",b)}
 for(const n of [15,16,17])pl("U2",n,"local",2);for(const n of [5,6,7,12,14,18,19,20,21,22,23,25,26])nc("U2",n);
 fields(s,[["U2",85,83,"start"],["J3",16,37,"middle"],["F1",28,29.25,"start"],["R7",45,42,"middle"],["R6",45,49.25,"middle"],["Y2",42,26.5,"middle"],["R8",42,18.25,"middle"],["C10",29.5,35.25,"end"],["C11",49.5,35.25,"end"],["R9",67,19.25,"start"],["C12",57.5,55.25,"end"],["C13",101.5,20.25,"start"],["C14",114,20.25,"start"],["R12",109,59,"middle"],["R11",109,65,"middle"],["R13",127,76.25,"start"],["D6",123,84.25,"end"],["R14",141,76.25,"start"],["D7",137,84.25,"end"],["R10",108,86.25,"start"],["J4",30,66.75,"middle"]]);
 sheets.push(s);
 }
 {
 const s=sh("headers"),{p,w,l,v,nc,pl,put,port,gl,B}=tools(s);
 B("Digital expansion",10,10,77,42);B("Analog and power expansion",10,46,77,77);B("Buffered D13 status LED",82,10,139,42);
 put("J5",30,25,0,[30,16]);put("J6",61,25,0,[61,14]);put("J7",30,61,0,[30,53]);put("J8",61,61,0,[61,51]);
 for(let n=1;n<=8;n++)pl("J5",n,"port",2);
 for(let n=1;n<=10;n++){if(n!==7)pl("J6",n,"port",2);else pl("J6",n,"global",2)}
 for(let n=1;n<=6;n++)pl("J7",n,n>=5?"local":"port",2);
 nc("J8",1);for(const n of [2,4,5,6,7])pl("J8",n,"global",2);for(const n of [3,8])pl("J8",n,"port",2);
 put("U5",99,25,0,[99,18],2);put("R15",116,25,270);put("D8",126,25,180);
 pl("U5",5,"local",2,2);w("LED_BUF",p("U5",7,2),[109,25],p("R15",1));w("LED_BUF",p("U5",6,2),[91,27],[91,33],[109,33],[109,25]);w("L_LED_A",p("R15",2),p("D8",2));w("GND",p("D8",1),[134,25],[134,31]);v("GND",[134,31]);
 fields(s,[["J5",30,15,"middle"],["J6",61,13,"middle"],["J7",30,52.25,"middle"],["J8",61,50.25,"middle"],["U5",99,19,"middle",2],["R15",116,21,"middle"],["D8",126,20.5,"middle"]]);
 sheets.push(s);
 }
 const report={baseline:"5dd41d1daa578ceae6c6c148b6f3848ad7aeb57d",status:"structural_validation_native_erc_pending",sheets:{}};
 for(const s of sheets)report.sheets[s.id]=s.validate();
 const files={};for(const s of sheets){files[s.id+".kicad_sch"]=s.native();files["render/"+s.id+".svg"]=s.svg(render)}
 const root=[`(kicad_sch (version 20260306) (generator "kicad_scene_author") (generator_version "0.1") (uuid ${Q(rootId)}) (paper "A4") (title_block (title "Uno-compatible functional hierarchy") (rev "PoC")) (lib_symbols)`];
 // Functional rows share port y coordinates; actual wires rather than label islands.
 const signalRows=['D0_RX','D1_TX','A0','A1','A2','A3','A4_SDA','A5_SCL','AREF','D2','D3','D4','D5','D6','D7','D8','D9','D10','D11_MOSI','D12_MISO','D13_SCK','RESET'];
 const layouts={usb:{x:25,y:16,w:48,h:17,pins:[['USBVCC','R',21],['D1_TX','R',24],['D0_RX','R',27],['DTR','R',30]]},power:{x:130,y:16,w:52,h:17,pins:[['USBVCC','L',21],['VIN','R',27]]},mcu:{x:25,y:44,w:48,h:72,pins:[['DTR','R',47],...signalRows.map((n,i)=>[n,'R',50+i*3])]},headers:{x:130,y:44,w:52,h:72,pins:[...signalRows.map((n,i)=>[n,'L',50+i*3]),['VIN','R',47]]}};
 const wire=(a,b)=>root.push(`(wire (pts (xy ${pt(a)}) (xy ${pt(b)})) (stroke (width 0) (type default)) (uuid ${Q(u())}))`);
 const dot=p=>root.push(`(junction (at ${pt(p)}) (diameter 0) (color 0 0 0 0) (uuid ${Q(u())}))`);
 const label=(n,p)=>root.push(`(label ${Q(n)} (at ${pt(p)} 0) ${effect(1.0,'left bottom')} (uuid ${Q(u())}))`);
 for(let i=0;i<sheets.length;i++){
  const s=sheets[i],{x,y,w,h,pins}=layouts[s.id],expected=cross(s.id).sort();
  if(JSON.stringify(pins.map(p=>p[0]).sort())!==JSON.stringify(expected))throw Error('root pin inventory changed '+s.id);
  const nodes=pins.map(([n,side,row])=>`(pin ${Q(n)} bidirectional (at ${pt([side==='L'?x:x+w,row])} ${side==='L'?180:0}) ${effect(1.27,side==='L'?'left':'right')} (uuid ${Q(u())}))`);
  root.push(`(sheet (at ${pt([x,y])}) (size ${pt([w,h])}) (stroke (width 0.254) (type default)) (fill (color 0 0 0 0)) (uuid ${Q(sheetIds[s.id])}) (property "Sheetname" ${Q(s.title)} (at ${pt([x,y-1])} 0) ${effect(1.27,'left bottom')}) (property "Sheetfile" ${Q(s.id+'.kicad_sch')} (at ${pt([x,y+h+1])} 0) ${effect(1.27,'left top')}) ${nodes.join(' ')} (instances (project ${Q(project)} (path ${Q('/'+rootId)} (page ${Q(String(i+2))})))))`);
 }
 wire([73,21],[130,21]);label('USBVCC',[87,21]);
 wire([182,27],[187,27]);wire([187,27],[187,47]);wire([187,47],[182,47]);label('VIN',[185,27]);
 wire([73,30],[78,30]);wire([78,30],[78,47]);wire([78,47],[73,47]);label('DTR',[74,30]);
 for(const [i,n] of signalRows.entries()){
  const y=50+i*3;
  if(n==='D0_RX'||n==='D1_TX'){
   const x=n==='D0_RX'?94:106,uy=n==='D0_RX'?27:24;
   wire([73,uy],[x,uy]);wire([x,uy],[x,y]);wire([73,y],[x,y]);wire([x,y],[130,y]);dot([x,y]);
  }else wire([73,y],[130,y]);
  label(n,[113,y]);
 }
 for(const [text,x,y,size] of [['Uno-compatible functional hierarchy',25,130,2.54],['ATmega328P application MCU; ATmega16U2 USB serial interface.',25,135,1.27],['16 MHz clock; 5 V and 3.3 V rails; Arduino-compatible headers.',25,138,1.27]])root.push(`(text ${Q(text)} (at ${pt([x,y])} 0) ${effect(size,'left')} (uuid ${Q(u())}))`);
 root.push('(sheet_instances (path "/" (page "1"))) (embedded_fonts no))');files[project+".kicad_sch"]=root.join("\n")+"\n";
 Object.assign(files,api.projectFiles(files,project));
 files["composition-report.json"]=JSON.stringify(report,null,2)+"\n";return {files,report}
}
