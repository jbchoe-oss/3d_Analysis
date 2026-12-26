// Intersect each convex plate with a global X or Z station. Transform local
// plate resultants into the section normal before integrating along the cut.
function sectionRows(i,station){
 const {plates,springs,axes}=currentResults()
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
document.getElementById('showForces').onclick=()=>{
 $('plateTitle').textContent='기초판 전단력도 · 모멘트도'
 $('inspection').innerHTML='<p>판 중심 단면력을 절단선 전체 폭에 걸쳐 적분한 근삿값입니다. 개구부는 제외합니다.</p>'+
  ['X 방향 · 전체 Z 폭','Z 방향 · 전체 X 폭'].map((title,i)=>
   '<h3>'+title+'</h3><div class="pair">'+plots(sectionRows(i),i)+'</div>').join('')
 $('plateDialog').showModal()
 $('plateDialog').scrollTop=0
}
function diagrams(){
 setResultButtons(true)
 const i=($('graphCut')||$('cut')).selectedIndex
 const rows=sectionRows(i)
 $('plots').innerHTML=plots(rows,i)
}
function plots(rows,i){
 return ['전단력 SFD (kN)','모멘트 BMD (kN·m)'].map((label,j)=>chart(rows.map(r=>[r[0],r[j+1]]),i?'Z (m)':'X (m)',label)).join('')
}

function chart(rows,xname,yname){
 const xs=rows.map(a=>a[0]),ys=rows.map(a=>a[1])
 const axis=(values,title)=>{
  const lo=Math.min(...values,0),hi=Math.max(...values,0)
  const step=(hi-lo||1)/10
  return {title:{text:title},range:[lo,lo+10*step],tickmode:'array',
   tickvals:Array.from({length:11},(_,i)=>lo+i*step),
   ticktext:Array.from({length:11},(_,i)=>Number((lo+i*step).toFixed(digits())).toFixed(digits())),
   tickformat:'.'+digits()+'f',showticklabels:true,showgrid:true,ticks:'outside',ticklen:3,
   automargin:true,tickfont:{size:10},gridcolor:'#dce6ee'}
 }
 const id='plot-'+(++chart.serial)
 requestAnimationFrame(()=>{
  const div=document.getElementById(id)
  if(!div)return
  Plotly.newPlot(div,[{x:xs,y:ys,type:'scatter',mode:'lines+markers',line:{color:'#08796d'},marker:{size:4}}],
   {height:340,margin:{l:56,r:16,t:30,b:60},dragmode:'pan',xaxis:{...axis(xs,xname),tickangle:-70},yaxis:axis(ys,yname)},
   {responsive:true,displaylogo:false,scrollZoom:true,doubleClick:'reset'})
 })
 return '<div class="chart" id="'+id+'"></div>'
}
chart.serial=0

function inspectPlate(id){
 const {plates,springs}=currentResults()
 const q=plates[id]
 const nodes=q.nodes.map(n=>springs.find(s=>s.node===n))
 const fmt=n=>n.toFixed(digits())
 const avg=k=>nodes.reduce((a,n)=>a+n[k]/4,0)
 $('plateTitle').textContent='Plate '+id+' · 4절점 사각형 · '+q.nodes.join(' → ')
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
document.getElementById('closeDetail').onclick=()=>$('plateDialog').close()

function setResultButtons(enabled){
 for(const key of ['showForces','showDisplacements','showReactions'])$(key).disabled=!enabled
}
function nodeResults(reactions){
 const r=currentResults()
 const entries=Object.entries(reactions?r.restraints:r.nodal_results)
 const aliases=new Map()
 for(const [key,id] of Object.entries(r.node_ids)){
  if(!aliases.has(id))aliases.set(id,[])
  aliases.get(id).push(key)
 }
 const components=reactions?['FX','FY','FZ','MX','MY','MZ']:['DX','DY','DZ','RX','RY','RZ']
 const units=reactions?['kN','kN·m']:['mm','rad']
 $('plateTitle').textContent=reactions?'지점 반력 · Support Reaction':'절점 변위 · Node Displacement'
 $('inspection').innerHTML='<p>Global · +Y 위쪽 · 좌표 m · '+(reactions?'각 지점 기준 반력과 모멘트 · 지반 스프링 포함':'변위 mm · 회전 rad · 아래로 침하하면 DY 음수')+'</p>'+
  '<div class="row"><label>절점 검색 <input id="nodeFilter" type="search" placeholder="번호 또는 이름"></label><span id="nodeCount"></span></div>'+
  '<div class="scroll nodeScroll"><table id="nodeTable"><thead></thead><tbody></tbody></table></div>'
 const table=$('nodeTable')
 const header=table.tHead.insertRow()
 for(const title of ['Node','X','Y','Z',...components.map((k,i)=>k+' ('+units[i<3?0:1]+')')]){
  header.appendChild(document.createElement('th')).textContent=title
 }
 const fmt=v=>v!==0&&+v.toFixed(digits())===0?v.toExponential(digits()):v.toFixed(digits())
 const rows=entries.map(([id,data])=>{
  const tr=table.tBodies[0].insertRow()
  const label=aliases.has(id)?id+' ('+aliases.get(id).join(', ')+')':id
  const values=reactions?data.total:data.dofs.map((v,i)=>i<3?v*1000:v)
  for(const v of [label,...data.xyz.map(fmt),...values.map(fmt)])tr.insertCell().textContent=v
  return [label.toLowerCase(),tr]
 })
 const filter=$('nodeFilter')
 filter.oninput=()=>{
  let count=0
  const query=filter.value.trim().toLowerCase()
  for(const [name,tr] of rows){
   tr.hidden=!name.includes(query)
   if(!tr.hidden)count++
  }
  $('nodeCount').textContent=count+' / '+rows.length+'개'
 }
 filter.oninput()
 $('plateDialog').showModal()
 $('plateDialog').scrollTop=0
}
document.getElementById('showDisplacements').onclick=()=>nodeResults(false)
document.getElementById('showReactions').onclick=()=>nodeResults(true)
