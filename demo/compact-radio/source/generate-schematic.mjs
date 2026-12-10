// Compact radio schematic-only composition. All electrical coordinates use 50 mil units.
// Generate the hierarchical schematic from the final part inventory.
import fs from 'node:fs/promises';
import path from 'node:path';
import {openCatalog,openCatalogSource} from '../../../packages/authoring/catalog-node.mjs';
import {Sheet,uuidFactory,topNodes,tag,pt,effect,Q,projectFiles} from '../../../packages/authoring/schematic.mjs';
import {verifyNative,parse} from '../../../packages/authoring/verify.mjs';
import {renderLibraryObject} from '../../../packages/renderer/dist/index.js';
const [source,custom,dest,only]=process.argv.slice(2);
if(!source||!custom||!dest)throw Error('usage: node generate-schematic.mjs <pinned catalog> <compiled local catalog api/v1> <output> [sheet]');
const remote=await openCatalogSource(source),local=openCatalog(custom);
const original=JSON.parse(await fs.readFile(new URL('design-intent.json',import.meta.url),'utf8'));
const alias=n=>n==='VMCU'?'+3V3':n==='USB_5V'?'+5V':n;
const parts=original.parts.map(p=>({...p,pins:Object.fromEntries(Object.entries(p.pins).map(([k,n])=>[k,alias(n)]))}));
const by=Object.fromEntries(parts.map(p=>[p.ref,p])),objects={},definitions={};
for(const c of parts){if(objects[c.k])continue;const s=await (c.symbol.startsWith('Compact:')?local:remote).symbol(c.symbol);objects[c.k]=s.object;definitions[c.symbol]=s.definition;}
// Give the stock flash GND pin name room below RESET/SIO3. Keep the pin map
// and footprint, and use a distinct project-local symbol name.
// Native review found the USB connector GND number crowding the shield name.
// Preserve pin identity and placement; only reduce the shield-name font.
const usbConnector=objects[by.J2.k];
definitions[usbConnector.id]=definitions[usbConnector.id].replace(/(\(name "Shield"\s+\(effects\s+\(font\s+\(size)\s+[^)]+\)/,'$1 1.0 1.0)');
const flash=objects[by.U2.k],flashName='MX25R3235FM1xx0_CompactRadio';
const flashId='Compact:'+flashName;
definitions[flashId]=definitions[flash.id].replaceAll(flash.id,flashId)
 .replaceAll(/MX25R3235FM1xx0(?=_[01]_1")/g,flashName)
 .replace(/\(end\s+7\.62 -10\.16\)/,'(end 7.62 -15.24)')
 .replace(/\(at\s+0 -12\.7 90\)/,'(at 0 -17.78 90)');
objects[by.U2.k]={...flash,id:flashId,geometry:{...flash.geometry,groups:flash.geometry.groups.map(group=>({
 ...group,
 graphics:group.graphics.map(graphic=>graphic[0]==='rectangle'
  ?graphic.map(item=>item[0]==='end'?['end','7.62','-15.24']:item):graphic),
 pins:group.pins.map(pin=>pin.number==='4'?{...pin,at:[0,-17.78,90]}:pin),
}))}};
by.U2.symbol=flashId;
// The exact device is unavailable in the stock catalog. Preserve its original
// verified pin names, numbers and electrical types, reorganize only geometry.
// Screen coordinates below: [pin number, x, y, native pin angle].
const unitDefs=[
 {id:'io',box:[-9,-11,9,32],pins:[
 ...[25,26,27,28,29,30,31,32,33].map((n,i)=>[n,-13,-8+i*2,0]),
 ...[5,6,7,9,10,11,48,49,37,38].map((n,i)=>[n,13,-8+i*2,180]),
 ...[23,24,34,35,36,39,40].map((n,i)=>[n,-13,17+i*2,0]),
 ...[51,52,53,54].map((n,i)=>[n,13,17+i*2,180])]},
 {id:'clock',box:[-9,-11,9,17],pins:[[13,-13,-8,0],[14,-13,-2,0],[55,-13,8,0],[56,-13,14,0],[15,13,0,180],[12,13,6,180]]},
 {id:'supply',box:[-12,-43,12,42],pins:[
 ...[8,41,50,47,46,44].map((n,i)=>[n,-16,-40+i*14,0]),
 [16,16,-30,180],[22,16,-6,180],[42,16,18,180],[43,16,30,180],
 ...[17,19,45,57].map((n,i)=>[n,-9+6*i,46,90])]},
 {id:'rf',box:[-10,-14,10,34],pins:[[21,14,-10,180],[20,14,10,180],[18,14,30,180]]},
 {id:'flash',box:[-9,-9,9,5],pins:[[4,13,-6,180],[3,13,-4,180],[1,13,-2,180],[2,13,0,180]]}
];
const mcu=objects.u,origDef=definitions[mcu.id],oldGroups=topNodes(origDef).filter(n=>tag(n)==='symbol');
const oldPins=oldGroups.flatMap(g=>topNodes(g).filter(n=>tag(n)==='pin'));
const pinNodes=new Map(oldPins.map(n=>[parse(n).find(x=>Array.isArray(x)&&x[0]==='number')[1],n.replace(/(\(name\s+"[^"]*"\s+\(effects\s+\(font\s+\(size)\s+[^)]+\)/g,'$1 1.27 1.27)').replace(/(\(number\s+"[^"]*"\s+\(effects\s+\(font\s+\(size)\s+[^)]+\)/g,'$1 1.0 1.0)')]));
const selectedFunctions={1:'SPI_MOSI',2:'SPI_MISO',3:'SPI_SCLK',4:'SPI_CS#',30:'SWCLK',31:'SWDIO',32:'SWO',55:'LFXTAL_I',56:'LFXTAL_O'};
for(const [n,fn] of Object.entries(selectedFunctions)){
 const node=pinNodes.get(n);
 pinNodes.set(n,node.replace(/\(name "([^"]+)"/,(_,name)=>`(name "${name}/${fn}"`));
}
const originalPins=new Map(mcu.geometry.groups.flatMap(g=>g.pins).map(p=>[p.number,p]));
let allNumbers=unitDefs.flatMap(d=>d.pins.map(p=>String(p[0])));
if(allNumbers.length!==57||new Set(allNumbers).size!==57||allNumbers.some(n=>!originalPins.has(n)))throw Error('unit coverage');
const geom=[],nativeGroups=[];
for(let i=0;i<unitDefs.length;i++){const d=unitDefs[i],unit=i+1,[x1,y1,x2,y2]=d.box;
 const rect=`(rectangle (start ${pt([x1,-y1])}) (end ${pt([x2,-y2])}) (stroke (width 0.254) (type default)) (fill (type background)))`;
 const pins=d.pins.map(([n,x,y,a])=>({...originalPins.get(String(n)),name:parse(pinNodes.get(String(n))).find(x=>Array.isArray(x)&&x[0]==='name')[1],attributes:parse(pinNodes.get(String(n))).slice(3).filter(Array.isArray),at:[x*1.27,-y*1.27,a],length_mm:5.08}));
 geom.push({unit,style:1,name:`EFR32FG25_${unit}_1`,graphics:[parse(rect)],pins});
 nativeGroups.push(`(symbol "EFR32FG25_${unit}_1" ${rect} ${d.pins.map(([n,x,y,a])=>pinNodes.get(String(n)).replace(/\(at [^)]*\)/,`(at ${pt([x,-y])} ${a})`).replace(/\(length [^)]*\)/,'(length 5.08)')).join('\n')})`);
}
objects.u={...mcu,geometry:{...mcu.geometry,groups:geom,pin_numbers:allNumbers,attributes:mcu.geometry.attributes.filter(n=>n[0]!=='pin_names').concat([['pin_names',['offset','0.508']]])},metadata:{...mcu.metadata,unit_count:5}};
definitions[mcu.id]=`(symbol ${Q(mcu.id)} ${topNodes(origDef).filter(n=>!['symbol','pin_names'].includes(tag(n))).join('\n')} (pin_names (offset 0.508)) ${nativeGroups.join('\n')})`;
// Custom balun uses short named pins inside a wider body, with readable numbers.
const bal=objects.bal, balDef=definitions[bal.id];
const balNames=n=>n.replace(/(\(name\s+"[^"]*"\s+\(effects\s+\(font\s+\(size)\s+[^)]+\)/g,'$1 1.0 1.0)').replace(/(\(number\s+"[^"]*"\s+\(effects\s+\(font\s+\(size)\s+[^)]+\)/g,'$1 1.0 1.0)');
const balNew=`(symbol ${Q(bal.id)} ${topNodes(balDef).filter(n=>tag(n)!=='pin_names').map(balNames).join('\n')} (pin_names (offset 0.508)))`;
definitions[bal.id]=balNew;
objects.bal={...bal,geometry:{...bal.geometry,attributes:bal.geometry.attributes.filter(n=>n[0]!=='pin_names').concat([['pin_names',['offset','0.508']]]),groups:bal.geometry.groups.map(g=>({...g,pins:g.pins.map(p=>({...p,attributes:p.attributes.map(a=>['name','number'].includes(a[0])?[a[0],a[1],['effects',['font',['size','1.0','1.0']]]]:a)}))}))}};
const unitPart=i=>({...by.U1,unit:i+1,pins:Object.fromEntries(unitDefs[i].pins.map(([n])=>[n,by.U1.pins[n]]))});
// Keep exact MPN in a hidden native property, concise drawing values where useful.
const display={J2:'USB Micro-B',J3:'LEFT',J4:'RIGHT',X1:'39 MHz / 10 pF',X2:'32.768 kHz',U4:'0900BL15C0050001E',FB1:'70R ferrite',FB2:'33R ferrite',C26:'12p (DNP)',C27:'12p (DNP)'};
for(const c of parts)if(display[c.ref])c.value=display[c.ref];
const u=uuidFactory(),root=u(),project='radio',sheets=[],sheetIds={},reports={};let powerCount=0;
function make(id,title,refs,unit=null,ports=[],paper='A4',offsetX=0){
 const sheetId=u();sheetIds[id]=sheetId;
 const ps=refs.map(r=>by[r]);if(unit!==null)ps.unshift(unitPart(unit));
 const s=new Sheet({id,title,paper,parts:ps,objects,definitions,rootId:root,sheetId,fileId:u(),project,ports,uuid:u,powerReference:()=>`#PWR${String(++powerCount).padStart(4,'0')}`});
 const shift=([x,y])=>[x+offsetX,y];
 const p=(r,n)=>{const [x,y]=s.pin(r,n,r==='U1'?unit+1:1);return [x-offsetX,y];};
 const put=(r,x,y,a=0,fx=x,fy=y-5,anchor='middle',mirror=null)=>{
 const un=r==='U1'?unit+1:1;s.placeSymbol(r,...shift([x,y]),a,un,{mirror});s.placeField(r,'Reference',shift([fx,fy]),anchor,un);s.placeField(r,'Value',shift([fx,fy+1.5]),anchor,un);};
 const v=(r,x,y,a=0,side='R')=>put(r,x,y,a,x+(side==='R'?2.5:-2.5),y-.75,side==='R'?'start':'end');
 const h=(r,x,y,a=270)=>put(r,x,y,a,x,y-4,'middle');
 const w=(n,...ps)=>s.connect(n,...ps.map(shift)),g=(at)=>s.powerSymbol('GND',shift(at)),pw=(n,at)=>s.powerSymbol(n,shift(at)),nc=(r,n)=>s.noConnect(r,n,r==='U1'?unit+1:1);
 const label=(n,at,side='R',kind='local')=>s.label(n,shift(at),side,kind);
 const ground=(r,n,x,y)=>{w('GND',p(r,n),[x,y]);g([x,y]);};
 const done=()=>{reports[id]=s.validate();if(reports[id].crossings)throw Error(id+' crossings '+reports[id].crossings);sheets.push(s);};
 return {s,p,put,v,h,w,g,pw,nc,label,ground,done};
}
// GPIO: direct pin-to-header wires; connector positions are schematic only.
if(!only||only==='io'){
 const {p,put,w,g,pw,nc,label,done}=make('io','GPIO and debug headers',['J3','J4'],0,['RESET']);
 put('U1',70,45,0,70,30);put('J3',43,45,0,38,43,'end','y');put('J4',97,45,0,100,43,'start');
 for(const [i,n] of [25,26,27,28,29,30,31,32,33].entries())w(by.U1.pins[n],p('U1',n),p('J3',i+2));
 for(const [i,n] of [5,6,7,9,10,11,48,49,37,38].entries())w(by.U1.pins[n],p('U1',n),p('J4',i+2));
 // Label debug names at actual wire points, not as isolated pin stubs.
 
 w('RESET',p('J3',11),[53,55]);label('RESET',[53,55],'R','port');
 w('+3V3',p('J3',12),[50,57],[50,63],[55,63]);pw('+3V3',[55,63]);
 for(const r of ['J3','J4']){const [x,y]=p(r,1),a=r==='J3'?x+3:x-3,b=r==='J3'?x-3:x+3;w('GND',[x,y],[a,y],[a,27],[b,27]);g([b,27]);}
 w('GND',p('J4',12),[90,57],[90,63]);g([90,63]);
 for(const n of [23,24,34,35,36,39,40,51,52,53,54])nc('U1',n);
 done();
}
// Oscillators and reset physically beside the corresponding pins.
if(!only||only==='clock'){
 const {p,put,v,h,w,g,pw,nc,label,done}=make('clock','Clock oscillators and reset',['X1','X2','C25','C26','C27','R1'],1,['RESET']);
 put('U1',68,40,0,68,25);
 put('X1',43,35,90,39,29,'end');put('X2',43,51,90,43,43,'middle');
 w('HF_I',p('X1',1),p('U1',13));w('HF_O',p('X1',3),p('U1',14));
 w('GND',p('X1',2),[35,35],[35,39]);g([35,39]);
 w('LF_I',p('X2',1),p('U1',55));w('LF_O',p('X2',2),p('U1',56));
 put('C26',31,48,90,26,44,'end');put('C27',31,54,90,23,55,'end');
 w('LF_I',p('C26',1),p('X2',1));w('LF_O',p('C27',1),p('X2',2));
 w('GND',p('C26',2),[25,48],[25,54],p('C27',2));w('GND',[25,54],[25,58]);g([25,58]);
 put('R1',93,32,180,98,31,'start');v('C25',93,48);
 w('+3V3',p('R1',2),[93,27]);pw('+3V3',[93,27]);
 w('RESET',p('U1',15),[93,40],p('R1',1));w('RESET',[93,40],p('C25',1));w('RESET',[93,40],[104,40]);label('RESET',[104,40],'R','port');
 w('GND',p('C25',2),[93,53]);g([93,53]);nc('U1',12);
 done();
}
// Local supply bypass pairs explicitly connected to each MCU pin.
if(!only||only==='supply'){
 const {p,put,v,h,w,g,pw,nc,done}=make('supply','MCU direct supply and pin-local bypass',['FB1','FB2',...Array.from({length:17},(_,i)=>'C'+(i+1)),'C19','C20'],2,[],'A4');
 put('U1',86,65,0,86,17);
 function pair(pin,refs){const [x,y]=p('U1',pin),a=48,b=60;v(refs[0],a,y+5);v(refs[1],b,y+5);w('+3V3',[a,y],[b,y],[x,y]);pw('+3V3',[a,y]);for(const [r,xx] of [[refs[0],a],[refs[1],b]])w('+3V3',[xx,y],p(r,1));w('GND',p(refs[0],2),[a,y+9],[b,y+9],p(refs[1],2));w('GND',[a,y+9],[a-6,y+9]);g([a-6,y+9]);}
 for(const [pin,refs] of [[8,['C8','C9']],[41,['C10','C11']],[50,['C16','C17']],[47,['C14','C15']],[46,['C12','C13']],[44,['C19','C20']]])pair(pin,refs);
 // RFVDD: MCU on left, post-filter capacitors, bead, upstream rail on right.
 const y=35;v('C1',112,y+5);v('C2',124,y+5);h('FB1',138,y,90);
 w('RFVDD',p('U1',16),[112,y],[124,y],p('FB1',2));
 for(const [r,x] of [['C1',112],['C2',124]])w('RFVDD',[x,y],p(r,1));
 w('GND',p('C1',2),[112,y+9],[124,y+9],p('C2',2));g([112,y+9]);
 w('+3V3',p('FB1',1),[148,y]);pw('+3V3',[148,y]);
 // PAVDD: high-frequency capacitor on PA side, two upstream caps.
 const z=59;v('C5',112,z+5);h('FB2',128,z,90);v('C3',143,z+5);v('C4',155,z+5);
 w('PAVDD',p('U1',22),[112,z],p('FB2',2));w('PAVDD',[112,z],p('C5',1));w('GND',p('C5',2),[112,z+9]);g([112,z+9]);
 w('+3V3',p('FB2',1),[143,z],[155,z]);pw('+3V3',[155,z]);for(const [r,x] of [['C3',143],['C4',155]])w('+3V3',[x,z],p(r,1));
 w('GND',p('C3',2),[143,z+9],[155,z+9],p('C4',2));g([143,z+9]);
 const t=83;v('C6',112,t+5);v('C7',124,t+5);w('DECOUPLE',p('U1',42),[112,t],[124,t]);for(const [r,x] of [['C6',112],['C7',124]])w('DECOUPLE',[x,t],p(r,1));
 w('GND',p('C6',2),[112,t+9],[124,t+9],p('C7',2));g([112,t+9]);nc('U1',43);
 for(const n of [17,19,45,57]){const [x,y]=p('U1',n);w('GND',[x,y],[x,114]);}
 w('GND',[77,114],[83,114],[89,114],[95,114]);g([86,114]);
 done();
}
// RF matching: symmetric differential ladder and explicit bridge and shunt returns.
if(!only||only==='rf'){
 const {p,put,v,h,w,g,nc,done}=make('rf','915 MHz differential matching and antenna',['LN1','LN2','CN2','LP1','LP2','CP2','CD1','CN4','CP4','U4','CM1','LM1','CM2','LR1','J1'],3,[],'A4',34);
 put('U1',20,40,0,20,22);put('U4',96,40,0,96,30,'middle','y');
 function ladder(k,y,cy,pin){
 const n0='RF_'+k,n1=n0+'1',n2=n0+'2',nb='RF_B'+k;
 h('L'+k+'1',42,y);h('L'+k+'2',54,y);h('C'+k+'2',54,cy);h('C'+k+'4',76,y);
 w(n0,p('U1',pin),p('L'+k+'1',1));w(n1,p('L'+k+'1',2),[48,y],p('L'+k+'2',1));
 w(n1,[48,y],[48,cy],p('C'+k+'2',1));w(n2,p('L'+k+'2',2),[60,y],[66,y],p('C'+k+'4',1));w(n2,p('C'+k+'2',2),[60,cy],[60,y]);
 const b=p('U4',k==='N'?3:4);w(nb,p('C'+k+'4',2),[84,y],[84,b[1]],b);
 }
 ladder('N',30,21,21);ladder('P',50,59,20);
 v('CD1',66,40);w('RF_N2',[66,30],p('CD1',1));w('RF_P2',[66,50],p('CD1',2));
 nc('U4',6);w('GND',p('U4',2),[96,50]);g([96,50]);w('GND',p('U4',5),[107,42],[107,46]);g([107,46]);
 v('CM1',114,47);h('LM1',126,38);v('CM2',138,47);put('J1',153,38,0,153,32);
 w('RF_UB',p('U4',1),[114,38],p('LM1',1));w('RF_UB',[114,38],p('CM1',1));w('GND',p('CM1',2),[114,52]);g([114,52]);
 w('ANT',p('LM1',2),[138,38],[145,38],p('J1',1));w('ANT',[138,38],p('CM2',1));w('GND',p('CM2',2),[138,52]);g([138,52]);w('GND',p('J1',2),[153,44]);g([153,44]);
 h('LR1',126,70);w('RF_RX',p('U1',18),p('LR1',1));w('ANT',p('LR1',2),[145,70],[145,38]);
 done();
}
// SPI: direct MCU to memory wiring; local CS and protection/reset straps.
if(!only||only==='flash'){
 const {p,put,v,w,g,pw,done}=make('flash','SPI flash memory',['U2','R2','R3','R4','C18'],4);
 put('U1',40,43,0,40,30);put('U2',88,43,0,92,23,'start');
 for(const [a,b] of [[4,1],[3,6],[1,5],[2,2]])w(by.U1.pins[a],p('U1',a),p('U2',b));
 put('R2',66,28,180,71,27,'start');w('FLASH_CS',p('R2',1),[66,37]);w('+3V3',p('R2',2),[66,23]);pw('+3V3',[66,23]);
 v('R3',68,53);v('R4',77,61);
 w('FLASH_WP',p('U2',3),[68,45],p('R3',1));w('FLASH_RESET',p('U2',7),[77,47],p('R4',1));
 w('+3V3',p('R3',2),[68,66],[77,66],p('R4',2));w('+3V3',[68,66],[61,66]);pw('+3V3',[61,66]);
 v('C18',104,34);w('+3V3',p('U2',8),[88,28],[104,28],p('C18',1));pw('+3V3',[88,28]);w('GND',p('C18',2),[104,39]);g([104,39]);w('GND',p('U2',4),[88,58]);g([88,58]);
 done();
}
// USB power: conventional left-to-right supply, local input/output banks.
if(!only||only==='usb'){
 const {s,p,put,v,w,g,pw,nc,done}=make('usb','USB 5 V input and 3.3 V regulator',['J2','U3','C21','C22','C23','C24']);
 put('J2',26,40,0,26,29);put('U3',76,38,0,76,29);
 for(const [r,x] of [['C21',43],['C22',55],['C23',96],['C24',108]])v(r,x,44);
 w('+5V',p('J2',1),[43,36],[55,36],[66,36],p('U3',1));for(const [r,x] of [['C21',43],['C22',55]])w('+5V',[x,36],p(r,1));w('+5V',p('U3',3),[66,38],[66,36]);pw('+5V',[43,36]);
 w('+3V3',p('U3',5),[96,36],[108,36]);for(const [r,x] of [['C23',96],['C24',108]])w('+3V3',[x,36],p(r,1));pw('+3V3',[108,36]);
 for(const n of [2,3,4])nc('J2',n);nc('U3',4);
 w('GND',p('J2',5),[26,52],[24,52],p('J2','SH'));g([26,52]);
 for(const [r,x] of [['C21',43],['C22',55],['C23',96],['C24',108]])w('GND',p(r,2),[x,52]);w('GND',p('U3',2),[76,52]);w('GND',[43,52],[55,52],[76,52],[96,52],[108,52]);g([76,52]);done();
}
const files={};for(const s of sheets){
 let native=s.native().replace('(rev "PoC")','(rev "1")');
 // Actual KiCad DNP status and exact MPN in native properties.
 for(const n of topNodes(native).filter(n=>tag(n)==='symbol')){
 const ref=parse(n).find(x=>Array.isArray(x)&&x[0]==='property'&&x[1]==='Reference')?.[2],c=by[ref];
 if(!c)continue;
 let next=c.dnp?n.replace('(dnp no)','(dnp yes)'):n;
 if(c.mpn){const at=next.match(/\(at ([^)]*)\)/)[1];next=next.replace('(property "Datasheet"',`(property "MPN" ${Q(c.mpn)} (at ${at}) (hide yes) ${effect()}) (property "Datasheet"`);}
 native=native.replace(n,next);
 }
 files[s.id+'.kicad_sch']=native;files['render/'+s.id+'.svg']=s.svg(renderLibraryObject);
}
if(!only){
 // Native hierarchy with explicit RESET sheet ports and direct connection.
 const slots={usb:[25,28],supply:[85,28],rf:[145,28],io:[25,64],clock:[85,64],flash:[145,64]};
 let nodes=[];
 for(const [i,s] of sheets.entries()){
 const [x,y]=slots[s.id],width=45,height=25,pins=[];
 if(s.id==='io')pins.push(`(pin "RESET" bidirectional (at ${pt([x+width,y+12])} 0) ${effect(1.27,'right')} (uuid ${Q(u())}))`);
 if(s.id==='clock')pins.push(`(pin "RESET" bidirectional (at ${pt([x,y+12])} 180) ${effect(1.27,'left')} (uuid ${Q(u())}))`);
 nodes.push(`(sheet (at ${pt([x,y])}) (size ${pt([width,height])}) (stroke (width 0.254) (type default)) (fill (color 0 0 0 0)) (uuid ${Q(sheetIds[s.id])}) (property "Sheetname" ${Q(s.title)} (at ${pt([x,y-1])} 0) ${effect(1.27,'left bottom')}) (property "Sheetfile" ${Q(s.id+'.kicad_sch')} (at ${pt([x,y+height+1])} 0) ${effect(1.27,'left top')}) ${pins.join(' ')} (instances (project ${Q(project)} (path ${Q('/'+root)} (page ${Q(String(i+2))})))))`);
 }
 nodes.push(`(wire (pts (xy ${pt([70,76])}) (xy ${pt([85,76])})) (stroke (width 0) (type default)) (uuid ${Q(u())}))`);
 for(const [text,y,size] of [['Compact 915 MHz FSK radio',108,2.54],['EFR32FG25 wireless controller; 915 MHz differential matching and antenna.',114,1.27],['USB 5 V input; 3.3 V rail; SPI flash; GPIO and debug headers.',117,1.27]])nodes.push(`(text ${Q(text)} (at ${pt([25,y])} 0) ${effect(size,'left')} (uuid ${Q(u())}))`);
 files['radio.kicad_sch']=`(kicad_sch (version 20260306) (generator "kicad_scene_author") (generator_version "0.1") (uuid ${Q(root)}) (paper "A4") (title_block (title "Compact 915 MHz FSK radio") (rev "1")) (lib_symbols) ${nodes.join('\n')} (sheet_instances (path "/" (page "1"))) (embedded_fonts no))\n`;
 Object.assign(files,projectFiles(files,project));
 const libraries=new Set(),footprintPins=new Map();
 for(const id of new Set(parts.map(part=>part.footprint))){
  const [library,name]=id.split(':');
  const catalog=library==='Compact'?local:remote;
  const footprint=await catalog.footprint(id);
  if(!footprint.native?.text)throw Error('missing native footprint '+id);
  files[`libraries/footprints/${library}.pretty/${name}.kicad_mod`]=footprint.native.text;
  footprintPins.set(id,new Set(footprint.geometry.pads.filter(pad=>
   pad.number&&pad.layers.some(layer=>layer.endsWith('.Cu'))
  ).map(pad=>pad.number)));
  libraries.add(library);
 }
 for(const part of parts){
  const pads=footprintPins.get(part.footprint),pins=Object.keys(part.pins);
  if(pads.size!==pins.length||pins.some(pin=>!pads.has(pin)))throw Error('footprint pad mismatch: '+part.ref);
 }
 files['fp-lib-table']='(fp_lib_table\n'+[...libraries].sort().map(library=>
  `  (lib (name ${Q(library)})(type "KiCad")(uri "\${KIPRJMOD}/libraries/footprints/${library}.pretty")(options "")(descr "Pinned project footprint"))`
 ).join('\n')+'\n)\n';
 const nets={},nc=[];
 for(const c of parts)for(const [n,net] of Object.entries(c.pins)){const t=c.ref+'.'+n;if(net===null)nc.push(t);else(nets[net]??=[]).push(t);}
 reports.native=verifyNative(files,'radio.kicad_sch',nets,nc);
 files['intent.json']=JSON.stringify({parts,netAliases:{VMCU:'+3V3',USB_5V:'+5V'},baseline:'design-intent.json'},null,2)+'\n';
}
files['composition-report.json']=JSON.stringify(reports,null,2)+'\n';
for(const [f,t] of Object.entries(files)){const full=path.join(dest,f);await fs.mkdir(path.dirname(full),{recursive:true});await fs.writeFile(full,t);}
console.log(JSON.stringify(reports,null,2));
