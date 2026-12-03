// Independent verifier: parse emitted KiCad S-expressions and reconstruct pin partitions.
export const {parse,verifyNative} = (function nativeVerification(){
 const parse=s=>{let t=s.match(/"(?:\\.|[^"\\])*"|[()]|[^\s()"]+/g)||[],i=0;function rec(){let a=t[i++];if(a!=="("){if(a===undefined||a===")")throw Error("bad token");return a[0]==='"'?JSON.parse(a):a}let o=[];while(t[i]!==")"){if(i>=t.length)throw Error("unclosed node");o.push(rec())}i++;return o}let o=rec();if(i!==t.length)throw Error("trailing tokens");return o};
 const all=(a,k)=>a.filter(x=>Array.isArray(x)&&x[0]===k),get=(a,k)=>all(a,k)[0],grid=n=>{let x=Number(n)/1.27;if(!Number.isFinite(x)||Math.abs(x-Math.round(x))>1e-5)throw Error("off-grid "+n);return Math.round(x)},xy=a=>a.slice(1,3).map(grid),key=p=>p.join(","),on=(p,a,b)=>((a[0]===b[0]&&p[0]===a[0])||(a[1]===b[1]&&p[1]===a[1]))&&p.every((x,i)=>x>=Math.min(a[i],b[i])&&x<=Math.max(a[i],b[i])),rot=(p,a)=>({0:p,90:[p[1],-p[0]],180:[-p[0],-p[1]],270:[-p[1],p[0]]})[a],add=(a,b)=>[a[0]+b[0],a[1]+b[1]];
 function verifyNative(files,rootName,intended,expectedNC){
  let parent=new Map(),find=x=>{if(!parent.has(x))parent.set(x,x);let p=parent.get(x);if(p!==x){p=find(p);parent.set(x,p)}return p},join=(a,b)=>{let x=find(a),y=find(b);if(x!==y)parent.set(x,y)},pins=new Map(),ncPins=[],uuids=new Set(),root=parse(files[rootName]),children=all(root,"sheet"),seenRefs=new Set(),allPorts=new Map(),wireCount=0;
  const checkUuid=n=>{if(!Array.isArray(n))return;for(const c of n.slice(1)){if(Array.isArray(c)&&c[0]==="uuid"){if(uuids.has(c[1]))throw Error("duplicate UUID "+c[1]);uuids.add(c[1])}else if(Array.isArray(c))checkUuid(c)}};
  function sheet(n,id,isRoot=false){
   if(!isRoot&&all(n,"sheet").length)throw Error("nested hierarchy not supported by this verifier");
   checkUuid(n);const local=p=>id+"@"+key(p),sites=new Map(),pinSites=new Map(),ncUsed=new Set(),wires=[],nc=new Set(),junction=new Set(),labels=[],symbols=all(n,"symbol"),l=get(n,"lib_symbols"),defs=Object.fromEntries(all(l||[],"symbol").map(d=>[d[1],d]));let mark=p=>{sites.set(key(p),p);find(local(p));return local(p)};
   for(const w of all(n,"wire")){let a=xy(get(w,"pts")[1]),b=xy(get(w,"pts")[2]);if(a[0]!==b[0]&&a[1]!==b[1])throw Error("diagonal wire");if(key(a)===key(b))throw Error("zero length wire");wires.push([a,b]);mark(a);mark(b);wireCount++}
   for(const j of all(n,"junction")){let p=xy(get(j,"at"));junction.add(key(p));mark(p)}
   for(const v of all(n,"no_connect")){let p=xy(get(v,"at"));if(nc.has(key(p)))throw Error("duplicate NC");nc.add(key(p));mark(p)}
   for(const type of ["label","global_label","hierarchical_label"])for(const v of all(n,type)){let p=xy(get(v,"at"));labels.push({p,net:v[1],type});mark(p)}
   for(const s of symbols){let lib=get(s,"lib_id")[1],d=defs[lib];if(!d)throw Error("missing definition "+lib);let prop=Object.fromEntries(all(s,"property").map(p=>[p[1],p[2]])),ref=prop.Reference,unit=Number(get(s,"unit")[1]),at=get(s,"at"),origin=xy(at),angle=Number(at[3]??0),mirror=get(s,"mirror")?.[1],style=Number(get(s,"body_style")?.[1]??1),ps=all(d,"symbol").filter(g=>{let m=g[1].match(/_(\d+)_(\d+)$/);return m&&[0,unit].includes(+m[1])&&[0,style].includes(+m[2])}).flatMap(g=>all(g,"pin"));
    if(mirror&&!["x","y"].includes(mirror))throw Error("unsupported mirror");if(!ps.length)throw Error("empty pin definition "+lib);let refUnit=ref+":"+unit;if(seenRefs.has(refUnit))throw Error("duplicate symbol instance "+refUnit);seenRefs.add(refUnit);
    let declared=new Set(all(s,"pin").map(p=>p[1]));for(const pin of ps){let number=get(pin,"number")[1],raw=xy(get(pin,"at")),p=add(origin,rot([mirror==="y"?-raw[0]:raw[0],mirror==="x"?raw[1]:-raw[1]],angle)),node=mark(p);if(!declared.has(number))throw Error("missing instance pin "+ref+"."+number);
     if(get(d,"power")){if(prop.Value!=="PWR_FLAG")join(node,"global|"+prop.Value);continue}
     let name=ref+"."+number;if(pins.has(name))throw Error("duplicate physical pin "+name);pins.set(name,node);
     pinSites.set(key(p),(pinSites.get(key(p))??0)+1);if(nc.has(key(p))){ncPins.push(name);ncUsed.add(key(p))}
    }
   }
   if(isRoot){for(const child of all(n,"sheet")){let cid=get(child,"uuid")[1],origin=xy(get(child,"at")),size=xy(get(child,"size"));for(const pin of all(child,"pin")){let p=xy(get(pin,"at")),angle=Number(get(pin,"at")[3]??0);if(p[0]===origin[0]+size[0]&&angle!==0)throw Error("right-edge sheet pin "+pin[1]+" must use angle 0");if(p[0]===origin[0]&&angle!==180)throw Error("left-edge sheet pin "+pin[1]+" must use angle 180");join(mark(p),"port|"+cid+"|"+pin[1]);allPorts.set(cid+"|"+pin[1],false)}}}
   // Split geometric wires at explicit vertices, pin terminals, labels, or junctions.
   // Bare interior crossings without a site remain electrically distinct.
   for(const [a,b] of wires){const pts=[...sites.values()].filter(p=>on(p,a,b));pts.sort((p,q)=>p[0]-q[0]||p[1]-q[1]);for(let i=1;i<pts.length;i++)join(local(pts[i-1]),local(pts[i]));}
   for(const {p,net,type} of labels){if(!wires.some(([a,b])=>on(p,a,b)))throw Error("floating label "+net);join(local(p),(type==="global_label"?"global|":"local|"+id+"|")+net);if(type==="hierarchical_label"){let k=id+"|"+net;if(!allPorts.has(k))throw Error("unmatched hierarchy port "+net);allPorts.set(k,true);join(local(p),"port|"+k)}}
   for(const p of nc){let a=p.split(",").map(Number);if(!ncUsed.has(p))throw Error("no-connect without physical pin "+p);if(wires.some(([x,y])=>on(a,x,y)))throw Error("wired no-connect "+id+" "+p)}
   for(const [k,count] of pinSites){if(nc.has(k))continue;const p=k.split(",").map(Number);if(count<2&&!wires.some(([a,b])=>on(p,a,b)))throw Error("unwired physical pin "+id+" "+k)}
  }
  sheet(root,"root",true);
  const visitedFiles=new Set([rootName]);for(const s of children){let id=get(s,"uuid")[1],file=all(s,"property").find(p=>p[1]==="Sheetfile")?.[2];if(!file||!files[file])throw Error("missing child "+file);if(visitedFiles.has(file))throw Error("repeated sheet not supported by this verifier");visitedFiles.add(file);sheet(parse(files[file]),id)}
  if([...allPorts.values()].some(x=>!x))throw Error("root port without child label");
  const actual=new Map();for(const [name,node] of pins){if(ncPins.includes(name))continue;let r=find(node);if(!actual.has(r))actual.set(r,[]);actual.get(r).push(name)}
  const canon=xs=>xs.slice().sort().join("|"),actualSets=new Set([...actual.values()].map(canon)),expectedSets=new Set(Object.values(intended).map(canon));let missing=[...expectedSets].filter(x=>!actualSets.has(x)),extra=[...actualSets].filter(x=>!expectedSets.has(x));if(missing.length||extra.length)throw Error("native net partitions changed: "+JSON.stringify({missing,extra}));if(canon(ncPins)!==canon(expectedNC))throw Error("NC pin identities changed");
  return {status:"pass",physicalPins:pins.size,connectedPins:pins.size-ncPins.length,noConnectPins:ncPins.length,netPartitions:actualSets.size,rootPorts:allPorts.size,wires:wireCount,uniqueUuids:uuids.size};
 }
 return {parse,verifyNative}
})();
