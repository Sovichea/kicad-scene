// Public project-local catalog access. Fetch only the selected data shards.
import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash,randomUUID} from 'node:crypto';
import {brotliDecompressSync} from 'node:zlib';
import {openCatalogSource} from './catalog-node.mjs';
import {openCompressedCatalog} from './compressed-catalog.mjs';
import {createSearch} from './catalog-search.mjs';

export const CATALOGS = Object.freeze({
 library: {source:'https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/',package_id:'2775124082b4807012d6111788fac5283e4b1179f059afcdbffa5057322c3810',catalog_id:'f057384abc6dd7526a3b84edc27645fd60c4169f3021938c3ffa9619831f4208',env:'KICAD_SCENE_LIBRARY_CATALOG'},
 reference: {source:'https://raw.githubusercontent.com/Sovichea/kicad-scene-reference/2d8bf94ee2e8ce9b8dffe72c4ff7414b171726e2/catalog/v1/expanded-2026-12-r2/',package_id:'a8148e0a3e4d8df7d8370294bb1a0d0899eb8f4d09f3e0a329a7a052ac0b7264',catalog_id:'365aa9c7ee0b57f2ee235469a60654970f07857cd73aa94334048407bf8bfa85',env:'KICAD_SCENE_REFERENCE_CATALOG'},
});
const sha = b => createHash('sha256').update(b).digest('hex');
const canonical = v => Array.isArray(v) ? '['+v.map(canonical).join(',')+']' : v && typeof v==='object' ? '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}' : JSON.stringify(v);
const safe = rel => typeof rel==='string' && /^[A-Za-z0-9_.+/-]+$/.test(rel) && !rel.split('/').some(x=>!x||x==='.'||x==='..');
const MAX=256*1024*1024;
const decode = b => JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(b));
const runtimeRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const localCache = path.join(path.basename(runtimeRoot)==='.kicad-scene'?path.dirname(runtimeRoot):runtimeRoot,'outputs/catalog-cache');
export function catalogConfig(kind, options={}) {
 const spec=CATALOGS[kind]; if(!spec) throw Error('unknown catalog '+kind);
 const source=options.source || process.env[spec.env] || spec.source;
 const pinned=source===spec.source;
 return {source,expectedPackageId:options.expectedPackageId || (pinned?spec.package_id:undefined),expectedCatalogId:options.expectedCatalogId || (pinned?spec.catalog_id:undefined),cache:options.cache || process.env.KICAD_SCENE_CATALOG_CACHE || localCache};
}
function pin(manifest, c){
 if(c.expectedPackageId && manifest.package_id!==c.expectedPackageId) throw Error('catalog package identity mismatch');
 if(c.expectedCatalogId && manifest.catalog_id!==c.expectedCatalogId) throw Error('catalog identity mismatch');
}
async function localRoot(source,kind){
 let root=path.resolve(source);
 if(root.endsWith('manifest.json')) root=path.dirname(root);
 if(root.endsWith('latest.json')) root=path.dirname(root);
 try{await fs.access(path.join(root,'manifest.json'));return root;}catch(e){if(e.code!=='ENOENT')throw e;}
 let latest=path.join(root,'latest.json');
 try{await fs.access(latest);}catch(e){if(e.code!=='ENOENT')throw e;root=path.join(root,'catalog');latest=path.join(root,'latest.json');}
 const entry=decode(await fs.readFile(latest));
 if(entry.schema!==`kicad-scene-${kind}-latest/1` && !(kind==='library' && entry.schema==='kicad-scene-library-latest/1'))throw Error('unsupported latest catalog schema');
 if(!safe(entry.catalog)||!entry.catalog.endsWith('/manifest.json'))throw Error('unsafe latest catalog path');
 const target=path.resolve(root,entry.catalog),real=await fs.realpath(target),base=await fs.realpath(root);
 if(!real.startsWith(base+path.sep))throw Error('latest path escapes catalog');
 const manifest=decode(await fs.readFile(real));
 if(entry.package_id!==manifest.package_id||entry.catalog_id!==manifest.catalog_id)throw Error('latest catalog identity mismatch');
 return path.dirname(real);
}
async function dataSource(c,kind){
 if(!/^https?:\/\//i.test(c.source)){
  const root=await fs.realpath(await localRoot(c.source,kind));
  return {root,async bytes(rel){if(!safe(rel))throw Error('unsafe catalog path');const file=await fs.realpath(path.join(root,rel));if(!file.startsWith(root+path.sep))throw Error('catalog path escapes package');return new Uint8Array(await fs.readFile(file));}};
 }
 const url=new URL(c.source);if(url.protocol!=='https:')throw Error('catalog requires HTTPS');
 if(url.pathname.endsWith('/manifest.json'))url.pathname=url.pathname.slice(0,-13);
 if(!url.pathname.endsWith('/'))url.pathname+='/';
 const root=path.join(c.cache,kind,sha(url.href+'|'+(c.expectedPackageId||'')));
 return {async bytes(rel){
  if(!safe(rel))throw Error('unsafe catalog path');const target=path.join(root,sha(rel));
  try{return new Uint8Array(await fs.readFile(target));}catch(e){if(e.code!=='ENOENT')throw e;}
  const response=await fetch(new URL(rel,url),{signal:AbortSignal.timeout(30000)});
  if(!response.ok)throw Error(`catalog request failed: ${response.status} ${rel}`);
  const bytes=new Uint8Array(await response.arrayBuffer());if(bytes.length>MAX)throw Error('catalog download exceeds size limit');
  await fs.mkdir(root,{recursive:true});const temp=target+'.'+randomUUID();
  try{await fs.writeFile(temp,bytes,{flag:'wx'});await fs.rename(temp,target);}finally{await fs.rm(temp,{force:true});}
  return bytes;
 }};
}
export async function openLibraryCatalog(options={}){
 const c=catalogConfig('library',options),source=await dataSource(c,'library');
 const manifest=decode(await source.bytes('manifest.json'));pin(manifest,c);
 const catalog=manifest.schema==='kicad-scene-library-package/1' ? await openCompressedCatalog(source,{decompress:b=>new Uint8Array(brotliDecompressSync(b,{maxOutputLength:64*1024*1024})),sha256:sha}) : source.root ? await openCatalogSource(source.root) : (()=>{throw Error('remote library must be compressed');})();
 pin(catalog.manifest,c);return catalog;
}
export async function searchLibrary(catalog,query,options={}){
 if(typeof catalog.searchIndex!=='function')throw Error('metadata search requires a compressed catalog; use exact symbol/footprint lookup or a compressed package');
 return createSearch(await catalog.searchIndex()).page(query,options);
}
export async function openReferenceCatalog(options={}){
 const c=catalogConfig('reference',options),source=await dataSource(c,'reference');
 const manifest=decode(await source.bytes('manifest.json'));pin(manifest,c);
 const packed=manifest.schema==='kicad-scene-reference-package/1';
 if(!packed && manifest.schema!=='kicad-scene-reference-catalog/1')throw Error('unsupported reference catalog schema');
 const key=packed?'package_id':'catalog_id',copy={...manifest};delete copy[key];
 if(sha(canonical(copy))!==manifest[key])throw Error('reference manifest identity mismatch');
 const cache=new Map();
 async function read(rel){
  if(cache.has(rel))return cache.get(rel);
  const d=manifest.files?.[rel];if(!d||!safe(d.path))throw Error('unknown reference artifact '+rel);
  const expected=packed?d.uncompressed_bytes:d.bytes;if(!Number.isSafeInteger(expected)||expected<0||expected>MAX)throw Error('reference artifact exceeds size limit');
  let raw=await source.bytes(d.path);
  if(packed){if(raw.length!==d.compressed_bytes||sha(raw)!==d.compressed_sha256)throw Error('reference compressed hash/size mismatch: '+rel);raw=brotliDecompressSync(raw,{maxOutputLength:MAX});}
  if(raw.length!==expected||sha(raw)!==(packed?d.uncompressed_sha256:d.sha256))throw Error('reference artifact hash/size mismatch: '+rel);
  const value=decode(raw);cache.set(rel,value);if(cache.size>8)cache.delete(cache.keys().next().value);return value;
 }
 async function artifact(id,kind){const row=manifest.boards.find(b=>b.id===id);if(!row)throw Error('unknown reference board '+id);return read(row.locators[kind]);}
 return {manifest,async search(query,{limit=10,offset=0}={}){
  const index=await read('search.json');if(index.schema!=='kicad-scene-reference-search/1')throw Error('invalid reference search schema');
  const terms=query.toLowerCase().match(/[a-z0-9_.+/#-]+/g)||[];
  const rows=index.records.map(r=>Object.fromEntries(index.fields.map((f,i)=>[f,r[i]]))).map(row=>{const s=Object.values(row).join(' ').toLowerCase();return {row,score:terms.reduce((n,t)=>n+s.split(t).length-1,0)};}).filter(x=>!terms.length||x.score).sort((a,b)=>b.score-a.score||a.row.id.localeCompare(b.row.id));
  return {total:rows.length,offset,limit,results:rows.slice(offset,offset+limit).map(x=>x.row)};
 },board:id=>artifact(id,'summary'),placement:id=>artifact(id,'placement'),routing:id=>artifact(id,'routing'),metrics:id=>artifact(id,'metrics'),async patterns(id,{kind,limit=10,offset=0}={}){const result=(await artifact(id,'patterns')).patterns.filter(p=>!kind||p.kind===kind);return {total:result.length,offset,limit,results:result.slice(offset,offset+limit)};}};
}
