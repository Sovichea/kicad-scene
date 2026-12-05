import {Board,boardToScene} from '../../../packages/authoring/pcb.mjs';
import {loadFabrication,applyFabrication,projectRules} from '../../fabrication.mjs';
import {Sheet,uuidFactory} from '../../../packages/authoring/schematic.mjs';
import {renderLibraryObject,renderScene} from '../../../packages/renderer/dist/index.js';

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
 // Label-driven schematic, same explicit intent as PCB.
 const uuid=uuidFactory(),rootId=uuid(),sheet=new Sheet({id:'radio',title:'Compact 915 MHz radio / breadboard breakout',paper:'A2',parts,objects,definitions,rootId,fileId:rootId,project:'radio',uuid,powerReference:()=> '#PWR0001'});
 function put(p,x,y,a=0,fieldY=y-8){sheet.placeSymbol(p.ref,x,y,a);sheet.placeField(p.ref,'Reference',[x,fieldY]);sheet.placeField(p.ref,'Value',[x,fieldY+1.5]);}
 const named=Object.fromEntries(parts.map(p=>[p.ref,p]));
 put(named.U1,62,52,0,17);put(named.J3,136,34,0,14);put(named.J4,182,34,0,14);
 put(named.U2,240,35,0,20);put(named.U3,300,35,0,24);put(named.U4,360,35,0,24);
 put(named.J1,410,34,0,23);put(named.J2,410,70,0,52);
 put(named.X1,245,76,0,65);put(named.X2,300,76,0,65);
 const remaining=parts.filter(p=>!['U1','U2','U3','U4','J1','J2','J3','J4','X1','X2'].includes(p.ref));
 for(const [i,p] of remaining.entries())put(p,37+(i%8)*51,112+Math.floor(i/8)*25,270,106+Math.floor(i/8)*25);
 for(const p of parts)for(const [n,net] of Object.entries(p.pins)){
   if(net===null){sheet.noConnect(p.ref,n);continue}
   const pin=sheet.pinRecord(p.ref,n),end=pin.at.map((v,i)=>v+pin.out[i]*3);
   sheet.connect(net,pin.at,end);sheet.label(net,end,pin.out[0]<0?'L':'R');
 }
 const schematicReport=sheet.validate(),schematic=sheet.svg(renderLibraryObject),nativeSchematic=sheet.native();
 const board=new Board({title:'Compact 915 MHz radio',outline,nets,rules:projectRules(fabrication,{clearance_mm:.1,hole_clearance_mm:.2,edge_clearance_mm:.25,net_clearance_mm:{},strict_pad_checks:true}),catalogId:remote.manifest.catalog_id,packageId:remote.manifest.package_id});
 for(const p of parts){const a=placements[p.ref];board.place(p,Object.values(footprints).find(f=>f.id===p.footprint),a.at,a.angle,a.opts);}
 const rfNets=nets.filter(n=>n.startsWith('RF_')||n==='ANT'||['HF_I','HF_O','LF_I','LF_O'].includes(n));
 applyFabrication(board.model,fabrication);
 const scene=boardToScene(board.model,board.objects,board.title);
 return {board,fabrication,parts,placements,rfNets,routePriority:['SWO','RESET','RF_P1','RFVDD','PA09'],header:{pitch:2.54,spacing:headerSpacing,rows:{J3:left,J4:right},mount:'underside',holes_per_side:2},schematicReport,schematic,nativeSchematic,scene,preview:renderScene(scene,{layers:['F.Cu','F.Fab','F.SilkS','Edge.Cuts']})};
}
