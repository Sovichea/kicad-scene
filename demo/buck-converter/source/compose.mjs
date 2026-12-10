import {Board,boardToScene} from '../../../packages/authoring/pcb.mjs';
import {Sheet,uuidFactory,pt,effect,Q} from '../../../packages/authoring/schematic.mjs';
import {renderScene,renderLibraryObject} from '../../../packages/renderer/dist/index.js';
import {createHash} from 'node:crypto';

import {loadFabrication,applyFabrication,projectRules} from './fabrication.mjs';

// Single electrical intent drives the schematic and PCB candidate.
export async function buck(catalog,fabrication=loadFabrication('JLC04161H-1080A')){
 const ids={u:'Regulator_Switching:LMR33630ADDA',r:'Device:R',c:'Device:C',l:'Device:L',j:'Connector_Generic:Conn_01x02'};
 const objects={},definitions={};for(const [k,id] of Object.entries(ids)){const s=await catalog.symbol(id);objects[k]=s.object;definitions[id]=s.definition;}
 const fp={u:objects.u.metadata.footprint,r:'Resistor_SMD:R_0603_1608Metric',small:'Capacitor_SMD:C_0603_1608Metric',big:'Capacitor_SMD:C_1210_3225Metric',l:'Inductor_SMD:L_Coilcraft_XAL6060-XXX',j:'TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal'};
 const footprints={};for(const [k,id] of Object.entries(fp))footprints[k]=await catalog.footprint(id);
 const controller = footprints.u;
 const modelText = controller.native.text.replace(
   '/HTSOP-8-1EP_3.9x4.9mm_Pitch1.27mm.step',
   '/HTSOP-8-1EP_3.9x4.9mm_P1.27mm.step',
 );
 footprints.u = {...controller, native: {...controller.native, text: modelText,
   sha256: createHash('sha256').update(modelText).digest('hex')}};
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
 put('J1',16,24,0,'y',16,16);put('U1',60,28,0,null,60,17);put('C1',30,33,0,null,32.5,30,'start');put('C2',43,33,0,null,40.5,36,'end');
 put('C3',80,18,270,null,80,12);put('C4',47,40,0,null,49.5,39,'start');put('L1',96,26,270,null,96,20);
 put('R1',104,37,0,null,106.5,36,'start');put('R2',104,51,0,null,106.5,50,'start');
 for(let i=5;i<=8;i++)put('C'+i,116+(i-5)*12,36,0,null,118.5+(i-5)*12,35,'start');
 put('J2',170,26,0,null,170,18);
 const p=(r,n)=>s.pin(r,n),w=(n,...ps)=>s.connect(n,...ps);
 w('VIN_24V',p('J1',1),[30,24],[43,24],[48,24],p('U1',2));w('VIN_24V',[30,24],p('C1',1));w('VIN_24V',[43,24],p('C2',1));w('VIN_24V',p('U1',3),[48,28],[48,24]);s.label('VIN_24V',[30,24],'R');s.powerFlag('VIN_24V',[26,24]);
 w('GND',p('J1',2),[24,26],[24,48],[30,48],[43,48],[47,48],[60,48]);w('GND',p('C1',2),[30,48]);w('GND',p('C2',2),[43,48]);w('GND',p('C4',2),[47,48]);w('GND',p('U1',1),[60,48]);s.powerSymbol('GND',[60,48]);s.powerFlag('GND',[35,48]);
 w('VCC',p('U1',6),[47,32],p('C4',1));w('BOOT',p('U1',7),[74,24],[74,18],p('C3',1));w('SW',p('U1',8),[88,26],p('L1',1));w('SW',p('C3',2),[88,18],[88,26]);s.noConnect('U1',4);
 w('VOUT_3V3',p('L1',2),[104,26],[116,26],[128,26],[140,26],[152,26],p('J2',1));s.label('VOUT_3V3',[110,26],'R');w('VOUT_3V3',[104,26],p('R1',1));for(let i=5;i<=8;i++)w('VOUT_3V3',[116+(i-5)*12,26],p('C'+i,1));
 w('FB',p('U1',5),[74,30],[74,44],[104,44]);w('FB',p('R1',2),[104,44],p('R2',1));w('GND',p('R2',2),[104,58]);s.powerSymbol('GND',[104,58]);
 w('GND',p('J2',2),[165,28],[165,44],[152,44],[140,44],[128,44],[116,44]);for(let i=5;i<=8;i++)w('GND',p('C'+i,2),[116+(i-5)*12,44]);s.powerSymbol('GND',[128,44]);
 const schematicReport=s.validate(),schematic=s.svg(renderLibraryObject);
 const notes=[['24 V to 3.3 V / 2 A synchronous buck',16,68,2.54],['LMR33630ADDA; 6.8 uH output inductor; four 22 uF output capacitors.',16,73,1.27],['Design example: verify thermal performance and effective capacitance under bias.',16,76,1.27]];
 const nativeSchematic=s.native().replace('(embedded_fonts no))',notes.map(([text,x,y,size])=>`(text ${Q(text)} (at ${pt([x,y])} 0) ${effect(size,'left')} (uuid ${Q(uuid())}))`).join('\n')+'\n(embedded_fonts no))');

 const board=new Board({title:'24 V to 3.3 V / 2 A buck',outline:[0,0,50,30],nets,rules:projectRules(fabrication,{clearance_mm:.2,hole_clearance_mm:.25,edge_clearance_mm:.3,net_clearance_mm:{}}),catalogId:catalog.manifest.catalog_id,packageId:catalog.manifest.package_id});
 const place=(ref,at,angle=0,opts={})=>{const part=parts.find(c=>c.ref===ref),actual=objects[part.k].geometry.pin_numbers;if(actual.length!==Object.keys(part.pins).length||actual.some(n=>!(n in part.pins)))throw Error('symbol pin coverage '+ref);return board.place(part,Object.values(footprints).find(f=>f.id===part.footprint),at,angle,opts)};
 // Placement and copper authored from the reviewed physical layout.
 place("U1",[22,21],90,{"referenceAt":[17.5,20.5]});
 place("J1",[5,7],0,{"referenceAt":[7.5,3.7],"fixed":true});
 place("J2",[37,7],0,{"referenceAt":[39.5,3.7],"fixed":true});
 place("C1",[19,14.5],0,{"referenceAt":[19,12.3]});
 place("C2",[23.27,16.4],0,{"referenceAt":[23.27,14.9]});
 place("C3",[23.85,25.65],0,{"referenceAt":[23.85,27.15]});
 place("C4",[21.365,26.4],90,{"referenceAt":[21.365,28.6]});
 place("L1",[29,21],270,{"referenceAt":[34.3,21]});
 place("R1",[17.5,27.1],0,{"referenceAt":[17.5,28.7]});
 place("R2",[17.5,24.2],180,{"referenceAt":[17.5,22.8]});
 place("C5",[29,15],180,{"referenceAt":[32.2,15]});
 place("C6",[29,11.5],180,{"referenceAt":[32.2,11.5]});
 place("C7",[29,8],180,{"referenceAt":[32.2,8]});
 place("C8",[29,4.5],180,{"referenceAt":[32.2,4.5]});
 // Low-current control and feedback connections.
 board.track("BOOT","F.Cu",0.3,[22.635,23.7],[22.635,25.21]);
 board.track("BOOT","F.Cu",0.3,[22.635,25.21],[23.075,25.65]);
 board.track("VCC","F.Cu",0.4,[21.365,23.7],[21.365,25.625]);
 board.track("FB","F.Cu",0.25,[20.095,23.7],[19.595,24.2]);
 board.track("FB","F.Cu",0.25,[19.595,24.2],[18.325,24.2]);
 board.track("FB","F.Cu",0.25,[18.325,24.2],[18.325,27.1]);
 board.track("GND","F.Cu",0.65,[21.365,27.175],[21.365,27.9]);
 board.track("GND","F.Cu",0.65,[16.675,24.2],[15.5,24.2]);
 board.track("VOUT_3V3","F.Cu",0.3,[16.675,27.1],[15.5,27.1]);
 board.track("VOUT_3V3","B.Cu",0.25,[31.7,15],[33.0,16.3]);
 board.track("VOUT_3V3","B.Cu",0.25,[33.0,16.3],[33.0,27.2]);
 board.track("VOUT_3V3","B.Cu",0.25,[33.0,27.2],[31.4,28.8]);
 board.track("VOUT_3V3","B.Cu",0.25,[31.4,28.8],[17.2,28.8]);
 board.track("VOUT_3V3","B.Cu",0.25,[17.2,28.8],[15.5,27.1]);
 // Local ground and thermal plane access, plus two feedback-sense vias.
 board.via("GND",[21.365,27.9],0.6,0.3);
 board.via("GND",[15.5,24.2],0.6,0.3);
 board.via("GND",[24.1,15.45],0.6,0.3);
 board.via("GND",[24.9,17.5],0.6,0.3);
 board.via("GND",[19,20.35],0.6,0.3);
 board.via("GND",[19,21.65],0.6,0.3);
 board.via("GND",[25,20.35],0.6,0.3);
 board.via("GND",[25,21.65],0.6,0.3);
 board.via("GND",[26.5,4.5],0.6,0.3);
 board.via("GND",[26.5,8],0.6,0.3);
 board.via("GND",[26.5,11.5],0.6,0.3);
 board.via("GND",[26.5,15],0.6,0.3);
 board.via("VOUT_3V3",[15.5,27.1],0.6,0.3);
 board.via("VOUT_3V3",[31.7,15],0.6,0.3);
 board.via("GND",[20.0,12.65],0.6,0.3);
 board.via("GND",[20.95,12.65],0.6,0.3);
 // Explicit power polygons and continuous inner ground references.
 board.region("VIN_24V","F.Cu",[[3.7,5.7],[6.3,5.7],[6.3,10],[9,12.7],[15.8,12.7],[16.95,13.15],[18.1,13.15],[18.1,15.85],[18.85,16.6],[20.8,16.6],[21.35,16.05],[22.945,16.05],[22.945,19.075],[21.065,19.075],[21.065,17.7],[18.4,17.7],[16.2,15.5],[9,15.5],[3.7,10.2]],[]);
 board.region("SW","F.Cu",[[23.605,22.925],[24.205,22.925],[24.85,22.55],[26.25,22.305],[31.75,22.305],[31.75,23.735],[26.4,23.735],[25.075,25.175],[25.075,26.125],[24.175,26.125],[24.175,25.175],[23.605,24.475]],[]);
 board.region("VOUT_3V3","F.Cu",[[26.25,18.265],[28.65,18.265],[29.65,17.265],[29.65,4.0],[29.9,3.15],[31.05,3.15],[32.2,4.3],[35.4,5.7],[38.3,5.7],[38.3,8.3],[35.7,8.3],[34.2,7.4],[32.2,7.4],[32.2,18.7],[31.75,19.695],[26.25,19.695]],[]);
 board.region("GND","F.Cu",[[28.1,16.35],[28.1,3.15],[26.95,3.15],[26.0,4.1],[26.0,15.4],[26.675,16.075],[26.65,16.1],[25.55,17.2],[25.55,18.95],[24.975,19.525],[24.9,19.525],[24.495,19.075],[24.495,14.4],[24.0,13.9],[22.945,13.9],[22.945,15.0],[23.605,15.925],[23.605,19.525],[19.55,19.525],[18.55,19.95],[18.55,22.05],[19.55,22.475],[24.45,22.475],[25.45,22.05],[25.45,19.85],[25.8,19.4],[25.8,17.75],[26.3,17.25],[27.2,16.35]],[]);
 board.region("GND","In1.Cu",[[0.5,0.5],[49.5,0.5],[49.5,29.5],[0.5,29.5]],[]);
 board.region("GND","In2.Cu",[[0.5,0.5],[49.5,0.5],[49.5,29.5],[0.5,29.5]],[]);
 board.region("GND","B.Cu",[[0.5,0.5],[49.5,0.5],[49.5,29.5],[0.5,29.5]],[]);
 board.track("GND","F.Cu",0.65,[20.15,13.55],[20,12.65]);
 board.track("GND","F.Cu",0.65,[20.8,13.55],[20.95,12.65]);
 // Pin legends align with the individual terminals; ratings occupy separate free board areas.
 board.model.silkscreen=[
   {"text":"VIN+","at":[5,13.6],"size_mm":1,"thickness_mm":0.15},
   {"text":"GND","at":[10.08,13.6],"size_mm":1,"thickness_mm":0.15},
   {"text":"VOUT+","at":[37,13.6],"size_mm":1,"thickness_mm":0.15},
   {"text":"GND","at":[42.08,13.6],"size_mm":1,"thickness_mm":0.15},
   {"text":"INPUT 24V","at":[7.54,24.5],"size_mm":1,"thickness_mm":0.15},
   {"text":"OUTPUT 3.3V / 2A","at":[40,24.5],"size_mm":1,"thickness_mm":0.15}
 ];
 applyFabrication(board.model,fabrication);
 const scene=boardToScene(board.model,board.objects,board.title);
 return {board:board.model,fabrication,scene,parts,schematic,schematicReport,nativeSchematic,top:renderScene(scene,{layers:['F.Cu','F.SilkS','F.Fab','Edge.Cuts']}),plane:renderScene(scene,{layers:['In1.Cu','Edge.Cuts'],showFields:false})};
}
