import assert from 'node:assert/strict';
import {test} from 'node:test';
import {uuidFactory} from './schematic.mjs';
import {SchematicPlan} from './schematic-plan.mjs';
import {composeHierarchy,planHierarchy} from './hierarchy.mjs';
import {openCatalogSource} from './catalog-node.mjs';
import {verifyNative} from './verify.mjs';
const catalog=await openCatalogSource(process.env.KICAD_SCENE_TEST_CATALOG),r=await catalog.symbol('Device:R');
const part=(ref,pins,value='100R')=>({ref,k:'r',unit:1,value,footprint:'',pins});
const opts=(parts,extra={})=>{const uuid=uuidFactory(),rootId=uuid();return {id:'plan',title:'Plan',parts,objects:{r:r.object},definitions:{[r.object.id]:r.definition},rootId,fileId:rootId,project:'plan',uuid,powerReference:()=>uuid(),intentRevision:'approved-M1',catalogRevision:'test-catalog',...extra};};
const native=(p,intent,nc=[])=>verifyNative({'plan.kicad_sch':p.toSheet().native()},'plan.kicad_sch',intent,nc);
function series(){const o=opts([part('R1',{1:null,2:'SIG'}),part('R2',{1:'SIG',2:null})]),p=new SchematicPlan(o);p.placeSymbol('R1',40,40,90);p.placeFacing(['R1',2],['R2',1],{gap:10}).connectFacing(['R1',2],['R2',1]).noConnect('R1',1).noConnect('R2',2);p.autoFields();return {p,o};}

test('draft planning uses catalog geometry before all parts are placed and no native writer',()=>{
 const o=opts([part('R1',{1:null,2:null}),part('R2',{1:null,2:null})]),p=new SchematicPlan(o);p.placeSymbol('R1',40,40,90);assert.match(p.renderSVG(),/\[draft\]/);assert.deepEqual(p.inspectGeometry().unplaced,['R2:1']);assert.equal(p.inspectGeometry().electrical.status,'incomplete');assert.throws(()=>p.toSheet(),/unplaced/);assert.throws(()=>p.native(),/toSheet/);
});
test('plan snapshot round trip preserves fields, wire paths and exact SVG geometry; stale M1 rejected',()=>{
 const {p,o}=series(),s=p.snapshot(),q=SchematicPlan.fromSnapshot(o,JSON.parse(JSON.stringify(s)));
 assert.deepEqual(q.snapshot(),s);assert.equal(q.renderSVG({complete:true}),p.renderSVG({complete:true}));assert.equal(q.inspectGeometry().electrical.status,'validated-intent');assert.throws(()=>SchematicPlan.fromSnapshot({...o,intentRevision:'changed'},s),/stale/);assert.throws(()=>SchematicPlan.fromSnapshot({...o,parts:[part('R1',{1:null,2:'SIG'},'10k'),o.parts[1]]},s),/partDigests/);
 assert.equal(native(q,{SIG:['R1.2','R2.1']},['R1.1','R2.2']).status,'pass');
});
test('relative pin alignment uses transformed exact endpoints; block assembly is atomic and preserves approved parts',()=>{
 const parts=[part('R1',{1:null,2:null}),part('R2',{1:null,2:null})],o=opts(parts),p=new SchematicPlan(o),a=new SchematicPlan({...o,id:'block1',parts:[parts[0]]});
 a.placeSymbol('R1',20,20,90).noConnect('R1',1).noConnect('R1',2);a.autoFields();a.validate();
 p.appendBlock(a.snapshot(),{offset:[20,20]});assert.deepEqual(p.symbols.get('R1:1').pos,[40,40]);const before=p.snapshot();assert.throws(()=>p.appendBlock(a.snapshot()),/duplicate/);assert.deepEqual(p.snapshot(),before);
 p.alignPins(['R1',2],['R2',1],{direction:'down',gap:12,angle:0});const x=p.pin('R1',2),y=p.pin('R2',1);assert.deepEqual(y,[x[0],x[1]+12]);p.noConnect('R2',1).noConnect('R2',2);p.autoFields();assert.equal(native(p,{},['R1.1','R1.2','R2.1','R2.2']).status,'pass');
});
test('connected translation preserves physical pin partitions and NC markers; reject failed edit atomically',()=>{
 const {p}=series(),intent={SIG:['R1.2','R2.1']},nc=['R1.1','R2.2'];assert.equal(native(p,intent,nc).status,'pass');
 const old=p.pin('R1',1),stationary=p.pin('R2',1);p.move('R1',{dy:3});assert.deepEqual(p.pin('R2',1),stationary);assert.deepEqual(p.pin('R1',1),[old[0],old[1]+3]);assert.equal(native(p,intent,nc).status,'pass');assert.ok(p.segments.every(w=>w.a[0]===w.b[0]||w.a[1]===w.b[1]));
 const before=p.snapshot();assert.throws(()=>p.move('R1',{dx:-200}),/outside|PAGE/);assert.deepEqual(p.snapshot(),before);
});
test('label orientation is a dry-run proposal, preserves anchors and rejects stale proposals',()=>{
 const p=new SchematicPlan(opts([part('R1',{1:'LONG_SIGNAL',2:null})]));p.placeSymbol('R1',40,40,90);let pin=p.pinGeometry('R1',1),end=pin.at.map((v,i)=>v+pin.outward[i]);p.connect(pin.net,pin.at,end).label(pin.net,end,pin.outward[0]<0?'R':'L').noConnect('R1',2);p.autoFields();const before=p.snapshot(),proposal=p.suggestLabelOrientations();assert.deepEqual(p.snapshot(),before);assert.ok(proposal.changes.length>0);p.applyLabelOrientations(proposal);assert.deepEqual(p.terminals[0].at,end);assert.equal(native(p,{LONG_SIGNAL:['R1.1']},['R1.2']).status,'pass');assert.throws(()=>p.applyLabelOrientations(proposal),/stale/);
});
test('root preview does not consume UUIDs or serialize children; reviewed geometry required unchanged',()=>{
 const gen=uuidFactory(),rootId=gen();let calls=0;const uuid=()=>{calls++;return gen();};const common={rootId,project:'tree',uuid};
 const child=(name,ref,net)=>{const p=new SchematicPlan(opts([part(ref,{1:net,2:null})],{...common,id:name,title:name,sheetId:uuid(),fileId:uuid(),ports:[net]}));p.placeSymbol(ref,30,30,90).pinLabel(ref,1,'port',4).noConnect(ref,2);p.autoFields();return p.toSheet();};
 const a=child('left','R1','LINK'),b=child('right','R2','LINK'),options={...common,children:[{sheet:a,ports:{LINK:{net:'LINK',direction:'output',side:'R',row:0}},at:[25,25]},{sheet:b,ports:{LINK:{net:'LINK',direction:'input',side:'L',row:0}},at:[100,25]}],intended:{LINK:['R1.1','R2.1']},expectedNC:['R1.2','R2.2']};
 const before=calls,preview=planHierarchy(options);assert.equal(calls,before);assert.match(preview.svg,/<svg/);assert.ok(preview.planningOnly);const changed=structuredClone(preview.plan);changed.children[0].at[0]++;assert.throws(()=>composeHierarchy({...options,reviewedRoot:changed}),/reviewed root geometry changed/);assert.equal(calls,before);const result=composeHierarchy({...options,reviewedRoot:JSON.parse(JSON.stringify(preview.plan))});assert.deepEqual(result.rootPlan,preview.plan);assert.equal(result.report.connectivity.status,'pass');
});
