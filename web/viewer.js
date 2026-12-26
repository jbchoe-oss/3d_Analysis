const $ = id => document.getElementById(id)
let selectedPlate=null, showLoads=true
let scaleFactor=1,angle=.62, plan=false
const palette=bands
function draw(){
 if (!report) return
 const {params:p,model,result:{springs,plates}}=report
 const m=$('metric').selectedIndex
 const nodes=Object.fromEntries(springs.map(s=>[s.node,s]))
 const tiles=Object.entries(plates).map(([id,t])=>{
  const ns=t.nodes.map(k=>nodes[k])
  const values=ns.map(s=>m?s.settlement_mm:s.pressure_kPa)
  const value=m<2?values.reduce((a,b)=>a+b)/4:[...t.moment.slice(0,2),...t.shear][m-2]
  return {id,ns,value}
 })
 const lo=Math.min(...tiles.map(t=>t.value)),hi=Math.max(...tiles.map(t=>t.value))
 const flat=hi-lo<1e-7
 const c=plan?1:Math.cos(angle),s=plan?0:Math.sin(angle)
 const span=Math.abs(c)*p.Z+Math.abs(s)*p.X
 const height=plan?span:span*.45+p.height*.893
 const scale=scaleFactor*Math.min(640/(Math.abs(c)*p.X+Math.abs(s)*p.Z),(showLoads&&!plan?268:320)/height)
 function point(x,y,z){
  x-=p.X/2;z-=p.Z/2
  return [380+scale*(x*c-z*s),(showLoads&&!plan?218:195)+scale*((x*s+z*c)*(plan?1:.45)+(plan?0:(p.height/2-y)*.893))]
 }
 let html=''
 for(const {ns,id,value} of tiles){
  const fill=palette[flat?2:Math.min(9,Math.floor(10*(value-lo)/(hi-lo)))]
  html+='<polygon data-id="'+id+'" stroke="#243b56ad" stroke-width=".9" fill="'+fill+'" points="'+ns.map(n=>point(n.x,0,n.z)).join(' ')+'"><title>'+id+' · '+value.toFixed(digits())+'</title></polygon>'
 }
 if($('corners').checked||selectedPlate){
  const selected=new Set(tiles.find(t=>t.id===selectedPlate)?.ns||[])
  for(const n of springs){
   const active=selected.has(n)
   if(!active&&!$('corners').checked)continue
   const [x,y]=point(n.x,0,n.z)
   html+='<circle class="plateCorner" pointer-events="none" cx="'+x+'" cy="'+y+'" r="'+(active?4:2)+'" stroke="white" stroke-width=".7" fill="'+(active?'#bd1738':'#122d44')+'"/>'
  }
 }
 const ped=model.foundation_options.pedestal
 for(const [key,[a,b]] of Object.entries(model.members)){
  const ties=model.foundation_options.ties
  if(ties?.beams[key]){
   const loop=ties.beams[key],y=model.nodes[a][1]
   const face=dy=>loop.map(([x,z])=>point(x,y+dy,z))
   const low=face(-ties.depth/2),high=face(ties.depth/2)
   const surface=pts=>'<path fill="#6986bd" stroke="#244276" opacity=".85" d="M'+pts.join('L')+'Z"/>'
   for(let i=0;i<4;i++)html+=surface([low[i],low[(i+1)%4],high[(i+1)%4],high[i]])
   html+=surface(high)
   continue
  }
  if(ties && Object.keys(ties.upper).some(n=>n+'U'===key))continue
  if(ped?.members.includes(key)){
   const [cx,,cz]=model.nodes[a]
   const profile=y=>ped.vertices.map(([dx,dz])=>point(cx+dx,y,cz+dz))
   const base=profile(0),top=profile(model.nodes[ties?.upper[key]??b][1])
   const face=(pts,color)=>'<path fill="'+color+'" stroke="#154861" stroke-width=".6" opacity=".88" d="M'+pts.join('L')+'Z"/>'
   if(!plan){
    for(let j=0;j<base.length;j++){
     const k=(j+1)%base.length
     html+=face([base[j],base[k],top[k],top[j]],'#42768a')
    }
   }
   html+=face(top,'#78b0bf')
   continue
  }

  const [x,y]=point(...model.nodes[a]),[u,v]=point(...model.nodes[b])
  html+='<line stroke="#1d3b59" stroke-width="9" x1="'+x+'" y1="'+y+'" x2="'+u+'" y2="'+v+'"/><circle cx="'+u+'" cy="'+v+'" r="6" fill="#112a42" stroke="white"/>'
 }
 const flag=k=>$(k).checked
 const labelAt=([x,y],label,size=10,color='#123550')=>'<text x="'+x+'" y="'+y+'" fill="'+color+'" font-size="'+size+'">'+label+'</text>'
 const axes=([x,y],basis,len,upper=false)=>basis.map(([a,b,d],i)=>{
  const dx=(a*c-d*s)*len,dy=((a*s+d*c)*(plan?1:.45)-(plan?0:.893*b))*len
  const color=['#ca2e29','#07864b','#245be5'][i]
  const name=(upper?'XYZ':'xyz')[i]
  if(Math.hypot(dx,dy)<.1)return labelAt([x+4,y-5],(b>0?'⊙':'⊗')+name,12,color)
  return '<path stroke="'+color+'" stroke-width="2" d="M'+x+' '+y+'l'+dx+' '+dy+'"/>'+labelAt([x+dx*1.15,y+dy*1.15],name,12,color)
 }).join('')
 if(flag('globalAxes')) html+=axes([65,313],[[1,0,0],[0,1,0],[0,0,1]],45,true)
 if(flag('nodeIDs')){
  for(const n of springs) html+=labelAt(point(n.x,0,n.z),n.node,9)
  for(const [k,v] of Object.entries(model.nodes)) html+=labelAt(point(...v),k,14)
 }
 for(const {id,ns} of tiles){
  const center=point(ns.reduce((a,n)=>a+n.x/4,0),0,ns.reduce((a,n)=>a+n.z/4,0))
  if(flag('plateIDs'))html+=labelAt(center,id,9)
  if(flag('plateAxes')&&(!selectedPlate||id===selectedPlate)) html+=axes(center,report.result.axes.plates[id],selectedPlate?36:11)
 }
 if(flag('beamAxes'))for(const [id,[a,b]] of Object.entries(model.members)){
  const center=point(...model.nodes[a].map((v,i)=>(v+model.nodes[b][i])/2))
  html+=axes(center,report.result.axes.members[id],30)+labelAt(center,id)
 }
 if(flag('rxns')){
  const entries=Object.entries(report.result.restraints)
  const max=Math.max(...entries.map(([,r])=>Math.hypot(...r.total.slice(0,3))),1e-8)
  for(const [id,r] of entries){
   const [x,y]=point(...r.xyz)
   const [u,v]=point(...r.xyz.map((a,i)=>a+r.total[i]*40/(max*scale)))
   if(Math.hypot(u-x,v-y)>1) html+='<path stroke="#772eb4" stroke-width="1.8" marker-end="url(#reactionTip)" d="M'+(2*x-u)+' '+(2*y-v)+'L'+x+' '+y+'"/>'
   if(Math.abs(r.total[1])>1e-6)html+=labelAt([x,y],r.total[1].toFixed(digits()),9,'#7224a1')
  }
  html+='<defs><marker id="reactionTip" markerWidth="5" markerHeight="5" refX="5" refY="2.5" orient="auto"><path fill="#772eb4" d="M0 0L5 2.5L0 5Z"/></marker></defs>'
 }
 const forces=model.loads.D
 const targets=new Set(forces.map(([id])=>id))
 const fmt=v=>v>0?'+'+v:String(v)
 $('loadText').textContent=showLoads?[...targets].join(', ')+' 각 상단  ·  '+
  forces.filter(([id])=>id===forces[0][0]).map(([,axis,v])=>axis+' '+fmt(v)+(axis==='MZ'?' kN·m':' kN')).join('  /  '):''
 if(showLoads){
  html+='<defs><marker id="tip" markerWidth="5" markerHeight="5" refX="5" refY="2.5" orient="auto"><path fill="#cb3722" d="M0 0L5 2.5L0 5Z"/></marker></defs>'
  for(const [id,axis,v] of forces){
   const [x,y]=point(...model.nodes[id])
   const sign=Math.sign(v)
   let path=''
   if(axis==='FY' && plan){
    html+='<text x="'+x+'" y="'+(y-10)+'" text-anchor="middle" fill="#cb3722" font-size="22">'+(v>0?'⊙':'⊗')+'</text>'
   }else if(axis==='MZ'){
    // Project the right-hand rotation in XY. In plan or edge-on, use the signed label.
    if(plan||Math.abs(c)<.18) continue
    for(let j=0;j<=36;j++){
     const t=sign*j*Math.PI/24
     path+=(j?'L':'M')+(x+23*c*Math.cos(t))+' '+(y+23*(s*.45*Math.cos(t)-.893*Math.sin(t)))
    }
   }else{
    const dx=axis==='FX'?sign*c:0, dy=axis==='FY'?-sign:sign*s*(plan?1:.45)
    const len=Math.hypot(dx,dy)
    path='M'+(x-48*dx/len)+' '+(y-48*dy/len)+'L'+(x-7*dx/len)+' '+(y-7*dy/len)
   }
   if(path) html+='<path data-load="'+axis+'" d="'+path+'" stroke="#cb3722" fill="none" stroke-width="2.4" marker-end="url(#tip)"/>'
  }
 }
 $('scene').innerHTML=html
 const tile=tiles.find(t=>t.id===selectedPlate)
 const ids=new Set(tile?(m<2?tile.ns.map(n=>n.node):[tile.id]):[])
 const rows=$('grid').tBodies[0].rows
 for(const row of rows) row.classList.toggle('active',ids.has(row.cells[0].textContent))
 $('selection').textContent=tile?tile.id+'  ·  '+$('metric').selectedOptions[0].text+'  '+tile.value.toFixed(digits())+'  ·  '+tile.ns.map(n=>n.node).join(', '):'판을 클릭하면 해당 수치가 표에 강조됩니다.'
 if(tile) $('scene').querySelector('[data-id="'+tile.id+'"]').classList.add('active')
 $('legend').innerHTML=lo.toFixed(digits())+'<i style="background:'+(flat?palette[2]:'linear-gradient(to right,'+palette.join(',')+')')+'"></i>'+hi.toFixed(digits())
 $('info').textContent=tiles.length+' Plates · 4절점 사각형 · '+(m<2?'판별 4절점 평균 (상단 수치는 절점 기준)':'판 중심 국부축 값')+' · 드래그 회전'
}
$('scene').onpointerdown=e=>{
 const x=e.clientX,y=e.clientY,start=angle,id=e.target.dataset.id
 let moved=false
 const scene=$('scene')
 scene.setPointerCapture(e.pointerId)
 scene.onpointermove=v=>{
  if(Math.hypot(v.clientX-x,v.clientY-y)>4) moved=true
  if(moved && v.buttons){plan=false;angle=start+(v.clientX-x)/120;draw()}
 }
 scene.onpointerup=()=>{
  scene.onpointermove=null
  if(moved) return
  selectedPlate=id
  draw()
  const row=$('grid').querySelector('tr.active')
  if(row){
   inspectPlate(id)
   const box=$('grid').parentElement
   box.scrollTop+=row.getBoundingClientRect().top-box.getBoundingClientRect().top-48
  }
 }
 scene.onpointercancel=()=>{scene.onpointermove=null}
}
$('loads').onclick=()=>{
 showLoads=!showLoads
 $('loads').setAttribute('aria-pressed',String(showLoads))
 draw()
}
$('iso').onclick=()=>{plan=false;angle=.62;draw()}
$('top').onclick=()=>{plan=true;draw()}

for(const [id,name] of Object.entries({corners:'판 꼭짓점',globalAxes:'Global XYZ',beamAxes:'Beam xyz',plateAxes:'Plate xyz',nodeIDs:'Node ID',plateIDs:'Plate ID',rxns:'반력 · FY kN'})){
 const label=document.createElement('label'),input=document.createElement('input')
 input.type='checkbox'
 input.id=id
 input.checked=id==='globalAxes'
 input.onchange=draw
 label.append(input,name)
 $('switches').append(label)
}
function zoomModel(f){
 scaleFactor=f?Math.max(.4,Math.min(5,scaleFactor*f)):1
 $('zoomFit').textContent=Math.round(scaleFactor*100)+'%'
 draw()
}
$('zoomOut').onclick=()=>zoomModel(.8)
$('zoomIn').onclick=()=>zoomModel(1.25)
$('zoomFit').onclick=()=>zoomModel(0)
$('scene').onwheel=e=>{e.preventDefault();zoomModel(e.deltaY<0?1.15:1/1.15)}
