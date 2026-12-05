// Resolve real fabrication capabilities and physical stackup through the
// same catalog as routing, filling, DRC and native export.
import {execFileSync} from 'node:child_process';

export const PROFILE='fr4-4l-o1-i0.5-standard-color-routed';
export const LAYERS=['F.Cu','In1.Cu','In2.Cu','B.Cu'];

export function loadFabrication(stackupId){
 const args=['-m','kicad_scene','manufacturer','--profile',PROFILE,'--stackup',stackupId,'--format','json'];
 if(process.env.JLCPCB_DATASET)args.push('--dataset',process.env.JLCPCB_DATASET);
 const catalog=JSON.parse(execFileSync(process.env.PYTHON||'python',args,{encoding:'utf8',maxBuffer:32*1024*1024}));
 const profile=catalog.profiles[PROFILE],stackup=catalog.stackups[stackupId];
 if(catalog.validation.status!=='pass'||!profile||!stackup||profile.layers!==4||stackup.layers!==4||JSON.stringify(stackup.copper_oz)!=='[1,0.5,0.5,1]')throw Error('incompatible JLCPCB demo fabrication selection');
 return {manufacturer:'jlcpcb',profile:PROFILE,stackup_id:stackupId,dataset_version:catalog.dataset_version,capabilities:profile,physical:stackup,
   source:stackup.source,notice:catalog.notice};
}

// The normalized catalog's copper/mask conventions are shared with
// pcb_export.stackup_setup. Missing loss tangent stays unknown.
export function stackupLayers(selection){
 const s=selection.physical,copper=s.copper_mm??s.copper_oz.map(w=>w===1?.035:.0152),mask=s.mask_mm??.03048;
 const layers=[{name:'F.Mask',type:'Top Solder Mask',thickness_mm:mask,material:''}];
 for(const [i,name] of LAYERS.entries()){
  layers.push({name,type:'copper',thickness_mm:copper[i],material:''});
  if(i<s.gaps.length){
   const gap=s.gaps[i];
   layers.push({name:'dielectric '+(i+1),type:gap[0].kind,material:gap[0].material,
    thickness_mm:gap.reduce((n,p)=>n+p.thickness,0),sublayers:gap.map(p=>({thickness_mm:p.thickness,material:p.material,epsilon_r:p.er,...(p.df==null?{}:{loss_tangent:p.df})}))});
  }
 }
 layers.push({name:'B.Mask',type:'Bottom Solder Mask',thickness_mm:mask,material:''});
 const total=layers.reduce((n,l)=>n+l.thickness_mm,0);
 if(Math.abs(total-s.calculated_total_mm)>.02)throw Error('physical stackup arithmetic mismatch');
 return layers;
}

export function applyFabrication(board,selection){
 if(JSON.stringify(board.layers)!==JSON.stringify(LAYERS))throw Error('unexpected demo copper layers');
 const stackup=stackupLayers(selection);
 Object.assign(board,{material:'fr4',thickness_mm:Math.round(stackup.reduce((n,l)=>n+l.thickness_mm,0)*1e6)/1e6,
  nominal_thickness_mm:selection.physical.nominal_mm,stackup,manufacturing:{manufacturer:selection.manufacturer,profile:selection.profile,
   stackup:selection.stackup_id,dataset_version:selection.dataset_version}});
 return board;
}

export function projectRules(selection,preferred){
 const p=selection.capabilities;
 return {...preferred,clearance_mm:Math.max(preferred.clearance_mm,p.width),
  edge_clearance_mm:Math.max(preferred.edge_clearance_mm,p.edge_mm)};
}

// Preliminary uncovered microstrip estimate (IPC-2141 approximation).
// Not valid for arbitrary RF transitions or coplanar copper. A fabricated
// controlled-impedance feed requires the actual fabricator/field solution.
export function microstripWidth(selection,ohms){
 const s=selection.physical,gap=s.gaps[0],h=gap.reduce((sum,p)=>sum+p.thickness,0);
 if(gap.some(p=>p.er!==gap[0].er))throw Error('mixed dielectric requires a field solution');
 const t=s.copper_mm?.[0]??.035,er=gap[0].er;
 const w=(5.98*h/Math.exp(ohms*Math.sqrt(er+1.41)/87)-t)/.8;
 const width=Math.round(w*100)/100;
 if(width<selection.capabilities.width)throw Error('estimated feed width below fabrication minimum');
 return width;
}
