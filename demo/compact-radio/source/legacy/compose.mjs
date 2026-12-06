import {Board,boardToScene} from '../../../../packages/authoring/pcb.mjs';
import {loadFabrication,applyFabrication,projectRules} from '../../../common/fabrication.mjs';
import {Sheet,uuidFactory} from '../../../../packages/authoring/schematic.mjs';
import {renderLibraryObject,renderScene} from '../../../../packages/renderer/dist/index.js';

export const outline=[0,0,21.4,53];
export const headerSpacing=17.78;
const rfParts=new Set(['LN1','LN2','LP1','LP2','LR1','LM1','CN2','CP2','CN4','CP4','CD1','CM1','CM2']);
const ids={u:'Compact:EFR32FG25',bal:'Compact:BALUN_0900BL15C050',flash:'Memory_Flash:MX25R3235FM1xx0',ldo:'Regulator_Linear:AP2112K-3.3',r:'Device:R',c:'Device:C',l:'Device:L',bead:'Device:FerriteBead',hf:'Device:Crystal_GND24',lf:'Device:Crystal',usb:'Connector:USB_B_Micro',sma:'Connector:Conn_Coaxial',hdr:'Connector_Generic:Conn_01x12'};
const fp={u:'Package_DFN_QFN:QFN-56-1EP_7x7mm_P0.4mm_EP3.2x3.2mm_ThermalVias',bal:'Compact:Johanson_0900BL15C050',flash:'Package_SO:JEITA_SOIC-8_3.9x4.9mm_P1.27mm',ldo:'Package_TO_SOT_SMD:SOT-23-5',r:'Resistor_SMD:R_0402_1005Metric',c:'Capacitor_SMD:C_0402_1005Metric',l:'Inductor_SMD:L_0402_1005Metric',bead:'Inductor_SMD:L_0402_1005Metric',cRF:'Capacitor_SMD:C_0201_0603Metric',lRF:'Inductor_SMD:L_0201_0603Metric',hf:'Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm',lf:'Crystal:Crystal_SMD_3215-2Pin_3.2x1.5mm',usb:'Connector_USB:USB_Micro-B_Molex_47346-0001',sma:'Connector_Coaxial:SMA_Amphenol_132134_Vertical',hdr:'Connector_PinHeader_2.54mm:PinHeader_1x12_P2.54mm_Vertical'};
export async function compose(remote,local,fabrication=loadFabrication('JLC04161H-1080A')){
 const objects={},definitions={},footprints={};
 for(const [k,id] of Object.entries(ids)){const s=await (id.startsWith('Compact:')?local:remote).symbol(id);objects[k]=s.object;definitions[id]=s.definition;}
 for(const [k,id] of Object.entries(fp))footprints[k]=await (id.startsWith('Compact:')?local:remote).footprint(id);
 const parts=[],placements={};
 function add(ref,k,value,foot,pins,at,angle=0,opts={}){const actual=objects[k].geometry.pin_numbers;if(actual.length!==Object.keys(pins).length||actual.some(n=>!(n in pins)))throw Error('symbol pin coverage '+ref);parts.push({ref,k,value,footprint:fp[foot],pins,unit:1});placements[ref]={at,angle,opts};}
 function two(ref,k,value,a,b,at,angle=0){add(ref,k,value,rfParts.has(ref)?k+'RF':k,{'1':a,'2':b},at,angle)}
 const m=Object.fromEntries(Array.from({length:57},(_,i)=>[String(i+1),null]));
 Object.assign(m,{1:'FLASH_MOSI',2:'FLASH_MISO',3:'FLASH_SCLK',4:'FLASH_CS',5:'PC04',6:'PC05',7:'PC06',8:'VMCU',9:'PC07',10:'PC08',11:'PC09',13:'HF_I',14:'HF_O',15:'RESET',16:'RFVDD',17:'GND',18:'RF_RX',19:'GND',20:'RF_P',21:'RF_N',22:'PAVDD',23:'PB05',24:'PB04',25:'PB03',26:'PB02',27:'PB01',28:'PB00',29:'PA00',30:'SWCLK',31:'SWDIO',32:'SWO',33:'PA04',34:'PA05',35:'PA06',36:'PA07',37:'PA08',38:'PA09',41:'VMCU',42:'DECOUPLE',44:'VMCU',45:'GND',46:'VMCU',47:'VMCU',48:'PD07',49:'PD06',50:'VMCU',51:'PD05',52:'PD04',53:'PD03',54:'PD02',55:'LF_I',56:'LF_O',57:'GND'});
 const left=['GND','PB03','PB02','PB01','PB00','PA00','SWCLK','SWDIO','SWO','PA04','RESET','VMCU'];
 const right=['GND','PC04','PC05','PC06','PC07','PC08','PC09','PD07','PD06','PA08','PA09','GND'];
 const exported=new Set([...left,...right]);
 for(const [n,v] of Object.entries(m))if(v&&/^(PA|PB|PC|PD)\d\d$/.test(v)&&!exported.has(v))m[n]=null;
 add('U1','u','EFR32FG25B222F1920IM56', 'u',m,[10.7,18],180,{referenceAt:[10.7,18]});
 add('U2','flash','MX25R3235FM1xx0','flash',{1:'FLASH_CS',2:'FLASH_MISO',3:'FLASH_WP',4:'GND',5:'FLASH_MOSI',6:'FLASH_SCLK',7:'FLASH_RESET',8:'VMCU'},[10.7,32],90);
 add('U3','ldo','AP2112K-3.3','ldo',{1:'USB_5V',2:'GND',3:'USB_5V',4:null,5:'VMCU'},[10.7,43.7],90);
 add('U4','bal','0900BL15C050','bal',{1:'RF_UB',2:'GND',3:'RF_BN',4:'RF_BP',5:'GND',6:null},[9.5,7.1]);
 add('J1','sma','SMA 50R','sma',{1:'ANT',2:'GND'},[16.8,4.6],0,{fixed:true,referenceAt:[16.8,4.6]});
 add('J2','usb','USB power only','usb',{1:'USB_5V',2:null,3:null,4:null,5:'GND',SH:'GND'},[10.7,49.1],0,{fixed:true,referenceAt:[10.7,46]});
 const pinmap=a=>Object.fromEntries(a.map((n,i)=>[String(i+1),n]));
 add('J3','hdr','LEFT / underside','hdr',pinmap(left),[1.81,21],0,{fixed:true,referenceAt:[1.81,19]});
 add('J4','hdr','RIGHT / underside','hdr',pinmap(right),[19.59,21],0,{fixed:true,referenceAt:[19.59,19]});
 add('X1','hf','39.000 MHz','hf',{1:'HF_I',2:'GND',3:'HF_O',4:'GND'},[16.7,15.2],90);
 add('X2','lf','32.768 kHz','lf',{1:'LF_I',2:'LF_O'},[13.2,24.9],0);
 // A05 RF topology; Johanson is the documented alternate ceramic balun.
 two('LN1','l','0.8nH','RF_N','RF_N1',[9.55,12.75],270);
 two('LN2','l','0.9nH','RF_N1','RF_N2',[9.55,11.25],270);
 two('CN2','c','5.7pF','RF_N1','RF_N2',[8.5,11.25],270);
 two('LP1','l','0.8nH','RF_P','RF_P1',[12,12.75],270);
 two('LP2','l','0.9nH','RF_P1','RF_P2',[12,11.25],270);
 two('CP2','c','5.7pF','RF_P1','RF_P2',[13.05,11.25],270);
 two('CD1','c','4.2pF','RF_N2','RF_P2',[10.8,10.1],0);
 two('CN4','c','220pF','RF_N2','RF_BN',[8.2,9.65],270);
 two('CP4','c','220pF','RF_P2','RF_BP',[12.05,9.65],270);
 two('CM1','c','2.2pF','RF_UB','GND',[11.6,5.6],0);
 two('LM1','l','7.5nH','RF_UB','ANT',[11.7,7.25],0);
 two('CM2','c','4.4pF','ANT','GND',[11.7,8.5],0);
 two('LR1','l','18nH','RF_RX','ANT',[14.7,10.7],270);
 // Direct supply configuration (no integrated DC/DC). VREGSW is NC.
 two('FB1','bead','BLM03AG700SN1D','VMCU','RFVDD',[6.2,12.2],90);
 two('FB2','bead','BLM03PG330SN1D','VMCU','PAVDD',[5.0,12.2],90);
 two('C1','c','1u','RFVDD','GND',[6.2,10.25],90);
 two('C2','c','100p','RFVDD','GND',[7.45,12.2],90);
 two('C3','c','470n','VMCU','GND',[3.75,12.2],90);
 two('C4','c','100p','VMCU','GND',[3.75,14.2],90);
 two('C5','c','100p','PAVDD','GND',[5.0,10.25],90);
 two('C6','c','100n','DECOUPLE','GND',[5.2,15.25],0);
 two('C7','c','1u','DECOUPLE','GND',[5.2,16.5],0);
 two('C8','c','100n','VMCU','GND',[16.0,18.1],0);
 two('C9','c','1u','VMCU','GND',[16.0,19.35],0);
 two('C10','c','100n','VMCU','GND',[5.2,18],0);
 two('C11','c','1u','VMCU','GND',[5.2,19.25],0);
 two('C12','c','100n','VMCU','GND',[10.1,23.4],90);
 two('C13','c','1u','VMCU','GND',[8.8,23.4],90);
 two('C14','c','100n','VMCU','GND',[7.5,23.4],90);
 two('C15','c','1u','VMCU','GND',[6.2,23.4],90);
 two('C16','c','100n','VMCU','GND',[4.9,23.4],90);
 two('C17','c','1u','VMCU','GND',[4.9,25.55],90);
 two('C18','c','100n','VMCU','GND',[10.7,27.3],0);
 two('C19','c','4.7u','VMCU','GND',[6.0,39.5],0);
 two('C20','c','4.7u','VMCU','GND',[6.0,40.75],0);
 two('C21','c','1u','USB_5V','GND',[7.3,43.7],90);
 two('C22','c','1u','USB_5V','GND',[6.0,43.7],90);
 two('C23','c','1u','VMCU','GND',[14.1,43.7],90);
 two('C24','c','1u','VMCU','GND',[15.4,43.7],90);
 two('C25','c','100n','RESET','GND',[5.15,21.15],0);
 two('R1','r','10k','RESET','VMCU',[7.1,25.8],0);
 two('R2','r','330k','FLASH_CS','VMCU',[7.25,37.1],90);
 two('R3','r','10k','FLASH_WP','VMCU',[8.5,37.1],90);
 two('R4','r','10k','FLASH_RESET','VMCU',[9.75,37.1],90);
 // 32 kHz load-capacitor values are starting points, crystal-specific validation required.
 two('C26','c','12p','LF_I','GND',[16.3,24.05],90);
 two('C27','c','12p','LF_O','GND',[16.3,26.15],90);
 const nets=[...new Set(parts.flatMap(p=>Object.values(p.pins)).filter(Boolean))];
 // Functional schematic: local circuit topology is wired; only real interfaces
 // use labels. Geometry comes from the same frozen symbol definitions as PCB.
 const uuid=uuidFactory(),rootId=uuid(),sheet=new Sheet({id:'radio',title:'Compact 915 MHz radio / breadboard breakout',paper:'A2',parts,objects,definitions,rootId,fileId:rootId,project:'radio',uuid,powerReference:()=> '#PWR0001'});
 const named=Object.fromEntries(parts.map(p=>[p.ref,p]));
 const put=(ref,x,y,a=0,fx=x,fy=y-6,anchor='middle',mirror=null)=>{
  sheet.placeSymbol(ref,x,y,a,1,{mirror});sheet.placeField(ref,'Reference',[fx,fy],anchor);sheet.placeField(ref,'Value',[fx,fy+1.5],anchor);
 };
 const h=(r,x,y)=>put(r,x,y,270,x,y-6);
 const v=(r,x,y,a=0)=>put(r,x,y,a,x+3,y-1,'start');
 const p=(r,n)=>sheet.pin(r,n),w=(n,...ps)=>sheet.connect(n,...ps);
 const lab=(n,at,side='R')=>sheet.label(n,at,side);
 const nc=(r,n)=>sheet.noConnect(r,n);
 const block=(title,x1,y1,x2,y2)=>sheet.block(title,x1,y1,x2,y2);
 // High-pin-count interfaces keep named pin access; discrete circuits are
 // drawn below. Each label here corresponds to a real inter-block net.
 put('U1',62,52,0,62,17);put('J3',136,34,0,136,14);put('J4',182,34,0,182,14);
 put('U2',240,35,0,240,20);put('X1',300,35,0,300,25);put('J2',410,38,0,410,20);
 for(const ref of ['U1','J3','J4','U2','X1','J2'])for(const [n,net] of Object.entries(named[ref].pins)){
  if(net===null){nc(ref,n);continue}
  const pin=sheet.pinRecord(ref,n),end=pin.at.map((z,i)=>z+pin.out[i]*3);
  w(net,pin.at,end);lab(net,end,pin.out[0]<0?'L':'R');
 }
 // RF balanced ladder, real parallel branches, differential bridge, balun
 // and unbalanced antenna network. Each ground return is visibly connected.
 block('915 MHz matching, balun and antenna',12,85,249,170);
 function ladder(prefix,y,capY){
  const l1='L'+prefix+'1',l2='L'+prefix+'2',cap='C'+prefix+'2',dc='C'+prefix+'4';
  const n0='RF_'+prefix,n1=n0+'1',n2=n0+'2',nb='RF_B'+prefix;
  h(l1,34,y);h(l2,58,y);h(cap,58,capY);h(dc,100,y);
  w(n0,[21,y],p(l1,1));lab(n0,[21,y],'L');
  w(n1,p(l1,2),[44,y],p(l2,1));w(n1,[44,y],[44,capY],p(cap,1));
  w(n2,p(l2,2),[72,y],[78,y],p(dc,1));w(n2,p(cap,2),[72,capY],[72,y]);
  w(nb,p(dc,2),[114,y],[114,p('U4',prefix==='N'?3:4)[1]],p('U4',prefix==='N'?3:4));
 }
 put('U4',130,130,0,130,118,'middle','y');
 ladder('N',110,97);ladder('P',150,163);
 v('CD1',78,130);w('RF_N2',[78,110],p('CD1',1));w('RF_P2',[78,150],p('CD1',2));nc('U4',6);
 v('CM1',156,143);h('LM1',178,128);v('CM2',198,143);h('LR1',218,145);
 put('J1',238,128,0,238,120);
 w('RF_UB',p('U4',1),[156,128],p('LM1',1));w('RF_UB',[156,128],p('CM1',1));
 w('ANT',p('LM1',2),[198,128],[225,128],p('J1',1));w('ANT',[198,128],p('CM2',1));
 w('ANT',p('LR1',2),[225,145],[225,128]);w('RF_RX',[207,145],p('LR1',1));lab('RF_RX',[207,145],'L');
 w('GND',p('U4',2),[130,160],[142,160],[156,160],[198,160],[238,160],p('J1',2));
 w('GND',p('U4',5),[142,132],[142,160]);w('GND',p('CM1',2),[156,160]);w('GND',p('CM2',2),[198,160]);lab('GND',[130,160],'L');
 // USB-powered LDO: enable tied to VIN, both input and output banks
 // connected directly around the regulator.
 block('USB power and 3.3 V regulator',258,85,420,144);
 put('U3',330,105,0,330,94);
 for(const [r,x] of [['C21',286],['C22',306],['C23',354],['C24',374]])v(r,x,118);
 w('USB_5V',[273,103],[286,103],[306,103],[318,103],p('U3',1));lab('USB_5V',[273,103],'L');
 w('USB_5V',p('U3',3),[318,105],[318,103]);for(const [r,x] of [['C21',286],['C22',306]])w('USB_5V',[x,103],p(r,1));
 w('VMCU',p('U3',5),[354,103],[374,103],[390,103]);lab('VMCU',[390,103]);for(const [r,x] of [['C23',354],['C24',374]])w('VMCU',[x,103],p(r,1));
 nc('U3',4);w('GND',p('C21',2),[286,134],[306,134],[330,134],[354,134],[374,134],p('C24',2));
 for(const [r,x] of [['C22',306],['C23',354]])w('GND',p(r,2),[x,134]);w('GND',p('U3',2),[330,134]);lab('GND',[286,134],'L');
 // Two actual ferrite-filter circuits, not per-pin labels.
 block('RF and PA supply filters',258,150,420,196);
 function beadFilter(ref,net,x,caps){
  h(ref,x,163);w('VMCU',[x-11,163],p(ref,1));lab('VMCU',[x-11,163],'L');
  const xs=caps.map((_,i)=>x+15+i*16);
  w(net,p(ref,2),...xs.map(q=>[q,163]),[xs.at(-1)+8,163]);lab(net,[xs.at(-1)+8,163]);
  for(const [i,r] of caps.entries()){v(r,xs[i],175);w(net,[xs[i],163],p(r,1));w('GND',p(r,2),[xs[i],187]);}
  if(xs.length>1)w('GND',...xs.map(q=>[q,187]));lab('GND',[xs[0],187],'L');
 }
 beadFilter('FB1','RFVDD',280,['C1','C2']);beadFilter('FB2','PAVDD',365,['C5']);
 // Bypass banks grouped by the associated rail/function, with actual wires.
 block('MCU supply bypass and local bulk capacitance',12,178,248,291);
 function bank(rail,refs,x,y){
  const xs=refs.map((_,i)=>x+i*16);
  w(rail,[x-8,y],...xs.map(q=>[q,y]));lab(rail,[x-8,y],'L');
  for(const [i,r] of refs.entries()){v(r,xs[i],y+11);w(rail,[xs[i],y],p(r,1));w('GND',p(r,2),[xs[i],y+23]);}
  if(xs.length>1)w('GND',...xs.map(q=>[q,y+23]));lab('GND',[x,y+23],'L');
 }
 bank('VMCU',['C3','C4'],30,191);bank('DECOUPLE',['C6','C7'],90,191);
 bank('VMCU',['C8','C9'],150,191);bank('VMCU',['C10','C11'],210,191);
 bank('VMCU',['C12','C13'],30,226);bank('VMCU',['C14','C15'],90,226);
 bank('VMCU',['C16','C17'],150,226);bank('VMCU',['C18'],210,226);
 bank('VMCU',['C19','C20'],30,261);
 // Reset, flash straps and the low-frequency crystal.
 block('Reset and SPI flash pull-ups',258,202,420,249);
 v('R1',273,218,180);v('C25',273,237);
 w('VMCU',[273,209],p('R1',2));lab('VMCU',[273,209],'L');
 w('RESET',p('R1',1),[273,228],p('C25',1));w('RESET',[273,228],[286,228]);lab('RESET',[286,228]);
 w('GND',p('C25',2),[273,245]);lab('GND',[273,245],'L');
 const pulls=[['R2','FLASH_CS',314],['R3','FLASH_WP',352],['R4','FLASH_RESET',390]];
 w('VMCU',[304,209],...pulls.map(([, ,x])=>[x,209]));lab('VMCU',[304,209],'L');
 for(const [r,net,x] of pulls){v(r,x,218,180);w('VMCU',[x,209],p(r,2));w(net,p(r,1),[x,235]);lab(net,[x,235]);}
 block('32.768 kHz crystal and load capacitors',258,252,368,290);
 put('X2',310,264,0,310,257);v('C26',291,277);v('C27',329,277);
 w('LF_I',[278,264],[291,264],p('X2',1));lab('LF_I',[278,264],'L');w('LF_I',[291,264],p('C26',1));
 w('LF_O',p('X2',2),[329,264],[342,264]);lab('LF_O',[342,264]);w('LF_O',[329,264],p('C27',1));
 w('GND',p('C26',2),[291,286],[329,286],p('C27',2));lab('GND',[291,286],'L');
 const schematicReport=sheet.validate(),schematic=sheet.svg(renderLibraryObject),nativeSchematic=sheet.native();
 const board=new Board({title:'Compact 915 MHz radio',outline,nets,rules:projectRules(fabrication,{clearance_mm:.1,hole_clearance_mm:.2,edge_clearance_mm:.25,net_clearance_mm:{},strict_pad_checks:true}),catalogId:remote.manifest.catalog_id,packageId:remote.manifest.package_id});
 for(const p of parts){const a=placements[p.ref];board.place(p,Object.values(footprints).find(f=>f.id===p.footprint),a.at,a.angle,a.opts);}
 const rfNets=nets.filter(n=>n.startsWith('RF_')||n==='ANT'||['HF_I','HF_O','LF_I','LF_O'].includes(n));
 applyFabrication(board.model,fabrication);
 const scene=boardToScene(board.model,board.objects,board.title);
 return {board,fabrication,parts,placements,rfNets,routePriority:['SWO','RESET','RF_P1','RFVDD','PA09'],header:{pitch:2.54,spacing:headerSpacing,rows:{J3:left,J4:right},mount:'underside',holes_per_side:2},schematicReport,schematic,nativeSchematic,scene,preview:renderScene(scene,{layers:['F.Cu','F.Fab','F.SilkS','Edge.Cuts']})};
}
