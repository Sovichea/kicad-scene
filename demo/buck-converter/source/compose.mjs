import {Board,boardToScene} from '../../../packages/authoring/pcb.mjs';
import {Sheet,uuidFactory} from '../../../packages/authoring/schematic.mjs';
import {renderScene,renderLibraryObject} from '../../../packages/renderer/dist/index.js';

import {loadFabrication,applyFabrication,projectRules} from '../../common/fabrication.mjs';

// Single electrical intent drives the schematic and PCB candidate.
export async function buck(catalog,fabrication=loadFabrication('JLC04161H-1080A')){
 const ids={u:'Regulator_Switching:LMR33630ADDA',r:'Device:R',c:'Device:C',l:'Device:L',j:'Connector_Generic:Conn_01x02'};
 const objects={},definitions={};for(const [k,id] of Object.entries(ids)){const s=await catalog.symbol(id);objects[k]=s.object;definitions[id]=s.definition;}
 const fp={u:objects.u.metadata.footprint,r:'Resistor_SMD:R_0603_1608Metric',small:'Capacitor_SMD:C_0603_1608Metric',big:'Capacitor_SMD:C_1210_3225Metric',l:'Inductor_SMD:L_Coilcraft_XAL6060-XXX',j:'TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal'};
 const footprints={};for(const [k,id] of Object.entries(fp))footprints[k]=await catalog.footprint(id);
 const parts=[];
 const part=(ref,k,value,footprint,pins)=>parts.push({ref,k,value,footprint:fp[footprint],pins,unit:1});
 const two=(ref,k,value,footprint,a,b)=>part(ref,k,value,footprint,{'1':a,'2':b});
 part('U1','u','LMR33630ADDA','u',{'1':'GND','2':'VIN_24V','3':'VIN_24V','4':null,'5':'FB','6':'VCC','7':'BOOT','8':'SW','9':'GND'});
 two('J1','j','24 V IN','j','VIN_24V','GND');two('J2','j','3.3 V / 2 A','j','VOUT_3V3','GND');
 two('C1','c','10u / 50V','big','VIN_24V','GND');two('C2','c','220n/50V','small','VIN_24V','GND');
 two('C3','c','100n','small','BOOT','SW');two('C4','c','1u','small','VCC','GND');
 two('L1','l','6.8uH','l','SW','VOUT_3V3');two('R1','r','100k','r','VOUT_3V3','FB');two('R2','r','43.2k','r','FB','GND');
 for(let i=5;i<=8;i++)two('C'+i,'c','22u/10V','big','VOUT_3V3','GND');
 const nets=[...new Set(parts.flatMap(p=>Object.values(p.pins)).filter(Boolean))];
 let powerCount=0;const uuid=uuidFactory(),rootId=uuid(),s=new Sheet({id:'buck',title:'24 V to 3.3 V / 2 A synchronous buck',parts,objects,definitions,rootId,fileId:rootId,project:'buck',uuid,powerReference:()=> '#PWR'+String(++powerCount).padStart(4,'0')});
 const put=(ref,x,y,angle=0,mirror=null,fx=x,fy=y-6,anchor='middle')=>{s.placeSymbol(ref,x,y,angle,1,{mirror});s.placeField(ref,'Reference',[fx,fy],anchor);s.placeField(ref,'Value',[fx,fy+1.5],anchor)};
 put('J1',16,24,0,'y',16,16);put('U1',60,28,0,null,60,17);put('C1',30,33,0,null,27.5,32,'end');put('C2',43,33,0,null,40.5,32,'end');
 put('C3',80,18,270,null,80,12);put('C4',47,40,0,null,49.5,39,'start');put('L1',96,26,270,null,96,20);
 put('R1',104,37,0,null,106.5,36,'start');put('R2',104,51,0,null,106.5,50,'start');
 for(let i=5;i<=8;i++)put('C'+i,116+(i-5)*12,36,0,null,118.5+(i-5)*12,35,'start');
 put('J2',170,26,0,null,170,18);
 const p=(r,n)=>s.pin(r,n),w=(n,...ps)=>s.connect(n,...ps);
 w('VIN_24V',p('J1',1),[30,24],[43,24],[48,24],p('U1',2));w('VIN_24V',[30,24],p('C1',1));w('VIN_24V',[43,24],p('C2',1));w('VIN_24V',p('U1',3),[48,28],[48,24]);s.label('VIN_24V',[30,24],'R');s.powerFlag('VIN_24V',[26,24]);
 w('GND',p('J1',2),[24,26],[24,48],[30,48],[43,48],[47,48],[60,48]);w('GND',p('C1',2),[30,48]);w('GND',p('C2',2),[43,48]);w('GND',p('C4',2),[47,48]);w('GND',p('U1',1),[60,48]);s.powerSymbol('GND',[60,48]);s.powerFlag('GND',[28,48]);
 w('VCC',p('U1',6),[47,32],p('C4',1));w('BOOT',p('U1',7),[74,24],[74,18],p('C3',1));w('SW',p('U1',8),[88,26],p('L1',1));w('SW',p('C3',2),[88,18],[88,26]);s.noConnect('U1',4);
 w('VOUT_3V3',p('L1',2),[104,26],[116,26],[128,26],[140,26],[152,26],p('J2',1));s.label('VOUT_3V3',[110,26],'R');w('VOUT_3V3',[104,26],p('R1',1));for(let i=5;i<=8;i++)w('VOUT_3V3',[116+(i-5)*12,26],p('C'+i,1));
 w('FB',p('U1',5),[74,30],[74,44],[104,44]);w('FB',p('R1',2),[104,44],p('R2',1));w('GND',p('R2',2),[104,58]);s.powerSymbol('GND',[104,58]);
 w('GND',p('J2',2),[160,28],[160,44],[152,44],[140,44],[128,44],[116,44]);for(let i=5;i<=8;i++)w('GND',p('C'+i,2),[116+(i-5)*12,44]);s.powerSymbol('GND',[128,44]);
 const schematicReport=s.validate(),schematic=s.svg(renderLibraryObject),nativeSchematic=s.native();

 const board=new Board({title:'24 V to 3.3 V / 2 A buck',outline:[0,0,50,30],nets,rules:projectRules(fabrication,{clearance_mm:.2,hole_clearance_mm:.25,edge_clearance_mm:.3,net_clearance_mm:{}}),catalogId:catalog.manifest.catalog_id,packageId:catalog.manifest.package_id});
 const place=(ref,at,angle=0,opts={})=>{const part=parts.find(c=>c.ref===ref),actual=objects[part.k].geometry.pin_numbers;if(actual.length!==Object.keys(part.pins).length||actual.some(n=>!(n in part.pins)))throw Error('symbol pin coverage '+ref);return board.place(part,Object.values(footprints).find(f=>f.id===part.footprint),at,angle,opts)};
 place('U1',[19,16],0,{referenceAt:[19,12.5]});
 place('J1',[5,7],0,{fixed:true,referenceAt:[7.5,3.7]});
 place('J2',[37,7],0,{fixed:true,referenceAt:[39.5,3.7]});
 place('C1',[8,15.365],180,{referenceAt:[8,17.6]});
 // Align the HF input bypass with the adjacent VIN and PGND pads.
 place('C2',[13.7,14.73],270,{referenceAt:[13.7,17.4]});
 place('C3',[23.7,15],270,{referenceAt:[23.7,12.9]});
 place('C4',[24.3,17.4],0,{referenceAt:[24.3,18.9]});
 place('L1',[28,13],0,{referenceAt:[28,8.6]});
 place('R1',[25.3,20.7],270,{referenceAt:[26.9,20.7]});
 place('R2',[21.7,20.7],90,{referenceAt:[20.2,20.7]});
 for(let i=5;i<=8;i++)place('C'+i,[33+4*(i-5),20],90,{referenceAt:[33+4*(i-5),16.8]});
 const q=(r,n)=>board.pad(r,n),t=(n,width,...ps)=>board.track(n,'F.Cu',width,...ps);
 t('VIN_24V',.8,q('J1',1),[5,12],[6,13],[9.475,13],q('C1',1));
 t('VIN_24V',.5,q('C1',1),[13.56,15.365],q('C2',1));
 t('VIN_24V',.5,q('C2',1),[13.84,15.365],[15.2,15.365],q('U1',2));
 // Close the HF loop with direct top copper, not solely through a plane.
 t('GND',.5,q('C2',2),[13.84,14.095],q('U1',1),[18,14.095]);
 t('VIN_24V',.25,[15.2,15.365],[15.2,16.635],q('U1',3));
 t('SW',.5,q('U1',8),[23.7,14.095],[24.7,13.095],q('L1',1));
 t('SW',.25,[23.7,14.095],q('C3',2));
 t('BOOT',.3,q('U1',7),[22.8,15.365],q('C3',1));
 t('VCC',.3,q('U1',6),[22.8,16.635],q('C4',1));
 t('FB',.22,q('U1',5),q('R2',1),q('R1',2));
 t('VOUT_3V3',1.2,q('L1',2),[32,13],[37,8],q('J2',1));
 t('VOUT_3V3',1.0,[32,13],[32,17.525],q('C5',1));
 for(let i=5;i<8;i++)t('VOUT_3V3',1.0,q('C'+i,1),q('C'+(i+1),1));
 t('VOUT_3V3',.25,q('R1',1),[28.5,21.525],[30.5,19.525],[30.5,18.525],q('C5',1));
 const ground=(ref,pin,at,width=.4)=>{t('GND',width,q(ref,pin),at);board.via('GND',at)};
 ground('U1',1,[15.55,13.5],.35);
 ground('C1',2,[6.525,17.5],.5);ground('C2',2,[13.7,12.65],.4);
 ground('C4',2,[26.1,17.4],.35);ground('R2',2,[21.7,22.5],.25);
 for(let i=5;i<=8;i++)ground('C'+i,2,[33+4*(i-5),23.5],.5);
 const square=(x,y,r)=>[[x-r,y-r],[x+r,y-r],[x+r,y+r],[x-r,y+r]];
 for(const layer of ['In1.Cu','In2.Cu','B.Cu'])
  board.region('GND',layer,[[.5,.5],[49.5,.5],[49.5,29.5],[.5,29.5]],[square(5,7,1.65),square(37,7,1.65)]);
 applyFabrication(board.model,fabrication);
 const scene=boardToScene(board.model,board.objects,board.title);
 return {board:board.model,fabrication,scene,parts,schematic,schematicReport,nativeSchematic,top:renderScene(scene,{layers:['F.Cu','F.SilkS','F.Fab','Edge.Cuts']}),plane:renderScene(scene,{layers:['In1.Cu','Edge.Cuts'],showFields:false})};
}
