import {test} from 'node:test';
import assert from 'node:assert/strict';
import {Board,boardToScene} from './pcb.mjs';
const object={schema:'kicad-scene-library-object/1',kind:'footprint',id:'Test:X',geometry:{graphics:[['fp_rect',['start',-1,-1],['end',1,1],['layer','F.CrtYd']]],pads:[{number:'1',at:[.5,0,0],size_mm:[.4,.6],shape:'roundrect',type:'smd',layers:['F.Cu'],drill:[]}]}};
const part={ref:'X1',footprint:object.id,value:'X',pins:{'1':'A'}};
const build=()=>new Board({title:'test',outline:[0,0,10,10],layers:['F.Cu','B.Cu'],nets:['A'],rules:{clearance_mm:.2,hole_clearance_mm:.25,edge_clearance_mm:.3,net_clearance_mm:{}}});
test('physical placement, coordinate transform and scene adapter',()=>{const b=build();b.place(part,object,[5,5],90);assert.deepEqual(b.pad('X1',1),[5,5.5]);assert.deepEqual(b.model.pads[0].shape.bounds,[4.7,5.3,5.3,5.7]);assert.equal(boardToScene(b.model,b.objects).schema,'kicad-scene/2');assert.throws(()=>b.place(part,object,[5,5]));});
test('reject mismatched pin map and unsupported shape',()=>{assert.throws(()=>build().place({...part,pins:{'2':'A'}},object,[5,5]));const bad=structuredClone(object);bad.geometry.pads[0].shape='custom';assert.throws(()=>build().place(part,bad,[5,5]));});
test('resolved constraints gate authoring geometry',()=>{
 const bundle={authoring:{layers:{'F.Cu':{min_track_width:.16,clearance:.2},'B.Cu':{min_track_width:.16,clearance:.2}},via:{min_diameter:.5,min_drill:.25,min_ring:.1}}};
 const strict=new Board({title:'strict',outline:[0,0,10,10],layers:['F.Cu','B.Cu'],nets:['A'],rules:{},constraints:bundle});
 assert.throws(()=>strict.track('A','F.Cu',.12,[1,1],[2,1]));
 assert.throws(()=>strict.via('A',[2,2],.45,.2));
 assert.doesNotThrow(()=>strict.track('A','F.Cu',.2,[1,1],[2,1]));
 assert.doesNotThrow(()=>strict.via('A',[2,2],.6,.3));
 const loose=build();assert.doesNotThrow(()=>loose.track('A','F.Cu',.12,[1,1],[2,1]));
 assert.throws(()=>strict.place(part,object,[20,20]));
});

test('circular courtyard retains its shape and transforms its local center',()=>{
 const fp=structuredClone(object);
 fp.geometry.graphics=[['fp_circle',['center',.5,0],['end',2.5,0],['layer','F.CrtYd']]];
 const b=build();b.place(part,fp,[5,5],90,{fixed:true});
 assert.deepEqual(b.model.parts[0].envelope,{kind:'circle',at:[5,5.5],diameter:4});
 assert.deepEqual(b.model.parts[0].reference_at,[5,2.7]);
 assert.equal(boardToScene(b.model,b.objects).schema,'kicad-scene/2');
});
test('mixed courtyard bounds contain entire circle',()=>{
 const fp=structuredClone(object);
 fp.geometry.graphics.push(['fp_circle',['center',2,0],['end',2,2],['layer','F.CrtYd']]);
 const b=build();b.place(part,fp,[5,5],90);
 assert.deepEqual(b.model.parts[0].envelope.bounds,[3,4,7,9]);
});
test('courtyard arc bounds include extrema outside its three defining points',()=>{
 const fp=structuredClone(object);
 fp.geometry.graphics=[['fp_arc',['start',-1,0],['mid',0,1],['end',0,-1],['layer','F.CrtYd']]];
 const b=build();b.place(part,fp,[5,5],90);
 assert.deepEqual(b.model.parts[0].envelope.bounds,[4,4,6,6]);
});
test('plated oval drill keeps both dimensions and global angle',()=>{
 const fp=structuredClone(object);
 Object.assign(fp.geometry.pads[0],{type:'thru_hole',shape:'rect',at:[.5,0,90],size_mm:[3.5,1.5],layers:['*.Cu'],drill:['oval',3,1]});
 const b=build();b.place(part,fp,[5,5],180);
 assert.deepEqual(b.model.pads[0].drill_slot,{size_mm:[3,1],angle_deg:90});
 assert.equal(b.model.pads[0].drill_mm,1);
 assert.equal(b.model.pads[0].plated,true);
 assert.deepEqual(b.model.pads[0].layers,['F.Cu','B.Cu']);
 const np=structuredClone(fp);np.geometry.pads[0].type='np_thru_hole';np.geometry.pads[0].number='';
 const c=build();c.place({...part,pins:{}},np,[5,5]);
 assert.equal(c.model.pads[0].net,null);assert.equal(c.model.pads[0].plated,false);
 fp.geometry.pads[0].drill=['oval',1,0];assert.throws(()=>build().place(part,fp,[5,5]));
});

test('mask aperture layers and pad-local margin survive authoring',()=>{
 const fp=structuredClone(object);
 fp.geometry.attributes=[['solder_mask_margin',0.04]];
 fp.geometry.pads[0].layers=['F.Cu','F.Mask'];
 fp.geometry.pads[0].geometry_options=[['solder_mask_margin',0.08]];
 const b=build();b.place(part,fp,[5,5]);
 assert.equal(b.model.pads[0].mask_margin_mm,0.08);
 assert.deepEqual(b.model.pads[0].mask_layers,['F.Mask']);
 assert.equal(b.model.pads[0].pad_type,'smd');
 delete fp.geometry.pads[0].geometry_options;
 const c=build();c.place(part,fp,[5,5]);
 assert.equal(c.model.pads[0].mask_margin_mm,0.04);
});
