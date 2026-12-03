import {test} from 'node:test';
import assert from 'node:assert/strict';
import {Board,boardToScene} from './pcb.mjs';
const object={schema:'kicad-scene-library-object/1',kind:'footprint',id:'Test:X',geometry:{graphics:[['fp_rect',['start',-1,-1],['end',1,1],['layer','F.CrtYd']]],pads:[{number:'1',at:[.5,0,0],size_mm:[.4,.6],shape:'roundrect',type:'smd',layers:['F.Cu'],drill:[]}]}};
const part={ref:'X1',footprint:object.id,value:'X',pins:{'1':'A'}};
const build=()=>new Board({title:'test',outline:[0,0,10,10],layers:['F.Cu','B.Cu'],nets:['A'],rules:{clearance_mm:.2,hole_clearance_mm:.25,edge_clearance_mm:.3,net_clearance_mm:{}}});
test('physical placement, coordinate transform and scene adapter',()=>{const b=build();b.place(part,object,[5,5],90);assert.deepEqual(b.pad('X1',1),[5,5.5]);assert.deepEqual(b.model.pads[0].shape.bounds,[4.7,5.3,5.3,5.7]);assert.equal(boardToScene(b.model,b.objects).schema,'kicad-scene/2');assert.throws(()=>b.place(part,object,[5,5]));});
test('reject mismatched pin map and unsupported shape',()=>{assert.throws(()=>build().place({...part,pins:{'2':'A'}},object,[5,5]));const bad=structuredClone(object);bad.geometry.pads[0].shape='custom';assert.throws(()=>build().place(part,bad,[5,5]));});
