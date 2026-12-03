import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {Catalog} from './catalog.mjs';
export function openCatalog(directory){
 const root=fs.realpathSync(directory), read=rel=>{const p=fs.realpathSync(path.resolve(root,rel));if(!p.startsWith(root+path.sep))throw Error('descriptor escapes catalog');return fs.readFileSync(p,'utf8')};
 return new Catalog(JSON.parse(read('manifest.json')),read,s=>createHash('sha256').update(s,'utf8').digest('hex'));
}
