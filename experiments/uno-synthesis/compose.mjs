// Human-directed schematic composition using resolved library pins.
export function composeUno(base,plan,render,api){
 const {Sheet,uuidFactory,topNodes,tag,mm,pt,effect,Q,esc}=api;
 const u=uuidFactory(),rootId=u(),project=plan.name,sheetIds=Object.fromEntries(plan.sheets.map(s=>[s.id,u()])),rails=new Set(["GND","+5V","+3V3"]),netSheets=new Map(),definitions={};let pr=0;
 for(const s of plan.sheets){for(const c of s.parts)for(const net of Object.values(c.pins))if(net!==null){if(!netSheets.has(net))netSheets.set(net,new Set());netSheets.get(net).add(s.id)}
 const libs=topNodes(base.files[s.id+".kicad_sch"]).find(n=>tag(n)==="lib_symbols");for(const d of topNodes(libs)){const id=d.match(/^\(symbol "([^"]+)"/)?.[1];if(id)definitions[id]=d}}
 const cross=id=>[...netSheets].filter(([n,s])=>!rails.has(n)&&s.size>1&&s.has(id)).map(([n])=>n);
 const sh=id=>{const s=plan.sheets.find(s=>s.id===id);return new Sheet({id,title:s.title,paper:id==="usb"?"A3":"A4",parts:s.parts,objects:base.objects,definitions,rootId,sheetId:sheetIds[id],project,ports:cross(id),uuid:u,powerReference:()=>"#PWR"+String(++pr).padStart(4,"0")})};
 // All distances below are integer 50 mil grid units. The agent explicitly owns
 // the circuit composition. Only coordinate transforms and serialization are automated.
 function tools(s){
  const p=(ref,n,unit=1)=>s.pin(ref,n,unit),w=(net,...points)=>s.connect(net,...points),l=(net,at,side="R",kind="local")=>s.label(net,at,side,kind),v=(net,at)=>s.powerSymbol(net,at),nc=(ref,n,unit=1)=>s.noConnect(ref,n,unit),pl=(ref,n,kind="local",len=3,unit=1)=>s.pinLabel(ref,n,kind,len,unit);
  const put=(ref,x,y,a=0,style="top",unit=1)=>{s.placeSymbol(ref,x,y,a,unit);if(style==="right")s.fieldPair(ref,x+4,y-1,"start",unit);else if(style==="left")s.fieldPair(ref,x-4,y-1,"end",unit);else if(style==="bottom")s.fieldPair(ref,x,y+4,"middle",unit);else if(Array.isArray(style))s.fieldPair(ref,style[0],style[1],style[2]||"middle",unit);else s.fieldPair(ref,x,y-6,"middle",unit)};
  const port=(net,at,side="R")=>l(net,at,side,"port"),gl=(net,at,side="R")=>l(net,at,side,"global");
  return {p,w,l,v,nc,pl,put,port,gl}
 }
 const sheets=[];
 {
 const s=sh("power"),{p,w,l,v,nc,pl,put,port}=tools(s);
 s.block("DC input / 5 V regulator",8,10,130,54).block("3.3 V regulator",137,10,224,54).block("Automatic USB / VIN selection",8,60,119,110).block("Comparator supply",124,60,174,110).block("Power indicator",179,60,224,110);
 put("J1",17,26,0,[17,18]);put("D1",38,24,180);put("U3",78,24,0,[78,18]);put("C1",57,37,0,"right");put("C2",96,37,0,"right");put("C3",112,37,0,"right");
 w("PWRIN",p("J1",1),p("D1",2));w("VIN",p("D1",1),[57,24],p("U3",3));w("VIN",[57,24],p("C1",1));w("VIN",[57,24],[57,18],[61,18]);port("VIN",[61,18]);
 w("+5V",p("U3",2),[96,24],[112,24],[122,24]);w("+5V",[96,24],p("C2",1));w("+5V",[112,24],p("C3",1));v("+5V",[122,24]);
 w("GND",p("J1",2),[27,28],[27,34]);v("GND",[27,34]);nc("J1",3);
 w("GND",p("C1",2),[57,46],[78,46],[96,46],[112,46],p("C3",2));w("GND",p("U3",1),[78,46]);w("GND",p("C2",2),[96,46]);v("GND",[78,46]);
 put("U4",172,26,0,[172,18]);put("C4",198,37,0,"right");
 w("+5V",[149,24],[156,24],p("U4",1));w("+5V",[156,24],[156,26],p("U4",3));v("+5V",[149,24]);nc("U4",4);
 w("+3V3",p("U4",5),[198,24],[211,24]);w("+3V3",[198,24],p("C4",1));v("+3V3",[211,24]);
 w("GND",p("U4",2),[172,46],[198,46],p("C4",2));v("GND",[172,46]);
 put("R1",30,75,0,"right");put("R2",30,95,0,"right");put("U5",64,84,0,[64,76]);put("Q1",94,84,0,[101,82,"start"]);
 w("VIN",p("R1",1),[30,68],[24,68]);l("VIN",[24,68],"L");
 w("VIN_DIV",p("R1",2),[30,82],p("R2",1));w("VIN_DIV",[30,82],p("U5",3));w("GND",p("R2",2),[30,102]);v("GND",[30,102]);
 w("+3V3",p("U5",2),[50,86]);v("+3V3",[50,86]); // horizontal supply branch, separate from divider
 w("USB_GATE",p("U5",1),p("Q1",1));
 w("USBVCC",p("Q1",3),[96,70],[103,70]);port("USBVCC",[103,70],"R");
 w("+5V",p("Q1",2),[96,98],[108,98]);v("+5V",[108,98]);
 put("U5",139,86,0,[140,84,"start"],3);put("C5",158,86,0,"right");
 w("+5V",p("U5",8,3),[137,72],[158,72],p("C5",1));v("+5V",[147,72]);
 w("GND",p("U5",4,3),[137,100],[158,100],p("C5",2));v("GND",[147,100]);
 put("R3",199,77,0,"right");put("D2",199,91,270,"right");w("+5V",p("R3",1),[199,69]);v("+5V",[199,69]);w("PWR_LED_A",p("R3",2),p("D2",2));w("GND",p("D2",1),[199,102]);v("GND",[199,102]);
 sheets.push(s);
 }
 {
 const s=sh("mcu"),{p,w,l,v,nc,pl,put,port,gl}=tools(s);
 s.block("ATmega328P and local bypass",8,10,114,111).block("16 MHz resonator",116,10,184,57).block("Reset and auto-reset",116,59,224,103).block("ISP programming",8,113,114,140);
 put("U1",85,59,0,[85,100]);put("C7",42,24,0,"right");put("C8",57,24,0,"right");put("C9",62,50,0,"right");put("J2",62,127,0,[62,118]);
 w("+5V",p("C7",1),[42,17],[57,17],[85,17],[87,17],p("U1",20));w("+5V",[57,17],p("C8",1));w("+5V",[85,17],p("U1",7));v("+5V",[70,17]); // split point on shared rail
 w("GND",p("C7",2),[42,35],[57,35],p("C8",2));v("GND",[49,35]);
 w("AREF",p("U1",21),[62,35],p("C9",1));w("GND",p("C9",2),[62,58]);v("GND",[62,58]);w("AREF",[62,35],[62,39],[53,39]);port("AREF",[53,39],"L");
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
 s.block("USB input and termination",8,10,76,82).block("16 MHz oscillator",38,10,89,46).block("ATmega16U2 and power",90,10,162,102).block("UART outputs",137,60,207,83).block("Activity LEDs",171,84,217,128).block("DTR pull-down",137,84,166,128).block("USB ISP",8,84,82,113);
 put("U2",117,65,0,[117,102]);put("J3",25,55,0,[25,42]);put("F1",25,23,180,"right");put("R7",55,51,270);put("R6",55,61,270,"bottom");
 w("VBUS",p("J3",1),[34,51],[34,30],[25,30],p("F1",1));
 w("USBVCC",p("F1",2),[25,15],[30,15]);l("USBVCC",[30,15]);
 w("USB_DP",p("J3",3),[40,55],[40,51],p("R7",1));w("U_DP",p("R7",2),[72,51],[72,55],p("U2",29));
 w("USB_DM",p("J3",2),[40,57],[40,61],p("R6",1));w("U_DM",p("R6",2),[72,61],[72,57],p("U2",30));
 w("GND",p("J3",4),[25,72],[23,72],p("J3",5));v("GND",[24,72]);
 put("Y2",56,29,0,[56,23]);put("R8",56,19,270,[56,13]);put("C10",44,36,0,"left");put("C11",70,36,0,"right");
 w("USB_XTAL1",p("Y2",1),[44,29],[44,19],p("R8",1));w("USB_XTAL1",[44,29],p("C10",1));w("USB_XTAL1",[44,19],[44,16],[80,16],[80,47],p("U2",1));
 w("USB_XTAL2",p("Y2",2),[70,29],[70,19],p("R8",2));w("USB_XTAL2",[70,29],p("C11",1));w("USB_XTAL2",[70,29],[86,29],[86,51],p("U2",2));
 w("GND",p("C10",2),[44,43],[70,43],p("C11",2));v("GND",[56,43]);
 put("R9",96,33,0,"left");put("C12",94,75,0,"left");put("C13",139,25,0,"right");put("C14",154,25,0,"right");
 w("USB_RESET",p("R9",2),[96,43],p("U2",24));w("USB_RESET",[96,43],[96,40],[90,40]);l("USB_RESET",[90,40],"L");w("+5V",p("R9",1),[96,23]);v("+5V",[96,23]);
 w("UCAP",p("U2",27),[94,61],p("C12",1));w("GND",p("C12",2),[94,83]);v("GND",[94,83]);
 w("+5V",p("U2",4),[117,32],[119,32],p("U2",32));w("+5V",[119,32],[119,16],[139,16],p("C13",1));v("+5V",[130,16]);w("GND",p("C13",2),[139,32]);v("GND",[139,32]);
 w("USBVCC",p("U2",31),[115,21],[109,21]);port("USBVCC",[109,21],"L");w("USBVCC",p("C14",1),[154,16],[151,16]);l("USBVCC",[151,16],"L");w("GND",p("C14",2),[154,32]);v("GND",[154,32]);
 w("GND",p("U2",3),[117,97],[115,97],p("U2",28));v("GND",[116,97]);
 put("R12",154,71,270);put("R11",154,79,270,"bottom");
 w("USB_UART_RX",p("U2",8),[139,77],[139,71],p("R12",1));w("USB_UART_TX",p("U2",9),p("R11",1));pl("R12",2,"port",4);pl("R11",2,"port",4);
 put("R13",184,94,0,"right");put("D6",184,106,270,"right");put("R14",204,94,0,"right");put("D7",204,106,270,"right");
 w("+5V",p("R13",1),[184,88],[204,88],p("R14",1));v("+5V",[194,88]);
 w("RX_LED_A",p("R13",2),p("D6",2));w("TX_LED_A",p("R14",2),p("D7",2));
 w("RX_LED_CTL",p("U2",10),[177,81],[177,114],[184,114],p("D6",1));w("TX_LED_CTL",p("U2",11),[169,83],[169,120],[204,120],p("D7",1));
 put("R10",147,106,0,"right");w("DTR",p("U2",13),[147,87],p("R10",1));w("DTR",[147,92],[155,92]);port("DTR",[155,92]);w("GND",p("R10",2),[147,115]);v("GND",[147,115]);
 put("J4",55,98,0,[55,90]);for(const n of [1,3,4,5])pl("J4",n,"local",4);for(const n of [2,6]){const a=p("J4",n),b=[a[0]+5,a[1]];w(n===2?"+5V":"GND",a,b);gl(n===2?"+5V":"GND",b)}
 for(const n of [15,16,17])pl("U2",n,"local",4);for(const n of [5,6,7,12,14,18,19,20,21,22,23,25,26])nc("U2",n);
 sheets.push(s);
 }
 {
 const s=sh("headers"),{p,w,l,v,nc,pl,put,port,gl}=tools(s);
 s.block("Digital expansion",8,10,114,64).block("Analog and power expansion",8,68,114,122).block("Buffered D13 status LED",121,10,224,64);
 put("J5",43,34,0,[43,20]);put("J6",95,36,0,[95,20]);put("J7",43,92,0,[43,80]);put("J8",95,92,0,[95,78]);
 for(let n=1;n<=8;n++)pl("J5",n,"port",5);
 for(let n=1;n<=10;n++){if(n!==7)pl("J6",n,"port",5);else pl("J6",n,"global",5)}
 for(let n=1;n<=6;n++)pl("J7",n,"port",5);
 nc("J8",1);for(const n of [2,4,5,6,7])pl("J8",n,"global",5);for(const n of [3,8])pl("J8",n,"port",5);
 put("U5",158,40,0,[158,31],2);put("R15",183,40,270);put("D8",199,40,180);
 pl("U5",5,"port",4,2);w("LED_BUF",p("U5",7,2),[173,40],p("R15",1));w("LED_BUF",p("U5",6,2),[146,42],[146,53],[173,53],[173,40]);w("L_LED_A",p("R15",2),p("D8",2));w("GND",p("D8",1),[211,40],[211,48]);v("GND",[211,48]);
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
