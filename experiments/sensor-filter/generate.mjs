import fs from 'node:fs';
import path from 'node:path';
import {openCatalogSource} from '../../packages/authoring/catalog-node.mjs';
import * as api from '../../packages/authoring/schematic.mjs';
import {verifyNative} from '../../packages/authoring/verify.mjs';
import {renderLibraryObject} from '../../packages/renderer/dist/index.js';
import {sensor} from './compose.mjs';
const [catalog,dest]=process.argv.slice(2);if(!catalog||!dest)throw Error('usage: node generate.mjs catalog/api/v1 new-output-directory');
const out=await sensor(await openCatalogSource(catalog),api,renderLibraryObject,verifyNative);fs.mkdirSync(dest,{recursive:false});for(const [n,d] of Object.entries(out.files)){const f=path.join(dest,n);fs.mkdirSync(path.dirname(f),{recursive:true});fs.writeFileSync(f,d)}fs.writeFileSync(path.join(dest,'report.json'),JSON.stringify(out.report,null,2)+'\n');console.log(JSON.stringify(out.report,null,2));
