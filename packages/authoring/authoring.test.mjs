import assert from 'node:assert/strict';
import {test} from 'node:test';
import * as api from './schematic.mjs';
import {verifyNative,parse} from './verify.mjs';
import {editNative,moveField,translateSymbol} from './edit.mjs';
import {openCatalog} from './catalog-node.mjs';
import {renderLibraryObject} from '../renderer/dist/index.js';
import {sensor} from '../../experiments/sensor-filter/compose.mjs';
const catalog=openCatalog(process.env.KICAD_SCENE_TEST_CATALOG), out=sensor(catalog,api,renderLibraryObject,verifyNative),get=(n,k)=>n.find(x=>Array.isArray(x)&&x[0]===k);
const uid=s=>get(parse(s),'uuid')[1],nodes=(f,kind)=>api.topNodes(f).filter(n=>api.tag(n)===kind);
const source=out.files[out.root],node=nodes(source,'symbol').find(n=>get(parse(n),'lib_id')[1]==='Device:R');
test('compiled catalog identity and real footprint parity',()=>{const pair=catalog.pair('MCU_Microchip_ATmega:ATmega328P-P','Package_DIP:DIP-28_W7.62mm');assert.deepEqual(pair.parity,{missing:[],extra:[]});assert.equal(catalog.symbol('Device:R').object.id,'Device:R');assert.throws(()=>catalog.object('symbols','missing:R'));assert.throws(()=>catalog.load({path:'../manifest.json',sha256:'0'.repeat(64)}));const d=catalog.manifest.indexes.symbols;assert.throws(()=>catalog.load({...d,sha256:'0'.repeat(64)}));});
test('standalone catalog-backed circuit and mirror pin positions',()=>{assert.equal(out.report.netPartitions,3);assert.equal(out.report.physicalPins,18);assert.equal(out.report.noConnectPins,8);assert.deepEqual(out.sheet.pin('J1',1),[19,20]);assert.deepEqual(out.sheet.pin('J2',1),[60,20]);assert.match(source,/\(mirror y\)/);assert.match(source,/\(lib_id "power:PWR_FLAG"\)/);assert.match(out.files['sensor-filter.svg'],/scale\(-1 1\)/);});
test('emitted project resolves embedded symbols from an exact cache',()=>{assert.match(out.files['sensor-filter.kicad_pro'],/sensor-filter\.kicad_sch/);assert.match(out.files['sym-lib-table'],/Device/);for(const nick of ['Connector_Generic','Device','power'])assert.ok(out.files['symbol-cache/'+nick+'.kicad_sym']);assert.match(out.files['symbol-cache/power.kicad_sym'],/\(symbol "PWR_FLAG"/);});
test('field move preserves unrelated native bytes and all UUIDs',()=>{const e={file:out.root,uuid:uid(node),before:node,after:moveField(node,'Reference',[32,15.75])};const edited=editNative(out.files,out.root,[e],out.intended,out.nc);assert.equal(edited.files[out.root],source.replace(node,e.after));assert.deepEqual(edited.report,out.report);assert.throws(()=>editNative(edited.files,out.root,[e],out.intended,out.nc),/stale/);});
test('reject connectivity regression and changed component identity',()=>{const wire=nodes(source,'wire')[0],a=wire.replace(/\(xy [^)]*\)/,'(xy 25.4 25.4)');assert.throws(()=>editNative(out.files,out.root,[{file:out.root,uuid:uid(wire),before:wire,after:a}],out.intended,out.nc));assert.throws(()=>editNative(out.files,out.root,[{file:out.root,uuid:uid(node),before:node,after:node.replace('(lib_id "Device:R")','(lib_id "Device:C")')}],out.intended,out.nc));});
test('all cardinal rotations and mirror axes agree with explicit coordinate expectations',()=>{for(const mirror of [null,'x','y'])for(const angle of [0,90,180,270]){let o=catalog.symbol('Connector_Generic:Conn_01x06'),u=api.uuidFactory(),id=u(),s=new api.Sheet({id:'transform',title:'transform',parts:[{ref:'J1',k:'j',unit:1,value:'test',footprint:'',pins:Object.fromEntries(Array.from({length:6},(_,i)=>[String(i+1),null]))}],objects:{j:o.object},definitions:{[o.object.id]:o.definition},rootId:id,fileId:id,project:'transform',uuid:u,powerReference:()=>''});s.placeSymbol('J1',30,30,angle,1,{mirror}).fieldPair('J1',30,18);let x=mirror==='y'?4:-4,y=mirror==='x'?4:-4;let p=({0:[x,y],90:[-y,x],180:[-x,-y],270:[y,-x]})[angle].map(v=>v+30);assert.deepEqual(s.pin('J1',1),p);for(let n=1;n<=6;n++)s.noConnect('J1',n);verifyNative({'t.kicad_sch':s.native()},'t.kicad_sch',{},Array.from({length:6},(_,i)=>'J1.'+(i+1)));}});

test('explicit symbol translation and wire edits commit atomically',()=>{
 const symbol=node,after=translateSymbol(symbol,[2,0]),edits=[{file:out.root,uuid:uid(symbol),before:symbol,after}];
 // R1 is horizontal; shift only the two wire endpoints touching its pins.
 for(const pin of [1,2]){const old=out.sheet.pin('R1',pin).map(n=>Number((n*1.27).toFixed(6))), next=[Number((old[0]+2.54).toFixed(6)),old[1]], point='(xy '+old.join(' ')+')', replacement='(xy '+next.join(' ')+')';const wire=nodes(source,'wire').find(w=>w.includes(point));assert.ok(wire);edits.push({file:out.root,uuid:uid(wire),before:wire,after:wire.replace(point,replacement)})}
 assert.throws(()=>editNative(out.files,out.root,edits.slice(0,1),out.intended,out.nc));
 const edited=editNative(out.files,out.root,edits,out.intended,out.nc);assert.deepEqual(edited.report,out.report);
 assert.equal(edited.files[out.root],edits.reduce((src,e)=>src.replace(e.before,e.after),source));
});
