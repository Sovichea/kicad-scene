import {test} from 'node:test';
import assert from 'node:assert/strict';
import {renderScene} from '../dist/index.js';
test('scene primitives, layer filtering, native zone outline and safe text',()=>{
 const scene={schema:'kicad-scene/2',project:'<p>',docs:[{name:'board',kind:'board',items:[
 {uid:'a',kind:'track',layer:'F.Cu',box:[0,0,3,1],prims:[{t:'s',a:[0,0],b:[3,0],w:.4}]},
 {uid:'b',kind:'track',layer:'B.Cu',box:[0,2,3,3],prims:[{t:'s',a:[0,2],b:[3,2],w:.4}]},
 {uid:'z',kind:'zone',layer:'F.Cu',box:[0,0,4,4],prims:[{t:'p',pts:[[0,0],[4,0],[4,4],[0,4]],c:true,w:0}]},
 {uid:'t',kind:'text',layer:'F.SilkS',box:[0,0,2,1],text:'<script>',size:1,meta:{anchor:[1,.5]}}]}]};
 const r=renderScene(scene);assert.ok(r.svg.includes('data-item="a"'));assert.ok(!r.svg.includes('data-item="b"'));assert.ok(r.svg.includes('&lt;script&gt;'));assert.ok(r.warnings.some(w=>w.includes('outline')));
 assert.throws(()=>renderScene({...scene,errors:['broken']}));assert.throws(()=>renderScene({...scene,docs:[...scene.docs,...scene.docs]}));
});
test('schematic junction and wire share scene geometry',()=>{
 const r=renderScene({schema:'kicad-scene/2',project:'sheet',docs:[{name:'s',kind:'sheet',items:[{uid:'w',kind:'wire',box:[0,0,2,0],prims:[{t:'s',a:[0,0],b:[2,0],w:.2}]},{uid:'j',kind:'junction',box:[1,-.2,1.4,.2],meta:{at:[1.2,0],radius:.2}}]}]});assert.match(r.svg,/<circle/);assert.equal(r.warnings.length,0);
});
