import assert from 'node:assert/strict';
import {test} from 'node:test';
import {Sheet,uuidFactory} from './schematic.mjs';
import {composeHierarchy} from './hierarchy.mjs';
import {openCatalogSource} from './catalog-node.mjs';
import {measureSymbolGeometry,renderLibraryObject} from '../renderer/dist/index.js';
import {verifyNative,parse} from './verify.mjs';
import {captureNativeCorrections,replayNativeCorrections} from './native-corrections.mjs';
import {routeRoot} from './hierarchy-routing.mjs';
import {buildFixture} from '../../examples/schematic-composition/multi-sheet.mjs';

const catalog=await openCatalogSource(process.env.KICAD_SCENE_TEST_CATALOG);
const r=await catalog.symbol('Device:R');
const j=await catalog.symbol('Connector_Generic:Conn_01x06');
function fresh(parts){const uuid=uuidFactory(),rootId=uuid();return new Sheet({id:'geometry',title:'Geometry',parts,objects:{r:r.object,j:j.object},definitions:{[r.object.id]:r.definition,[j.object.id]:j.definition},rootId,fileId:rootId,project:'geometry',uuid,powerReference:()=>uuid()});}
const part=(ref,pins,k='r',value='10k')=>({ref,k,unit:1,value,footprint:'',pins});
const wireOut=(sheet,ref,pin,length=3)=>{const p=sheet.pinGeometry(ref,pin),end=p.at.map((v,i)=>v+p.outward[i]*length);sheet.connect(p.net,p.at,end);return end;};

test('pin geometry is immutable and all cardinal/mirror transforms face correctly',()=>{
 for(const mirror of [null,'x','y'])for(const angle of [0,90,180,270]){
  const s=fresh([part('R1',{1:'A',2:null}),part('R2',{1:'A',2:null})]);
  s.placeSymbol('R1',45,45,angle,1,{mirror});const a=s.pinGeometry('R1',1);a.at[0]+=99;a.outward[0]+=99;
  const p=s.pinGeometry('R1',1);s.placeFacing(['R1',1],['R2',1],{gap:2});const q=s.pinGeometry('R2',1);
  assert.deepEqual(q.at,p.at.map((v,i)=>v+2*p.outward[i]));assert.ok(q.outward.every((v,i)=>v===-p.outward[i]));
  s.connectFacing(['R1',1],['R2',1]);s.noConnect('R1',2).noConnect('R2',2);
  assert.equal(s.readabilityReport().findings.filter(x=>x.code.startsWith('PIN_')).length,0);
  assert.equal(s.autoFields().unresolved.length,0);assert.equal(s.validate().physicalPins,4);
  const out=s.native();assert.equal(verifyNative({'geometry.kicad_sch':out},'geometry.kicad_sch',{A:['R1.1','R2.1']},['R1.2','R2.2']).netPartitions,1);
 }
});

test('reject invalid facing connection without mutating the sheet',()=>{
 const s=fresh([part('R1',{1:'A',2:null}),part('R2',{1:'B',2:null})]);s.placeSymbol('R1',40,40);
 assert.throws(()=>s.placeFacing(['R1',1],['R2',1]),/matching connected nets/);assert.equal(s.symbols.size,1);assert.equal(s.pins.length,2);assert.equal(s.segments.length,0);
});

test('audit catches inward pin escapes, body intersections, overlapping fields and block borders',()=>{
 const s=fresh([part('R1',{1:'A',2:null})]);s.placeSymbol('R1',40,40);const p=s.pinGeometry('R1',1);
 s.connect('A',p.at,p.at.map((v,i)=>v-3*p.outward[i]));s.placeField('R1','Reference',[40,40]).placeField('R1','Value',[40,40]);
 s.block('Bad',40,30,60,60);const report=s.readabilityReport(),codes=new Set(report.findings.map(x=>x.code));
 for(const code of ['PIN_BACKWARD','WIRE_BODY','TEXT_TEXT','TEXT_GEOMETRY','TEXT_BLOCK_BORDER'])assert.ok(codes.has(code),code);
 assert.equal(report.status,'review');assert.equal(s.symbols.get('R1:1').pos[0],40);
});

test('autoFields avoids bodies, labels and wires, preserves explicit pairs, and resolves collisions on request',()=>{
 const s=fresh([part('R1',{1:'A',2:'B'}),part('R2',{1:'B',2:'C'})]);s.placeSymbol('R1',40,40,90);s.placeFacing(['R1',2],['R2',1]);s.connectFacing(['R1',2],['R2',1]);
 for(const [ref,pin] of [['R1',1],['R2',2]]){const p=s.pinGeometry(ref,pin),end=wireOut(s,ref,pin);s.label(p.net,end,p.outward[0]<0?'L':'R');}
 s.fieldPair('R1',40,40);const preserved=s.autoFields();assert.deepEqual(preserved.preserved,['R1:1']);assert.equal(preserved.unresolved.length,0);
 const fixed=s.autoFields({overwrite:true});assert.equal(fixed.placed.length,2);assert.equal(fixed.unresolved.length,0);
 const report=s.readabilityReport();assert.equal(report.findings.filter(x=>x.items?.some(id=>/:Reference$|:Value$/.test(id))).length,0,JSON.stringify(report));
 assert.equal(s.validate().physicalPins,4);assert.ok(s.svg(renderLibraryObject).includes('10k'));
});

test('fitted block shrinks whitespace while leaving symbols, wires, fields and notes intact',()=>{
 const s=fresh([part('R1',{1:'A',2:'B'})]);s.placeSymbol('R1',40,40,90);
 for(const pin of [1,2]){const p=s.pinGeometry('R1',pin),end=wireOut(s,'R1',pin);s.label(p.net,end,p.outward[0]<0?'L':'R');}
 s.block('Filter',20,20,80,70);s.note('Series resistor',[34,48],{block:'Filter'});assert.equal(s.autoFields().unresolved.length,0);
 const before=JSON.stringify([s.pins,s.segments,[...s.symbols.values()].map(x=>x.fields),s.notes]);const fitted=s.fitBlock('Filter');assert.ok(fitted.areaAfter<fitted.areaBefore);assert.equal(JSON.stringify([s.pins,s.segments,[...s.symbols.values()].map(x=>x.fields),s.notes]),before);assert.equal(s.compositionReport().missingBlockNotes.length,0);
});

test('geometry measures pin text separately from graphics',()=>{const m=measureSymbolGeometry(j.object,{unit:1});assert.ok(m.items.some(x=>x.kind==='body'));assert.ok(m.items.some(x=>x.kind==='pin'&&x.pin==='1'));assert.ok(m.items.some(x=>x.kind==='text'&&x.pin==='1'));assert.ok(m.items.every(x=>x.bounds.every(Number.isFinite)));});

test('complete root plus three child sheets, independently verified and rendered',async()=>{
 const {files,root,report}=await buildFixture(catalog);
 assert.equal(report.childSheets,3);assert.equal(report.connectivity.status,'pass');assert.equal(report.connectivity.netPartitions,4);assert.equal(report.connectivity.noConnectPins,8);assert.equal(report.rootPorts,4);assert.equal(report.singletonRootNets.length,0);
 assert.equal(Object.keys(report.sheets).length,3);assert.ok(Object.values(report.sheets).every(x=>x.readability.status==='clear-estimate'),JSON.stringify(report.sheets));
 assert.equal(Object.keys(files).filter(p=>p.endsWith('.kicad_sch')).length,4);assert.equal(Object.keys(files).filter(p=>p.endsWith('.svg')).length,4);assert.match(files[root],/\(sheet \(at/);
 const rootNodes=parse(files[root]),byTag=(nodes,tag)=>nodes.filter(n=>Array.isArray(n)&&n[0]===tag);
 const pins=byTag(rootNodes,'sheet').flatMap(n=>byTag(n,'pin'));
 assert.deepEqual(pins.map(p=>p[2]),['output','input','output','input']);
 assert.equal(pins.some(p=>p[1]==='GND'),false);
 assert.deepEqual(report.rootInterconnect.globalNets,[{net:'GND',sheets:['input.kicad_sch','output.kicad_sch']}]);
 assert.equal(report.rootInterconnect.nets.every(n=>n.mode==='wired'),true);
 assert.equal(byTag(rootNodes,'label').length,2);assert.match(files['input.kicad_sch'],/hierarchical_label "SIGNAL" \(shape output\)/);assert.match(files['output.kicad_sch'],/hierarchical_label "SIGNAL" \(shape input\)/);
 // Physical wires, not equal-named stubs, must establish connectivity.
 const intended={RAW:['J1.1','R1.1'],SIG_A:['R1.2','R2.1'],SIG_B:['R2.2','J2.1'],GND:['J1.2','J2.2']},nc=['J1','J2'].flatMap(ref=>[3,4,5,6].map(pin=>`${ref}.${pin}`));
 const noLabels=files[root].split('\n').filter(l=>!l.startsWith('(label ')).join('\n');
 assert.equal(verifyNative({...files,[root]:noLabels},root,intended,nc).status,'pass');
 const longest=files[root].split('\n').filter(l=>l.startsWith('(wire '))[1];assert.ok(longest);
 assert.throws(()=>verifyNative({...files,[root]:files[root].replace(longest,'')},root,intended,nc),/net partitions changed/);

});

test('hierarchy rejects missing ports and repeated child files rather than silently flattening',()=>{
 const uuid=uuidFactory(),rootId=uuid(),project='bad-hierarchy';
 const sheet=new Sheet({id:'child',title:'Child',parts:[part('R1',{1:'A',2:'B'})],objects:{r:r.object},definitions:{[r.object.id]:r.definition},rootId,sheetId:uuid(),fileId:uuid(),project,uuid,powerReference:()=>uuid(),ports:['A','B']});
 sheet.placeSymbol('R1',40,40,90).pinLabel('R1',1,'port',3).pinLabel('R1',2,'port',3);assert.equal(sheet.autoFields().unresolved.length,0);
 const args={project,rootId,uuid,intended:{A:['R1.1'],B:['R1.2']}};
 assert.throws(()=>composeHierarchy({...args,children:[{sheet,ports:{A:'A'}}]}),/exact child ports/);
 assert.throws(()=>composeHierarchy({...args,children:[{sheet},{sheet}]}),/distinct safe names/);
});

test('facing placement rejects occupied geometry without committing a new symbol',()=>{
 const s=fresh([part('R1',{1:'A',2:null}),part('R2',{1:'A',2:null}),part('R3',{1:null,2:null})]);s.placeSymbol('R1',40,40,90);
 const p=s.pinGeometry('R1',1),target=p.at.map((v,i)=>v+2*p.outward[i]);
 s.placeSymbol('R3',target[0],target[1],0);
 assert.throws(()=>s.placeFacing(['R1',1],['R2',1],{gap:2}),/no facing orientation/);assert.equal(s.symbols.size,2);
});

test('finalization fills missing fields automatically and reports native-readable geometry',()=>{
 const s=fresh([part('R1',{1:'A',2:'B'})]);s.placeSymbol('R1',40,40,90);
 for(const pin of [1,2]){const p=s.pinGeometry('R1',pin),end=wireOut(s,'R1',pin);s.label(p.net,end,p.outward[0]<0?'L':'R');}
 s.block('Filter',20,20,80,70);s.note('Series resistor',[34,48],{block:'Filter'});
 const report=s.finalizeComposition({fitBlocks:['Filter']});assert.equal(report.fieldPlacement.placed.length,1);assert.equal(report.fitted.length,1);assert.equal(report.readability.status,'clear-estimate');
});

// Root-only geometry tests: branching must be explicit and crossings may not
// create shared vertices. Test a narrow corridor that requires a crossover.
test('root interconnect creates explicit fanout junctions and one label per net',()=>{
 const port=(at,side,direction)=>({at,side,direction,labelWidth:2});
 const source=port([12,14],'R','output'),a=port([45,14],'L','input'),b=port([45,27],'L','input');
 const records=[{x:4,y:12,width:8,height:8},{x:45,y:12,width:8,height:8},{x:45,y:25,width:8,height:8}];
 const L={contains:(p)=>p[0]>=1&&p[0]<=60&&p[1]>=1&&p[1]<=45,titleBlock:{a:[100,100],b:[110,110]}};
 const result=routeRoot(records,L,new Map([['FAN',[source,a,b]]]));
 assert.equal(result.labels.length,1);assert.equal(result.junctions.length,1);assert.equal(result.crossings,0);
 assert.equal(result.segments.filter(s=>s.a.join()===result.junctions[0].at.join()||s.b.join()===result.junctions[0].at.join()).length,3);
});

test('root interconnect preserves electrical separation at a forced perpendicular crossover',()=>{
 const port=(at,side,direction)=>({at,side,direction,labelWidth:1});
 const records=[{x:1,y:7,width:8,height:14},{x:34,y:7,width:8,height:14}];
 // Both wires have endpoints on opposite sides in reversed vertical order.
 // The upper and lower blocked strips prevent going around either endpoint.
 const L={contains:p=>p[0]>=9&&p[0]<=34&&p[1]>=7&&p[1]<=22,titleBlock:{a:[100,100],b:[110,110]}};
 const a=port([9,10],'R','output'),b=port([34,18],'L','input'),c=port([9,18],'R','output'),d=port([34,10],'L','input');
 const result=routeRoot(records,L,new Map([['A',[a,b]],['B',[c,d]]]));
 assert.ok(result.crossings>=1);assert.equal(result.junctions.length,0);assert.equal(result.labels.length,2);
 // No endpoint of one wire may lie on a wire of the other net.
 const on=(p,s)=>p.every((v,i)=>v>=Math.min(s.a[i],s.b[i])&&v<=Math.max(s.a[i],s.b[i]));
 for(const x of result.segments)for(const y of result.segments)if(x.net!==y.net)assert.ok(!on(x.a,y)&&!on(x.b,y));
});

test('explicit subsystem placement preserves net partitions and rejects overlapping boxes',async()=>{
 const positions=[[22,20],[80,32],[140,20]];
 const {report}=await buildFixture(catalog,{positions});
 assert.deepEqual(report.rootLayout.map(r=>r.at),positions);
 assert.equal(report.connectivity.status,'pass');
 assert.ok(report.rootInterconnect.segments.some(s=>s.a[0]===s.b[0]));
 await assert.rejects(()=>buildFixture(catalog,{positions:[[22,20],[24,20],[140,20]]}),/overlaps or is outside page/);
});

test('root overview is editable native text and reserved from routing; explicit port rows align',async()=>{
 const positions=[[22,20],[80,20],[140,17]];
 const overview={at:[22,95],lines:['Three-stage signal chain','100R input series resistor; 1k conditioning stage']};
 const {files,root,report}=await buildFixture(catalog,{positions,overview,outputRow:1});
 assert.equal(report.paper,'A4');
 assert.equal(report.rootOrganization.placement,'explicit');
 assert.equal(report.rootOrganization.crossings,0);
 assert.ok(report.rootOrganization.wireLengthMm>0);
 assert.equal(report.rootLayout[1].ports.find(p=>p.name==='OUT').at[1],report.rootLayout[2].ports[0].at[1]);
 const texts=parse(files[root]).filter(n=>Array.isArray(n)&&n[0]==='text');
 assert.deepEqual(texts.map(n=>n[1]),['Multi-sheet signal chain',...overview.lines]);
 assert.ok(files['render/multi-sheet.svg'].includes(overview.lines[0]));
 assert.equal(report.connectivity.status,'pass');
 await assert.rejects(()=>buildFixture(catalog,{positions,overview:{at:[22,20],lines:['Overlapping text']}}),/overlap/);
});

test('automatic hierarchy evaluates a bounded set of routed layout candidates',async()=>{
 const {report}=await buildFixture(catalog);
 assert.equal(report.rootOrganization.placement,'optimized');
 assert.ok(report.rootOrganization.candidatesTried>1&&report.rootOrganization.candidatesTried<=8);
 assert.ok(report.rootOrganization.feasibleCandidates>=1);
 assert.equal(report.connectivity.status,'pass');
 assert.equal(report.rootInterconnect.crossings,0);
});

test('native corrections replay exact adjusted sheets and reject stale baselines',async()=>{
 const {files,root}=await buildFixture(catalog);
 const intent={RAW:['J1.1','R1.1'],SIG_A:['R1.2','R2.1'],SIG_B:['R2.2','J2.1'],GND:['J1.2','J2.2']};
 const nc=['J1','J2'].flatMap(ref=>[3,4,5,6].map(pin=>`${ref}.${pin}`));
 const final={...files,[root]:files[root].replace('Three-stage signal chain','Final inspected signal chain')};
 assert.notEqual(final[root],files[root]);
 const delta=captureNativeCorrections(files,final,root,intent,nc);
 const out=replayNativeCorrections(files,JSON.parse(JSON.stringify(delta)),intent,nc);
 for(const name of Object.keys(delta.sheets))assert.equal(out.files[name],final[name]);
 assert.equal(out.report.status,'pass');
 assert.equal(Object.keys(out.files).some(n=>n.startsWith('render/')),false);
 assert.throws(()=>replayNativeCorrections({...files,[root]:files[root]+'\n'},delta,intent,nc),/stale compose baseline/);
});
