const groups = [
 ['기초 형상 · m',{X:['폭 X',4],Z:['길이 Z',4],thickness:['두께',.6],height:['기둥 높이',3],minMesh:['최소 목표 크기 ≥ 0.2',.2],mesh:['목표 요소 크기',.25]}],
 ['지반',{ks:['지반반력계수 kN/m³',30000],allowable:['허용지내력 kPa',25]}],
 ['기둥 상단별 하중',{FY:['FY ↓ 음수 · kN',-100],FX:['FX · kN',0],MZ:['MZ · kN·m',120]}]
]
let report, previous
$('pairs').innerHTML=[1,2,3,4].map(i=>'<label><input type="checkbox" value="'+i+'">C'+i+'–C'+(i%4+1)+'</label>').join('')
const pairs=[...$('pairs').querySelectorAll('input')]
$('pairs').oninput=()=>{$('links').value=pairs.filter(c=>c.checked).map(c=>c.value).join('')}
function reset(values){
 const n=$('preset').selectedIndex
 $('fields').innerHTML=groups.map(([title,fields])=>'<h4>'+title+'</h4>'+Object.entries(fields).map(([key,[name,value]])=>
 '<label>'+name+'<input required type="number" step="any" id="'+key+'" value="'+value+'"></label>').join('')).join('')
 $('MZ').value=n===1?120:0
 if(n>=2){$('FY').value=-25;$('FX').value=10;$('mesh').value=.5}
 $('note').textContent=n===2?'4개 기둥에 각각 적용 · 판 E = 3×10⁷ kPa':'강체 근사 검증용 · 판 E = 3×10¹⁰ kPa'
 if(values) for(const key of keys) $(key).value=values[key]
 for(const [k,v] of Object.entries(defaults)) $(k).value=values?.[k]??v
 if(n>=3 && !values){
  for(const [k,v] of Object.entries({footprint:'ring',pedestal:'octagon',pw:.5,soilHeight:.8,tog:1,grout:.05,weight:'on'}))$(k).value=v
 }
 if(n===4 && !values){$("ties").value="custom";$("links").value="123";$("tieOffset").value=.2}
 for(const c of pairs)c.checked=$('links').value.includes(c.value)
 if(values && !values.pedestal)$('pedestal').value='default'
 if(values && values.tog==null)$('tog').value=values.height
 previous=null
 run()
}
function invalidate(){
 $('showForces').disabled=true
 syncShapes()
 preview(false)
 $('output').hidden=true
 $('strip').textContent=''
 $('save').disabled=true
 $('status').textContent='입력 변경 · 다시 해석하세요'
}
async function run(){
 invalidate()
 $('status').textContent='해석 중…'
 const params=readParams()
 const controls=[...$('inputs').elements]
 controls.forEach(el=>el.disabled=true)
 try{
  const response=await fetch('api/v1/analyze',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(params)})
  const data=await response.json()
  if(!response.ok)throw Error(data.error)
  selectedPlate=null
  report={params,...data}
  displayReport()

  previous=data.result.summary.max_kPa
  render()
  results()
  preview(true)
  $('output').hidden=false
  plastic()
  $('status').textContent='● 해석 완료　Service · Y ↑'
 }catch(e){report=null;$('status').textContent='해석 실패 · '+e.message}
 finally{controls.forEach(el=>el.disabled=false);$('save').disabled=!report}
}
function render(){
 const {springs,plates}=report.result
 const m=$('metric').selectedIndex
 const cols=m<2?['Node','X (m)','Z (m)','접지압 (kPa)','침하 (mm)','Ry (kN)']:['Plate','Mx','My','Mxy','Qx','Qy']
 const rows=m<2?springs.map(s=>[s.node,s.x,s.z,s.pressure_kPa,s.settlement_mm,s.reaction_kN[1]]):Object.entries(plates).map(([k,p])=>[k,...p.moment,...p.shear])
 $('grid').innerHTML='<thead><tr>'+cols.map(c=>'<th>'+c+'</th>').join('')+'</tr></thead><tbody>'+rows.map(([key,...vals])=>'<tr><td>'+key+'</td>'+vals.map(v=>'<td>'+v.toFixed(digits())+'</td>').join('')+'</tr>').join('')+'</tbody>'
 draw()
}
$('metric').onchange=render
$('inputs').onsubmit=e=>{e.preventDefault();run()}
$('inputs').oninput=e=>{const k=e.target.id
 if(k==='file')return
 if(k==='height')$('tog').value=+$('ground').value-Number($('soilHeight').value)+Number($('height').value)+Number($('grout').value)
 if(k==='connection'&&$('connection').value==='H')$('pedestal').value='default'
 if(k==='pedestal'&&$('pedestal').value!=='default')$('connection').value='point'
 invalidate()}
function syncShapes(){
 $('tiePanel').hidden=$('preset').selectedIndex<2
 $('tieEditor').hidden=$('ties').value!=='custom'
 const f=$('footprint').value,p=$('pedestal').value
 $('ringFields').hidden=f!=='ring'
 $('outlineFields').hidden=f!=='polygon'
 $('pedDims').hidden=['default','polygon'].includes(p)
 $('depthLabel').hidden=p!=='rectangle'
 $('pedProfile').hidden=p!=='polygon'
 $('pedNote').hidden=p==='default'
 $('widthLabel').textContent=p==='rectangle'?'폭 X m':'외접 지름 m'
 $('height').value=Number((+$('tog').value-$('grout').value-$('ground').value+Number($('soilHeight').value)).toFixed(8))
 const round=f==='circle'||f==='ring'
 $('X').parentElement.firstChild.nodeValue=round?'외경':'폭 X'
 $('Z').parentElement.hidden=round
 if(round) $('Z').value=$('X').value
}
const keys=groups.flatMap(([,fields])=>Object.keys(fields))
const schema='3d-analysis/v1'
const units={length:'m',force:'kN',vertical:'+Y',pressure:'kPa'}
function readParams(){
 const params={layout:$('preset').selectedIndex>=2?'frame':'single'}
 for(const key of keys) params[key]=$(key).valueAsNumber
 for(const k of ['footprint','pedestal','boundary','profile','ties','links','weight','showWater','showLevels']) params[k]=$(k).value
 for(const k of ['tieWidth','tieDepth','tieOffset','inner','pw','pd','ground','water','soilHeight','tog','grout','gammaC','gammaG','gammaS']) params[k]=$(k).valueAsNumber
 return {...params,spring:$('spring').value,anchor:$('anchor').valueAsNumber,material:$('material').value,connection:$('connection').value}
}
function download(name,data){
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([JSON.stringify({schema,units,...data},null,2)],{type:'application/json'}))
 a.download='3D-Analysis-'+name+'.json'
 a.click()
 setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
$('preset').onchange=()=>reset()
$('save').onclick=()=>download('report',report)
$('draft').onclick=()=>{
 if($('inputs').reportValidity()) download('input',{params:readParams()})
}
$('load').onclick=()=>$('file').click()
$('file').onchange=async()=>{
 const file=$('file').files[0]
 if(!file) return
 $('file').value=''
 try{
  if(file.size>10000000) throw Error()
  const data=JSON.parse(await file.text())
  const p=data.params
  if(p&&p.minMesh===undefined)p.minMesh=.2
  if(data.schema!==schema || Object.entries(units).some(([k,v])=>data.units[k]!==v)
    || !['single','frame'].includes(p.layout) || keys.some(k=>!Number.isFinite(p[k]))
    || Object.keys(p).some(k=>![...keys,"layout",...Object.keys(defaults)].includes(k))
    || !["steel","default","concrete"].includes(p.material??"default") || !Number.isFinite(p.anchor??0) || !["point","H"].includes(p.connection??"point") || !["compression","both","tension"].includes(p.spring??"compression")) throw Error()
  $('preset').selectedIndex=p.layout==='frame'?(p.ties==='custom'?4:p.footprint==='ring'?3:2):p.MZ===0?0:1
  reset(p)
 }catch{
  $('status').textContent='파일 오류 · 3D Analysis v1 입력 또는 결과 JSON을 확인하세요.'
 }
}
reset()

function currentResults(){return report.result}
$('digits').onchange=()=>{
 if(!$('output').hidden){displayReport();render();results();plastic()}
 redraw()
}
function displayReport(){
 const data=report,params=data.params,s=data.result.summary
  $('cards').innerHTML=[['최대 접지압 · kPa',s.max_kPa],['접촉률 · %',s.contact_pct],['최대 침하 · mm',s.max_settlement_mm],['연직반력 · kN',s.reaction_kN+s.fixed_vertical_kN]].map(([label,v])=>'<div>'+label+'<strong>'+v.toFixed(digits())+'</strong></div>').join('')
  $('check').textContent=s.max_kPa<=params.allowable?'허용지내력 이내':'허용지내력 초과'
  if(params.spring==='tension'||!s.contact_m2) $('check').textContent='압축 접촉 없음 · 지내력 판정 제외'
  $('check').style.color=s.max_kPa<=params.allowable?'#00796f':'#ba4022'
  $('detail').textContent='최소 접지압 '+s.min_kPa.toFixed(digits())+' kPa　접촉 '+s.contact_m2.toFixed(digits())+' m²　들림 '+s.uplift_m2.toFixed(digits())+' m²'+(previous==null?'':'　직전 대비 최대 접지압 변화 '+(s.max_kPa-previous).toFixed(digits())+' kPa')
  const w=data.model.foundation_options.weights
  const extra=Object.values(w).reduce((a,b)=>a+b,0)
  $('weights').textContent='자중 kN · 기초판 '+w.slab.toFixed(digits())+' / 페데스탈 '+w.pedestal.toFixed(digits())+' / 토사 '+w.soil.toFixed(digits())+' / 그라우트 '+w.grout.toFixed(digits())+' / 연결보 '+(w.girder||0).toFixed(digits())+' · 합계 '+extra.toFixed(digits())
  const applied=extra-params.FY*(params.layout==='single'?1:4)
  const total=s.reaction_kN+s.fixed_vertical_kN
  const error=Math.abs(applied-total)
  $('balance').textContent='연직 평형 '+(error<=1e-6*Math.max(1,Math.abs(applied))?'일치':'확인 필요')+
   ' · 하중 '+applied.toFixed(digits())+' kN · 총 반력 '+total.toFixed(digits())+' kN · 오차 '+error.toExponential(2)+' kN'
}
