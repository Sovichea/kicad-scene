// Standalone passive sensor front end, using the compiled catalog rather than the Uno synthesis adapter.
export async function sensor(catalog,api,render,verifyNative){
 const ids={r:"Device:R",c:"Device:C",j:"Connector_Generic:Conn_01x06"},objects={},definitions={};
 for(const [k,id] of Object.entries(ids)){const s=await catalog.symbol(id);objects[k]=s.object;definitions[id]=s.definition}
 const parts=[
  {ref:"J1",k:"j",unit:1,value:"Sensor input",footprint:"",pins:{"1":"IN","2":"GND","3":null,"4":null,"5":null,"6":null}},
  {ref:"J2",k:"j",unit:1,value:"ADC output",footprint:"",pins:{"1":"OUT","2":"GND","3":null,"4":null,"5":null,"6":null}},
  {ref:"R1",k:"r",unit:1,value:"10k",footprint:"",pins:{"1":"IN","2":"OUT"}},
  {ref:"R2",k:"r",unit:1,value:"10k",footprint:"",pins:{"1":"OUT","2":"GND"}},
  {ref:"C1",k:"c",unit:1,value:"100n",footprint:"",pins:{"1":"OUT","2":"GND"}}
 ];
 const fp={j:"Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical",r:"Resistor_SMD:R_0603_1608Metric",c:"Capacitor_SMD:C_0603_1608Metric"};
 for(const part of parts)part.footprint=fp[part.k];
 const uuid=api.uuidFactory(),rootId=uuid(),s=new api.Sheet({id:"sensor",title:"Passive sensor attenuator / low-pass filter",parts,objects,definitions,rootId,fileId:rootId,project:"sensor-filter",uuid,powerReference:()=>"#PWR0001"});
 const put=(ref,x,y,angle,mirror,fx,fy,anchor="middle")=>{s.placeSymbol(ref,x,y,angle,1,{mirror});s.placeField(ref,"Reference",[fx,fy],anchor);s.placeField(ref,"Value",[fx,fy+1.5],anchor)};
 put("J1",15,24,0,"y",15,16);put("J2",64,24,0,null,64,16);put("R1",28,20,270,null,28,16);
 put("R2",38,28,0,null,40.5,27,"start");put("C1",48,28,0,null,50.5,27,"start");
 const p=(r,n)=>s.pin(r,n),w=(n,...ps)=>s.connect(n,...ps);
 w("IN",p("J1",1),[22,20],p("R1",1));s.label("IN",[22,20],"R");
 w("OUT",p("R1",2),[38,20],[48,20],p("J2",1));w("OUT",[38,20],p("R2",1));w("OUT",[48,20],p("C1",1));s.label("OUT",[48,20],"R");
 w("GND",p("J1",2),[22,22],[22,34],[31,34],[38,34],[48,34],[58,34],[58,22],p("J2",2));w("GND",p("R2",2),[38,34]);w("GND",p("C1",2),[48,34]);s.powerSymbol("GND",[38,34]);s.powerFlag("GND",[31,34]);
 for(const j of ["J1","J2"])for(const n of [3,4,5,6])s.noConnect(j,n);
 const root="sensor-filter.kicad_sch",intended={IN:["J1.1","R1.1"],OUT:["R1.2","R2.1","C1.1","J2.1"],GND:["J1.2","J2.2","R2.2","C1.2"]},nc=parts.flatMap(c=>Object.entries(c.pins).filter(([,n])=>n===null).map(([n])=>c.ref+"."+n));
 const files={[root]:s.native(),"sensor-filter.svg":s.svg(render)};Object.assign(files,api.projectFiles(files,"sensor-filter"));const report=verifyNative(files,root,intended,nc);
 return {files,root,intended,nc,report,sheet:s,parts};
}
