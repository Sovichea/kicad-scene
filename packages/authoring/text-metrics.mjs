// Native stroke-font metrics shared with kicad_scene.font, in millimetres.
// Authored fields/notes/labels are single-line rows; no font shrinking.
import metrics from '../../src/kicad_scene/data/font_metrics.json' with {type:'json'};
const glyph=(c,bold=false)=>{const table=metrics[bold?'bold':'normal'].glyphs;return table[c]??table[c.toUpperCase()]??{adv:.9,x0:.1,x1:.8,y0:-1,y1:0};};
export const textAdvance=(text,size=1.27,bold=false)=>Array.from(String(text)).reduce((n,c)=>n+glyph(c,bold).adv*size,0);
export function nativeTextBounds(text,at,{size=1.27,anchor='middle',vertical='center',mode='property',angle=0,bold=false,italic=false,axisOffset=0}={}){
 const s=String(text),thickness=bold?.254:.1524,half=thickness/2;
 let baseline=metrics[bold?'bold':'normal'].vjust_baseline[vertical]*size;
 if((mode==='property'||mode==='hier')&&vertical==='center')baseline=.5*size-half;
 if(mode==='free'&&vertical==='center')baseline=.5*size-.326-(thickness-.1524)/2;
 if(mode==='label'&&vertical==='bottom')baseline=-.351*size;
 const width=textAdvance(s,size,bold),shift=axisOffset*(anchor==='start'?1:anchor==='end'?-1:0)*size;
 let pen=anchor==='start'?0:anchor==='end'?-width:-width/2,ps=[];
 const rad=angle*Math.PI/180,cos=Math.cos(rad),sin=Math.sin(rad);
 const transform=(x,y)=>[at[0]+(x+shift)*cos-y*sin,at[1]+(x+shift)*sin+y*cos];
 for(const c of s){const g=glyph(c,bold);if('x0'in g){const x0=pen+g.x0*size-half,x1=pen+g.x1*size+half,y0=baseline+g.y0*size-half,y1=baseline+g.y1*size+half;for(const x of [x0,x1])for(const y of [y0,y1])ps.push(transform(x+(italic?.125*(baseline-y):0),y));}pen+=g.adv*size;}
 if(!ps.length)ps=[at];return [Math.min(...ps.map(p=>p[0])),Math.min(...ps.map(p=>p[1])),Math.max(...ps.map(p=>p[0])),Math.max(...ps.map(p=>p[1]))];
}
