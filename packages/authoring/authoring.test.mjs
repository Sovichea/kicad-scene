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
test('standalone catalog-backed circuit and mirror pin positions',()=>{assert.equal(out.report.netPartitions,3);assert.equal(out.report.physicalPins,18);assert.equal(out.report.noConnectPins,8);assert.deepEqual(out.sheet.pin('J1',1),[19,20]);assert.deepEqual(out.sheet.pin('J2',1),[60,20]);assert.match(source,/\(mirror y\)/);assert.match(source,/\(lib_id "power:PWR_FLAG"\)/);assert.match(out.files['sensor-filter.svg'],/scale\(-1 1\)/);});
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
