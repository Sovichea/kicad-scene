import assert from 'node:assert/strict';
import {test} from 'node:test';
import * as api from './schematic.mjs';
import {verifyNative,parse} from './verify.mjs';
import {editNative,moveField,translateSymbol} from './edit.mjs';
import {openCatalogSource} from './catalog-node.mjs';
import {renderLibraryObject} from '../renderer/dist/index.js';
import {sensor} from '../../demo/sensor-filter/source/compose.mjs';
const catalog=await openCatalogSource(process.env.KICAD_SCENE_TEST_CATALOG), out=await sensor(catalog,api,renderLibraryObject,verifyNative),get=(n,k)=>n.find(x=>Array.isArray(x)&&x[0]===k);
const uid=s=>get(parse(s),'uuid')[1],nodes=(f,kind)=>api.topNodes(f).filter(n=>api.tag(n)===kind);
const source=out.files[out.root],node=nodes(source,'symbol').find(n=>get(parse(n),'lib_id')[1]==='Device:R');
test('compiled catalog identity and real footprint parity',async()=>{const pair=await catalog.pair('MCU_Microchip_ATmega:ATmega328P-P','Package_DIP:DIP-28_W7.62mm');assert.deepEqual(pair.parity,{missing:[],extra:[]});assert.equal((await catalog.symbol('Device:R')).object.id,'Device:R');await assert.rejects(async()=>catalog.object('symbols','missing:R'));if(catalog.load){assert.throws(()=>catalog.load({path:'../manifest.json',sha256:'0'.repeat(64)}));const d=catalog.manifest.indexes.symbols;assert.throws(()=>catalog.load({...d,sha256:'0'.repeat(64)}));}});
test('standalone catalog-backed circuit and mirror pin positions',()=>{assert.equal(out.report.netPartitions,3);assert.equal(out.report.physicalPins,18);assert.equal(out.report.noConnectPins,8);const [lx,ly]=out.sheet.symbols.get('J1:1').pos,[rx,ry]=out.sheet.symbols.get('J2:1').pos;assert.deepEqual(out.sheet.pin('J1',1),[lx+4,ly-4]);assert.deepEqual(out.sheet.pin('J2',1),[rx-4,ry-4]);assert.match(source,/\(mirror y\)/);assert.match(source,/\(lib_id "power:PWR_FLAG"\)/);assert.match(out.files['sensor-filter.svg'],/scale\(-1 1\)/);});
test('emitted project resolves embedded symbols from an exact cache',()=>{assert.match(out.files['sensor-filter.kicad_pro'],/sensor-filter\.kicad_sch/);assert.match(out.files['sym-lib-table'],/Device/);for(const nick of ['Connector_Generic','Device','power'])assert.ok(out.files['libraries/symbols/'+nick+'.kicad_sym']);assert.match(out.files['libraries/symbols/power.kicad_sym'],/\(symbol "PWR_FLAG"/);});
test('native and SVG schematic drawing defaults agree',()=>{const drawing=JSON.parse(out.files['sensor-filter.kicad_pro']).schematic.drawing;assert.deepEqual(drawing,{default_wire_thickness:6,default_bus_thickness:12,default_junction_size:40});const wires=nodes(source,'wire'),junctions=nodes(source,'junction');assert.ok(wires.length);assert.ok(junctions.length);for(const w of wires)assert.match(w,/\(stroke \(width 0\) \(type default\)\)/);for(const j of junctions)assert.match(j,/\(diameter 0\)/);const svg=out.files['sensor-filter.svg'];assert.match(svg,/stroke-width="0\.1524"/);assert.match(svg,/r="0\.508"/);});
test('page layout reserves the frame and title block',()=>{const a4=api.pageLayout('A4'),a3=api.pageLayout('A3');assert.deepEqual(a4.frame,{a:[8,8],b:[225,157]});assert.deepEqual(a4.content,{a:[10,10],b:[224,155]});assert.deepEqual(a4.titleBlock,{a:[139,130],b:[225,156]});assert.deepEqual(a3.titleBlock,{a:[236,199],b:[322,225]});const u=api.uuidFactory(),id=u(),s=new api.Sheet({id:'layout',title:'layout',parts:[],objects:{},definitions:{},rootId:id,fileId:id,project:'layout',uuid:u,powerReference:()=>''});s.block('bad',180,140,200,150);assert.throws(()=>s.validate(),/title block/);});
const customLayout=()=>{const layout=api.pageLayout('A4');layout.titleBlock={a:[50,50],b:[100,100]};return layout};
const blankSheet=layout=>{const u=api.uuidFactory(),id=u();return new api.Sheet({id:'check',title:'check',parts:[],objects:{},definitions:{},rootId:id,fileId:id,project:'check',uuid:u,powerReference:()=>'#PWR0001',layout})};
test('title block rejects endpoints, wires and field anchors', async () => {
  const resistor = await catalog.symbol('Device:R');
  const fresh = () => {
    const uuid = api.uuidFactory(), id = uuid();
    const sheet = new api.Sheet({
      id: 'layout', title: 'Layout',
      parts: [{ref: 'R1', k: 'r', unit: 1, value: '1k', footprint: '', pins: {'1': 'OUT', '2': null}}],
      objects: {r: resistor.object}, definitions: {[resistor.object.id]: resistor.definition},
      rootId: id, fileId: id, project: 'layout', uuid,
      powerReference: () => '', layout: customLayout(),
    });
    sheet.placeSymbol('R1', 30, 30).fieldPair('R1', 30, 24);
    sheet.noConnect('R1', 2);
    return sheet;
  };
  const endpoint = fresh(), endpointPin = endpoint.pin('R1', 1);
  endpoint.connect('OUT', endpointPin, [42, endpointPin[1]], [42, 60], [60, 60]);
  assert.throws(() => endpoint.validate(), /site overlaps title block/);

  const wire = fresh(), wirePin = wire.pin('R1', 1);
  wire.connect('OUT', wirePin, [42, wirePin[1]], [42, 60], [120, 60]);
  assert.throws(() => wire.validate(), /wire crosses title block/);

  const field = fresh(), fieldPin = field.pin('R1', 1);
  field.connect('OUT', fieldPin, [42, fieldPin[1]]);
  assert.doesNotThrow(() => field.validate());
  field.symbols.get('R1:1').fields.Reference.at = [60, 60];
  assert.throws(() => field.validate(), /field overlaps title block/);
});
test('pwr flag is not a net identity terminal and does not force global scope',async()=>{const orphan=blankSheet(api.pageLayout('A4'));orphan.connect('X',[40,40],[42,40]);orphan.powerFlag('X',[42,40]);assert.throws(()=>orphan.validate(),/wire island without pin/);const o=await catalog.symbol('Device:R'),u=api.uuidFactory(),id=u(),s=new api.Sheet({id:'flag',title:'flag',parts:[{ref:'R1',k:'r',unit:1,value:'1k',footprint:'',pins:{'1':'N','2':null}}],objects:{r:o.object},definitions:{[o.object.id]:o.definition},rootId:id,fileId:id,project:'flag',uuid:u,powerReference:()=>'#PWR0001'});s.placeSymbol('R1',30,30).fieldPair('R1',30,22);const pin=s.pin('R1',1),end=[pin[0]+2,pin[1]];s.connect('N',pin,end);s.label('N',end,'R','local');s.powerFlag('N',end);s.noConnect('R1',2);assert.doesNotThrow(()=>s.validate());});
test('field move preserves unrelated native bytes and all UUIDs',()=>{const e={file:out.root,uuid:uid(node),before:node,after:moveField(node,'Reference',[32,15.75])};const edited=editNative(out.files,out.root,[e],out.intended,out.nc);assert.equal(edited.files[out.root],source.replace(node,e.after));assert.deepEqual(edited.report,out.report);assert.throws(()=>editNative(edited.files,out.root,[e],out.intended,out.nc),/stale/);});
test('reject connectivity regression and changed component identity',()=>{const wire=nodes(source,'wire')[0],a=wire.replace(/\(xy [^)]*\)/,'(xy 25.4 25.4)');assert.throws(()=>editNative(out.files,out.root,[{file:out.root,uuid:uid(wire),before:wire,after:a}],out.intended,out.nc));assert.throws(()=>editNative(out.files,out.root,[{file:out.root,uuid:uid(node),before:node,after:node.replace('(lib_id "Device:R")','(lib_id "Device:C")')}],out.intended,out.nc));});
test('all cardinal rotations and mirror axes agree with explicit coordinate expectations',async()=>{for(const mirror of [null,'x','y'])for(const angle of [0,90,180,270]){let o=await catalog.symbol('Connector_Generic:Conn_01x06'),u=api.uuidFactory(),id=u(),s=new api.Sheet({id:'transform',title:'transform',parts:[{ref:'J1',k:'j',unit:1,value:'test',footprint:'',pins:Object.fromEntries(Array.from({length:6},(_,i)=>[String(i+1),null]))}],objects:{j:o.object},definitions:{[o.object.id]:o.definition},rootId:id,fileId:id,project:'transform',uuid:u,powerReference:()=>''});s.placeSymbol('J1',30,30,angle,1,{mirror}).fieldPair('J1',30,18);let x=mirror==='y'?4:-4,y=mirror==='x'?4:-4;let p=({0:[x,y],90:[-y,x],180:[-x,-y],270:[y,-x]})[angle].map(v=>v+30);assert.deepEqual(s.pin('J1',1),p);for(let n=1;n<=6;n++)s.noConnect('J1',n);verifyNative({'t.kicad_sch':s.native()},'t.kicad_sch',{},Array.from({length:6},(_,i)=>'J1.'+(i+1)));}});

test('explicit symbol translation and wire edits commit atomically',()=>{
 const symbol=node,after=translateSymbol(symbol,[2,0]),edits=[{file:out.root,uuid:uid(symbol),before:symbol,after}];
 // R1 is horizontal; shift only the two wire endpoints touching its pins.
 for(const pin of [1,2]){const old=out.sheet.pin('R1',pin).map(n=>Number((n*1.27).toFixed(6))), next=[Number((old[0]+2.54).toFixed(6)),old[1]], point='(xy '+old.join(' ')+')', replacement='(xy '+next.join(' ')+')';const wire=nodes(source,'wire').find(w=>w.includes(point));assert.ok(wire);edits.push({file:out.root,uuid:uid(wire),before:wire,after:wire.replace(point,replacement)})}
 assert.throws(()=>editNative(out.files,out.root,edits.slice(0,1),out.intended,out.nc));
 const edited=editNative(out.files,out.root,edits,out.intended,out.nc);assert.deepEqual(edited.report,out.report);
 assert.equal(edited.files[out.root],edits.reduce((src,e)=>src.replace(e.before,e.after),source));
});

test('45-degree TX/RX crossover preserves independent native net partitions',async()=>{
 const j=await catalog.symbol('Connector_Generic:Conn_01x06'),u=api.uuidFactory(),id=u();
 const part=(ref,reverse)=>({ref,k:'j',unit:1,value:'Header',footprint:'',pins:{1:reverse?'RX':'TX',2:reverse?'TX':'RX',3:null,4:null,5:null,6:null}});
 const s=new api.Sheet({id:'cross',title:'Crossover',parts:[part('J1',false),part('J2',true)],objects:{j:j.object},definitions:{[j.object.id]:j.definition},rootId:id,fileId:id,project:'cross',uuid:u,powerReference:()=>''});
 s.placeSymbol('J1',20,35,0,1,{mirror:'y'}).fieldPair('J1',20,25);
 s.placeSymbol('J2',60,35).fieldPair('J2',60,25);
 const a=s.pin('J1',1),b=s.pin('J1',2),c=s.pin('J2',1),d=s.pin('J2',2);
 s.connect('TX',a,[33,a[1]],[35,d[1]],d);
 s.connect('RX',b,[33,b[1]],[35,c[1]],c);
 for(const ref of ['J1','J2'])for(let i=3;i<=6;i++)s.noConnect(ref,i);
 assert.equal(s.validate().crossings,1);
 assert.equal(s.junctions.length,0);
 assert.ok(!s.readabilityReport().findings.some(f=>f.code==='DIAGONAL_WIRE'));
 const intended={TX:['J1.1','J2.2'],RX:['J1.2','J2.1']},nc=['J1','J2'].flatMap(ref=>[3,4,5,6].map(i=>`${ref}.${i}`));
 let files={'cross.kicad_sch':s.native()};
 assert.equal(verifyNative(files,'cross.kicad_sch',intended,nc).netPartitions,2);
 // Crossing at a directive anchor would ambiguously assign two distinct nets.
 s.netClassDirective('TX',[34,a[1]+1],'UART');
 assert.throws(()=>s.validate(),/membership mismatch/);
 s.directives=[];
 s.ruleArea({bounds:[[28,a[1]-1],[30,b[1]+1]],netClass:'UART',expected:['TX','RX']});
 s.netClassDirective('TX',[40,d[1]],'WIDE');
 assert.doesNotThrow(()=>s.validate());
 assert.deepEqual(s.netClasses,{RX:['UART'],TX:['UART','WIDE']});
 files={'cross.kicad_sch':s.native()};
 assert.throws(()=>api.projectFiles(files,'cross'),/undefined net class/);
 Object.assign(files,api.projectFiles(files,'cross',{netClasses:[
  {name:'Default',clearance:.2,track_width:.25,via_diameter:.6,via_drill:.3},
  {name:'UART',track_width:.3},{name:'WIDE',priority:0,clearance:.25}
 ]}));
 const native=parse(files['cross.kicad_sch']);
 assert.equal(native.filter(n=>Array.isArray(n)&&n[0]==='rule_area').length,1);
 assert.equal(native.filter(n=>Array.isArray(n)&&n[0]==='directive_label').length,2);
 assert.equal(JSON.parse(files['cross.kicad_pro']).net_settings.meta.version,5);
 assert.equal(verifyNative(files,'cross.kicad_sch',intended,nc).netPartitions,2);
 assert.match(s.svg(renderLibraryObject),/UART/);
 s.ruleAreas[0].expected=['TX'];
 assert.throws(()=>s.validate(),/membership mismatch/);
});

test('diagonal connected branches fail drafting audit; topology remains parseable',async()=>{
 const fixture=await sensor(catalog,api,renderLibraryObject,verifyNative),s=fixture.sheet;
 const pin=s.pin('R2',1),busY=s.pin('J2',1)[1],branch=[pin[0],busY];
 const same=(a,b)=>a[0]===b[0]&&a[1]===b[1];
 // Replace exactly one straight branch, independent of page translation.
 const count=s.segments.length;
 s.segments=s.segments.filter(e=>!(e.net==='OUT'&&((same(e.a,branch)&&same(e.b,pin))||(same(e.b,branch)&&same(e.a,pin)))));
 assert.equal(s.segments.length,count-1);
 s.connect('OUT',pin,[pin[0],busY+2],[pin[0]+2,busY]);
 assert.throws(()=>s.connect('OUT',[50,40],[52,41]),/45 degrees/);
 const native=s.native();
 assert.equal(verifyNative({[fixture.root]:native},fixture.root,fixture.intended,fixture.nc).netPartitions,3);
 assert.ok(s.junctions.some(p=>p[0]===pin[0]+2&&p[1]===busY));
 assert.ok(!s.junctions.some(p=>same(p,branch)));
 assert.ok(s.readabilityReport().findings.some(f=>f.code==='DIAGONAL_WIRE'));
});


// CT200h-style local composition: electrical geometry stays explicit.
async function compactPair(distance=8){
 const o=await catalog.symbol('Device:R'),u=api.uuidFactory(),id=u();
 const parts=[{ref:'R1',k:'r',unit:1,value:'1k',footprint:'',pins:{1:null,2:'N'}},{ref:'R2',k:'r',unit:1,value:'2k',footprint:'',pins:{1:'N',2:null}}];
 const s=new api.Sheet({id:'compact',title:'Compact',parts,objects:{r:o.object},definitions:{[o.object.id]:o.definition},rootId:id,fileId:id,project:'compact',uuid:u,powerReference:()=>''});
 s.placeSymbol('R1',30,30,270).fieldPair('R1',30,25).noConnect('R1',1);
 s.placeSymbol('R2',30+distance,30,270).fieldPair('R2',30+distance,25).noConnect('R2',2);
 return s;
}
test('direct pin wiring is net-checked and reports full local spans',async()=>{
 const s=await compactPair();
 assert.throws(()=>s.connectPins(['R1',1],['R2',1]),/matching connected nets/);
 assert.equal(s.segments.length,0);
 s.connectPins(['R1',2],['R2',1]);
 assert.equal(s.segments.length,1);
 const r=s.compositionReport();
 assert.equal(r.simplePaths.length,1);assert.equal(r.simplePaths[0].lengthGrid,2);assert.equal(r.totalWireLengthMm,2.54);assert.equal(r.longLocalPaths.length,0);
 assert.equal(verifyNative({'compact.kicad_sch':s.native()},'compact.kicad_sch',{N:['R1.2','R2.1']},['R1.1','R2.2']).netPartitions,1);
 const long=await compactPair(14),a=long.pin('R1',2),b=long.pin('R2',1);
 long.connect('N',a,[a[0]+3,a[1]],b);
 const report=long.compositionReport();assert.equal(report.longLocalPaths.length,1);assert.equal(report.longLocalPaths[0].lengthGrid,8);assert.equal(report.longLocalPaths[0].segments,2);
 const offset=await compactPair();offset.symbols.get('R2:1').pins.get('1').at[1]++;
 assert.throws(()=>offset.connectPins(['R1',2],['R2',1]),/aligned endpoints/);assert.equal(offset.segments.length,0);
});
test('native notes preserve connectivity, support text grid, and appear in the SVG',async()=>{
 const s=await compactPair();s.connectPins(['R1',2],['R2',1]);s.block('Series pair',20,20,55,45);
 const intent={N:['R1.2','R2.1']},nc=['R1.1','R2.2'],root='compact.kicad_sch',before=verifyNative({[root]:s.native()},root,intent,nc);
 assert.deepEqual(s.compositionReport().missingBlockNotes,['Series pair']);
 s.note('R1 < R2 & "test"\nVerify after assembly.',[23.25,37],{block:'Series pair'});
 const native=s.native(),texts=nodes(native,'text').map(parse);
 assert.ok(texts.some(n=>n[1]==='R1 < R2 & "test"'));assert.ok(texts.some(n=>n[1]==='Verify after assembly.'));
 assert.deepEqual(verifyNative({[root]:native},root,intent,nc),{...before,uniqueUuids:before.uniqueUuids+2});
 const svg=s.svg(renderLibraryObject);assert.match(svg,/R1 &lt; R2 &amp; &quot;test&quot;/);assert.match(svg,/Verify after assembly\./);
 assert.deepEqual(s.compositionReport().missingBlockNotes,[]);
 s.note('Standalone note',[65,40]);assert.deepEqual(s.compositionReport().unassignedNotes,[1]);
 assert.throws(()=>s.note('  ',[30,40]),/nonempty/);assert.throws(()=>s.note('bad',[30.1,40]),/text grid/);assert.throws(()=>s.note('bad',[30,40],{size:0}),/size/);
});
test('note bounds reserve page and title block; missing block association is rejected',()=>{
 const a=blankSheet(api.pageLayout('A4'));a.note('outside',[223,25]);assert.throws(()=>a.validate(),/note outside page frame/);
 const b=blankSheet(api.pageLayout('A4'));b.note('overlaps title',[135,135]);assert.throws(()=>b.validate(),/note overlaps title block/);
 const c=blankSheet(api.pageLayout('A4'));c.note('wrong group',[30,30],{block:'missing'});assert.throws(()=>c.validate(),/unknown or ambiguous note block/);
 const d=blankSheet(api.pageLayout('A4'));d.block('Local',20,20,60,50);d.note('Inside',[23,30]);assert.deepEqual(d.compositionReport().missingBlockNotes,[]);
});

test('readability detects terminal collisions and permits outward connection',async()=>{
 const s=await compactPair();
 s.powerSymbol('GND',[30,29]); // overlaps horizontal resistor body
 s.powerFlag('N',[45,45]);s.powerFlag('N',[45,44]);
 s.powerSymbol('+3V3',[60,60]);s.connect('+3V3',[60,60],[60,57]); // enters glyph
 s.powerSymbol('GND',[70,70]);s.connect('GND',[70,68],[70,70]); // legal
 s.block('Boundary',80,30,100,50);s.powerSymbol('GND',[90,49]);
 const r=s.readabilityReport();
 assert.ok(r.findings.some(f=>f.code==='TERMINAL_BODY'),JSON.stringify(r));
 assert.ok(r.findings.some(f=>f.code==='TERMINAL_TERMINAL'));
 assert.ok(r.findings.some(f=>f.code==='WIRE_TERMINAL'&&f.terminalNet==='+3V3'));
 assert.ok(!r.findings.some(f=>f.code==='WIRE_TERMINAL'&&f.items.includes('terminal:4')));
 assert.ok(r.findings.some(f=>f.code==='TERMINAL_BLOCK_BORDER'));
 assert.ok(Array.isArray(r.clearanceWarnings));
});

test('same-net wire near its connected symbol requires visual clearance',async()=>{
 const s=await compactPair();
 const p=s.pin('R1',2);
 s.connect('N',p,[p[0],p[1]+1],[30,p[1]+1]);
 const r=s.readabilityReport();
 assert.ok(r.clearanceWarnings.some(f=>f.items[0].startsWith('R1:1:body')&&f.items[1].startsWith('wire:')),JSON.stringify(r));
 const clear=await compactPair();
 clear.connectPins(['R1',2],['R2',1]);
 assert.ok(!clear.readabilityReport().clearanceWarnings.some(f=>f.items[0].includes(':body:')&&f.items[1].startsWith('wire:')));
});

test('only horizontal resistor values may fit inside their own body',async()=>{
 const o=await catalog.symbol('Device:R');
 const fresh=angle=>{
  const u=api.uuidFactory(),id=u(),s=new api.Sheet({id:'rv',title:'Resistor value',parts:[{ref:'R1',k:'r',unit:1,value:'1k',footprint:'',pins:{1:null,2:null}}],objects:{r:o.object},definitions:{[o.object.id]:o.definition},rootId:id,fileId:id,project:'rv',uuid:u,powerReference:()=>''});
  s.placeSymbol('R1',50,50,angle).placeField('R1','Reference',[50,45]).placeField('R1','Value',[50,50]);return s;
 };
 const collision=s=>s.readabilityReport().findings.some(f=>f.code==='TEXT_GEOMETRY'&&f.items.includes('R1:1:Value'));
 assert.equal(collision(fresh(90)),false);
 assert.equal(collision(fresh(270)),false);
 assert.equal(collision(fresh(0)),true);
 assert.equal(collision(fresh(180)),true);
 const h=fresh(90);h.placeField('R1','Value',[51.75,50]);assert.equal(collision(h),true);
 h.placeField('R1','Reference',[50,50]);assert.ok(h.readabilityReport().findings.some(f=>f.code==='TEXT_GEOMETRY'&&f.items.includes('R1:1:Reference')));
});
