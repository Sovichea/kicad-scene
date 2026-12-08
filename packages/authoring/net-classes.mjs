// KiCad 10 native net-settings and schematic directive authoring.
// PCB dimensions are millimetres; schematic widths are mils.
const dimensions=new Set(["clearance","track_width","via_diameter","via_drill","microvia_diameter","microvia_drill","diff_pair_width","diff_pair_gap","diff_pair_via_gap","wire_width","bus_width"]);
export function classNames(value) {
 const names=typeof value==="string"?[value]:value;
 if(!Array.isArray(names)||!names.length||names.some(n=>typeof n!=="string"||!n.trim()||n==="Default"||n.includes("${"))||new Set(names).size!==names.length)throw Error("invalid net class names");
 return names.slice();
}
export function expectedNets(value) {
 const names=typeof value==="string"?[value]:value;
 if(!Array.isArray(names)||!names.length||names.some(n=>typeof n!=="string"||!n)||new Set(names).size!==names.length)throw Error("expected net membership must be explicit and unique");
 return names.slice().sort();
}
export function nativeNetSettings(classes,patterns=[]) {
 if(!Array.isArray(classes)||!Array.isArray(patterns))throw Error("classes and patterns must be arrays");
 const seen=new Set(),out=classes.map((c,i)=>{
  if(!c||typeof c.name!=="string"||!c.name.trim()||seen.has(c.name))throw Error("invalid or duplicate net class");
  seen.add(c.name);
  const priority=c.name==="Default"?2147483647:(c.priority??i);
  if(!Number.isInteger(priority)||priority<0||priority>2147483646&&c.name!=="Default")throw Error("invalid class priority");
  const result={name:c.name,priority,schematic_color:"rgba(0, 0, 0, 0.000)",pcb_color:"rgba(0, 0, 0, 0.000)",tuning_profile:""};
  for(const [k,v] of Object.entries(c)){
   if(k==="name"||k==="priority")continue;
   if(!dimensions.has(k))throw Error("unsupported net class property "+k);
   if(typeof v!=="number"||!Number.isFinite(v)||v<0||(v===0&&!["clearance","diff_pair_gap","diff_pair_via_gap"].includes(k)))throw Error("invalid net class property "+k);
   result[k]=v;
  }
  if(c.name==="Default"){
   for(const k of ["clearance","track_width","via_diameter","via_drill"])if(result[k]===undefined)throw Error("Default class requires approved "+k);
   result.wire_width??=6;result.bus_width??=12;result.line_style=0;
  }
  if(result.via_diameter!==undefined&&result.via_drill!==undefined&&result.via_drill>=result.via_diameter)throw Error("via drill must be smaller than diameter");
  return result;
 });
 if(!seen.has("Default"))throw Error("explicit approved Default net class is required");
 const normalized=patterns.map(p=>{
  if(typeof p?.pattern!=="string"||!p.pattern||!seen.has(p.netclass))throw Error("invalid net class pattern");
  return {pattern:p.pattern,netclass:p.netclass};
 });
 return {meta:{version:5},classes:out,netclass_assignments:{},netclass_patterns:normalized,net_colors:null};
}
