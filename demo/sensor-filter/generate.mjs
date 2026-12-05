import fs from 'node:fs/promises';
import path from 'node:path';
import * as api from '../../packages/authoring/schematic.mjs';
import {verifyNative} from '../../packages/authoring/verify.mjs';
import {renderLibraryObject} from '../../packages/renderer/dist/index.js';
import {sensor} from './compose.mjs';
import {openDemoCatalog,layout,writeLayout} from '../layout.mjs';
const [source,dest,mode]=process.argv.slice(2);
if(!source||!dest)throw Error('usage: node generate.mjs <catalog directory or URL> <output directory> [render]');
const catalog=await openDemoCatalog(source),out=await sensor(catalog,api,renderLibraryObject,verifyNative);
const pcb=await layout(catalog,{title:'Passive sensor filter',parts:out.parts,outline:[0,0,40,24],
 poses:{J1:[5,5],J2:[35,5],R1:[15,5],R2:[23,9,90],C1:[28,9,90]},
 planes:{GND:['In1.Cu','In2.Cu']},nets:{IN:{width_mm:.25},OUT:{width_mm:.25},GND:{width_mm:.3}}});
if(mode!=='render'){
 await fs.mkdir(dest,{recursive:false});
 for(const [n,d] of Object.entries(out.files)){const f=path.join(dest,n);await fs.mkdir(path.dirname(f),{recursive:true});await fs.writeFile(f,d)}
 await fs.writeFile(path.join(dest,'report.json'),JSON.stringify(out.report,null,2)+'\n');
 await fs.writeFile(path.join(dest,'intent.json'),JSON.stringify({parts:out.parts},null,2)+'\n');
}
await writeLayout(pcb,dest,mode);
