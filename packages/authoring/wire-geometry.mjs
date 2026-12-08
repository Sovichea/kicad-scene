// Integer-grid schematic geometry. Connectivity is defined by explicit sites,
// not by every geometric intersection.
const cross=(a,b)=>a[0]*b[1]-a[1]*b[0];
const sub=(a,b)=>[a[0]-b[0],a[1]-b[1]];

export function pointOnSegment(p,a,b) {
 return cross(sub(p,a),sub(b,a))===0 &&
   p.every((n,i)=>n>=Math.min(a[i],b[i])&&n<=Math.max(a[i],b[i]));
}
export function isOctilinear(a,b) {
 const dx=Math.abs(b[0]-a[0]),dy=Math.abs(b[1]-a[1]);
 return dx===0||dy===0||dx===dy;
}
// A bare interior intersection is not a connection. Return its position
// for review metrics only; endpoints and collinear overlaps are separate.
export function interiorCrossing(a,b,c,d) {
 const r=sub(b,a),s=sub(d,c),den=cross(r,s);
 if(!den)return null;
 const t=cross(sub(c,a),s)/den,u=cross(sub(c,a),r)/den;
 if(t<=0||t>=1||u<=0||u>=1)return null;
 return [a[0]+t*r[0],a[1]+t*r[1]];
}
// Clip against a rectangle; touching the boundary alone does not intersect
// its open interior. Handles diagonal and reverse-directed wires exactly.
export function segmentInRect(a,b,lo,hi,{open=false}={}) {
 let t0=0,t1=1;
 for(let i=0;i<2;i++){
   const d=b[i]-a[i];
   if(!d){
     if(open?(a[i]<=lo[i]||a[i]>=hi[i]):(a[i]<lo[i]||a[i]>hi[i]))return false;
     continue;
   }
   const v=[(lo[i]-a[i])/d,(hi[i]-a[i])/d].sort((x,y)=>x-y);
   t0=Math.max(t0,v[0]);t1=Math.min(t1,v[1]);
   if(t0>t1)return false;
 }
 return open?t0<t1:t0<=t1;
}
