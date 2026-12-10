// Root-only orthogonal interconnection routing on the native 50 mil grid.
// Explicitly fail if the drawing cannot be routed; never turn signals into
// disconnected label stubs to conceal a failed route.
const key=p=>p.join(','), point=k=>k.split(',').map(Number), dirs=[[1,0],[0,1],[-1,0],[0,-1]];
const manhattan=(a,b)=>Math.abs(a[0]-b[0])+Math.abs(a[1]-b[1]);
const add=(a,b)=>a.map((v,i)=>v+b[i]);
const edgeKey=(a,b)=>[key(a),key(b)].sort().join('|');
class Heap {
 constructor(){this.items=[];}
 push(v){let a=this.items,i=a.length;a.push(v);while(i){let p=(i-1)>>1;if(a[p].score<=v.score)break;a[i]=a[p];i=p;}a[i]=v;}
 pop(){let a=this.items,first=a[0],v=a.pop();if(a.length){let i=0;while(2*i+1<a.length){let c=2*i+1;if(c+1<a.length&&a[c+1].score<a[c].score)c++;if(a[c].score>=v.score)break;a[i]=a[c];i=c;}a[i]=v;}return first;}
 get length(){return this.items.length;}
}
export function routeRoot(records,L,netGroups,reserved=[]){
 const nodes=new Map(),graphs=new Map(),labels=[],blocked=new Set(),ports=new Set();
 const reserve=(x1,y1,x2,y2)=>{for(let x=x1;x<=x2;x++)for(let y=y1;y<=y2;y++)blocked.add(key([x,y]));};
 for(const r of records)reserve(r.x,r.y-3,r.x+r.width,r.y+r.height+3);
 for(const b of reserved)reserve(...b);
 const allowed=p=>L.contains(p,p)&&!(p[0]>=L.titleBlock.a[0]&&p[0]<=L.titleBlock.b[0]&&p[1]>=L.titleBlock.a[1]&&p[1]<=L.titleBlock.b[1]);
 const graph=n=>{if(!graphs.has(n))graphs.set(n,new Map());return graphs.get(n);};
 const addEdge=(n,a,b)=>{const g=graph(n);for(const [u,v] of [[a,b],[b,a]]){const k=key(u),other=key(v);if(!g.has(k))g.set(k,new Set());g.get(k).add(other);if(!nodes.has(k))nodes.set(k,new Set());nodes.get(k).add(n);}};
 for(const [net,ps] of netGroups){
  // Exactly one naming label per connected net. A singleton stays visible
  // as an external interface stub and is reported for engineering review.
  const host=ps.find(p=>p.direction==='output')??ps[0];
  for(const p of ps){
   const d=p.side==='L'?-1:1;const length=p===host?Math.max(4,p.labelWidth+3):3;
   p.end=[p.at[0]+d*length,p.at[1]];ports.add(key(p.at));
   for(let i=0;i<length;i++){
    const a=[p.at[0]+d*i,p.at[1]],b=[a[0]+d,a[1]];
    if(!allowed(b)||blocked.has(key(b))||nodes.has(key(b)))throw Error('root pin escape obstructed: '+net);
    addEdge(net,a,b);
   }
   if(p===host){const at=[p.at[0]+d*2,p.at[1]],end=at[0]+d*p.labelWidth;labels.push({net,at,side:p.side});reserve(Math.min(at[0],end),at[1]-2,Math.max(at[0],end),at[1]-1);}
  }
 }
 const labelKeys=new Set(labels.map(l=>key(l.at)));
 function foreignStraight(k,net,axis){
  const foreign=[...(nodes.get(k)??[])].filter(n=>n!==net);if(!foreign.length)return true;
  if(foreign.length!==1||ports.has(k)||labelKeys.has(k))return false;
  const neighbors=[...graph(foreign[0]).get(k)??[]].map(point),p=point(k);
  return neighbors.length===2&&neighbors.every(q=>q[axis]===p[axis])&&neighbors[0][1-axis]!==neighbors[1][1-axis];
 }
 function search(net,start,targets){
  const targetList=[...targets].map(point),heuristic=p=>Math.min(...targetList.map(t=>manhattan(p,t)));
  const queue=new Heap(),best=new Map(),prev=new Map();const id=(p,d)=>key(p)+':'+d;
  const s=id(start,4);best.set(s,0);queue.push({p:start,d:4,g:0,score:heuristic(start),id:s});
  while(queue.length){const u=queue.pop();if(u.g!==best.get(u.id))continue;const k=key(u.p);if(targets.has(k)){let path=[];for(let state=u.id;state;state=prev.get(state))path.push(point(state.split(':')[0]));return path.reverse();}
   const atForeign=[...(nodes.get(k)??[])].some(n=>n!==net);
   for(let d=0;d<4;d++){if(atForeign&&d!==u.d)continue;const p=add(u.p,dirs[d]),v=key(p),axis=d%2===0?0:1;
    if(!allowed(p)||blocked.has(v)||ports.has(v)||!foreignStraight(v,net,axis))continue;
    // Do not enter any existing same-net wire except an allowed tree target.
    if(graph(net).has(v)&&!targets.has(v))continue;
    const crossing=[...(nodes.get(v)??[])].some(n=>n!==net);
    if(crossing&&targets.has(v))continue;
    const cost=u.g+1+(u.d!==4&&u.d!==d?5:0)+(crossing?20:0),vid=id(p,d);if(cost>=(best.get(vid)??Infinity))continue;
    best.set(vid,cost);prev.set(vid,u.id);queue.push({p,d,g:cost,score:cost+heuristic(p),id:vid});
   }
  }
  throw Error('cannot draw root interconnection '+net+'; rearrange child order/ports or choose larger paper');
 }
 // Grow a tree for each net. Crossing is allowed only through the straight
 // interior of both wires: no endpoint, label or junction at the crossing.
 for(const [net,ps] of netGroups){
  const first=ps.find(p=>p.direction==='output')??ps[0],tree=new Set([key(first.end)]),pending=ps.filter(p=>p!==first);
  while(pending.length){pending.sort((a,b)=>Math.min(...[...tree].map(k=>manhattan(a.end,point(k))))-Math.min(...[...tree].map(k=>manhattan(b.end,point(k)))));const p=pending.shift();
   const targets=new Set([...tree].filter(k=>(nodes.get(k)?.size??0)===1&&!labelKeys.has(k)));
   if(!targets.size)throw Error('no unambiguous root connection target '+net);
   const path=search(net,p.end,targets);for(let i=1;i<path.length;i++){addEdge(net,path[i-1],path[i]);tree.add(key(path[i-1]));tree.add(key(path[i]));}
  }
 }
 const segments=[],junctions=[];
 for(const [net,g] of graphs){const stops=new Set();for(const [k,ns] of g){const p=point(k),qs=[...ns].map(point);if(ns.size!==2||ports.has(k)||labelKeys.has(k)||!(qs[0][0]===qs[1][0]||qs[0][1]===qs[1][1]))stops.add(k);if(ns.size>=3)junctions.push({net,at:p});}
  const used=new Set();for(const k of stops)for(const next of g.get(k)){let prev=k,end=next,edge=edgeKey(point(prev),point(end));if(used.has(edge))continue;used.add(edge);while(!stops.has(end)){const n=[...g.get(end)].find(v=>v!==prev);prev=end;end=n;used.add(edgeKey(point(prev),point(end)));}segments.push({net,a:point(k),b:point(end)});}
 }
 return {segments,junctions,labels,crossings:[...nodes.values()].filter(ns=>ns.size>1).length};
}
