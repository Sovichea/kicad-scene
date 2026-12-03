// Lazy, verified access to an existing library-v1 catalog. No network or KiCad dependency.
import {topNodes,tag} from './schematic.mjs';
export const Catalog=(function catalogModule(topNodes,tag){
 const parseName=s=>{const m=s.match(/^\(\s*symbol\s+("(?:\\.|[^"\\])*"|[^\s()]+)/);if(!m)throw Error("invalid symbol definition");return m[1][0]==='"'?JSON.parse(m[1]):m[1]};
 const propertyName=s=>{const m=s.match(/^\(\s*property\s+("(?:\\.|[^"\\])*"|[^\s()]+)/);if(!m)throw Error("invalid native property");return m[1][0]==='"'?JSON.parse(m[1]):m[1]};
 const rename=(s,name)=>s.replace(/^\(\s*symbol\s+("(?:\\.|[^"\\])*"|[^\s()]+)/,"(symbol "+JSON.stringify(name));
 const geom=new Set(["symbol","pin","arc","circle","curve","polyline","rectangle","text","text_box","line","polygon","bezier"]);
 class Catalog{
  constructor(manifest,read,sha256){if(!manifest?.indexes?.symbols||!manifest?.indexes?.footprints||typeof read!=="function"||typeof sha256!=="function")throw Error("invalid catalog");this.manifest=manifest;this.read=read;this.sha256=sha256;this.cache=new Map()}
  load(d){if(!d||typeof d.path!=="string"||d.path.includes("\\")||d.path.split("/").some(s=>!s||s===".."||s==="." )||! /^[A-Za-z0-9_.+/-]+$/.test(d.path)||! /^[0-9a-f]{64}$/.test(d.sha256))throw Error("unsafe descriptor");let key=d.path+"|"+d.sha256;if(this.cache.has(key))return this.cache.get(key);const raw=this.read(d.path);if(typeof raw!=="string"||this.sha256(raw)!==d.sha256)throw Error("catalog hash mismatch "+d.path);const data=JSON.parse(raw);this.cache.set(key,data);return data}
  object(kind,id){if(!["symbols","footprints"].includes(kind)||typeof id!=="string"||!id.includes(":"))throw Error("invalid library identity");const [lib]=id.split(":"),category=this.load(this.manifest.indexes[kind]),entry=category.libraries.find(x=>x.id===lib);if(!entry)throw Error("missing library "+lib);const index=this.load(entry),item=index.items.find(x=>x.id===id);if(!item)throw Error("missing object "+id);const o=this.load(item);if(o.schema!=="kicad-scene-library-object/1"||o.id!==id||o.kind!==(kind==="symbols"?"symbol":"footprint")||!o.native?.text||this.sha256(o.native.text)!==o.native.sha256)throw Error("invalid library object "+id);return o}
  symbol(id){let o=this.object("symbols",id),chain=[],seen=new Set();for(let item=o;item;){if(seen.has(item.id))throw Error("symbol inheritance cycle");seen.add(item.id);chain.unshift(item);item=item.metadata.extends?this.object("symbols",item.metadata.extends):null}
   const props=new Map(),attrs=new Map();let body=[];
   for(const item of chain){const nodes=topNodes(item.native.text);for(const n of nodes){let k=tag(n);if(k==="property")props.set(propertyName(n),n);else if(k==="extends")continue;else if(geom.has(k)){if(item!==chain[0])throw Error("derived geometry override");body.push(n)}else{if(!attrs.has(k))attrs.set(k,[]);}}
    for(const k of new Set(nodes.map(tag).filter(k=>!geom.has(k)&&k!=="property"&&k!=="extends")))attrs.set(k,nodes.filter(n=>tag(n)===k));
   }
   const name=o.name;body=body.map(n=>{if(tag(n)!=="symbol")return n;let suffix=parseName(n).match(/_(\d+)_(\d+)$/);if(!suffix)throw Error("invalid unit name");return rename(n,name+suffix[0])});
   return {object:o,definition:`(symbol ${JSON.stringify(o.id)} ${[...attrs.values()].flat().concat([...props.values()],body).join("\n")})`,chain:chain.map(x=>({id:x.id,text:x.native.text}))};
  }
  footprint(id){return this.object("footprints",id)}
  pair(symbolId,footprintId){const s=this.symbol(symbolId),f=this.footprint(footprintId),pins=new Set(s.object.geometry.pin_numbers.filter(Boolean)),pads=new Set(f.geometry.pads.filter(p=>p.number&&p.layers.some(l=>l==="*.Cu"||l.endsWith(".Cu"))).map(p=>p.number));return {...s,footprint:f,parity:{missing:[...pins].filter(n=>!pads.has(n)).sort(),extra:[...pads].filter(n=>!pins.has(n)).sort()}}}
 }
 return Catalog
})(topNodes,tag);
