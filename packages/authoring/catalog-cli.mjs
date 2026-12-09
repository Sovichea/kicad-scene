// Machine-readable CLI bridge. Arguments are validated by the Python CLI.
import {openLibraryCatalog,openReferenceCatalog,searchLibrary} from './catalog-access.mjs';
import fs from 'node:fs/promises';
try {
 const a=JSON.parse(process.argv[2]);
 const options={source:a.source,expectedPackageId:a.package_id,expectedCatalogId:a.catalog_id};
 const catalog=await (a.group==='library'?openLibraryCatalog(options):openReferenceCatalog(options));
 let value;
 if(a.group==='library'){
  if(a.action==='search') value=await searchLibrary(catalog,a.query,{kind:a.kind,library:a.library,limit:a.limit,offset:a.offset});
  else if(a.action==='symbol'){
   const s=await catalog.symbol(a.id);value=a.full?s:{id:s.object.id,metadata:s.object.metadata,pins:s.object.geometry.groups.flatMap(g=>g.pins.map(p=>({unit:g.unit,style:g.style,...p}))),native_sha256:s.object.native.sha256};
  }else if(a.action==='footprint'){
   const f=await catalog.footprint(a.id);value=a.full?f:{id:f.id,metadata:f.metadata,pads:f.geometry.pads,native_sha256:f.native.sha256};
  }else if(a.action==='pair'){
   const p=await catalog.pair(a.symbol,a.footprint);value=a.full?p:{symbol:p.object.id,footprint:p.footprint.id,parity:p.parity,note:'Numbered copper-pad parity only; check datasheet, pin functions and land pattern.'};
  }else throw Error('unknown library action');
 }else{
  if(a.action==='search')value=await catalog.search(a.query,{limit:a.limit,offset:a.offset});
  else if(a.action==='patterns')value=await catalog.patterns(a.id,{kind:a.kind,limit:a.limit,offset:a.offset});
  else if(['board','placement','routing','metrics'].includes(a.action))value=await catalog[a.action](a.id);
  else throw Error('unknown reference action');
 }
 const result={catalog_id:catalog.manifest.catalog_id,package_id:catalog.manifest.package_id??null,result:value};
 if(a.group==='reference')result.policy='Reference evidence only; verify source applicability, license, target roles, geometry and constraints. Do not copy coordinates/copper blindly.';
 const text=JSON.stringify(result,null,2)+'\n';
 if(a.output){await fs.writeFile(a.output,text,{flag:'wx'});console.log(JSON.stringify({output:a.output,catalog_id:result.catalog_id,package_id:result.package_id}));}else process.stdout.write(text);
}catch(error){console.error('catalog: '+error.message+(error.cause?.message?' ('+error.cause.message+')':''));process.exitCode=2;}
