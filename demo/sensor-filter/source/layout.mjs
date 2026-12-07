import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {brotliDecompressSync} from 'node:zlib';
import {openCompressedCatalog,createHttpSource} from '../../../packages/authoring/compressed-catalog.mjs';
import {openCatalogSource} from '../../../packages/authoring/catalog-node.mjs';
import {Board,boardToScene} from '../../../packages/authoring/pcb.mjs';
import {renderScene} from '../../../packages/renderer/dist/index.js';
import {loadFabrication,applyFabrication,projectRules} from './fabrication.mjs';

export const CATALOG='https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/';

// HTTP package files are content-verified after decompression. Cache the raw
// compressed bytes on disk so repeated demo builds do not re-download them.
function cachedHttpSource(baseUrl){
 const source=createHttpSource(baseUrl);
 const root=path.join(os.tmpdir(),'kicad-scene-catalog-cache');
 return {
  async bytes(rel){
   const name=createHash('sha256').update(baseUrl+'|'+rel).digest('hex');
   const target=path.join(root,name);
   try{return new Uint8Array(await fs.readFile(target));}catch{}
   const data=await source.bytes(rel);
   await fs.mkdir(root,{recursive:true});
   await fs.writeFile(target,data);
   return data;
  },
 };
}

export async function openDemoCatalog(source){
 const catalog=/^https?:\/\//.test(source)?await openCompressedCatalog(cachedHttpSource(source.endsWith('/')?source:source+'/'),{
  decompress:b=>new Uint8Array(brotliDecompressSync(b,{maxOutputLength:64*1024*1024})),
  sha256:b=>createHash('sha256').update(b).digest('hex'),libraryCacheSize:12}):await openCatalogSource(source);
 return catalog;
}

// All poses are authored explicitly. Mechanical interfaces are locked,
// not optimized by routing. This is a reference design proposal, not
// an approval of fit in a particular user's enclosure.
export async function layout(catalog,{title,parts,outline,poses,planes,nets={},priority=[],groups=[],rules={clearance_mm:.15,hole_clearance_mm:.25,edge_clearance_mm:.3,net_clearance_mm:{}}}){
 const fabrication=loadFabrication('JLC04161H-1080A');
 const names=[...new Set(parts.flatMap(p=>Object.values(p.pins)).filter(Boolean))];
 const board=new Board({title,outline,nets:names,rules:projectRules(fabrication,{...rules,strict_pad_checks:true}),catalogId:catalog.manifest.catalog_id,packageId:catalog.manifest.package_id});
 if(Object.keys(poses).length!==parts.length)throw Error('placement table does not cover all physical parts');
 const mechanical=[];
 for(const part of parts){
  if(!poses[part.ref])throw Error('missing explicit pose '+part.ref);
  const [x,y,angle=0]=poses[part.ref],fixed=/^(J|SW|H|D[268]$)/.test(part.ref);
  const object=await catalog.footprint(part.footprint);
  board.place(part,object,[x,y],angle,{fixed});
  if(fixed)mechanical.push({ref:part.ref,footprint:part.footprint,origin:[x,y],angle,side:'F',approval:'reference demo proposal; enclosure fit unverified'});
 }
 applyFabrication(board.model,fabrication);
 const routingIntent={schema:'pcb-route-board/1',planes,defaults:{active_layers:['F.Cu','B.Cu'],width_mm:.18,grid_mm:.1,max_length_mm:180,via_diameter_mm:.55,via_drill_mm:.25,max_vias:6,max_cells:500000,margins_mm:[4,12,100],costs:{layer_weights:[1,1],via:28,secondary_via_extra:12,bend:5,extra_turn:3}},nets,priority,groups,protected_nets:[],protected_layers:[],max_passes:4,plane_escape:{diameter_mm:.55,drill_mm:.25,layer:'F.Cu'}};
 const scene=boardToScene(board.model,board.objects,board.title);
 return {board,scene,fabrication,routingIntent,mechanical};
}

export async function writeLayout(out,dest,mode){
 if(mode==='render'){
  const routed=JSON.parse(await fs.readFile(path.join(dest,'routed.json'),'utf8'));
  out.scene=boardToScene(routed,out.board.objects,out.board.title);
 }else{
  const files={'board.json':out.board.model,'fabrication.json':out.fabrication,'routing-intent.json':out.routingIntent,
   'mechanical-placement.json':{status:'reference-demo-proposal',anchors:out.mechanical}};
  for(const [n,v] of Object.entries(files))await fs.writeFile(path.join(dest,n),JSON.stringify(v,null,2)+'\n');
 }
 for(const [name,layers] of Object.entries({top:['F.Cu','F.Fab','F.SilkS','Edge.Cuts'],bottom:['B.Cu','Edge.Cuts'],ground:['In1.Cu','Edge.Cuts'],power:['In2.Cu','Edge.Cuts']})){
  const r=renderScene(out.scene,{layers,showFields:name==='top'});
  await fs.writeFile(path.join(dest,name+'.svg'),r.svg);
  await fs.writeFile(path.join(dest,name+'-warnings.json'),JSON.stringify(r.warnings,null,2)+'\n');
 }
 await fs.writeFile(path.join(dest,'scene.json'),JSON.stringify(out.scene,null,2)+'\n');
}
