import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {renderLibraryObject as render} from '../dist/index.js';
const here=fileURLToPath(new URL('.',import.meta.url));
const records=JSON.parse(execFileSync(process.env.PYTHON||'python',[`${here}fixtures.py`],{encoding:'utf8'}));
const {Gate,Alias,Demo}=records;
const clone=structuredClone;
const has=(svg,s)=>assert.ok(svg.includes(s),s);
const lacks=(svg,s)=>assert.ok(!svg.includes(s),s);

test('compiler schema and symbol units',()=>{
  const r=render(Gate);has(r.svg,'data-pin="1"');has(r.svg,'data-pin="2"');lacks(r.svg,'data-pin="3"');lacks(r.svg,'data-pin="4"');assert.deepEqual(r.warnings,[]);
  const other=render(Gate,{unit:2});has(other.svg,'data-pin="4"');lacks(other.svg,'data-pin="1"');
});
test('alternate body style and shared geometry',()=>{
  const r=render(Gate,{style:2});has(r.svg,'CLK');lacks(r.svg,'IN_A');has(r.svg,'r="0.2"');lacks(r.svg,'data-pin="2"');
});
test('inherited symbol field values',()=>{has(render(Alias).svg,'>Alias</tspan>');has(render(Alias).svg,'data-pin="1"');});
test('hidden pins, text switches, highlight',()=>{
  const r=render(Gate,{showHidden:true,showPinNames:false,showPinNumbers:false,showFields:false,highlight:['1']});has(r.svg,'data-pin="3"');lacks(r.svg,'IN_A');lacks(r.svg,'>Gate</tspan>');has(r.svg,'#0076c8');assert.ok(r.warnings.includes('hidden pin displayed'));
});
test('native symbol y-up transform and default stroke',()=>{
  const r=render(Gate);has(r.svg,'M -4 -1 L -2 -1');has(r.svg,'M -2 -2 L 2 -2 L 2 2 L -2 2 Z');has(r.svg,'stroke-width="0.1524"');
});
test('footprint top, rotated custom geometry, actual arcs, slots',()=>{
  const r=render(Demo);has(r.svg,'data-pad="1" data-layer="F.Cu"');has(r.svg,'M -1 0 L -1 -1 L 0 0 Z');has(r.svg,' A ');has(r.svg,'data-drill="2"');has(r.svg,'width="0.4" height="0.8"');has(r.svg,'translate(1 -0.1) rotate(-90)');lacks(r.svg,'data-pad="3"');assert.deepEqual(r.warnings,[]);
});
test('layer filtering, wildcard plated pads, paste-only, backside',()=>{
  const back=render(Demo,{layers:['B.Cu'],showDrills:false});has(back.svg,'data-pad="2"');has(back.svg,'data-pad="3"');lacks(back.svg,'data-pad="1"');lacks(back.svg,'data-drill=');
  const paste=render(Demo,{layers:['F.Paste'],showDrills:false});has(paste.svg,'data-pad="" data-layer="F.Paste"');lacks(paste.svg,'data-pad="1"');lacks(paste.svg,'>1</tspan>');
});
test('arcs through midpoint choose major sweep and bounds',()=>{
  const o=clone(Demo);o.geometry.pads=[];o.geometry.properties=[];o.geometry.graphics=[['fp_arc',['start','1','0'],['mid','-1','0'],['end','0','1'],['stroke',['width','0.1']],['layer','F.SilkS']]];
  const r=render(o,{padding:0.1});has(r.svg,'A 1 1 0 1 0 0 1');assert.ok(r.bounds[0]<-1&&r.bounds[1]<-1);
});
test('unsupported shape produces diagnostic not silent success',()=>{const o=clone(Demo);o.geometry.pads[0].shape='mystery';const r=render(o);assert.ok(r.warnings.includes('unsupported pad shape: mystery'));});
test('nonfinite primitive is reported without malformed SVG',()=>{const o=clone(Demo);o.geometry.graphics[0][1]=['start','Infinity','0'];const r=render(o);assert.ok(r.warnings.some(x=>x.includes('geometry')));lacks(r.svg,'Infinity');});
test('untrusted text and layer names cannot inject active SVG content',()=>{
  const o=clone(Gate);const malicious='"><script>alert(1)</script><image href="https://example.org/x" onload="alert(1)">';o.id=malicious;o.geometry.groups.find(g=>g.unit===1&&g.style===1).pins[0].name=malicious;
  const r=render(o);has(r.svg,'&lt;script&gt;');lacks(r.svg,'<script>');lacks(r.svg,'<image ');lacks(r.svg,' onload="');
});
test('determinism, no input mutation, theme and bounds',()=>{const input=JSON.stringify(Demo);assert.deepEqual(render(Demo),render(Demo));assert.equal(JSON.stringify(Demo),input);const r=render(Demo,{theme:'dark'});has(r.svg,'#17202b');assert.ok(r.bounds.every(Number.isFinite));assert.ok(r.bounds[2]>r.bounds[0]&&r.bounds[3]>r.bounds[1]);});
test('unsupported schema and unknown unit fail closed',()=>{assert.throws(()=>render({...Gate,schema:'unknown'}),/schema/);assert.throws(()=>render(Gate,{unit:9}),/unit/);});
