const defaults={ties:'legacy',links:'1234',tieWidth:.3,tieDepth:.45,tieOffset:.5,footprint:'rectangle',pedestal:'rectangle',ground:0,tog:3,grout:0,soilHeight:0,water:-1,showLevels:'on',showWater:'on',weight:'off',gammaC:24,gammaS:18,gammaG:22,inner:2,pw:.4,pd:.5,
 boundary:'0,0;4,0;4,3;3,3;3,4;0,4',profile:'0,0;0.5,0;0.5,0.3;0.25,0.5;0,0.4',material:'default',spring:'compression',anchor:0,connection:'point'}
let zoom=1,rotation=35,timer,version=0
const rcFields={b:['폭',400],h:['높이',500],cover_axis:['철근 중심',50],diameter:['철근 직경',20],ny:['y 개수',3],nz:['z 개수',4],fc:['fc',28],fy:['fy',400]}
$('bars').innerHTML=Object.entries(rcFields).map(([id,[text,v]])=>'<label>'+text+'<input type="number" id="rc_'+id+'" value="'+v+'"></label>').join('')
function preview(solved){
 const p=readParams()
 $('note').textContent=p.material==='steel'?'강판 · E 200 GPa, ν 0.3 · 선형 탄성 판':p.layout==='frame'?'4개 기둥에 각각 적용 · 판 E = 3×10⁷ kPa':'강체 근사 검증용 · 판 E = 3×10¹⁰ kPa'
 $('dimensions').textContent=p.X+' × '+p.Z+' m · t '+p.thickness+' m · H '+p.height+' m　각 상단 FX '+p.FX+' / FY '+p.FY+' kN · MZ '+p.MZ+' kN·m'
 const el=n=>'EL '+(n>=0?'+':'')+n.toFixed(3)
 $('elevations').textContent='Ground '+el(p.ground)+' · TOG '+el(p.tog)+' · 기초 상단 '+el(p.ground-p.soilHeight)+' · 하단 '+el(p.ground-p.soilHeight-p.thickness)+(p.showWater==='on'?' · GWL '+el(p.water):'')
 const top=p.ground+p.tieOffset
 $('tieElev').textContent='보 상단 '+el(top)+' / 하단 '+el(top-p.tieDepth)
 if(p.ties==='custom') $('elevations').textContent+=' · Tie top '+el(top)
 const id=++version
 clearTimeout(timer)
 const mode=$('mode').value
 const sheet=mode==='plan'||mode==='section'
 $('drawingPanel').hidden=!sheet
 $('drawing').replaceChildren()
 if(!solved || mode!==$('vtk').dataset.mode) $('vtk').hidden=true
 $('curves').replaceChildren()
 $('rc').hidden=mode!=='pm'
 $('turn').disabled=sheet||mode==='pressure'
 if(mode==='pressure'&&!solved){
  $('notice').textContent='해석 후 절점 접지압을 표시합니다.'
  return
 }
 $('notice').textContent='렌더링 중…'
 timer=setTimeout(async()=>{
  try{
   const section=Object.fromEntries(Object.keys(rcFields).map(k=>[k,$('rc_'+k).valueAsNumber]))
   const res=await fetch('api/v1/view',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode,direction:$('direction').value,fraction:$('fraction').value/1000,zoom,angle:rotation,params:p,section})})
   const data=await res.json()
   if(id!==version)return
   if(!res.ok)throw Error(data.error)
   if(sheet){
    drawSheet(data,p,mode)
    $('notice').textContent=p.pedestal==='default'&&p.connection!=='H'?'기존 예제의 기둥은 기호로 표시합니다.':''
    return
   }
   $('vtk').src='data:image/png;base64,'+data.png
   $('vtk').dataset.mode=mode
   $('vtk').hidden=false
   $('notice').textContent=mode==='pressure'?'절점 압축 접지압 · 12색 · 선형 보간 · +X 오른쪽 / +Z 아래':''
   if(data.curves) $('curves').innerHTML=data.curves.map((a,i)=>chart(a.map(r=>[r[1+i],r[0]]),i?'Mz (kN·m)':'My (kN·m)','P (kN)')).join('')
  }catch(e){if(id===version)$('notice').textContent=e.message}
 },250)
}
function redraw(){preview(!$('output').hidden)}
$('mode').onchange=redraw
$('turn').onclick=()=>{rotation+=30;redraw()}
$('bars').oninput=redraw
$('refresh').onclick=redraw
function chart(rows,xname,yname){
 const axis=i=>{
  const v=rows.map(r=>r[i])
  const a=Math.min(...v,0), b=Math.max(...v,0)
  return n=>(n-a)/(b-a||1)
 }
 const u=axis(0),v=axis(1)
 const x=n=>55+260*u(n), y=n=>160-125*v(n)
 const label=n=>Number(n.toPrecision(4))
 const pts=rows.map(([a,b])=>x(a)+','+y(b)).join(' ')
 const dots=rows.map(([a,b])=>'<circle cx="'+x(a)+'" cy="'+y(b)+'" r="2.4" fill="#08796d"><title>'+a.toFixed(4)+' / '+b.toFixed(4)+'</title></circle>').join('')
 const ys=rows.map(r=>r[1]),xs=rows.map(r=>r[0])
 return '<svg class="chart" viewBox="0 0 350 204" font-size="11"><text x="8" y="16">'+yname+'</text><text x="145" y="198">'+xname+'</text><path stroke="#7e92a5" d="M55 '+y(0)+'H315 M'+x(0)+' 35V160"/><polyline fill="none" stroke="#11887e" stroke-width="2" points="'+pts+'"/>'+dots+[Math.min(...ys,0),Math.max(...ys,0)].map(n=>'<text x="52" text-anchor="end" y="'+y(n)+'">'+label(n)+'</text>').join('')+[...new Set([Math.min(...xs,0),Math.max(...xs,0)])].map(n=>'<text text-anchor="middle" x="'+x(n)+'" y="178">'+label(n)+'</text>').join('')+'</svg>'
}
// Intersect each convex plate with a global X or Z station. Transform local
// plate resultants into the section normal before integrating along the cut.
function sectionRows(i,station){
 const {plates,springs,axes}=report.result
 const nodes=new Map(springs.map(n=>[n.node,i?[n.z,n.x]:[n.x,n.z]]))
 const cells=Object.entries(plates).map(([id,q])=>{
  const v=q.nodes.map(n=>nodes.get(n))
  const [a,b]=axes.plates[id].map(row=>row[2*i])
  const [mx,my,mxy]=q.moment
  return {v,shear:a*q.shear[0]+b*q.shear[1],moment:a*a*mx+b*b*my+2*a*b*mxy}
 })
 const stations=station===undefined?[...new Set(cells.map(c=>+((c.v.reduce((s,v)=>s+v[0],0)/4).toFixed(8))))].sort((a,b)=>a-b):[station]
 return stations.map(at=>{
  let force=0,bending=0,width=0
  for(const {v,shear,moment} of cells){
   const u=[]
   for(let k=0;k<4;k++){
    const [x,y]=v[k],[z,w]=v[(k+1)%4]
    if((x<=at)!==(z<=at))u.push(y+(at-x)*(w-y)/(z-x))
   }
   if(u.length<2)continue
   const length=Math.max(...u)-Math.min(...u)
   width+=length
   force+=shear*length
   bending+=moment*length
  }
  return [at,force,bending,width]
 })
}
function diagrams(){
 const i=$('cut').selectedIndex
 const rows=sectionRows(i)
 $('plots').innerHTML=plots(rows,i)
}
function plots(rows,i){
 return ['SFD (kN)','BMD (kN·m)'].map((label,j)=>chart(rows.map(r=>[r[0],r[j+1]]),i?'Z (m)':'X (m)',label)).join('')
}
function inspectPlate(id){
 const {plates,springs}=report.result
 const q=plates[id]
 const nodes=q.nodes.map(n=>springs.find(s=>s.node===n))
 const fmt=n=>n.toFixed(4)
 const avg=k=>nodes.reduce((a,n)=>a+n[k]/4,0)
 $('plateTitle').textContent='Plate '+id+' · Service'
 $('inspection').innerHTML='<h3>Bearing Pressure · 평균 '+fmt(avg('pressure_kPa'))+' kPa</h3>'+
 '<p>4절점 산술평균 · 판 중심 국부 Mx, My, Mxy (kN·m/m) = '+q.moment.map(fmt).join(' / ')+' · Qx, Qy (kN/m) = '+q.shear.map(fmt).join(' / ')+'</p>'+
 '<div class="scroll"><table><tr><th>Node</th><th>X m</th><th>Z m</th><th>접지압 kPa</th><th>침하 mm</th><th>FY kN</th></tr>'+
 nodes.map(n=>'<tr><td>'+n.node+'</td>'+[n.x,n.z,n.pressure_kPa,n.settlement_mm,n.reaction_kN[1]].map(v=>'<td>'+fmt(v)+'</td>').join('')+'</tr>').join('')+'</table></div>'+
 '<p>선택 판 중심을 지나는 전체 기초 단면의 근사 적분값입니다. 개구부를 제외합니다.</p>'+
 ['x','z'].map((k,i)=>{
  const at=avg(k),cut=sectionRows(i,at)[0]
  return '<h3>'+k.toUpperCase()+' = '+fmt(at)+' m · 유효 폭 '+fmt(cut[3])+' m · V '+fmt(cut[1])+' kN · M '+fmt(cut[2])+' kN·m</h3><div class="pair">'+plots(sectionRows(i),i)+'</div>'
 }).join('')
 $('plateDialog').showModal()
}
$('closeDetail').onclick=()=>$('plateDialog').close()
$('cut').onchange=diagrams
function results(){
 diagrams()
 const entries=Object.entries(report.result.restraints)
 const row=values=>'<tr>'+values.map(n=>'<td>'+n+'</td>').join('')+'</tr>'
 const total=Array(6).fill(0)
 const rows=entries.map(([name,{total:f,xyz:[x,y,z]}])=>{
  const [a,b,c,d,e,g]=f
  ;[a,b,c,d+y*c-z*b,e+z*a-x*c,g+x*b-y*a].forEach((v,i)=>total[i]+=v)
  return row([name,...f.map(n=>n.toFixed(4))])
 })
 $('reactions').innerHTML='<thead><tr>'+['Node','FX','FY','FZ','MX','MY','MZ'].map(k=>'<th>'+k+'</th>').join('')+'</tr></thead><tbody>'+row(['Σ @ O',...total.map(n=>n.toFixed(4))])+rows.join('')+'</tbody>'
}
function plastic(){
 const fy=$('yieldStress').valueAsNumber,e=$('strain').valueAsNumber/100
 if(!$('output').hidden && report?.params.material==='steel' && fy>0){
  // Independent pure bending of a rectangular 1 m strip, no system redistribution.
  const mp=fy*1000*report.params.thickness**2/4
  let demand=0,location=''
  for(const [id,q] of Object.entries(report.result.plates)){
   for(const [i,m] of q.moment.slice(0,2).entries()){
    if(Math.abs(m)>demand){demand=Math.abs(m);location=id+(i?' My':' Mx')}
   }
  }
  const ratio=demand/mp
  const strain=ratio<=2/3?0:ratio>=1?Infinity:100*fy/200000*(1/Math.sqrt(3*(1-ratio))-1)
  $('strip').textContent='강판 1 m 띠 순수 휨 근사 · '+location+' |M| '+demand.toFixed(3)+' / Mp '+mp.toFixed(3)+' kN·m/m · '+
   (ratio>=1?'전소성 한계 도달 · 변형률 산정 불가':'표면 소성변형률 '+strain.toFixed(4)+'% '+(strain>5?'(5% 초과)':'(5% 이하)'))+
   ' · Mxy, 축력 및 재분배 제외 · 설계 판정 불가'
 }else $('strip').textContent=''
 const sigma=Math.sign(e)*Math.min(fy,Math.abs(e)*200000)
 const ep=Math.abs(e-sigma/200000)*100
 $('plastic').textContent=fy>0&&Number.isFinite(e)?'응력 '+sigma.toFixed(2)+' MPa · 소성변형률 '+ep.toFixed(4)+'% · '+(ep>5?'5% 초과':'5% 이하')+' (판 설계 판정 제외)':'입력 확인'
}
$('yieldStress').oninput=$('strain').oninput=plastic
plastic()
function magnify(factor){
 zoom=factor?Math.min(5,Math.max(.4,zoom*factor)):1
 $('actual').textContent=Math.round(100*zoom)+'%'
 redraw()
}
$('larger').onclick=()=>magnify(1.25)
$('smaller').onclick=()=>magnify(.8)
$('actual').onclick=()=>magnify(0)
$('vtk').onwheel=e=>{e.preventDefault();magnify(e.deltaY<0?1.15:1/1.15)}
$('vtk').onpointerdown=e=>{
 const start=e.clientX
 $('vtk').setPointerCapture(e.pointerId)
 $('vtk').onpointerup=v=>{
  if($('mode').value==='pressure')return
  rotation+=(v.clientX-start)*.5
  redraw()
 }
}
let lastDrawing
function drawSheet(d,p,mode){
 lastDrawing=d
 const planView=mode==='plan',L=d.levels
 const width=d.alongX?p.X:p.Z
 const low=Math.min(L.bottom,L.showWater==='on'?L.water:L.bottom)
 const high=Math.max(L.tog,L.showWater==='on'?L.water:L.tog)
 const scale=zoom*Math.min(570/(planView?p.X:width),392/(planView?p.Z:high-low))
 const X=x=>380+(x-(planView?p.X:width)/2)*scale
 const Y=y=>260+(planView?y-p.Z/2:(high+low)/2-y)*scale
 const pt=([x,y])=>X(x)+','+Y(y)
 const fmt=n=>n.toFixed(3)
 const text=(x,y,t,c='#183752',align='middle')=>'<text x="'+x+'" y="'+y+'" text-anchor="'+align+'" font-size="14" fill="'+c+'">'+t+'</text>'
 const line=(x,y,u,v,c='#768799',dash='')=>'<line stroke="'+c+'" stroke-width="1.5" stroke-dasharray="'+dash+'" x1="'+x+'" y1="'+y+'" x2="'+u+'" y2="'+v+'"/>'
 const path=loop=>'M'+loop.map(pt).join('L')+'Z'
 const slab=(a,b,y,z,c)=>'<rect x="'+X(a)+'" y="'+Y(z)+'" width="'+(b-a)*scale+'" height="'+(z-y)*scale+'" fill="'+c+'" stroke="#324d64"/>'
 const pos=(d.alongX?'Z':'X')+' = '+fmt(d.at)+' m'
 $('station').textContent=pos
 let html=text(18,24,planView?'PLAN · X →   Z ↓':'A–A · '+(d.alongX?'X':'Z')+' →   Y ↑','#00796f','start')
 if(planView){
  html+='<path fill="#d1dfeb" fill-rule="evenodd" stroke="#385473" stroke-width="2" d="'+d.loops.map(path).join('')+'"/>'
  for(const g of d.girders)html+='<path d="'+path(g.outline)+'" fill="#7189bb" stroke="#345081"/>'
  for(const col of d.columns){
   html+='<path d="'+path(col.outline)+'" fill="#167d81" stroke="#0a465b"/>'+text(X(col.xy[0]),Y(col.xy[1])-6,col.name,'white')
  }
  const a=d.alongX?[X(0)-28,Y(d.at)]:[X(d.at),Y(0)-28]
  const b=d.alongX?[X(p.X)+28,Y(d.at)]:[X(d.at),Y(p.Z)+28]
  html+=line(...a,...b,'#bc3d21','10 5')+text(...a,'A','#bc3d21')+text(...b,'A','#bc3d21')
  html+=text(745,70,'Z  '+fmt(p.Z)+' m')+text(745,100,pos,'#bc3d21')
  if(p.footprint==='ring')html+=text(745,132,'Ø in '+fmt(p.inner)+' m')
  if(!['default','polygon'].includes(p.pedestal))html+=text(745,175,p.pedestal==='rectangle'?fmt(p.pw)+' × '+fmt(p.pd)+' m':'Ø '+fmt(p.pw)+' m')
 }else{
  for(const [a,b] of d.soil)html+=slab(a,b,L.top,L.ground,'#decaab')
  for(const [a,b] of d.base)html+=slab(a,b,L.bottom,L.top,'#b3c9de')
  for(const col of d.columns)for(const [a,b] of col.cuts){
   html+=slab(a,b,L.top,L.tog-L.grout,'#47979e')+text(X((a+b)/2),Y(L.tog)-10,col.name)
   if(L.grout)html+=slab(a,b,L.tog-L.grout,L.tog,'#f4a535')
  }
  for(const g of d.girders)for(const [a,b] of g.cuts) html+=slab(a,b,g.bottom,g.top,'#7189bb')
  const refs=[['TOG',L.tog,'#a25600'],['Ground',L.ground,'#905528'],['Mat top',L.top,'#31516a'],['Mat bottom',L.bottom,'#31516a']]
  if(d.girders.length)refs.push(['Tie top',d.girders[0].top,'#345081'])
  if(L.showWater==='on')refs.push(['GWL',L.water,'#0876c5'])
  let prev=20
  for(const [name,el,col] of refs.sort((a,b)=>b[1]-a[1])){
   const y=Y(el),v=Math.max(y,prev+21)
   html+=line(24,y,679,y,col,'6 5')+line(679,y,697,v,col)+text(704,v+4,name+' EL '+(el>=0?'+':'')+fmt(el),col,'start')
   prev=v
  }
  html+=text(757,24,pos,'#bc3d21')
 }
 const w=planView?p.X:width
 html+=line(X(0),493,X(w),493)+line(X(0),487,X(0),499)+line(X(w),487,X(w),499)+text(380,517,fmt(w)+' m')
 $('drawing').innerHTML=html
}
$('direction').onchange=redraw
$('fraction').oninput=redraw
$('centerCut').onclick=()=>{$('fraction').value=500;redraw()}
$('columnCut').onclick=()=>{
 const i=$('direction').value==='X'?1:0
 if(lastDrawing)$('fraction').value=1000*lastDrawing.columns[0].xy[i]/$(i?'Z':'X').value
 redraw()
}
$('swap').onclick=()=>{$('mode').value=$('mode').value==='plan'?'section':'plan';redraw()}
$('drawing').onwheel=e=>{e.preventDefault();magnify(e.deltaY<0?1.15:1/1.15)}
