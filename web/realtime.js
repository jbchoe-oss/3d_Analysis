// Three.js r180 + OrbitControls. Coordinates are in metres, Y up.
const bands=['#26359d','#1867d1','#139be0','#16c6cd','#37c885','#a0d849','#f1dd41','#ffa031','#ee532b','#ba192f']
const digits=()=>Number(document.getElementById('digits').value)
function makeScene(){
 const {T,OrbitControls}=ThreeEngine
 const box=document.getElementById('viewport'),legend=document.getElementById('scaleBar')
 const renderer=new T.WebGLRenderer({antialias:true,powerPreference:"high-performance"})
 const canvas=renderer.domElement
 box.append(canvas)
 const quality=Math.min(devicePixelRatio,1.5)
 renderer.setPixelRatio(quality)
 renderer.setClearColor(0xf2f7fc)
 const camera=new T.OrthographicCamera(-1,1,1,-1,.001,500)
 const controls=new OrbitControls(camera,canvas)
 controls.rotateSpeed=1.35
 controls.panSpeed=1.4
 controls.zoomSpeed=1.55
 controls.zoomToCursor=true
 controls.minZoom=.2;controls.maxZoom=50
 controls.mouseButtons.MIDDLE=T.MOUSE.PAN
 const scene=new T.Scene(),group=new T.Group(),sun=new T.DirectionalLight(0xffffff,2)
 sun.position.set(4,10,6)
 scene.add(group,sun,new T.HemisphereLight(0xffffff,0xc7dcff,1.8))
 let span=5,center=new T.Vector3(),lastMode,points,wire,surface,ids,down
 // Camera orientation stays readable even when the model origin is off-screen.
 const compass=document.createElement('div')
 compass.className='compass';box.append(compass)
 function paint(){
  const axes=['X','Y','Z'].map((name,i)=>{
   const v=new T.Vector3().setComponent(i,1).applyQuaternion(camera.quaternion.clone().invert())
   const color=['#c53928','#007a57','#175bbb'][i]
   const x=48+v.x*34,y=48-v.y*34
   const title=Math.abs(v.z)>.999?name+(v.z>0?'⊙':'⊗'):name
   return '<path stroke="'+color+'" stroke-width="2" d="M48 48L'+x+' '+y+'"/><text x="'+x+'" y="'+y+'" fill="'+color+'" stroke="white" stroke-width="3" paint-order="stroke">'+title+'</text>'
  })
  const orientation=camera.quaternion.toArray().map(v=>v.toFixed(4)).join(',')
  if(compass.dataset.orientation!==orientation){
  compass.dataset.orientation=orientation
  compass.innerHTML='<svg viewBox="0 0 96 96" text-anchor="middle" dominant-baseline="central">'+axes.join('')+'</svg>'
  }
  renderer.render(scene,camera)
  const actual=document.getElementById('actual')
  if(actual&&!box.parentElement.hidden&&actual.textContent!==Math.round(camera.zoom*100)+"%")actual.textContent=Math.round(camera.zoom*100)+'%'
  for(const label of box.querySelectorAll('span')){
   const v=label.pos.clone().project(camera)
   label.style.left=(1+v.x)*50+'%';label.style.top=(1-v.y)*50+'%'
  }
 }
 // Coalesce input events and restore full resolution once motion settles.
 let frame=0,restore=0,moving=false
 function schedule(){
  if(frame)return
  frame=requestAnimationFrame(()=>{
   frame=0
   const ratio=moving?Math.min(.85,quality):quality
   if(renderer.getPixelRatio()!==ratio)renderer.setPixelRatio(ratio)
   paint()
  })
 }
 controls.addEventListener('change',()=>{
  moving=true
  clearTimeout(restore)
  restore=setTimeout(()=>{moving=false;schedule()},160)
  schedule()
 })
 function resize(){
  const w=box.clientWidth,h=box.clientHeight
  if(!w||!h)return
  const s=span*.55/Math.min(w,h)
  Object.assign(camera,{left:-w*s,right:w*s,top:h*s,bottom:-h*s})
  camera.updateProjectionMatrix()
  renderer.setSize(w,h,false);paint()
 }
 new ResizeObserver(resize).observe(box)
 function fit(top=false){
  controls.target.copy(center)
  camera.position.copy(center).addScaledVector(top?new T.Vector3(0,1,.00001):new T.Vector3(.8,.8,1),40)
  camera.zoom=1;controls.update();resize()
 }
 function solids(loop,y,h,color,holes=[]){
  const path=a=>a.map(([x,z])=>new T.Vector2(x,-z))
  const shape=new T.Shape(path(loop))
  shape.holes=holes.map(a=>new T.Path(path(a)))
  const g=new T.ExtrudeGeometry(shape,{depth:h,bevelEnabled:false})
  g.rotateX(-Math.PI/2).translate(0,y,0)
  group.add(new T.Mesh(g,new T.MeshStandardMaterial({color})),
   new T.LineSegments(new T.EdgesGeometry(g,18),new T.LineBasicMaterial({color:0x395670})))
 }
 function pressure(r){
  const nodes=new Map(r.springs.map(n=>[n.node,n]))
  const q=r.springs.map(n=>n.pressure_kPa)
  const lo=Math.min(...q),hi=Math.max(...q),flat=hi-lo<1e-9
  const pos=[],values=[]
  ids=[]
  for(const [id,p] of Object.entries(r.plates)){
   if(![3,4].includes(p.nodes.length))throw Error('Plate '+id+' 연결 오류')
   for(const i of p.nodes.length===4?[0,1,2,0,2,3]:[0,1,2]){
    const n=nodes.get(p.nodes[i])
    pos.push(n.x,0,n.z);values.push(flat?.5:(n.pressure_kPa-lo)/(hi-lo));ids.push(id)
   }
  }
  const g=new T.BufferGeometry()
  g.setAttribute('position',new T.Float32BufferAttribute(pos,3))
  g.setAttribute('q',new T.Float32BufferAttribute(values,1))
  // Interpolate pressure first, then quantize. Never interpolate palette RGB.
  surface=new T.Mesh(g,new T.ShaderMaterial({
   side:T.DoubleSide,uniforms:{colors:{value:bands.map(c=>new T.Color(c))}},
   vertexShader:'attribute float q; varying float v; void main(){v=q;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
   fragmentShader:`uniform vec3 colors[10]; varying float v;
   void main(){gl_FragColor=vec4(colors[int(clamp(floor(v*10.),0.,9.))],1.);
   #include <colorspace_fragment>
   }`
  }))
  group.add(surface)
  const tick=i=>(lo+(hi-lo)*i/10).toFixed(digits())
  legend.innerHTML='절점 접지압 (kPa) · '+(flat?'균일 '+tick(0):'선형 보간'+bands.map((c,i)=>'<b><i style="background:'+c+'"></i>'+tick(i)+' – '+tick(i+1)+'</b>').join(''))
 }
 function label(text,x,y,z){
  const el=document.createElement('span')
  el.pos=new T.Vector3(x,y,z);el.textContent=text;box.append(el)
 }
 function show(d,r,isPressure,minMesh){
  const info=document.getElementById('edgeInfo')
  info.textContent=''
  const segments=[],seen=new Set()
  if(r){
   const nodes=new Map(r.springs.map(n=>[n.node,n]))
   let shortest=Infinity,count=0
   for(const plate of Object.values(r.plates)){
    const loop=plate.nodes.map(id=>nodes.get(id))
    const length=Math.min(...loop.map(({x,z},i)=>{
     const b=loop[(i+1)%loop.length]
     const key=[loop[i].node,b.node].sort().join('/')
     if(!seen.has(key)){
      seen.add(key)
      segments.push(x,.001,z,b.x,.001,b.z)
     }
     return Math.hypot(x-b.x,z-b.z)
    }))
    shortest=Math.min(shortest,length)
    if(length<minMesh-1e-8)count++
   }
   info.style.color=count?'#a23e18':'#345573'
   info.textContent='4절점 사각형 '+Object.keys(r.plates).length+'개 · 최단 변 '+shortest.toFixed(digits())+' m'+(count?' · 주의: 경계·접합부 분할 등으로 최소 목표 미만 '+count+'개':'')
  }
  group.traverse(o=>{o.geometry?.dispose();o.material?.dispose()})
  group.clear();box.querySelectorAll('span').forEach(e=>e.remove())
  legend.replaceChildren();surface=points=wire=null
  const l=d.levels,loop=d.loop||d.loops[0]
  columnReadout(isPressure?r.springs:null)
  if(isPressure)pressure(r)
  else{
   solids(loop,l.bottom-l.top,l.top-l.bottom,0x91b4d0,d.loops?.slice(1))
   for(const p of d.columns||Object.values(d.posts)){
    const h=p.h??l.height
    solids(p.loop||p.outline,0,h,0xb1c8d8)
    if(l.grout)solids(p.loop||p.outline,h,l.grout,0xe8b259)
   }
   for(const g of Object.values(d.girders))solids(g.loop||g.outline,g.loop?g.bottom:g.bottom-l.top,g.depth??g.top-g.bottom,0x4db4aa)
   for(const [x,z] of d.anchors||[]){
    const t=l.top-l.bottom
    const g=new T.CylinderGeometry(.035,.035,t*1.4+.1,16).translate(x,(.1-t*1.4)/2,z)
    group.add(new T.Mesh(g,new T.MeshStandardMaterial({color:0xe18c22})))
   }
   if(d.frame)for(const [a,b] of d.frame)group.add(new T.Line(new T.BufferGeometry().setFromPoints([a,b].map(v=>new T.Vector3(...v))),new T.LineBasicMaterial({color:0x1d486b})))
   if(l.showLevels!=='off'){
    const x=Math.max(...loop.map(v=>v[0])),z=Math.max(...loop.map(v=>v[1]))
    for(const [name,v,k] of [['TOG',l.tog,0],['GL',l.ground,z],['GWL',l.water,z/2]]){
     if(!Number.isFinite(v)||name==='GWL'&&l.showWater==='off')continue
     if(name!=='TOG'){
      const plane=new T.PlaneGeometry(x*1.08,z*1.08).rotateX(-Math.PI/2).translate(x/2,v-l.top,z/2)
      group.add(new T.Mesh(plane,new T.MeshBasicMaterial({color:name==='GL'?0xbc9763:0x078fd2,side:T.DoubleSide,transparent:true,opacity:.12,depthWrite:false})))
     }
     label(name+' '+v.toFixed(digits()),name==='GWL'?0:x,v-l.top,k)
    }
   }
  }
  const bounds=new T.Box3()
  for(const o of group.children)if(!o.material.transparent)bounds.expandByObject(o)
  const previousCenter=center.clone()
  bounds.getCenter(center);span=bounds.getSize(new T.Vector3()).length()
  if(r){
   const g=new T.BufferGeometry().setFromPoints(r.springs.map(n=>new T.Vector3(n.x,.002,n.z)))
   points=new T.Points(g,new T.PointsMaterial({color:0x102039,size:4,sizeAttenuation:false}))
   const lines=new T.BufferGeometry()
   lines.setAttribute('position',new T.Float32BufferAttribute(segments,3))
   wire=new T.LineSegments(lines,new T.LineBasicMaterial({color:0x243b56}))
   group.add(points,wire)
  }
  dots()
  if(lastMode!==isPressure||!center.equals(previousCenter))fit(isPressure)
  else resize()
  lastMode=isPressure
 }
 function dots(){
  if(points)points.visible=document.getElementById('dots').checked
  if(wire)wire.visible=document.getElementById('meshEdges').checked
  paint()
 }
 document.getElementById('meshEdges').onchange=dots
 document.getElementById('dots').onchange=dots
 canvas.onpointerdown=e=>down=[e.clientX,e.clientY]
 canvas.onclick=e=>{
  if(!surface||!down||Math.hypot(e.clientX-down[0],e.clientY-down[1])>4)return
  const b=canvas.getBoundingClientRect(),ray=new T.Raycaster()
  ray.setFromCamera({x:2*(e.clientX-b.left)/b.width-1,y:1-2*(e.clientY-b.top)/b.height},camera)
  const hit=ray.intersectObject(surface)[0]
  if(hit&&typeof inspectPlate==='function')inspectPlate(ids[3*hit.faceIndex])
 }
 return {show,fit,turn(){camera.position.sub(controls.target).applyAxisAngle(camera.up,Math.PI/6).add(controls.target);controls.update()},
  scale(f){if(!f)return fit(lastMode);camera.zoom=T.MathUtils.clamp(camera.zoom*f,.2,50);resize()}}
}
let liveView
function live(){return liveView??=makeScene()}
document.getElementById('fit3d').onclick=()=>live().fit()
document.getElementById('top3d').onclick=()=>live().fit(true)

// Group actual nodes only. Never sample across openings or average adjacent columns.
function columnReadout(nodes){
 let panel=document.getElementById('columnPressure')
 const prev=panel?.querySelector('select')?.value
 if(panel)panel.remove()
 if(!nodes)return
 const groups=new Map()
 for(const n of nodes){
  const key=Number(n.x.toFixed(8))
  if(!groups.has(key))groups.set(key,[])
  groups.get(key).push(n)
 }
 panel=document.createElement('section')
 panel.id='columnPressure'
 panel.innerHTML='<label>Z 방향 절점 비교 · X (m) <select></select></label><p></p><details><summary>절점별 접지압 보기</summary><div class="scroll"><table></table></div></details>'
 document.getElementById('scaleBar').after(panel)
 const select=panel.querySelector('select')
 const xs=[...groups.keys()].sort((a,b)=>a-b)
 for(const x of xs)select.add(new Option(x.toFixed(Math.max(4,digits()))+' ('+groups.get(x).length+'점)',x))
 select.value=prev!==undefined&&groups.has(+prev)?prev:xs.reduce((best,x)=>groups.get(x).length>groups.get(best).length?x:best)
 select.onchange=()=>{
  const row=groups.get(+select.value).sort((a,b)=>a.z-b.z)
  const values=row.map(n=>n.pressure_kPa)
  const lo=Math.min(...values),hi=Math.max(...values)
  const f=v=>v.toFixed(digits())
  const diff=hi-lo
  panel.querySelector('p').textContent='최소 '+f(lo)+' · 최대 '+f(hi)+' kPa · '+(row.length<2?'비교할 절점 부족':'차이 '+(diff>0&&+f(diff)===0?diff.toExponential(2):f(diff))+' kPa')
  const table=panel.querySelector('table')
  table.innerHTML='<tr><th>Node</th><th>Z (m)</th><th>q (kPa)</th><th>침하 (mm)</th></tr>'
  for(const n of row){
   const tr=table.insertRow()
   for(const value of [n.node,f(n.z),f(n.pressure_kPa),f(n.settlement_mm)])tr.insertCell().textContent=value
  }
 }
 select.onchange()
}
