const $=id=>document.getElementById(id)
const choices={rectangle:'사각',circle:'원형',octagon:'팔각',polygon:'비정형'}
let p,source,layout,result,epoch=0,timer,view='geometry',angle=35,zoom=1
const f=n=>n.toFixed(digits())
const el=n=>(n>=0?'+':'')+f(n)
const elem=tag=>document.createElement(tag)
function button(title,action){
 const b=elem('button');b.textContent=title;b.onclick=action;return b
}
function field(row,k,items){
 const input=elem(items?'select':'input')
 if(items)for(const [value,label] of Object.entries(items))input.add(new Option(label,value))
 else if(['boundary','profile'].includes(k))input.style.width='240px'
 else {input.type='number';input.step='any'}
 input.value=row[k]??''
 input.dataset.key=k
 input.oninput=()=>{
  row[k]=input.type==='number'?input.valueAsNumber:input.value
  if(items)tables()
  update()
 }
 return input
}
function edit(id){
 const target=$(id)
 if(!target)return
 target.scrollIntoView({block:'center'})
 target.querySelector('input,select')?.focus()
}
function next(rows,prefix){
 let i=1
 while(rows.some(r=>r.id===prefix+i))i++
 return prefix+i
}
function change(){tables();update()}
function tables(){
 p.minMesh??=.2
 $('base').replaceChildren()
 for(const [k,name] of Object.entries({shape:'형상',X:'폭 X',Z:'길이 Z',t:'두께',minMesh:'최소 목표 ≥ 0.2',mesh:'메시',ground:'Ground EL',soil:'토피',grout:'그라우트',ks:'ks',gc:'콘크리트',gs:'토사',gg:'그라우트 γ',boundary:'꼭짓점 X,Z'})){
  if(k==='boundary'&&p.shape!=='polygon')continue
  const label=elem('label');label.append(name,field(p,k,k==='shape'?choices:null));$('base').append(label)
 }
 const names=Object.fromEntries(p.columns.map(r=>[r.id,r.id]))
 for(const posts of [true,false]){
  const rows=posts?p.columns:p.beams
  const table=elem('table'),head=table.createTHead().insertRow()
  const titles=posts?['ID','형상','X','Z','폭 / Ø','깊이','회전 °','TOG EL','FY','TOC EL','']:['ID','시작','끝','폭','깊이','상단 ΔEL','상단 EL','']
  for(const s of titles){const th=elem('th');th.textContent=s;head.append(th)}
  const body=table.createTBody()
  for(const r of rows){
   const tr=body.insertRow();tr.id=r.id;tr.insertCell().textContent=r.id
   for(const k of posts?['shape','x','z','b','d','angle','tog','fy']:['start','end','b','d','el']){
    const cell=tr.insertCell()
    if(posts && (k==='d'&&r.shape!=='rectangle'||k==='b'&&r.shape==='polygon')){cell.textContent='—';continue}
    cell.append(field(r,k,k==='shape'?choices:['start','end'].includes(k)?names:null))
    if(k==='shape'&&r.shape==='polygon')cell.append(field(r,'profile'))
   }
   tr.insertCell().className='elevation'
   tr.insertCell().append(button('복사',()=>{
    const copy={...r,id:next(rows,posts?'P':'TG')}
    if(posts)copy.x+=1
    rows.push(copy);change();edit(copy.id)
   }),button('삭제',()=>{
    if(posts&&p.beams.some(b=>b.start===r.id||b.end===r.id)){
     $('warning').textContent='연결된 보를 먼저 변경하거나 삭제하세요.';return
    }
    rows.splice(rows.indexOf(r),1);change()
   }))
  }
  $(posts?'postTable':'beamTable').replaceChildren(table)
 }
}
$('addP').onclick=()=>{
 const id=next(p.columns,'P')
 p.columns.push({id,x:p.X/2,z:p.Z/2,shape:'rectangle',b:.5,d:.5,tog:p.ground+.5,angle:0,fy:-100})
 change();edit(id)
}
$('addG').onclick=()=>{
 const id=next(p.beams,'TG')
 for(const a of p.columns)for(const b of p.columns){
  if(a===b||p.beams.some(r=>[r.start,r.end].includes(a.id)&&[r.start,r.end].includes(b.id)))continue
  p.beams.push({id,start:a.id,end:b.id,b:.3,d:.5,el:.1});change();edit(id);return
 }
 $('warning').textContent='연결 가능한 기둥 쌍이 없습니다.'
}
async function api(body,endpoint='view'){
 const response=await fetch('/api/v1/'+endpoint,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
 const data=await response.json()
 if(!response.ok)throw Error(data.error)
 return data
}
let renderId=0
function currentResults(){return result.result}
function photo(){
 if(!layout)return
 renderId++;$('photo').hidden=true;$('livePanel').hidden=false
 try{live().show(layout,result?.result,view==='pressure',p.minMesh)}
 catch(e){$('livePanel').hidden=true;$('warning').textContent='Three.js 오류 · PyVista PNG를 선택하세요. '+e.message}
}
$('png').onclick=async()=>{
 const id=++renderId,token=epoch
 try{
  const data=await api({mode:view,params:p,angle,zoom})
  if(token===epoch&&id===renderId){$('photo').hidden=false;$('photo').src='data:image/png;base64,'+data.png}
 }catch(e){if(token===epoch)$('warning').textContent=e.message}
}
function update(solve=false){
 $('showForces').disabled=true
 clearTimeout(timer)
 const token=++epoch
 $('livePanel').hidden=true;$('plots').replaceChildren()
 view='geometry';result=null;layout=null
 for(const k of ['plan','section','stats','summary','warning'])$(k).replaceChildren()
 $('photo').hidden=true;$('photo').removeAttribute('src');$('export').disabled=true
 for(const r of [...p.columns,...p.beams])$(r.id).querySelector('.elevation').textContent=el(r.tog!==undefined?r.tog-p.grout:p.ground+r.el)
 $('status').textContent=solve?'해석 중…':'입력 변경 · 재해석 필요'
 timer=setTimeout(async()=>{
  try{
   const data=await api({mode:'layout',params:p})
   if(token!==epoch)return
   layout=data;draw();photo()
   if(!solve)return
   const report=await api(p,'analyze')
   if(token!==epoch)return
   result=report;photo();diagrams();summary()
   $('status').textContent='해석 완료';$('export').disabled=false
  }catch(e){if(token===epoch){$('status').textContent='입력·해석 확인 필요';$('warning').textContent=e.message}}
 },250)
}
$('digits').onchange=()=>{if(result){summary();diagrams()}draw();photo()}
function summary(){
   const s=result.result.summary,w=result.model.foundation_options.weights
   const total=Object.values(w).reduce((a,b)=>a+b,0)-p.columns.reduce((a,c)=>a+c.fy,0)
   $('stats').textContent='접지압 '+f(s.min_kPa)+' ~ '+f(s.max_kPa)+' kPa　최대 침하 '+f(s.max_settlement_mm)+' mm'
   $('summary').textContent='총 하중 '+f(total)+' kN · 총 반력 '+f(s.reaction_kN)+' kN · 접촉률 '+f(s.contact_pct)+'% · 판 '+Object.keys(result.result.plates).length+'개'
}
function draw(){
 if(!layout)return
 const {posts,girders,levels:L}=layout
 const scale=Math.min(530/p.X,350/p.Z)
 const x=n=>310+scale*(n-p.X/2),z=n=>208+scale*(n-p.Z/2)
 const text=(a,b,s)=>'<text x="'+a+'" y="'+b+'" text-anchor="middle" font-size="14" fill="#123c58" pointer-events="none" stroke="white" stroke-width="3" paint-order="stroke">'+s+'</text>'
 const polygon=(loop,color,attr='')=>'<polygon '+attr+' points="'+loop.map(v=>x(v[0])+','+z(v[1])).join(' ')+'" fill="'+color+'" stroke="#294d69"/>'
 let html=polygon(layout.loop,'#dae6ef','data-g="base"')
 for(const [k,g] of Object.entries(girders)){
  html+=polygon(g.loop,'#708ab7','data-g="'+k+'"')+text(x((g.loop[0][0]+g.loop[2][0])/2),z((g.loop[0][1]+g.loop[2][1])/2)+4,k)
 }
 for(const r of p.columns)html+=polygon(posts[r.id].loop,'#148687','data-p="'+r.id+'"')+text(x(r.x),z(r.z)+5,r.id)
 const i=$('dir').selectedIndex,span=i?p.Z:p.X,at=(i?p.X:p.Z)*$('cut').value/1000
 $('pos').textContent=(i?'X':'Z')+' = '+f(at)+' m'
 html+='<path stroke="#bd4625" pointer-events="none" stroke-dasharray="9 5" d="'+(i?'M'+x(at)+' 22V395':'M25 '+z(at)+'H595')+'"/>'
 $('plan').innerHTML=html+text(310,409,'X  '+p.X+' m')+text(33,200,'Z '+p.Z)
 const factor=Math.min(490/span,110/(L.tog-L.bottom))
 const u=n=>268+(n-span/2)*factor,v=n=>134-(n-L.bottom)*factor
 const slice=(loop,from,to,color)=>{
  const hits=[]
  loop.forEach((a,j)=>{
   const b=loop[(j+1)%loop.length]
   if((a[1-i]<=at)!==(b[1-i]<=at))hits.push(a[i]+(b[i]-a[i])*(at-a[1-i])/(b[1-i]-a[1-i]))
  })
  hits.sort((a,b)=>a-b)
  let s=''
  for(let j=0;j<hits.length;j+=2)s+='<rect x="'+u(hits[j])+'" y="'+v(to)+'" width="'+factor*(hits[j+1]-hits[j])+'" height="'+(to-from)*factor+'" fill="'+color+'" stroke="#43596c"/>'
  return s
 }
 let section=slice(layout.loop,L.top,L.ground,'#e6d6bb')+slice(layout.loop,L.bottom,L.top,'#b7cbe0')
 for(const g of Object.values(girders))section+=slice(g.loop,L.top+g.bottom,L.top+g.bottom+g.depth,'#708ab7')
 for(const c of Object.values(posts))section+=slice(c.loop,L.top,c.tog-p.grout,'#148687')+(p.grout?slice(c.loop,c.tog-p.grout,c.tog,'orange'):'')
 $('section').innerHTML=section+'<path d="M12 '+v(L.ground)+'H515" stroke="#995432" stroke-dasharray="6 3"/>'+text(560,v(L.ground)+4,'GL '+el(L.ground))+text(560,139,'EL '+el(L.bottom))
 for(const el of $('plan').querySelectorAll('[data-g]'))el.ondblclick=()=>edit(el.dataset.g)
 for(const el of $('plan').querySelectorAll('[data-p]')){
  const r=p.columns.find(q=>q.id===el.dataset.p)
  el.ondblclick=()=>edit(r.id)
  el.onpointerdown=e=>{
   const start=new DOMPoint(e.clientX,e.clientY).matrixTransform($('plan').getScreenCTM().inverse())
   el.setPointerCapture(e.pointerId)
   let dx=0,dz=0
   el.onpointermove=event=>{
    const end=new DOMPoint(event.clientX,event.clientY).matrixTransform($('plan').getScreenCTM().inverse())
    dx=end.x-start.x;dz=end.y-start.y
    el.setAttribute('transform','translate('+dx+' '+dz+')')
   }
   el.onpointercancel=()=>{el.onpointermove=null;draw()}
   el.onpointerup=()=>{
    el.onpointermove=null
    if(Math.hypot(dx,dz)<3){el.removeAttribute('transform');return}
    r.x=+(r.x+dx/scale).toFixed(2);r.z=+(r.z+dz/scale).toFixed(2)
    change()
   }
  }
 }
}
$('dir').onchange=draw;$('cut').oninput=draw
$('solve').onclick=()=>update(true)
$('geo').onclick=()=>{view='geometry';photo()}
$('pressure').onclick=()=>{if(result){view='pressure';photo()}else $('warning').textContent='수정한 모델을 먼저 해석하세요.'}
$('rotate').onclick=()=>{live().turn()}
$('plus').onclick=()=>{live().scale(1.25)}
$('minus').onclick=()=>{live().scale(.8)}
function save(name,data){
 const a=elem('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}))
 a.download=name+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
}
$('save').onclick=()=>save('mixed-input',p)
$('export').onclick=()=>save('mixed-result',{params:p,...result})
$('load').onclick=()=>$('file').click()
$('file').onchange=async()=>{
 try{
  const file=$('file').files[0]
  if(!file)return
  const json=JSON.parse(await file.text()),next=json.params??json
  if(next.layout!=='mixed')throw Error('혼합 예제 JSON을 선택하세요.')
  await api({mode:'layout',params:next})
  p=next;tables();update(true)
 }catch(e){$('warning').textContent=e.message}
 $('file').value=''
}
$('reset').onclick=()=>{p=structuredClone(source);zoom=1;angle=35;tables();update(true)}
fetch('/example.json').then(r=>r.json()).then(data=>{source=data;$('reset').click()})
$('graphCut').onchange=()=>{if(result)diagrams()}
