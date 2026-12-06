import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {brotliDecompressSync} from 'node:zlib';
import {openCompressedCatalog,createHttpSource} from '../../../../packages/authoring/compressed-catalog.mjs';
import {openCompressedCatalogNode} from '../../../../packages/authoring/compressed-catalog-node.mjs';
import {openCatalog} from '../../../../packages/authoring/catalog-node.mjs';
import {boardToScene} from '../../../../packages/authoring/pcb.mjs';
import {renderScene} from '../../../../packages/renderer/dist/index.js';
import {compose} from './compose.mjs';
import {microstripWidth} from '../../../common/fabrication.mjs';
const [source,custom,dest,mode]=process.argv.slice(2);
if(!source||!custom||!dest)throw Error('usage: node generate.mjs <catalog URL/directory> <local compiled catalog api/v1> <output directory> [render]');
const remote=/^https?:\/\//.test(source)?await openCompressedCatalog(createHttpSource(source.endsWith('/')?source:source+'/'),{decompress:b=>new Uint8Array(brotliDecompressSync(b,{maxOutputLength:64*1024*1024})),sha256:b=>createHash('sha256').update(b).digest('hex'),libraryCacheSize:12}):await openCompressedCatalogNode(source,{libraryCacheSize:12});
if(remote.manifest.package_id!=='2775124082b4807012d6111788fac5283e4b1179f059afcdbffa5057322c3810')throw Error('unexpected package');
const a=await compose(remote,openCatalog(custom));await fs.mkdir(dest,{recursive:true});
const write=(n,v)=>fs.writeFile(path.join(dest,n),typeof v==='string'?v:JSON.stringify(v,null,2)+'\n');
if(mode==='render'){
 const model=JSON.parse(await fs.readFile(path.join(dest,'routed.json'),'utf8')),scene=boardToScene(model,a.board.objects,a.board.title);
 await write('scene.json',scene);
 await write('top-clean.svg',renderScene(scene,{layers:['F.Cu','F.Fab','F.SilkS','Edge.Cuts'],showFields:false}).svg);
 for(const [name,layers] of Object.entries({top:['F.Cu','F.Fab','F.SilkS','Edge.Cuts'],bottom:['B.Cu','Edge.Cuts'],ground:['In1.Cu','Edge.Cuts'],power:['In2.Cu','Edge.Cuts']})){
   const r=renderScene(scene,{layers,showFields:name==='top'});await write(name+'.svg',r.svg);await write(name+'-warnings.json',r.warnings);
 }
}else{
 const planes={GND:'In1.Cu',VMCU:'In2.Cu'};
 // RF matching/clock local connections retain small geometry; the antenna
 // feed uses a stackup-dependent preliminary microstrip estimate. These
 // widths are design targets, not proof of RF/thermal qualification.
 const feed=microstripWidth(a.fabrication,50);
 const nets=Object.fromEntries(a.rfNets.map(net=>[net,{active_layers:['F.Cu'],max_vias:0,width_mm:net==='ANT'?feed:.12}]));
 for(const [net,width_mm] of Object.entries({USB_5V:.25,VMCU:.15,GND:.15,RFVDD:.18,PAVDD:.18,DECOUPLE:.15})){
   if(a.board.model.nets.includes(net))nets[net]={...(nets[net]||{}),width_mm};
 }
 const electrical={antenna_feed:{target_ohms:50,reference_layer:'In1.Cu',width_mm:feed,method:'IPC-2141 approximate microstrip; pending fabricator/field validation'},
   width_policy:'0.12 mm dense signals and local matching; wider power distribution and plane access as specified',net_widths:nets};
 const routingIntent={schema:'pcb-route-board/1',planes,defaults:{active_layers:['F.Cu','B.Cu','In2.Cu'],width_mm:.12,grid_mm:.05,max_length_mm:90,via_diameter_mm:.5,via_drill_mm:.2,max_vias:4,max_cells:500000,margins_mm:[3,9,100],costs:{layer_weights:[1,1,1.65],via:28,secondary_via_extra:12,bend:5,extra_turn:3}},nets,priority:a.routePriority,rf_nets:a.rfNets,protected_nets:[],protected_layers:[],max_passes:4,plane_escape:{diameter_mm:.5,drill_mm:.2,layer:'F.Cu'}};
 await write('board.json',a.board.model);await write('fabrication.json',{...a.fabrication,electrical});await write('intent.json',{parts:a.parts,rfNets:a.rfNets,routePriority:a.routePriority,planes,header:a.header});await write('routing-intent.json',routingIntent);await write('schematic.svg',a.schematic);await write('radio.kicad_sch',a.nativeSchematic);await write('schematic-report.json',a.schematicReport);await write('placement.svg',a.preview.svg);
}
