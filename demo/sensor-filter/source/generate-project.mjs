import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {boardToScene} from '../../../packages/authoring/pcb.mjs';
import {routePlan} from './routing.mjs';
import * as api from '../../../packages/authoring/schematic.mjs';
import {verifyNative} from '../../../packages/authoring/verify.mjs';
import {renderLibraryObject} from '../../../packages/renderer/dist/index.js';
import {sensor} from './compose.mjs';
import {openDemoCatalog,layout,writeLayout} from '../../common/layout.mjs';
const [source,dest,mode]=process.argv.slice(2);
if(!source||!dest)throw Error('usage: node generate-project.mjs <catalog directory or URL> <output directory> [render]');
const catalog=await openDemoCatalog(source),out=await sensor(catalog,api,renderLibraryObject,verifyNative);
const pcb=await layout(catalog,{title:'Passive sensor filter',parts:out.parts,outline:[0,0,40,24],
 poses:{J1:[5,5],J2:[35,5],R1:[24,5],R2:[27,7.5,90],C1:[30,7.5,90]},
 planes:{GND:['In1.Cu','In2.Cu']},nets:{IN:{width_mm:.3},OUT:{width_mm:.3},GND:{width_mm:.4}}});
for(const part of pcb.board.model.parts)if(part.id==='R2'||part.id==='C1')part.reference_at=[part.origin[0],10.7];
pcb.scene=boardToScene(pcb.board.model,pcb.board.objects,pcb.board.title);
if(mode!=='render'){
 await fs.mkdir(dest,{recursive:false});
 for(const [n,d] of Object.entries(out.files)){const f=path.join(dest,n);await fs.mkdir(path.dirname(f),{recursive:true});await fs.writeFile(f,d)}
 await fs.writeFile(path.join(dest,'report.json'),JSON.stringify(out.report,null,2)+'\n');
 await fs.writeFile(path.join(dest,'intent.json'),JSON.stringify({parts:out.parts},null,2)+'\n');
}
await writeLayout(pcb,dest,mode);
if(mode!=='render'){
 const baseline=await fs.readFile(path.join(dest,'board.json'));
 const plan=routePlan(pcb.board);
 plan.baseline_sha256=createHash('sha256').update(baseline).digest('hex');
 await fs.writeFile(path.join(dest,'route-plan.json'),JSON.stringify(plan,null,2)+'\n');
}
