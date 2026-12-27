"""Offline regression tests using the UI3 editor functions in an installed lan.py."""
import ast,json,subprocess,sys
from pathlib import Path
import admin_layout_lan as patch
raw=Path(sys.argv[1]).read_bytes()
s=patch.build(raw).decode() if patch.MARK.encode() not in raw else raw.decode()
vars={}
for x in ast.parse(s).body:
    if isinstance(x,ast.Assign) and getattr(x.targets[0],'id',None) in ('TABS_JS','NVT3_CHANGES'):
        vars[x.targets[0].id]=ast.literal_eval(x.value)
js=vars['TABS_JS']
for a,b in vars['NVT3_CHANGES']:js=js.replace(a,b)
def block(x,y):return js[js.index(x):js.index(y,js.index(x))]
core=block('function clash21','function fits21')+block('function fits21','}')+'}'
core+=block('function gridValid21','function base21')+block('function rect21','function widget21')+block('function change21','function step21')
test=r"""
const assert=require('node:assert/strict'),handlers={};
var window={PointerEvent:PTR,addEventListener(){}},document={addEventListener(k,f){handlers[k]=f}};
var native21=['pv','cards'],names21={pv:'PV',cards:'Devices'},drag21=null,preview21=false,editing=false,history21=[],redo21=[],selection21=0;
var board={clientWidth:960,clientHeight:640,getBoundingClientRect:()=>({left:0,top:0,width:960,height:640})};
var mask={id:'mask21_0',parentNode:board,style:{},classList:{toggle(){}},firstChild:{},setPointerCapture(){}};
function $(k){return board}
function select21(i){selection21=i}
function redraw21(){}
function msg(){}
function reset(){work21=[item21('pv',0,0,12,8),item21('cards',24,0,24,32)];history21=[]}
var work21;reset()
"""
events=r"""
function simulate(method){
 var resize=false;
 const touch=method==='touch';
 function emit(what,x,y,id=1){
  const t={closest:s=>s==='.mask21'?mask:resize?{}:null};
  const e={target:t,clientX:x,clientY:y,button:0,stopImmediatePropagation(){}};
  if(method==='pointer')e.pointerId=id;
  if(touch)e.changedTouches=[{identifier:id,clientX:x,clientY:y}];
  handlers[method+what](e)
 }
 var start=touch?'start':'down',end=touch?'end':'up';
 reset();emit(start,30,30);emit('move',110,130);emit(end,110,130);
 assert.equal(work21[0].x,4);assert.equal(work21[0].y,5);
 resize=true;emit(start,310,250);emit('move',390,290);emit(end,390,290);
 assert.equal(work21[0].w,16);assert.equal(work21[0].h,10);
 emit(start,390,290);emit(end,760,290);assert.equal(work21[0].w,16);
 emit(start,390,290);emit(end,5,5);assert.equal(work21[0].w,6);assert.equal(work21[0].h,4);
 resize=false;emit(start,110,130);emit(end,600,100);
 assert.equal(work21[0].x,24);assert.equal(work21[1].x,4);
 assert.equal(history21.length,4);
 reset();emit(start,20,20);emit('move',100,60);handlers.keydown({key:'Escape'});assert.equal(work21[0].x,0);
 assert.equal(adminDrag34,null);
 console.log(method,'move/resize/bounds/swap/cancel OK')
}
"""
for ptr,methods in [('true',['pointer']),('false',['mouse','touch'])]:
    script=test.replace('PTR',ptr)+core+patch.JS+events+json.dumps(methods)+'.forEach(simulate);'
    subprocess.run(['node'],input=script.encode(),check=True)
