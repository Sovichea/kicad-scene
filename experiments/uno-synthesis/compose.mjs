// Human-directed schematic composition using resolved library pins.
export function composeUno(base,plan,render,api){
 const {Sheet,uuidFactory,topNodes,tag,mm,pt,effect,Q,esc}=api;
 const u=uuidFactory(),rootId=u(),project=plan.name,sheetIds=Object.fromEntries(plan.sheets.map(s=>[s.id,u()])),rails=new Set(["GND","+5V","+3V3"]),netSheets=new Map(),definitions={};let pr=0;
 for(const s of plan.sheets){for(const c of s.parts)for(const net of Object.values(c.pins))if(net!==null){if(!netSheets.has(net))netSheets.set(net,new Set());netSheets.get(net).add(s.id)}
 const libs=topNodes(base.files[s.id+".kicad_sch"]).find(n=>tag(n)==="lib_symbols");for(const d of topNodes(libs)){const id=d.match(/^\(symbol "([^"]+)"/)?.[1];if(id)definitions[id]=d}}
 const cross=id=>[...netSheets].filter(([n,s])=>!rails.has(n)&&s.size>1&&s.has(id)).map(([n])=>n);
 const sh=id=>{const s=plan.sheets.find(s=>s.id===id);return new Sheet({id,title:s.title,paper:id==="usb"?"A3":"A4",parts:s.parts,objects:base.objects,definitions,rootId,sheetId:sheetIds[id],fileId:u(),project,ports:cross(id),uuid:u,powerReference:()=>"#PWR"+String(++pr).padStart(4,"0")})};
 // All distances below are integer 50 mil grid units. The agent explicitly owns
 // the circuit composition. Only coordinate transforms and serialization are automated.
 function tools(s){
  const p=(ref,n,unit=1)=>s.pin(ref,n,unit),w=(net,...points)=>s.connect(net,...points),l=(net,at,side="R",kind="local")=>s.label(net,at,side,kind),v=(net,at)=>s.powerSymbol(net,at),nc=(ref,n,unit=1)=>s.noConnect(ref,n,unit),pl=(ref,n,kind="local",len=3,unit=1)=>s.pinLabel(ref,n,kind,len,unit);
  const put=(ref,x,y,a=0,style="top",unit=1)=>{s.placeSymbol(ref,x,y,a,unit);if(style==="right")s.fieldPair(ref,x+(a?7:4),y-1,a?"middle":"start",unit);else if(style==="left")s.fieldPair(ref,x-4,y-1,"end",unit);else if(style==="bottom")s.fieldPair(ref,x,y+4,"middle",unit);else if(Array.isArray(style))s.fieldPair(ref,style[0],style[1],style[2]||"middle",unit);else s.fieldPair(ref,x,y-6,"middle",unit)};
  const port=(net,at,side="R")=>l(net,at,side,"port"),gl=(net,at,side="R")=>l(net,at,side,"global");
  return {p,w,l,v,nc,pl,put,port,gl}
 }
 const sheets=[];
 {
 const s=sh("power"),{p,w,l,v,nc,pl,put,port}=tools(s);
 s.block("DC input / 5 V regulator",8,10,82,43).block("3.3 V regulator",87,10,146,43).block("Automatic USB / VIN selection",8,48,82,87).block("Comparator supply",87,48,116,87).block("Power indicator",121,48,146,87);
 put("J1",17,23,0,[17,16]);put("D1",30,21,180,[30,15]);put("U3",49,21,0,[49,15]);put("C1",38,30,0,"right");put("C2",61,30,0,"right");put("C3",72,30,0,"right");
 w("PWRIN",p("J1",1),p("D1",2));w("VIN",p("D1",1),[38,21],p("U3",3));w("VIN",[38,21],p("C1",1));w("VIN",[38,21],[38,17],[40,17]);port("VIN",[40,17]);
 w("+5V",p("U3",2),[61,21],[72,21],[78,21]);w("+5V",[61,21],p("C2",1));w("+5V",[72,21],p("C3",1));v("+5V",[78,21]);
 w("GND",p("J1",2),[25,25],[25,32]);v("GND",[25,32]);nc("J1",3);
 w("GND",p("C1",2),[38,36],[49,36],[61,36],[72,36],p("C3",2));w("GND",p("U3",1),[49,36]);w("GND",p("C2",2),[61,36]);v("GND",[49,36]);
 put("U4",111,23,0,[111,15]);put("C4",129,30,0,"right");
 w("+5V",[93,21],[100,21],p("U4",1));w("+5V",[100,21],[100,23],p("U4",3));v("+5V",[93,21]);nc("U4",4);
 w("+3V3",p("U4",5),[129,21],[140,21]);w("+3V3",[129,21],p("C4",1));v("+3V3",[140,21]);
 w("GND",p("U4",2),[111,36],[129,36],p("C4",2));v("GND",[111,36]);
 put("R1",20,59,0,"right");put("R2",20,73,0,"right");put("U5",42,66,0,[42,58]);put("Q1",60,66,0,[66,64,"start"]);
 w("VIN",p("R1",1),[20,54],[16,54]);l("VIN",[16,54],"L");
 w("VIN_DIV",p("R1",2),[20,64],p("R2",1));w("VIN_DIV",[20,64],p("U5",3));w("GND",p("R2",2),[20,80]);v("GND",[20,80]);
 w("+3V3",p("U5",2),[32,68],[32,74]);v("+3V3",[32,74]);
 w("USB_GATE",p("U5",1),p("Q1",1));
 w("USBVCC",p("Q1",3),[62,55],[65,55]);port("USBVCC",[65,55],"R");
 w("+5V",p("Q1",2),[62,76],[73,76]);v("+5V",[73,76]);
 put("U5",97,66,0,[98,64,"start"],3);put("C5",108,66,0,"right");
 w("+5V",p("U5",8,3),[95,56],[108,56],p("C5",1));v("+5V",[101,56]);
 w("GND",p("U5",4,3),[95,76],[108,76],p("C5",2));v("GND",[101,76]);
 put("R3",132,60,0,"right");put("D2",132,70,270,"right");w("+5V",p("R3",1),[132,54]);v("+5V",[132,54]);w("PWR_LED_A",p("R3",2),p("D2",2));w("GND",p("D2",1),[132,78]);v("GND",[132,78]);

 // Reference/value pairs follow the actual body outlines, not symbol origins.
 for(const [ref,x,y,anchor,unit] of [["J1",17,17.5,"middle",1],["D1",30,17,"middle",1],["U3",49,17,"middle",1],["C1",40.5,29.25,"start",1],["C2",63.5,29.25,"start",1],["C3",74.5,29.25,"start",1],["U4",111,17,"middle",1],["C4",131.5,29.25,"start",1],["R1",22,58.25,"start",1],["R2",22,72.25,"start",1],["U5",42,59.5,"middle",1],["Q1",64.5,65.25,"start",1],["U5",97,65.25,"start",3],["C5",110.5,65.25,"start",1],["R3",134,59.25,"start",1],["D2",130,69.25,"end",1]]){
  s.placeField(ref,"Reference",[x,y],anchor,unit);
  s.placeField(ref,"Value",[x,y+1.5],anchor,unit);
 }
 sheets.push(s);
 }
 {
 const s=sh("mcu"),{p,w,l,v,nc,pl,put,port,gl}=tools(s);
 s.block("ATmega328P and local bypass",8,10,114,111).block("16 MHz resonator",116,10,184,57).block("Reset and auto-reset",116,59,224,103).block("ISP programming",8,113,114,140);
 put("U1",85,59,0,[95,94,"start"]);put("C7",42,24,0,"right");put("C8",57,24,0,"right");put("C9",62,50,0,"right");put("J2",62,127,0,[62,118]);
 w("+5V",p("C7",1),[42,17],[57,17],[85,17],[87,17],p("U1",20));w("+5V",[57,17],p("C8",1));w("+5V",[85,17],p("U1",7));v("+5V",[70,17]); // split point on shared rail
 w("GND",p("C7",2),[42,35],[57,35],p("C8",2));v("GND",[49,35]);
 w("AREF",p("U1",21),[62,35],p("C9",1));w("GND",p("C9",2),[62,58]);v("GND",[62,58]);w("AREF",[62,35],[62,43],[53,43]);port("AREF",[53,43],"L");
 w("GND",p("U1",8),[85,96]);v("GND",[85,96]);
 put("Y1",140,36,0,[140,30]);put("R4",140,24,270);
 w("XTAL1",p("U1",9),[120,47],[120,36],p("Y1",1));w("XTAL1",[120,36],[120,24],p("R4",1));
 w("XTAL2",p("U1",10),[124,49],[124,53],[162,53],[162,36],p("Y1",3));w("XTAL2",[162,36],[162,24],p("R4",2));
 w("GND",p("Y1",2),[140,45]);v("GND",[140,45]);
 put("R5",159,73,0,"right");put("D3",174,73,90,"right");put("C6",139,84,270);put("SW1",190,84,0,[190,77]);
 w("RESET",p("U1",1),[150,65],[150,84],p("C6",2));w("RESET",[150,84],[159,84],[174,84],p("SW1",1));w("RESET",p("R5",2),[159,84]);w("RESET",p("D3",2),[174,84]);w("RESET",[150,84],[150,92],[154,92]);port("RESET",[154,92]);
 w("+5V",p("R5",1),[159,67],[174,67],p("D3",1));v("+5V",[166,67]);
 w("DTR",p("C6",1),[130,84]);port("DTR",[130,84],"L");
 w("GND",p("SW1",2),[201,84],[201,92]);v("GND",[201,92]);
 // Pin labels are intentional inter-sheet interfaces, not replacements for subcircuit wires.
 for(const n of [14,15,16,17,18,19,23,24,25,26,27,28,2,3,4,5,6,11,12,13])pl("U1",n,"port",3);
 for(const n of [1,3,4,5])pl("J2",n,"local",4);
 // Dense connector supply pins retain global names; the other supply occurrences use stock symbols.
 for(const n of [2,6]){const a=p("J2",n),b=[a[0]+5,a[1]];w(n===2?"+5V":"GND",a,b);gl(n===2?"+5V":"GND",b)}
 sheets.push(s);
 }
 {
 const s=sh("usb"),{p,w,l,v,nc,pl,put,port,gl}=tools(s);
 s.block("USB-to-UART controller",8,10,169,101).block("Activity LEDs",171,85,224,129).block("DTR pull-down",135,103,158,129).block("USB ISP",8,104,82,130);
 put("U2",117,65,0,[125,95,"start"]);put("J3",25,55,0,[25,42]);put("F1",25,23,180,"right");put("R7",55,51,270);put("R6",55,61,270,"bottom");
 w("VBUS",p("J3",1),[34,51],[34,30],[25,30],p("F1",1));
 w("USBVCC",p("F1",2),[25,15],[30,15]);l("USBVCC",[30,15]);
 w("USB_DP",p("J3",3),[40,55],[40,51],p("R7",1));w("U_DP",p("R7",2),[72,51],[72,55],p("U2",29));
 w("USB_DM",p("J3",2),[40,57],[40,61],p("R6",1));w("U_DM",p("R6",2),[72,61],[72,57],p("U2",30));
 w("GND",p("J3",4),[25,72],[23,72],p("J3",5));v("GND",[24,72]);
 put("Y2",56,29,0,[56,23]);put("R8",56,19,270,[56,12]);put("C10",44,36,0,"left");put("C11",70,36,0,"right");
 w("USB_XTAL1",p("Y2",1),[44,29],[44,19],p("R8",1));w("USB_XTAL1",[44,29],p("C10",1));w("USB_XTAL1",[44,19],[44,16],[91,16],[91,47],p("U2",1));
 w("USB_XTAL2",p("Y2",2),[70,29],[70,19],p("R8",2));w("USB_XTAL2",[70,29],p("C11",1));w("USB_XTAL2",[70,29],[86,29],[86,51],p("U2",2));
 w("GND",p("C10",2),[44,43],[70,43],p("C11",2));v("GND",[56,43]);
 put("R9",96,33,0,"right");put("C12",94,75,0,"left");put("C13",139,25,0,"right");put("C14",154,25,0,"right");
 w("USB_RESET",p("R9",2),[96,43],p("U2",24));l("USB_RESET",[96,43],"R");w("+5V",p("R9",1),[96,23]);v("+5V",[96,23]);
 w("UCAP",p("U2",27),[94,61],p("C12",1));w("GND",p("C12",2),[94,83]);v("GND",[94,83]);
 w("+5V",p("U2",4),[117,32],[119,32],p("U2",32));w("+5V",[119,32],[119,16],[139,16],p("C13",1));v("+5V",[130,16]);w("GND",p("C13",2),[139,32]);v("GND",[139,32]);
 w("USBVCC",p("U2",31),[115,21],[109,21]);port("USBVCC",[109,21],"L");w("USBVCC",p("C14",1),[154,16],[151,16]);l("USBVCC",[151,16],"L");w("GND",p("C14",2),[154,32]);v("GND",[154,32]);
 w("GND",p("U2",3),[117,95],[115,95],p("U2",28));v("GND",[116,95]);
 put("R12",154,71,270);put("R11",154,79,270,[154,73]);
 w("USB_UART_RX",p("U2",8),[139,77],[139,71],p("R12",1));w("USB_UART_TX",p("U2",9),p("R11",1));pl("R12",2,"port",4);pl("R11",2,"port",4);
 put("R13",184,98,0,"right");put("D6",184,110,270,"right");put("R14",204,98,0,"right");put("D7",204,110,270,"right");
 w("+5V",p("R13",1),[184,92],[204,92],p("R14",1));v("+5V",[194,92]);
 w("RX_LED_A",p("R13",2),p("D6",2));w("TX_LED_A",p("R14",2),p("D7",2));
 w("RX_LED_CTL",p("U2",10),[168,81],[168,114],[184,114],p("D6",1));w("TX_LED_CTL",p("U2",11),[163,83],[163,120],[204,120],p("D7",1));
 put("R10",147,114,0,"right");w("DTR",p("U2",13),[147,87],p("R10",1));w("DTR",[147,92],[155,92]);port("DTR",[155,92]);w("GND",p("R10",2),[147,122]);v("GND",[147,122]);
 put("J4",55,117,0,[55,109]);for(const n of [1,3,4,5])pl("J4",n,"local",4);for(const n of [2,6]){const a=p("J4",n),b=[a[0]+5,a[1]];w(n===2?"+5V":"GND",a,b);gl(n===2?"+5V":"GND",b)}
 for(const n of [15,16,17])pl("U2",n,"local",4);for(const n of [5,6,7,12,14,18,19,20,21,22,23,25,26])nc("U2",n);
 sheets.push(s);
 }
 {
 const s=sh("headers"),{p,w,l,v,nc,pl,put,port,gl}=tools(s);
 s.block("Digital expansion",8,10,114,64).block("Analog and power expansion",8,68,114,122).block("Buffered D13 status LED",121,10,224,64);
 put("J5",43,34,0,[43,20]);put("J6",95,36,0,[95,20]);put("J7",43,92,0,[43,80]);put("J8",95,92,0,[95,78]);
 for(let n=1;n<=8;n++)pl("J5",n,"port",5);
 for(let n=1;n<=10;n++){if(n!==7)pl("J6",n,"port",5);else pl("J6",n,"global",5)}
 for(let n=1;n<=6;n++)pl("J7",n,n>=5?"local":"port",5);
 nc("J8",1);for(const n of [2,4,5,6,7])pl("J8",n,"global",5);for(const n of [3,8])pl("J8",n,"port",5);
 put("U5",158,40,0,[158,31],2);put("R15",183,40,270);put("D8",199,40,180);
 pl("U5",5,"local",4,2);w("LED_BUF",p("U5",7,2),[173,40],p("R15",1));w("LED_BUF",p("U5",6,2),[146,42],[146,53],[173,53],[173,40]);w("L_LED_A",p("R15",2),p("D8",2));w("GND",p("D8",1),[211,40],[211,48]);v("GND",[211,48]);
 sheets.push(s);
 }
 const report={baseline:"5dd41d1daa578ceae6c6c148b6f3848ad7aeb57d",status:"structural_validation_native_erc_pending",sheets:{}};
 for(const s of sheets)report.sheets[s.id]=s.validate();
 const files={};for(const s of sheets){files[s.id+".kicad_sch"]=s.native();files["render/"+s.id+".svg"]=s.svg(render)}
 const root=[`(kicad_sch (version 20260306) (generator "kicad_scene_author") (generator_version "0.1") (uuid ${Q(rootId)}) (paper "A3") (title_block (title "Uno-compatible functional hierarchy") (rev "PoC")) (lib_symbols)`];
 for(let i=0;i<sheets.length;i++){let s=sheets[i],x=20+(i%2)*155,y=20+Math.floor(i/2)*105,w=104,names=cross(s.id).sort(),h=Math.max(26,8+3*names.length),pins=[];for(let j=0;j<names.length;j++){let n=names[j],a=[x+w,y+5+j*3],b=[a[0]+5,a[1]];pins.push(`(pin ${Q(n)} bidirectional (at ${pt(a)} 180) ${effect(1.27,"right")} (uuid ${Q(u())}))`);root.push(`(wire (pts (xy ${pt(a)}) (xy ${pt(b)})) (stroke (width 0) (type default)) (uuid ${Q(u())}))`,`(label ${Q(n)} (at ${pt(b)} 0) ${effect(1.0,"left bottom")} (uuid ${Q(u())}))`)}
 root.push(`(sheet (at ${pt([x,y])}) (size ${pt([w,h])}) (stroke (width 0.254) (type default)) (fill (color 0 0 0 0)) (uuid ${Q(sheetIds[s.id])}) (property "Sheetname" ${Q(s.title)} (at ${pt([x,y-1])} 0) ${effect(1.27,"left bottom")}) (property "Sheetfile" ${Q(s.id+".kicad_sch")} (at ${pt([x,y+h+1])} 0) ${effect(1.27,"left top")}) ${pins.join(" ")} (instances (project ${Q(project)} (path ${Q("/"+rootId)} (page ${Q(String(i+2))})))))`)}
 root.push('(sheet_instances (path "/" (page "1"))) (embedded_fonts no))');files[project+".kicad_sch"]=root.join("\n")+"\n";
 files["composition-report.json"]=JSON.stringify(report,null,2)+"\n";return {files,report}
}
