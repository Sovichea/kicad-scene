// Fixed, source-authored branch deltas. Never invoke a whole-board router.
export function routePlan(board) {
 const p=(r,n)=>board.pad(r,n);
 const id=(r,n)=>{
  const rows=board.model.pads.filter(x=>x.part===r&&x.pin===String(n)&&x.layers.includes('F.Cu'));
  if(rows.length!==1)throw Error('ambiguous physical terminal '+r+'.'+n);
  return rows[0].id;
 };
 const stages=[];
 function stage(net,from,to,points,vias,reason){
  const t=board.model.tracks.length,v=board.model.vias.length;
  board.track(net,'F.Cu',net==='GND'?.4:.3,...points);
  for(const at of vias)board.via(net,at,.55,.25);
  stages.push({net,terminals:[id(...from),id(...to)],tracks:board.model.tracks.slice(t),vias:board.model.vias.slice(v),reason});
 }
 stage('IN',['J1',1],['R1',1],[p('J1',1),p('R1',1)],[],'Direct input; keep filtered high-impedance node near ADC.');
 stage('OUT',['R1',2],['J2',1],[p('R1',2),[27,5],[30,5],p('J2',1)],[],'Straight output trunk with defined shunt junctions.');
 stage('OUT',['R2',1],['R1',2],[p('R2',1),[27,5]],[],'Short divider branch.');
 stage('OUT',['C1',1],['J2',1],[p('C1',1),[30,5]],[],'Short capacitor branch near ADC.');
 stage('GND',['C1',2],['J2',2],[p('C1',2),[30,9.4],[33.14,9.4],p('J2',2)],[[30,9.4]],'Local capacitor return and ground via.');
 stage('GND',['R2',2],['C1',2],[p('R2',2),[27,9.4],[30,9.4]],[[27,9.4]],'Short divider return and ground via.');
 stage('GND',['J1',2],['R2',2],[p('J1',2),[6.86,9.4],[27,9.4]],[],'Close pre-fill ground; preserve dedicated inner reference planes.');
 return {schema:'demo-authored-route-plan/1',stages,planes:{GND:['In1.Cu','In2.Cu']}};
}
