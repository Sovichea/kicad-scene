// PCB companion to the existing verified hierarchical schematic fixture.
// Mechanical interfaces use a documented authored proposal, not an
// Arduino shield geometry claim. The DC barrel jack is replaced by a
// three-pin input header to avoid unsupported plated slot routing.
import fs from 'node:fs/promises';
import path from 'node:path';
import {openDemoCatalog,layout,writeLayout} from '../layout.mjs';
const [source,dest,mode]=process.argv.slice(2);
if(!source||!dest)throw Error('usage: node generate.mjs <catalog directory or URL> <output directory> [render]');
const read=n=>fs.readFile(new URL(n,import.meta.url),'utf8');
const plan=JSON.parse(await read('circuit-intent.json'));
const byRef=new Map();
for(const sheet of plan.sheets)for(const part of sheet.parts){
 if(!byRef.has(part.ref))byRef.set(part.ref,{...part,pins:{}});
 const physical=byRef.get(part.ref);
 if(physical.footprint!==part.footprint||physical.k!==part.k)throw Error('inconsistent multiunit part '+part.ref);
 for(const [pin,net] of Object.entries(part.pins)){
  if(pin in physical.pins)throw Error('duplicate physical pin '+part.ref+'.'+pin);
  physical.pins[pin]=net;
 }
}
const old=byRef.get('J1').footprint,replacement='Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical';
byRef.get('J1').footprint=replacement;byRef.get('J1').value='DC input header';
const parts=[...byRef.values()];
const poses={
 J1:[5,8],J2:[86,38],J3:[22,30,180],J4:[44,38],
 J5:[51,5,270],J6:[20,5,270],J7:[75,72,270],J8:[46,72,270],
 U1:[67,23],U2:[34,29],U3:[17,11],U4:[27,11],U5:[29,52],Q1:[22,51],
 D1:[10,8,90],C1:[9,17],C2:[19,20],C3:[22,8],C4:[31,11],
 R1:[13,48],R2:[13,53],R3:[9,60],D2:[9,64],C5:[29,47],
 Y1:[61,46],R4:[61,50],R5:[61,19],D3:[56,19],SW1:[55,61],
 C6:[55,24],C7:[62,31],C8:[80,43],C9:[80,49],
 F1:[27,25],R6:[28,31],R7:[28,34],Y2:[32,17],
 C10:[29,21],C11:[39,21],R8:[35,12],C12:[39,31],C13:[39,26],C14:[34,35],
 R9:[41,23],R10:[46,46],R11:[45,26],R12:[45,30],
 R13:[12,40],D6:[8,40],R14:[12,44],D7:[8,44],R15:[36,52],D8:[41,52]
};
const catalog=await openDemoCatalog(source);
const nets=Object.fromEntries(['PWRIN','VIN','VBUS','USBVCC','+5V','+3V3','GND'].map(n=>[n,{width_mm:n==='GND'?.25:.35}]));
for(const n of ['XTAL1','XTAL2','USB_XTAL1','USB_XTAL2'])nets[n]={width_mm:.15,active_layers:['F.Cu'],max_vias:0};
for(const n of ['USB_DP','USB_DM','U_DP','U_DM'])nets[n]={width_mm:.18,active_layers:['F.Cu'],max_vias:0};
const pcb=await layout(catalog,{title:'Uno-inspired controller (non-shield layout)',parts,outline:[0,0,100,78],poses,planes:{GND:'In1.Cu','+5V':'In2.Cu'},nets,
 priority:['USB_DP','USB_DM','U_DP','U_DM','XTAL1','XTAL2','USB_XTAL1','USB_XTAL2']});
if(mode!=='render'){
 await fs.mkdir(dest,{recursive:false});
 for(const n of [plan.name+'.kicad_sch',...plan.sheets.map(s=>s.id+'.kicad_sch')]){
  let file=await read(n);
  if(n==='power.kicad_sch'){
   if(!file.includes(old))throw Error('DC connector footprint not found in schematic');
   file=file.replaceAll(old,replacement).replaceAll('"DC input"','"DC input header"');
  }
  await fs.writeFile(path.join(dest,n),file);
 }
 for(const n of [plan.name+'.kicad_pro','sym-lib-table'])await fs.writeFile(path.join(dest,n),await read(n));
 await fs.cp(new URL('symbol-cache/',import.meta.url),path.join(dest,'symbol-cache'),{recursive:true});
 await fs.writeFile(path.join(dest,'intent.json'),JSON.stringify({parts,changes:[{ref:'J1',from:old,to:replacement,reason:'round-hole input header; mechanical substitution pending review'}]},null,2)+'\n');
}
await writeLayout(pcb,dest,mode);
