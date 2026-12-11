// Public functional hierarchy composer. One native root, one level of
// distinct child files; the caller owns functional partition and net mapping.
// No hidden conversion of a single sheet to hierarchy or per-pin labels.
import {effect,esc,mm,pt,pageLayout,projectFiles,Q} from './schematic.mjs';
import {verifyNative} from './verify.mjs';
import {textAdvance,nativeTextBounds} from './text-metrics.mjs';
import {routeRoot} from './hierarchy-routing.mjs';
import {renderLibraryObject} from '../renderer/dist/index.js';

const safeName=s=>typeof s==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.-]*\.kicad_sch$/.test(s)&&!s.includes('..');
const wire=(a,b,uuid)=>`(wire (pts (xy ${pt(a)}) (xy ${pt(b)})) (stroke (width 0) (type default)) (uuid ${Q(uuid())}))`;
const textWidth=(s,size=1.27)=>Math.ceil(textAdvance(s,size)/1.27);

// Preview and native composition share exact root placement and routing.
// Preview mode never emits native sheets or consumes the UUID allocator.
export function planHierarchy(options){return composeHierarchy({...options,previewOnly:true,reviewedRoot:null});}
export function composeHierarchy({project,rootId,uuid,children,intended,expectedNC=[],title=project,paper='A4',overview=null,netClasses=null,netClassPatterns=[],previewOnly=false,reviewedRoot=null}) {
 if(!safeName(project+'.kicad_sch')||typeof rootId!=='string'||typeof uuid!=='function'||!Array.isArray(children)||!children.length||!intended||typeof intended!=='object')throw Error('invalid hierarchy contract');
 const rootName=project+'.kicad_sch',L=pageLayout(paper),files={},ids=new Set([rootId]),names=new Set([rootName]),fileIds=new Set([rootId]),records=[],nets=new Map();
 // Native editable overview text, not a custom worksheet. Reserve its
 // measured region before placing sheets or routing any root signal.
 let annotation=[],annotationBox=null;
 if(overview!==null){
  const {at,lines}=overview;
  if(!Array.isArray(at)||at.length!==2||!at.every(Number.isInteger)||!Array.isArray(lines)||!lines.length||lines.some(s=>typeof s!=='string'||!s.trim()||/[\r\n]/.test(s)))throw Error('overview requires a grid anchor and nonempty single-line description/specifications');
  annotation=[{text:title,at,size:2.54},...lines.map((text,i)=>({text,at:[at[0],at[1]+4+2*i],size:1.27}))];
  const boxes=annotation.map(t=>nativeTextBounds(t.text,t.at.map(n=>n*1.27),{size:t.size,anchor:'start',mode:'free'}).map(n=>n/1.27));
  annotationBox=[Math.floor(Math.min(...boxes.map(b=>b[0])))-1,Math.floor(Math.min(...boxes.map(b=>b[1])))-1,Math.ceil(Math.max(...boxes.map(b=>b[2])))+1,Math.ceil(Math.max(...boxes.map(b=>b[3])))+1];
  if(!L.contains(annotationBox.slice(0,2),annotationBox.slice(2))||L.overlaps(annotationBox.slice(0,2),annotationBox.slice(2),L.titleBlock.a,L.titleBlock.b))throw Error('root overview overlaps page or standard title block');
 }
 for(const {sheet,file=sheet.id+'.kicad_sch',ports=null,at=null} of children){
  if(!safeName(file)||names.has(file))throw Error('child files must be distinct safe names; repeated files are unsupported: '+file);
  if(!sheet.sheetId||ids.has(sheet.sheetId)||!sheet.fileId||fileIds.has(sheet.fileId)||sheet.rootId!==rootId||sheet.project!==project)throw Error('child identity/root mismatch '+file);
  ids.add(sheet.sheetId);fileIds.add(sheet.fileId);names.add(file);
  const {readability,...composition}=previewOnly||reviewedRoot
   ? sheet.compositionReport() : sheet.finalizeComposition();
  const actual=[...new Set(sheet.terminals.filter(t=>t.kind==='port').map(t=>t.net))].sort(),declared=[...sheet.ports].sort();
  if(JSON.stringify(actual)!==JSON.stringify(declared))throw Error('declared child ports must be wired '+file);
  const mapping=ports??Object.fromEntries(declared.map(n=>[n,n]));
  if(JSON.stringify(Object.keys(mapping).sort())!==JSON.stringify(declared))throw Error('parent mapping must cover exact child ports '+file);
  const pins=Object.keys(mapping).map(name=>{const value=mapping[name],{net,direction='bidirectional',side=direction==='input'?'L':'R',row=null}=typeof value==='string'?{net:value}:value??{};if(typeof net!=='string'||!net.trim()||/[\r\n]/.test(net)||!['L','R'].includes(side)||!['input','output','bidirectional','tri_state','passive'].includes(direction))throw Error('invalid parent net, direction or side for '+name);nets.set(net,(nets.get(net)??0)+1);if(row!==null&&(!Number.isInteger(row)||row<0||row>100))throw Error('invalid root port row '+name);return {name,net,side,direction,row,sideFixed:typeof value==='object'&&value!==null&&Object.hasOwn(value,'side'),rowFixed:row!==null,labelWidth:textWidth(net,1.0)};});
  const bySide=side=>pins.filter(p=>p.side===side),sideWidth=side=>Math.max(0,...bySide(side).map(p=>textWidth(p.name)));
  for(const side of ['L','R']){
   const ps=bySide(side),used=new Set();
   for(const p of ps.filter(p=>p.row!==null)){if(used.has(p.row))throw Error('duplicate root port row on '+side+' of '+file);used.add(p.row);}
   let row=0;for(const p of ps.filter(p=>p.row===null)){while(used.has(row))row++;p.row=row;used.add(row++);}
  }
  const width=Math.max(18,textWidth(sheet.title)+4,textWidth(file)+4,sideWidth('L')+sideWidth('R')+5);
  const height=Math.max(10,4+3*Math.max(0,...pins.map(p=>p.row+1))),margin=side=>bySide(side).length?5+Math.max(...bySide(side).map(p=>textWidth(p.net,1.0))):0;
  if(at!==null&&(!Array.isArray(at)||at.length!==2||!at.every(Number.isInteger)))throw Error('child at must be an integer 50 mil grid point '+file);
  records.push({sheet,file,pins,width,height,left:margin('L'),right:margin('R'),composition,readability,at});
 }
 // Select from bounded deterministic candidates on the requested paper.
 // Explicit poses/sides/rows remain authoritative; no connectivity changes.
 const manual=records.some(r=>r.at!==null);
 if(manual&&records.some(r=>r.at===null))throw Error('explicit root placement requires at for every child');
 const reserved=annotationBox?[annotationBox]:[];
 const startX=L.content.a[0]+3,startY=L.content.a[1]+4,limitX=L.content.b[0]-2,limitY=L.content.b[1]-2;
 const globalRails=new Map();
 for(const r of records)for(const t of r.sheet.terminals.filter(t=>t.kind==='power'||t.kind==='global')){
  if(!globalRails.has(t.net))globalRails.set(t.net,new Set());globalRails.get(t.net).add(r.file);
 }
 for(const net of globalRails.keys())if(nets.has(net))throw Error('global net also mapped as a root port: '+net+'; use explicit child ports or global symbols consistently');
 const members=new Map();
 for(const r of records)for(const p of r.pins){if(!members.has(p.net))members.set(p.net,new Set());members.get(p.net).add(r.file);}
 const affinity=(a,b)=>a.pins.filter(p=>members.get(p.net).has(b.file)).length;
 const original=records.map((_,i)=>i),degree=i=>original.reduce((sum,j)=>sum+(i===j?0:affinity(records[i],records[j])),0);
 const byDegree=original.slice().sort((a,b)=>degree(b)-degree(a)||a-b);
 const chain=[byDegree[0]];
 while(chain.length<records.length){
  const pending=original.filter(i=>!chain.includes(i));
  pending.sort((a,b)=>affinity(records[chain.at(-1)],records[b])-affinity(records[chain.at(-1)],records[a])||degree(b)-degree(a)||a-b);
  chain.push(pending[0]);
 }
 const centered=chain.slice(1);centered.splice(Math.floor(centered.length/2),0,chain[0]);
 const candidates=[],seen=new Set();
 for(const order of manual?[original]:[original,chain,centered,original.slice().reverse()]){
  for(const adapt of manual?[false]:[false,true]){
   const k=order.join(',')+':'+adapt;if(seen.has(k))continue;seen.add(k);
   candidates.push({order,adapt});
  }
 }
 let selected=null,lastError=null,evaluated=0;
 for(const {order,adapt} of candidates){
  try{
   const rs=records.map(r=>({...r,pins:r.pins.map(p=>({...p}))}));
   const rank=new Map(order.map((n,i)=>[records[n].file,i]));
   const netRank=new Map([...members].map(([net,fs])=>[net,Math.min(...[...fs].map(f=>rank.get(f)))]));
   if(adapt)for(const r of rs){
    for(const p of r.pins)if(!p.sideFixed){
     const peers=[...members.get(p.net)].filter(f=>f!==r.file);
     if(peers.length){const avg=peers.reduce((sum,f)=>sum+rank.get(f),0)/peers.length;p.side=avg<rank.get(r.file)?'L':'R';}
    }
    for(const side of ['L','R']){
     const ps=r.pins.filter(p=>p.side===side),used=new Set();
     for(const p of ps.filter(p=>p.rowFixed)){if(used.has(p.row))throw Error('fixed rows conflict after side optimization');used.add(p.row);}
     const free=ps.filter(p=>!p.rowFixed).sort((a,b)=>netRank.get(a.net)-netRank.get(b.net)||a.net.localeCompare(b.net));
     let row=0;for(const p of free){while(used.has(row))row++;p.row=row;used.add(row++);}
    }
    const ps=side=>r.pins.filter(p=>p.side===side),sw=side=>Math.max(0,...ps(side).map(p=>textWidth(p.name))),margin=side=>ps(side).length?5+Math.max(...ps(side).map(p=>p.labelWidth)):0;
    r.width=Math.max(18,textWidth(r.sheet.title)+4,textWidth(r.file)+4,sw('L')+sw('R')+5);
    r.height=Math.max(10,4+3*Math.max(0,...r.pins.map(p=>p.row+1)));
    r.left=margin('L');r.right=margin('R');
   }
   let x=startX,y=startY,rowHeight=0;
   const occupied=reserved.slice();
   for(const i of order){
    const r=rs[i],w=r.left+r.width+r.right,h=r.height+4;
    const fits=(x,y)=>L.contains([x,y-3],[x+w,y+h])&&x+w<=limitX&&y+h<=limitY&&!L.overlaps([x,y-3],[x+w,y+h],L.titleBlock.a,L.titleBlock.b)&&!occupied.some(b=>L.overlaps([x,y-3],[x+w,y+h],b.slice(0,2),b.slice(2)));
    if(manual){x=r.at[0]-r.left;y=r.at[1];if(!fits(x,y))throw Error('explicit root placement overlaps or is outside page: '+r.file);}
    else{if(!fits(x,y)){x=startX;y+=rowHeight+5;rowHeight=0;}if(!fits(x,y))throw Error('hierarchy does not fit '+paper+' without shrinking text');}
    r.x=x+r.left;r.y=y;occupied.push([x,y-3,x+w,y+h]);x+=w+4;rowHeight=Math.max(rowHeight,h);
   }
   const netGroups=new Map();
   for(const r of rs)for(const p of r.pins){p.at=[p.side==='L'?r.x:r.x+r.width,r.y+2+p.row*3];if(!netGroups.has(p.net))netGroups.set(p.net,[]);netGroups.get(p.net).push(p);}
   const interconnect=routeRoot(rs,L,netGroups,reserved);
   const length=interconnect.segments.reduce((sum,s)=>sum+Math.hypot(s.b[0]-s.a[0],s.b[1]-s.a[1]),0);
   const spread=rs.reduce((sum,r)=>sum+Math.min(...rs.filter(q=>q!==r).map(q=>Math.abs(r.x-q.x)+Math.abs(r.y-q.y)),0x7fffffff),0);
   // Actual routed geometry is scored, not just center-to-center distance.
   const score=100*interconnect.crossings+length+3*interconnect.segments.length+(rs.length>1?spread*.05:0);
   evaluated++;
   if(!selected||score<selected.score)selected={rs,occupied,netGroups,interconnect,score,length};
  }catch(error){lastError=error;}
 }
 if(!selected)throw lastError??Error('no feasible root layout; revise partition, port rows or placement');
 records.splice(0,records.length,...selected.rs);
 const {occupied,netGroups,interconnect}=selected;
 const rootPlan=structuredClone({schema:'kicad-scene-root-plan/1',project,rootId,title,paper,overview:annotation,
  children:records.map(r=>({file:r.file,sheetId:r.sheet.sheetId,title:r.sheet.title,at:[r.x,r.y],size:[r.width,r.height],ports:r.pins})),interconnect});
 if(reviewedRoot&&JSON.stringify(rootPlan)!==JSON.stringify(reviewedRoot))throw Error('reviewed root geometry changed; preview and review again');
 const root=[`(kicad_sch (version 20260306) (generator "kicad_scene_author") (generator_version "0.1") (uuid ${Q(rootId)}) (paper ${Q(paper)}) (title_block (title ${Q(title)})) (lib_symbols)`];
 const txt=(p,s,size=1.27,anchor='start')=>`<text x="${mm(p[0])}" y="${mm(p[1])}" font-family="Arial,sans-serif" font-size="${size}" text-anchor="${anchor}" dominant-baseline="central" fill="#243349">${esc(s)}</text>`;
 const render=annotation.length?['']:['',txt([5,4],title,2.5)];
 for(const a of annotation){if(!previewOnly)root.push(`(text ${Q(a.text)} (at ${pt(a.at)} 0) ${effect(a.size,'left')} (uuid ${Q(uuid())}))`);render.push(txt(a.at,a.text,a.size));}
 const reports={};
 const routedPoints=interconnect.segments.flatMap(s=>[s.a,s.b]);
 render[0]=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${mm(Math.max(...occupied.map(b=>b[2]),...routedPoints.map(p=>p[0]))+4)} ${mm(Math.max(...occupied.map(b=>b[3]),...routedPoints.map(p=>p[1]))+4)}"><rect width="100%" height="100%" fill="white"/>`;
 for(const {a,b} of interconnect.segments){if(!previewOnly)root.push(wire(a,b,uuid));render.push(`<line x1="${mm(a[0])}" y1="${mm(a[1])}" x2="${mm(b[0])}" y2="${mm(b[1])}" stroke="#087955" stroke-width=".1524"/>`);}
 for(const {at} of interconnect.junctions){if(!previewOnly)root.push(`(junction (at ${pt(at)}) (diameter 0) (color 0 0 0 0) (uuid ${Q(uuid())}))`);render.push(`<circle cx="${mm(at[0])}" cy="${mm(at[1])}" r=".508" fill="#087955"/>`);}
 for(const {net,at,side} of interconnect.labels){const left=side==='L';if(!previewOnly)root.push(`(label ${Q(net)} (at ${pt(at)} 0) ${effect(1.0,left?'right bottom':'left bottom')} (uuid ${Q(uuid())}))`);render.push(txt([at[0],at[1]-.8],net,1.0,left?'end':'start'));}

 for(const [i,r] of records.entries()){
  const {sheet,file,x,y,width:w,height:h}=r,pinNodes=[];
  render.push(`<rect x="${mm(x)}" y="${mm(y)}" width="${mm(w)}" height="${mm(h)}" fill="#fff2cb" stroke="#873c25" stroke-width=".254"/>`,txt([x,y-1.5],sheet.title),txt([x,y+h+1.5],file));
  for(const p of r.pins){
   const left=p.side==='L',d=left?-1:1,a=p.at;
   if(!previewOnly)pinNodes.push(`(pin ${Q(p.name)} ${p.direction} (at ${pt(a)} ${left?180:0}) ${effect(1.27,left?'left':'right')} (uuid ${Q(uuid())}))`);
   render.push(txt([a[0]-d*.5,a[1]],p.name,1.27,left?'start':'end'));
  }
  if(!previewOnly)root.push(`(sheet (at ${pt([x,y])}) (size ${pt([w,h])}) (stroke (width 0.254) (type default)) (fill (color 0 0 0 0)) (uuid ${Q(sheet.sheetId)}) (property "Sheetname" ${Q(sheet.title)} (at ${pt([x,y-1])} 0) ${effect(1.27,'left bottom')}) (property "Sheetfile" ${Q(file)} (at ${pt([x,y+h+1])} 0) ${effect(1.27,'left top')}) ${pinNodes.join(' ')} (instances (project ${Q(project)} (path ${Q('/'+rootId)} (page ${Q(String(i+2))})))))`);
  if(!previewOnly){files[file]=sheet.native({portDirections:Object.fromEntries(r.pins.map(p=>[p.name,p.direction]))});files['render/'+file.replace(/\.kicad_sch$/,'.svg')]=sheet.svg(renderLibraryObject,{crop:"content"});}
  reports[file]={composition:r.composition,readability:r.readability};
 }
 render.push('</svg>');
 if(previewOnly)return {plan:rootPlan,svg:render.join('\n')+'\n',planningOnly:true};
 root.push('(sheet_instances (path "/" (page "1"))) (embedded_fonts no))');
 files[rootName]=root.join('\n')+'\n';files['render/'+project+'.svg']=render.join('\n')+'\n';
 Object.assign(files,projectFiles(files,project,{netClasses,netClassPatterns}));
 const connectivity=verifyNative(files,rootName,intended,expectedNC);
 const report={schema:'kicad-scene-hierarchy-composition/1',root:rootName,paper,overview:annotation,rootOrganization:{placement:manual?'explicit':'optimized',candidatesTried:candidates.length,feasibleCandidates:evaluated,score:Math.round(selected.score*1000)/1000,wireLengthMm:Number((interconnect.segments.reduce((sum,s)=>sum+Math.hypot(s.b[0]-s.a[0],s.b[1]-s.a[1]),0)*1.27).toFixed(3)),crossings:interconnect.crossings},childSheets:records.length,rootPorts:records.reduce((a,r)=>a+r.pins.length,0),rootLayout:records.map(r=>({file:r.file,at:[r.x,r.y],size:[r.width,r.height],ports:r.pins})),singletonRootNets:[...nets].filter(([,count])=>count===1).map(([n])=>n),rootInterconnect:{...interconnect,nets:[...netGroups].map(([net,ps])=>({net,ports:ps.length,mode:ps.length>1?'wired':'external-stub'})),globalNets:[...globalRails].map(([net,files])=>({net,sheets:[...files]}))},connectivity,sheets:reports,status:([...nets.values()].some(count=>count===1)||Object.values(reports).some(r=>r.readability.status!=='clear-estimate'||r.composition.missingBlockNotes.length))?'review':'clear-estimate'};
 files['composition-report.json']=JSON.stringify(report,null,2)+'\n';
 return {files,root:rootName,report,rootPlan};
}
