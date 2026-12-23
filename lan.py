"""Optional LAN dashboard sharing the existing NVT HTTP listener."""
import mq_house
import asyncio
import base64
import hmac
import io
import json
import os
from pathlib import Path
import re
import sys
import time
from aiohttp import ClientError, web, ClientSession, ClientTimeout, DummyCookieJar, WSMsgType
from dashboard import CLOUD

ROOT=Path('/opt/nvt')
SESSION=Path('/var/lib/nvt/lan-session.json')


def page(html):
    def replace(start,end,value):
        nonlocal html
        a=html.index(start)
        html=html[:a]+value+html[html.index(end,a):]
    replace('function pair(){','function sample(){',"""var reason12='TX3 · Chưa ghép Gateway';
function pair(){
 disconnectMQ();nvtLocal=true;paired=false;state={};lastOK=0;render();
 $('badge').hidden=false;$('badge').textContent=reason12;
 $('badge').onclick=function(){location.reload()}
}
""")
    replace('function setupSolar(){','var nvtLocal=',"""function setupSolar(){msg('Cấu hình trên TX3 bằng SSH · sudo python3 lan.py mq')}
""")
    replace('function connectMQ(){','function updateSolar(){', '''function connectMQ(){
 if(demo||!state.solarEnabled||document.hidden||mqSocket||Date.now()<retryAt||!mqSet.length)return;
 var x=mqSocket=new XMLHttpRequest();mqSince=Date.now();x.close=function(){x.abort()};
 x.open('GET','/lan/solar');x.setRequestHeader('X-MQ','1');x.timeout=4000;
 x.onloadend=function(){
  if(mqSocket!==x)return;
  mqSocket=null;retryAt=Date.now()+1000;
  if(x.status!==200){mqNote='TX3 · Mất kết nối MQ';return}
  var s=JSON.parse(x.responseText),now=Date.now();mqNote=s.note;mqRows={};lastMQ=0;checkDay();
  s.rows.forEach(function(r){
   if(mqSet.indexOf(r.id)<0)return;
   var v=r.payload;if(v.limmiter_power==null)v.limmiter_power=v.limiter_power;
   if(v.limmiter_today==null)v.limmiter_today=v.limiter_today;
   lastMQ=Math.max(lastMQ,now-r.age);mqRows[r.id]={time:now-r.age,v:v};
   var daily=mqDaily[r.id]||(mqDaily[r.id]={});
   ['today_kwh','energy_today','limmiter_today'].forEach(function(k){if(typeof v[k]==='number'&&v[k]>=0)daily[k]=k==='limmiter_today'?Math.max(daily[k]||0,v[k]):v[k]})
  });
  if(lastMQ-cacheStamp>8000){cacheStamp=lastMQ;try{localStorage.setItem('solarDay',JSON.stringify({tag:dayTag,values:mqDaily}))}catch(e){}}
  state.solar=calculateSolar(mqSet,mqRows,mqDaily,now);solar();mqFeedback()
 };x.send()
}
''')
    html=html.replace(",'/'+path);if(job)",",'/lan/'+path);if(job)")
    html=html.replace("if(nvtLocal)return pair()", "if(nvtLocal)return location.reload()")
    html=html.replace("function send(d,c,value){","function send(d,c,value){if(!state.lanControl)return msg('Điều khiển đang tắt trên HTTP');")
    html=html.replace("b.disabled=!!test||demo||!a", "b.disabled=!state.lanControl||!!test||demo||!a")
    html=html.replace("b.textContent=test||demo?", "b.textContent=!state.lanControl?'Chỉ xem':test||demo?")
    html=html.replace('v1.0.1 · Camera','v2.3.0 · Camera')
    html=html.replace('</style>','''
#cards button[data-a],#openGate{touch-action:manipulation}
#cards button[data-a]:active,#openGate:active{transform:scale(.94);filter:brightness(1.45)}
#cards button.wait5{opacity:1;box-shadow:inset 0 0 0 2px #ffcb68;color:#ffda87}
</style>''',1)
    html=html.replace('function send(d,c,value){','''var pending5={},audio5,refreshTimer5;
function tap5(){
 try{if(navigator.vibrate&&navigator.vibrate(22))return}catch(e){}
 try{
  var a=audio5||(audio5=new (window.AudioContext||window.webkitAudioContext)());
  if(a.state==='suspended')a.resume().catch(function(){});
  var o=a.createOscillator(),gain=a.createGain(),t=a.currentTime;
  o.frequency.value=980;gain.gain.setValueAtTime(.09,t);
  gain.gain.exponentialRampToValueAtTime(.0001,t+.06);
  o.connect(gain);gain.connect(a.destination);o.start(t);o.stop(t+.065)
 }catch(e){}
}
function refresh5(){
 clearTimeout(refreshTimer5);
 if(document.hidden||asleep6)return;
 if(current6){refreshTimer5=setTimeout(refresh5,180);return}
 poll()
}
function finish5(id,p,error){
 if(pending5[id]!==p)return;
 clearTimeout(p.timer);delete pending5[id];delete lock[id];
 if(error){render();msg('Chưa xác nhận lệnh. Kiểm tra thiết bị.');refresh5()}
}
function confirm5(){
 (state.devices||[]).forEach(function(d){
  if(!ready(d))return;
  d.caps.forEach(function(c){
   var id=chan(d,c),p=pending5[id];
   if(p&&p.sent&&c.value===p.target)finish5(id,p,false)
  })
 })
}
function send(d,c,value){''')
    html=html.replace('state=s;updateSolar();','state=s;confirm5();updateSolar();')
    html=html.replace('function btn(v,label,cl,disabled){actions.push',"""function btn(v,label,cl,disabled){
 if(pending5[id]){cl+=' wait5';label=pending5[id].target?'… Bật':'… Tắt'}
 actions.push""")
    html=html.replace("if(g){\n  lock[id]=Infinity", "tap5();if(g){\n  lock[id]=Infinity")
    replace(" lock[id]=Date.now()+(c.type==='enum'","\n}", """ var p=null;
 if(c.type==='bool'){
  p=pending5[id]={target:value};lock[id]=Infinity;
  p.timer=setTimeout(function(){finish5(id,p,true)},8000)
 }else{
  lock[id]=Date.now()+450;
  setTimeout(function(){if(lock[id]<=Date.now()){delete lock[id];render()}},460)
 }
 render();
 api('command',{platform:d.platform,deviceId:d.id,capability:c.id,value:value,gate:g}).then(function(){
  if(p)p.sent=true;
  refresh5();
  if(p)[650,1600,3200,6000].forEach(function(ms){setTimeout(function(){if(pending5[id]===p)refresh5()},ms)})
 },function(){if(p)finish5(id,p,true);else msg('Chưa xác nhận lệnh. Kiểm tra thiết bị trước khi thử lại.')})""")

    # Commands sent from other clients have no local tap to trigger refresh5.
    # Reuse the normal poll guard and leave retry scheduling to the error path.
    html=html.replace('setInterval(poll,15000);', """
function externalState6(){
 if(!lastOK||current6||document.hidden||asleep6||nvtLocal||demo)return;
 poll()
}
setInterval(externalState6,2000);
window.addEventListener('focus',externalState6);
""")
    if 'function externalState6()' not in html:
        raise ValueError('Không tìm thấy lịch cập nhật trạng thái Dashboard')
    html=html.replace('layout();weather();forecast();if(demo)', 'layout();render();weather();forecast();if(demo)')
    if "'/lan/'+path" not in html or 'nvtNext' not in html or 'id=code ' in html:
        raise ValueError('Dashboard không tương thích')
    html=html.replace("'● Mất kết nối'", "(nvtLocal?reason12:'● Mất kết nối')")
    html=html.replace("if(x.status===401){paired=false;", """if(x.status===401){
 var denied={};try{denied=JSON.parse(x.responseText)}catch(ignore){}
 reason12=denied.error==='ip'?'IP '+denied.ip+' chưa được cấp quyền':denied.error==='unpaired'?'TX3 · Chưa ghép Gateway':'Phiên Gateway hết hạn · Kiểm tra Admin';
 paired=false;""")
    html=html.replace("function btn(v,label,cl,disabled){","function btn(v,label,cl,disabled){if(!demo&&!state.lanControl)disabled=true;")
    html=html.replace("Điều khiển đang tắt trên HTTP","Thiết bị này chỉ được xem")
    html=html.replace("$('badge').hidden=!demo&&!!lastOK;", "$('badge').hidden=!demo&&!!lastOK&&!!state.lanControl;")
    html=html.replace("reason12:'● Mất kết nối'):''", "reason12:'● Mất kết nối'):(!state.lanControl?'Chỉ xem':'')")
    html=html.replace("$('logout').onclick=function(){api('logout',{}).then(function(){location.reload()})};", "$('logout').hidden=true;$('sync').disabled=!state.lanControl;")
    html=html.replace("function prefsCall7(action){","function prefsCall7(action){if(!demo&&!state.lanControl&&action!=='read')return Promise.reject('readonly');")
    html=html.replace("Cấu hình trên TX3 bằng SSH · sudo python3 lan.py mq","Mở Admin → Gateway và MQ Solar")
    if "denied.error==='ip'" not in html or "api('logout'" in html:
        raise ValueError('Dashboard không tương thích với phân quyền')
    return tab_page(html)


def tab_page(html):
    html=html.replace('</style>',"""#nav20{position:absolute;bottom:4px;left:10px;right:10px;overflow-x:auto;white-space:nowrap;-webkit-overflow-scrolling:touch;padding:2px 0}
#nav20 button{min-height:44px;min-width:108px;margin:0 6px 0 0;padding:8px 18px}
#nav20 button[aria-pressed=true]{background:#74ead5;color:#092831;font-weight:700}
.row20{padding:12px 0;border-bottom:1px solid #83b7c044;display:flex;flex-wrap:wrap;align-items:center}
.row20 input,.row20 select,.row20 button{margin:3px;min-height:44px;width:auto;max-width:98%}
.row20 select{font:inherit;background:#163448;color:white;padding:7px;border:1px solid #436372;border-radius:9px}
.row20 input{max-width:175px}
.notices23{width:100%;height:100%;text-align:left;padding:8px;overflow:auto}
.notices23 b{color:#ffda9c}.notices23 p{border-top:1px solid #ffffff26;padding:8px 0;margin:0;font-size:14px}
.pick23{font:inherit;padding:10px;border-radius:10px;color:white;background:#18364e}.quick23{width:95%;white-space:normal;font-size:inherit;min-height:46px}
#tools21{position:fixed;top:1px;left:0;right:0;background:#092031;z-index:3;white-space:nowrap;overflow-x:auto;padding:3px;-webkit-overflow-scrolling:touch}
#tools21 button,#lib21 button,#devices21 button{padding:8px 11px;margin:1px 3px;min-height:42px}
#save21{background:#77ead2;color:#092334}
#remove21{color:#ffb399}
#fields21 label{display:block;margin:12px 0}
#fields21 input{width:100%;height:38px;display:block}
#fields21 b{color:#77ead2;overflow-wrap:break-word}
body.edit21 #nav20,body.edit21 header{pointer-events:none;visibility:hidden}
body.edit21 #board>*:not(.mask21){pointer-events:none}
body.edit21:not(.preview21) #board{background-image:linear-gradient(90deg,#a0f6ff30 1px,transparent 1px),linear-gradient(#a0f6ff30 1px,transparent 1px);background-size:4.166667% 6.25%}
body.edit21[data-ipad=yes] #tools21{top:20px}
#board .mask21{position:absolute;z-index:2;border:2px dashed #a8dcedaa;background:#12273722;touch-action:none;cursor:move;border-radius:12px;user-select:none;-webkit-user-select:none;-webkit-touch-callout:none}
.mask21 span,.mask21 b{position:absolute;top:0;left:0;padding:6px 10px;border-radius:8px;background:#17364e;color:white;font-size:14px}
.mask21 b{left:auto;top:auto;bottom:0;right:0;font-size:22px;cursor:nwse-resize;padding:8px 13px}
#board .chosen21{border:2px solid #77ead2;z-index:3}
.chosen21 b,.chosen21 span{background:#77ead2;color:#071923}
#board .bad21{border-color:#ff8860;background:#ff603555}
#board .style21{border-radius:var(--radius21)!important;opacity:var(--alpha21);background-color:var(--color21)!important;font-size:var(--font21);overflow:auto}
#board .extra21{position:absolute;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;white-space:pre-line;overflow-wrap:break-word;word-break:break-word;padding:6px}
.extra21 article{width:100%;min-height:100%;overflow:auto}
.extra21 canvas{height:62%;width:96%;margin-top:6px}
#board #cards.style21{overflow:auto}
body.edit21 #board{isolation:isolate}

</style>""",1)
    for old,new in [
        ("if(editing||!ready(d)||value", "if((work21&&pop!=='cam')||editing||!ready(d)||value"),
        ("$('cards').onclick=function(e){var b=", "singles21(list);$('cards').onclick=function(e){if(work21)return;var b="),
        ("function layout(){","function layout(){clear21();"),

        ('<button id=smart8>', '<button id=design21>Chỉnh trang hiện tại</button><button id=edit20>Tab Dashboard</button><button id=smart8>'),
        ("$('smart8').onclick=", "$('design21').onclick=start21;$('edit20').onclick=function(){editor20()};$('smart8').onclick="),
        ("function begin(){","function begin(){go20(0);if(home21)return start21();"),
        ("split5(cfg.face);","place20();split5(cfg.face);"),
        ("!match8(k,ex8.filter)","!match8(k,current20()?current20().filter:ex8.filter)"),
        ("Math.min(cfg.cols,cfg.widths[k]||1)","Math.min((current20()||activeGrid21())?cols20:cfg.cols,cfg.widths[k]||1)"),
        ("$('cam').hidden||cfg.standbyOnly||cfg.mode==='calendar'", "$('cam').hidden||(!live20()&&(cfg.standbyOnly||cfg.mode==='calendar'))"),
        ('layout();render();weather();forecast();if(demo)', TABS_JS+'\nlayout();render();weather();forecast();if(demo)')]:
        if old not in html:
            raise ValueError('Dashboard thiếu thành phần tab '+old)
        html=html.replace(old,new,1)
    return html


TABS_JS=r"""var pages20=[],active20=0,scroll20=[],draft20,undo20=null,last20=Date.now(),cols20=1;
var home21=null,work21=null,selection21=0,history21=[],redo21=[],preview21=false,drag21=null;
var names21={quick:'Ngữ cảnh nhanh',notices:'Trung tâm thông báo',pv:'MQ Solar',calendar:'Lịch âm dương',weather:'Thời tiết',cam:'Camera cổng',cards:'Nhóm thiết bị',clock:'Đồng hồ',analog:'Đồng hồ kim',photo:'Ảnh cá nhân',note:'Văn bản',health:'Trạng thái TX3',chart:'Công suất 24 giờ',device:'Công tắc'};
var native21=['pv','calendar','weather','cam','cards'];
function activeGrid21(){return editing?null:work21||(active20?current20().grid:home21)}
function clash21(a,b){return a.x<b.x+b.w&&b.x<a.x+a.w&&a.y<b.y+b.h&&b.y<a.y+a.h}
function fits21(a){return a.x>=0&&a.y>=0&&a.w>=4&&a.h>=2&&a.x+a.w<=24&&a.y+a.h<=16}
var busy23=false;
function choices23(){
 var map=Object.create(null);
 devices().forEach(function(d){
  if(cfg.hidden[key(d)])return;
  d.caps.forEach(function(c){
   var k=chan(d,c),title=(cfg.names[key(d)]||d.name)+' · '+(cfg.names[k]||c.name||c.id);
   if(c.type!=='bool'||gate(d,c)||cfg.roller===k||cfg.extras8.omit[k]||c.can22===false||/cổng|cửa|khóa|khoá|gate|door|lock|roller/i.test(title+' '+d.name))return;
   map[k]={d:d,c:c,title:title}
  })
 });return map
}
function quickForm23(t,edit){
 var map=choices23(),sel=t.ref?JSON.parse(t.ref):[];
 modal('quick23','<div class=row><h2>Ngữ cảnh nhanh</h2><button id=ok23 class=good>Lưu</button><button onclick="closeBox()">Hủy</button></div><input id=name23 maxlength=60 placeholder="Tên nút, ví dụ Đi ngủ"><p>Chọn tối đa 6 công tắc an toàn. Lệnh chạy ngay theo thứ tự hiển thị, có xác nhận khi bấm.</p><div id=pick23></div>');
 $('name23').value=t.text;
 var rows=[];
 Object.keys(map).forEach(function(k){
  var row=make21($('pick23'),'label','row',map[k].title),s=make21(row,'select','pick23');
  s.add(new Option('Bỏ qua',''));s.add(new Option('Bật','1'));s.add(new Option('Tắt','0'));
  sel.forEach(function(a){if(a[0]===k)s.value=a[1]?'1':'0'});rows.push([k,s])
 });
 if(!rows.length)make21($('pick23'),'p','','Chưa có kênh phù hợp. Kiểm tra quyền và kết nối Gateway.');
 $('ok23').onclick=function(){
  var a=rows.filter(function(r){return r[1].value!==''}).map(function(r){return [r[0],r[1].value==='1']});
  if(!a.length||a.length>6||!$('name23').value.trim()||JSON.stringify(a).length>2048)return msg('Nhập tên và chọn từ 1 đến 6 kênh.');
  var next=copy21(t);next.text=$('name23').value.trim();next.ref=JSON.stringify(a);closeBox();
  if(edit){var grid=copy21(work21);grid[selection21]=next;change21(grid,selection21)}else add21(next)
 }
}
function validQuick23(text){
 try{var a=JSON.parse(text);return a.length<=6&&a.length>0&&a.every(function(v){return Array.isArray(v)&&v.length===2&&typeof v[0]==='string'&&typeof v[1]==='boolean'})}catch(e){return false}
}
function runQuick23(t){
 if(work21||busy23||window.top!==window.self||!state.lanControl)return msg('Chưa thể chạy ngữ cảnh trên màn hình này.');
 var list=JSON.parse(t.ref),sent=0;
 function get(a){
  var m=choices23()[a[0]];
  if(!m||!ready(m.d)||typeof m.c.value!=='boolean'||!state.lanControl)throw Error();
  return m
 }
 try{if(!confirm(t.text+'?\n'+list.map(function(a){return (a[1]?'Bật ':'Tắt ')+get(a).title}).join('\n')))return}catch(e){return msg('Kiểm tra quyền hoặc thiết bị đang ngoại tuyến.')}
 busy23=true;
 list.reduce(function(chain,a){return chain.then(function(){
  var m=get(a);if(m.c.value===a[1])return;
  return api('command',{platform:m.d.platform,deviceId:m.d.id,capability:m.c.id,value:a[1],gate:false}).then(function(){sent++})
 })},Promise.resolve()).then(function(){msg('Đã gửi '+sent+' lệnh. Đang đọc lại trạng thái.')},function(){msg('Dừng sau '+sent+' lệnh. Kiểm tra thiết bị.')}).then(function(){busy23=false;refresh5()})
}
function notices23(e,h){
 if(!h){e.textContent='Chưa có dữ liệu TX3';return}
 if(e._health===h)return;e._health=h;e.textContent='';
 var rows=h.journal||[],warnings=[];
 if(!h.mqtt)warnings.push('MQTT mất kết nối');
 if(h.free!=null&&h.free<2)warnings.push('Ổ hệ thống còn '+h.free+' GiB');
 if(h.history_ok===false)warnings.push('Không ghi được lịch sử');
 var box=make21(e,'div','notices23');make21(box,'b','',warnings.join(' · ')||'Sự kiện TX3');
 rows.forEach(function(r){make21(box,'p','',new Date(r[0]*1000).toLocaleString()+' · '+r[1]+(r[1].indexOf('Khởi động')===0?'':r[2]?' · Phục hồi':' · Gián đoạn'))});
 if(!rows.length)make21(box,'p','','Chưa có sự kiện')
}
function gridValid21(g){
 if(g==null)return true;
 return Array.isArray(g)&&g.length>0&&g.length<=18&&g.every(function(t,i){
  return t&&typeof t.kind==='string'&&Object.prototype.hasOwnProperty.call(names21,t.kind)&&typeof t.text==='string'&&t.text.length<=180&&typeof t.ref==='string'&&(t.kind==='photo'?t.ref.length<=200000&&/^data:image[/]jpeg;base64,[A-Za-z0-9+/]+=*$/.test(t.ref):t.kind==='quick'?t.ref.length<=2048&&validQuick23(t.ref):t.ref.length<=256)&&/^#[0-9a-f]{6}$/i.test(t.color)&&[t.x,t.y,t.w,t.h,t.font,t.alpha,t.radius].every(Number.isInteger)&&t.font>=12&&t.font<=60&&t.alpha>=30&&t.alpha<=100&&t.radius>=0&&t.radius<=36&&fits21(t)&&!g.slice(0,i).some(function(q){return clash21(t,q)||(t.kind===q.kind&&(native21.indexOf(t.kind)>=0||(t.kind==='device'&&t.ref===q.ref)))})
 })
}
function item21(kind,x,y,w,h){return {kind:kind,x:x,y:y,w:w,h:h,font:kind==='clock'?36:16,text:kind==='note'?'Nhà mình':'',ref:'',color:'#193b54',alpha:100,radius:18}}
function copy21(v){return JSON.parse(JSON.stringify(v))}
function base21(){
 var b=$('board'),list=[];
 native21.forEach(function(k){
  var e=$(k);if(!e.offsetWidth||!e.offsetHeight)return;
  var x=Math.round(e.offsetLeft*24/b.clientWidth),y=Math.round(e.offsetTop*16/b.clientHeight);
  list.push(item21(k,x,y,Math.round((e.offsetLeft+e.offsetWidth)*24/b.clientWidth)-x,Math.round((e.offsetTop+e.offsetHeight)*16/b.clientHeight)-y))
 });
 return gridValid21(list)?list:[item21('pv',0,0,14,12),item21('weather',0,12,14,4),item21('calendar',14,0,10,8),item21('cards',14,8,10,8)]
}
function make21(parent,tag,cls,txt){
 var el=document.createElement(tag);el.className=cls;if(txt!=null)el.textContent=txt;parent.appendChild(el);return el
}
function rect21(e,t){
 var b=$('board'),w=b.clientWidth/24,h=b.clientHeight/16;
 e.style.left=Math.round(t.x*w)+'px';e.style.top=Math.round(t.y*h)+'px';
 e.style.width=Math.round(t.w*w-7)+'px';e.style.height=Math.round(t.h*h-7)+'px'
}
function widget21(t,i){return native21.indexOf(t.kind)>=0?$(t.kind):$('extra21_'+i)}
function clear21(){
 drag21=null;
 Array.prototype.forEach.call(document.querySelectorAll('.extra21,.mask21'),function(e){e.remove()});
 native21.forEach(function(k){var e=$(k);e.classList.remove('style21');e.style.removeProperty('--radius21');e.style.removeProperty('--alpha21');e.style.removeProperty('--color21');e.style.removeProperty('--font21')})
}
function draw21(g){
 var board=$('board');
 native21.forEach(function(k){$(k).style.display='none'});$('cam').hidden=true;
 g.forEach(function(t,i){
  var e=widget21(t,i);
  if(!e){e=make21(board,'section','extra21','');e.id='extra21_'+i}
  e.style.display='';e.hidden=false;rect21(e,t);
  e.classList.add('style21');
  e.style.setProperty('--radius21',t.radius+'px');e.style.setProperty('--alpha21',t.alpha/100);e.style.setProperty('--color21',t.color);e.style.setProperty('--font21',t.font+'px');
  if(t.kind==='calendar')e.className='style21 '+(e.clientHeight<256?'compactCal ':'')+(e.clientWidth<355?'slimCal':'');
  if(t.kind==='cards'){cols20=cfg.extras8.list?1:Math.min(current20()?current20().cols:cfg.cols,Math.max(1,Math.floor(e.clientWidth/205)));e.style.gridTemplateColumns='repeat('+cols20+',minmax(0,1fr))'}
  if(t.kind==='quick'){var b=make21(e,'button','good quick23','▶ '+t.text);b.onclick=function(){runQuick23(t)}}
  if(t.kind==='notices')data21('health');
  if(t.kind==='note')e.textContent=t.text;
  if(t.kind==='photo'){var pic=make21(e,'img','');pic.style.cssText='width:100%;height:100%;object-fit:contain';pic.src=t.ref;pic.alt='Ảnh cá nhân'}
  if(t.kind==='notices'||t.kind==='health'||t.kind==='chart')data21(t.kind==='notices'?'health':t.kind);
  if(work21&&!preview21){
   var mask=make21(board,'div','mask21');mask.id='mask21_'+i;rect21(mask,t);
   make21(mask,'span','',names21[t.kind]);make21(mask,'b','','↘');
   mask.onmousedown=mask.ontouchstart=function(ev){
    if(pop)return;ev.preventDefault();select21(i);
    var pt=ev.touches?ev.touches[0]:ev;
    drag21={index:i,start:copy21(t),resize:ev.target.tagName==='B',x:pt.clientX,y:pt.clientY}
   }
  }
 });
 $('pick8').style.display=current20()?'none':'';update21();if(work21)select21(selection21)
}
var cache21={},next21={};
function data21(k){
 if(Date.now()<(next21[k]||0))return;
 next21[k]=Date.now()+(k==='health'?30000:120000);
 var x=new XMLHttpRequest();x.open('GET',k==='health'?'/api/health':'/api/history');x.timeout=5000;
 x.onloadend=function(){try{cache21[k]=x.status===200?JSON.parse(x.responseText):null}catch(e){cache21[k]=null}update21()};x.send()
}
function analog21(e){
 var c=e.firstChild;
 if(!c){c=make21(e,'canvas','');c.width=c.height=320;c.style.cssText='height:100%;width:100%;object-fit:contain;margin:0';c.setAttribute('aria-label','Đồng hồ kim')}
 var ctx=c.getContext('2d'),d=new Date(),turn=Math.PI*2;
 ctx.clearRect(0,0,320,320);ctx.save();ctx.translate(160,160);
 function line(a,r1,r2,w,color){ctx.save();ctx.rotate(turn*a);ctx.strokeStyle=color;ctx.lineWidth=w;ctx.lineCap='round';ctx.beginPath();ctx.moveTo(0,-r1);ctx.lineTo(0,-r2);ctx.stroke();ctx.restore()}
 for(var n=0;n<60;n++)line(n/60,n%5?146:136,151,n%5?2:5,n%5?'#91a9bb':'#effaff');
 line((d.getHours()+d.getMinutes()/60)/12,0,72,11,'#effaff');line(d.getMinutes()/60,0,112,7,'#77ead2');line(d.getSeconds()/60,-20,128,3,'#ffad71');ctx.restore()
}
function photo21(file,done){
 if(!file||!/^image\/(png|jpeg|webp)$/i.test(file.type)||file.size>10000000)return msg('Chọn ảnh JPEG, PNG hoặc WebP dưới 10 MB.');
 var img=new Image(),url=URL.createObjectURL(file);
 img.onerror=function(){URL.revokeObjectURL(url);msg('Không đọc được ảnh.')};
 img.onload=function(){
  URL.revokeObjectURL(url);if(pop!=='library21')return;
  try{
   var scale=Math.min(1,800/Math.max(img.width,img.height)),c=document.createElement('canvas');
   c.width=Math.max(1,Math.round(img.width*scale));c.height=Math.max(1,Math.round(img.height*scale));c.getContext('2d').drawImage(img,0,0,c.width,c.height);
   var data=c.toDataURL('image/jpeg',0.76);
   if(data.length>200000)data=c.toDataURL('image/jpeg',0.46);
   if(data.length>200000)return msg('Ảnh quá lớn. Thử ảnh nhỏ hơn.');done(data)
  }catch(e){msg('Không xử lý được ảnh.')}
 };img.src=url
}
function update21(){
 var g=activeGrid21();if(!g)return;
 g.forEach(function(t,i){
  var e=widget21(t,i),k=t.kind;if(!e)return;
  if(k==='notices')notices23(e,cache21.health);
  if(k==='analog')analog21(e);
  if(k==='clock'){var d=new Date();e.textContent=pad(d.getHours())+':'+pad(d.getMinutes())+(cfg.seconds?':'+pad(d.getSeconds()):'')}
  if(k==='health'){var h=cache21.health;e.textContent=h?'TX3 · '+h.temp+' °C\nRAM trống '+h.ram+' MiB\nMQTT '+(h.mqtt?'đã kết nối':'mất kết nối'):'Chờ dữ liệu TX3'}
  if(k==='chart'){
   var rows=cache21.chart;if(e._points===rows&&rows)return;e._points=rows;
   if(!Array.isArray(rows)||!rows.length){e.textContent='Chưa có lịch sử 24 giờ';return}
   var peak=rows.reduce(function(m,r){return Math.max(m,r[1])},0),now=Date.now()/1000;
   e.textContent='24 giờ · Đỉnh '+Math.round(peak)+' W';
   var cv=make21(e,'canvas','');cv.width=900;cv.height=200;var ctx=cv.getContext('2d');ctx.fillStyle='#70ead3';
   rows.forEach(function(r){ctx.fillRect(900-(now-r[0])/96,200,2,-Math.max(1,195*r[1]/Math.max(1,peak)))})
  }
 })
}
function singles21(list){
 var g=activeGrid21();if(!g)return;
 g.forEach(function(t,i){
  if(t.kind!=='device')return;
  var e=widget21(t,i);if(!e)return;
  var j=list.map(key).indexOf(t.ref),src=$('cards').querySelector('article[data-i="'+j+'"]');
  if(!src){e.textContent='Thiết bị bị ẩn hoặc chưa có dữ liệu';e._src=null;return}
  if(e._src!==src){
   e._src=src;e.textContent='';var clone=src.cloneNode(true);e.appendChild(clone);
   var originals=src.querySelectorAll('button');
   Array.prototype.forEach.call(clone.querySelectorAll('button'),function(btn,n){
    btn.removeAttribute('data-a');btn.onclick=function(){if(!work21&&!pop&&src.parentNode===$('cards')&&list[j]&&key(list[j])===t.ref&&!originals[n].disabled)originals[n].click()}
   })
  }
 })
}
setInterval(function(){var g=activeGrid21();if(!g||document.hidden)return;update21();g.forEach(function(t){if(t.kind==='notices'||t.kind==='health'||t.kind==='chart')data21(t.kind==='notices'?'health':t.kind)})},1000);
function select21(i){
 selection21=i;
 work21.forEach(function(t,j){var m=$('mask21_'+j);if(m)m.classList.toggle('chosen21',i===j)});
 $('back21').disabled=!history21.length;$('again21').disabled=!redo21.length;
 $('copy21').disabled=native21.indexOf(work21[i].kind)>=0||work21[i].kind==='device';
 $('remove21').disabled=work21.length===1;
 $('preview21').textContent=preview21?'Sửa tiếp':'Xem thử'
}
function redraw21(){layout();render();frame()}
function change21(next,index){
 if(!gridValid21(next)){msg('Vùng này đang có widget. Thu nhỏ hoặc di chuyển widget khác.');return false}
 history21.push({grid:work21,index:selection21});if(history21.length>40)history21.shift();
 redo21=[];work21=next;selection21=index;redraw21();return true
}
function step21(from,to){
 if(!from.length)return;to.push({grid:work21,index:selection21});var s=from.pop();work21=s.grid;selection21=s.index;redraw21()
}
function move21(ev){
 if(!drag21)return;ev.preventDefault();
 var d=drag21,t=copy21(d.start),p=ev.touches?ev.touches[0]:ev,b=$('board');
 var dx=Math.round((p.clientX-d.x)*24/b.clientWidth),dy=Math.round((p.clientY-d.y)*16/b.clientHeight);
 if(d.resize){t.w=clip(t.w+dx,4,24-t.x);t.h=clip(t.h+dy,2,16-t.y)}
 else{t.x=clip(t.x+dx,0,24-t.w);t.y=clip(t.y+dy,0,16-t.h)}
 var next=copy21(work21);next[d.index]=t;
 if(!d.resize&&(dx||dy)){
  var box=b.getBoundingClientRect(),cx=(p.clientX-box.left)*24/box.width,cy=(p.clientY-box.top)*16/box.height;
  next.some(function(q,j){
   if(j===d.index||cx<q.x||cx>=q.x+q.w||cy<q.y||cy>=q.y+q.h)return false;
   ['x','y','w','h'].forEach(function(k){t[k]=q[k];q[k]=d.start[k]});return true
  })
 }
 var mask=$('mask21_'+d.index);if(!mask)return;
 rect21(mask,t);d.next=gridValid21(next)?next:null;mask.classList.toggle('bad21',!d.next)
}
function end21(ev){
 if(!drag21)return;var d=drag21;drag21=null;
 if(ev.type!=='touchcancel'&&d.next&&JSON.stringify(d.next)!==JSON.stringify(work21))change21(d.next,d.index);
 else redraw21()
}
document.addEventListener('mousemove',move21);document.addEventListener('touchmove',move21,{passive:false});
['mouseup','touchend','touchcancel'].forEach(function(k){document.addEventListener(k,end21)});
function add21(t){
 var a=copy21(work21);if(a.length>=18)return msg('Tối đa 18 widget mỗi trang.');
 for(var h=5;h>=2;h--)for(var w=8;w>=4;w--)for(var y=0;y<=16-h;y++)for(var x=0;x<=24-w;x++){
  t.x=x;t.y=y;t.w=w;t.h=h;if(!a.some(function(q){return clash21(t,q)}))return change21(a.concat([t]),a.length)
 }
 var best=-1,area=0;a.forEach(function(q,i){if((q.w>=8||q.h>=4)&&q.w*q.h>area){area=q.w*q.h;best=i}});
 if(best<0)return msg('Hãy thu nhỏ một widget để tạo khoảng trống.');
 var q=a[best];t.x=q.x;t.y=q.y;t.w=q.w;t.h=q.h;
 if(q.w>=8&&(q.h<4||q.w>q.h*1.6)){q.w=Math.ceil(q.w/2);t.x+=q.w;t.w-=q.w}
 else{q.h=Math.ceil(q.h/2);t.y+=q.h;t.h-=q.h}
 change21(a.concat([t]),a.length)
}
function library21(){
 modal('library21','<div class=row><h2>Thêm widget</h2><button onclick="closeBox()">Đóng</button></div><p>Nếu hết chỗ, vùng lớn nhất sẽ được chia đôi. Dùng Hoàn tác để quay lại.</p><div id=lib21></div><h3>Thiết bị đang hiển thị trong nhóm</h3><div id=devices21></div>');
 function offer(k,title,ref){
  var b=make21($(ref?'devices21':'lib21'),'button','',title);
  b.disabled=work21.some(function(t){return t.kind===k&&(native21.indexOf(k)>=0||ref&&t.ref===ref)});
  b.onclick=function(){var t=item21(k,0,0,8,4);if(k==='quick')return quickForm23(t,false);t.ref=ref||'';closeBox();add21(t)}
 }
 Object.keys(names21).forEach(function(k){if(k!=='device'&&k!=='photo')offer(k,names21[k])});
 var file=make21($('lib21'),'input','');file.type='file';file.hidden=true;file.accept='image/jpeg,image/png,image/webp';file.id='pic21';
 make21($('lib21'),'button','','Ảnh cá nhân').onclick=function(){file.click()};
 file.onchange=function(){photo21(file.files[0],function(data){var t=item21('photo',0,0,8,4);t.ref=data;closeBox();add21(t)})};
 devices().forEach(function(d,i){if($('cards').querySelector('article[data-i="'+i+'"]'))offer('device',cfg.names[key(d)]||d.name,key(d))})
}
function properties21(){
 var t=work21[selection21];if(t.kind==='quick')return quickForm23(t,true);
 modal('props21','<div class=row><h2>'+names21[t.kind]+'</h2><button id=apply21 class=good>Áp dụng</button><button onclick="closeBox()">Hủy</button></div><div id=fields21></div>');
 var fields=t.kind==='note'?[['text','Văn bản','text']]:[];
 fields=fields.concat([['color','Màu nền','color'],['font','Cỡ chữ cơ bản','range',12,60],['alpha','Độ rõ (%)','range',30,100],['radius','Bo góc','range',0,36],['w','Rộng (24 cột)','range',4,24-t.x],['h','Cao (16 hàng)','range',2,16-t.y]]);
 fields.forEach(function(f){var label=make21($('fields21'),'label','',f[1]),value=make21(label,'b','', ' '+t[f[0]]),input=make21(label,'input','');input.id='prop21'+f[0];input.type=f[2];input.maxLength=180;if(f[3])input.min=f[3];if(f[3]===0)input.min=0;if(f[4])input.max=f[4];input.value=t[f[0]];input.oninput=function(){value.textContent=' '+input.value}});
 $('apply21').onclick=function(){var a=copy21(work21);fields.forEach(function(f){var v=$('prop21'+f[0]).value;a[selection21][f[0]]=f[2]==='range'?+v:v});if(gridValid21(a)){closeBox();change21(a,selection21)}else msg('Kích thước mới chạm widget khác.')}
}
function start21(){
 if(work21)return;closeBox();work21=copy21(activeGrid21()||base21());selection21=0;history21=[];redo21=[];preview21=false;
 document.body.classList.add('edit21');$('tools21').hidden=false;redraw21();
 msg('Kéo để di chuyển, kéo ↘ để đổi kích thước. Thả vào giữa ô khác để đổi chỗ.')
}
function exit21(save,reset){
 if(save){
  var list=copy21(pages20),home=home21,idx=active20;
  if(idx){if(reset)delete list[idx-1].grid;else list[idx-1].grid=work21}
  else home=reset?null:work21;
  if(!save20(list,home))return;active20=idx
 }
 work21=null;drag21=null;preview21=false;$('tools21').hidden=true;document.body.classList.remove('preview21');document.body.classList.remove('edit21');$('toast').hidden=true;bar20();redraw21()
}
var tools21=make21(document.body,'div','','');tools21.id='tools21';tools21.hidden=true;
function tool21(id,title,fn){var b=make21(tools21,'button','',title);b.id=id+'21';b.onclick=fn}
tool21('save','Lưu',function(){exit21(true)});tool21('cancel','Hủy',function(){exit21(false)});
tool21('add','＋ Widget',library21);tool21('props','Thuộc tính',properties21);
tool21('back','Hoàn tác',function(){step21(history21,redo21)});tool21('again','Làm lại',function(){step21(redo21,history21)});
tool21('preview','Xem thử',function(){preview21=!preview21;document.body.classList.toggle('preview21',preview21);redraw21()});
tool21('copy','Nhân đôi',function(){add21(copy21(work21[selection21]))});
tool21('remove','Bỏ ô',function(){if(work21.length>1){var a=copy21(work21);a.splice(selection21,1);change21(a,0)}});
tool21('reset','Mặc định',function(){if(confirm('Khôi phục bố cục mẫu cho riêng trang này?'))exit21(true,true)});

var idle20=0;
try{idle20=Number(localStorage.getItem('nvt.return20'))||0}catch(ignore){}
function touch20(){last20=Date.now()}
document.addEventListener('touchstart',touch20,true);
document.addEventListener('mousedown',touch20,true);
document.addEventListener('keydown',touch20,true);
document.addEventListener('scroll',touch20,true);
setInterval(function(){if(!work21&&idle20&&active20&&!editing&&!pop&&!document.hidden&&Date.now()-last20>=idle20*60000)go20(0)},3000);
var types20={devices:'Thiết bị',solar:'MQ Solar + thời tiết',watch:'Camera + thiết bị',energy:'MQ Solar + thiết bị',date:'Lịch + thiết bị'};
function valid20(a){
 return Array.isArray(a)&&a.length<=12&&a.every(function(p){
  return p&&gridValid21(p.grid)&&typeof p.name==='string'&&p.name.trim()&&p.name.length<=32&&Object.prototype.hasOwnProperty.call(types20,p.type)&&typeof p.type==='string'&&typeof p.filter==='string'&&p.filter.length<=120&&[40,50,60,70].indexOf(p.size)>=0&&[1,2,3,4].indexOf(p.cols)>=0
 })
}
try{var local20=JSON.parse(localStorage.getItem('nvt.pages20'));if(valid20(local20))pages20=local20;else if(local20&&valid20(local20.tabs)&&gridValid21(local20.home)){pages20=local20.tabs;home21=local20.home||null}}catch(ignore){}
function current20(){return editing?null:pages20[active20-1]}
function live20(){var p=current20();var g=activeGrid21();return g?g.some(function(t){return t.kind==='cam'}):p&&p.type==='watch'}
function bar20(){
 var nav=$('nav20');nav.textContent='';nav.hidden=!pages20.length||editing;
 $('toast').style.bottom=nav.hidden?'':'66px';
 $('board').style.bottom=nav.hidden?'':'58px';
 if(nav.hidden)return;
 [{name:'Nhà mình'}].concat(pages20).forEach(function(p,i){
  var button=document.createElement('button');button.textContent=p.name;button.setAttribute('aria-pressed',i===active20?'true':'false');
  button.onclick=function(){go20(i)};nav.appendChild(button)
 });
 var b=nav.children[active20];if(b.offsetLeft<nav.scrollLeft||b.offsetLeft+b.offsetWidth>nav.scrollLeft+nav.clientWidth)nav.scrollLeft=b.offsetLeft-12
}
function go20(i){
 if(work21||editing||pop)return;
 scroll20[active20]=$('cards').scrollTop;active20=i;last20=Date.now();bar20();layout();render();frame();$('cards').scrollTop=scroll20[i]||0
}
function place20(){
 var g=activeGrid21();if(g)return draw21(g);
 var p=current20(),board=$('board'),w=board.clientWidth,h=board.clientHeight;
 var left=p&&({solar:'pv',energy:'pv',watch:'cam',date:'calendar'})[p.type],right=p&&p.type==='solar'?'weather':'cards';
 var tall=w<700||right==='weather',span=Math.floor(((tall?h:w)-10)*(p?p.size:50)/100);
 ['pv','weather','calendar','cam','cards'].forEach(function(id){
  var e=$(id);e.style.display='';
  if(!p)return;
  if(id!==left&&id!==right){e.style.display='none';if(id==='cam')e.hidden=true;return}
  e.hidden=false;
  var second=!!left&&id===right,x=second&&!tall?span+10:0,y=second&&tall?span+10:0;
  var width=id===left&&!tall?span:w-x,height=id===left&&tall?span:h-y;
  e.style.left=x+'px';e.style.top=y+'px';e.style.width=width+'px';e.style.height=height+'px';
  if(id==='calendar')e.className=(height<256?'compactCal ':'')+(width<355?'slimCal':'');
  if(id==='cards'){cols20=cfg.extras8.list?1:Math.min(p.cols,Math.max(1,Math.floor(width/205)));e.style.gridTemplateColumns='repeat('+cols20+',minmax(0,1fr))'}
 });
 $('pick8').style.display=p?'none':''
}
function bundle21(tabs,home){return home?{home:home,tabs:tabs}:tabs}
function save20(a,home){
 if(home===undefined)home=home21;
 if(!gridValid21(home))return false;
 if(!valid20(a)){msg('Kiểm tra tên và bố cục tab.');return false}
 try{localStorage.setItem('nvt.pages20',JSON.stringify(bundle21(a,home)))}catch(e){msg('Không thể lưu trên trình duyệt.');return false}
 undo20={tabs:pages20,home:home21};home21=home;pages20=a;active20=0;scroll20=[];bar20();return true
}
function transfer20(write){
 if(write&&!state.lanControl)return msg('Chỉ thiết bị có quyền điều khiển mới được chia sẻ.');
 if(!confirm(write?'Ảnh và ghi chú sẽ được chia sẻ cho các máy được cấp quyền. Thay bản tab chung trên TX3 bằng các tab đã lưu trên máy này?':'Thay các tab trên máy này bằng bản chung trên TX3?'))return;
 var x=new XMLHttpRequest();x.open(write?'POST':'GET','/lan/tabs');x.timeout=9000;x.setRequestHeader('X-MQ','1');
 x.onloadend=function(){
  if(x.status!==200)return msg(x.status===404?'Chưa có bản tab chung trên TX3.':'Không kết nối được hoặc thiếu quyền.');
  if(write)return msg('Đã lưu bản tab chung trên TX3.');
  if(pop!=='tabs20')return;
  try{var b=JSON.parse(x.responseText);if(save20(Array.isArray(b)?b:b.tabs,Array.isArray(b)?null:b.home)){closeBox();msg('Đã tải các tab từ TX3.')}}catch(e){msg('Không đọc được cấu hình.')}
 };var body=write?JSON.stringify(bundle21(pages20,home21)):null;
 if(write&&new Blob([body]).size>1048576)return msg('Bản chia sẻ vượt 1 MiB. Hãy bớt ảnh.');x.send(body)
}
function editor20(a,idle){
 draft20=a||JSON.parse(JSON.stringify(pages20));
 modal('tabs20','<div class=row><h2>Tab Dashboard</h2><button id=done20 class=good>Lưu</button><button onclick="closeBox()">Hủy</button></div><p>Nhà mình luôn là trang đầu. Thêm tối đa 12 tab. Chọn nhóm theo tên phòng trong Nhóm và sắp xếp thiết bị.</p><label>Trở về Nhà mình khi không thao tác trên máy này <select id=idle20><option value=0>Không tự chuyển</option><option value=1>Sau 1 phút</option><option value=3>Sau 3 phút</option><option value=5>Sau 5 phút</option></select></label><div id=rows20></div><button id=add20>＋ Thêm tab</button> <button id=sample20>Thêm bộ gợi ý</button> <button id=reset20>Chỉ giữ Nhà mình</button> <button id=undo20>Hoàn tác lần lưu</button><h3>Bản dùng chung trên TX3</h3><p>Lưu thay đổi trước khi chia sẻ. Chuyển bố cục, ảnh, ghi chú, tên tab, mã thiết bị và bộ lọc. Không nhập bí mật vào ô văn bản. Tên phòng cần giống nhau trên hai máy.</p><button id=push20>Chia sẻ bản đã lưu</button> <button id=pull20>Tải từ TX3</button>',true);
 $('idle20').value=String(idle==null?idle20:idle);
 var rooms=['','*','-'];devices().forEach(function(d){var r=cfg.extras8.room[key(d)];if(r&&rooms.indexOf('@'+r)<0)rooms.push('@'+r)});
 function refresh(){var y=$('box').scrollTop;editor20(draft20,$('idle20').value);$('box').scrollTop=y}
 draft20.forEach(function(p,i){
  var row=document.createElement('div');row.className='row20';$('rows20').appendChild(row);
  var n=document.createElement('input');n.maxLength=32;n.value=p.name;n.placeholder='Tên tab';n.setAttribute('aria-label','Tên tab '+(i+1));n.oninput=function(){p.name=n.value};row.appendChild(n);
  function select(k,keys,labels,title){
   var e=document.createElement('select');e.setAttribute('aria-label',title);e.title=title;
   keys.forEach(function(v,j){e.add(new Option(labels[j],String(v)))});e.value=String(p[k]);e.onchange=function(){p[k]=keys[e.selectedIndex];if(k==='type'){if(p.grid&&!confirm('Đổi mẫu sẽ bỏ bố cục tùy chỉnh của tab này khi lưu. Tiếp tục?')){p.type=oldType;refresh();return}delete p.grid;refresh()}};row.appendChild(e)
  }
  var oldType=p.type,kinds=Object.keys(types20);select('type',kinds,kinds.map(function(k){return types20[k]}),'Bố cục');
  if(!p.grid&&p.type!=='devices')select('size',[40,50,60,70],['Vùng đầu 40%','Vùng đầu 50%','Vùng đầu 60%','Vùng đầu 70%'],'Tỷ lệ vùng đầu');
  if(p.grid||p.type!=='solar'){
   var filters=rooms.slice();if(filters.indexOf(p.filter)<0)filters.push(p.filter);
   select('filter',filters,filters.map(function(r,j){return ['Tất cả','★ Yêu thích','Chưa phân nhóm'][j]||r.slice(1)}),'Nhóm thiết bị');
   select('cols',[1,2,3,4],['1 cột','2 cột','3 cột','4 cột'],'Số cột tối đa')
  }
  function button(t,fn){var b=document.createElement('button');b.textContent=t;b.onclick=function(){fn();refresh()};row.appendChild(b)}
  if(i)button('↑',function(){draft20.splice(i-1,0,draft20.splice(i,1)[0])});
  if(i<draft20.length-1)button('↓',function(){draft20.splice(i+1,0,draft20.splice(i,1)[0])});
  if(p.grid)button('Bỏ tùy chỉnh',function(){delete p.grid});
  if(draft20.length<12)button('Nhân đôi',function(){var dupe=copy21(p);dupe.name=p.name.slice(0,24)+' (2)';draft20.splice(i+1,0,dupe)});
  button('Xóa',function(){draft20.splice(i,1)})
 });
 function append(name,type){draft20.push({name:name,type:type,filter:'',cols:3,size:type==='solar'?70:60})}
 $('add20').disabled=draft20.length>=12;$('add20').onclick=function(){append('Tab '+(draft20.length+1),'devices');refresh();$('rows20').lastChild.firstChild.focus()};
 $('sample20').disabled=draft20.length>9;$('sample20').onclick=function(){append('Thiết bị','devices');append('Điện mặt trời','solar');append('Camera','watch');refresh()};
 $('reset20').onclick=function(){editor20([])};$('undo20').disabled=!undo20;$('undo20').onclick=function(){if(save20(undo20.tabs,undo20.home))closeBox()};
 $('done20').onclick=function(){if(save20(draft20)){idle20=Number($('idle20').value);try{localStorage.setItem('nvt.return20',String(idle20))}catch(e){closeBox();msg('Đã lưu tab nhưng chưa lưu thời gian chờ.');return}closeBox();frame();msg('Đã lưu tab trên máy này.')}};
 $('push20').disabled=!state.lanControl;$('push20').onclick=function(){transfer20(true)};$('pull20').onclick=function(){transfer20(false)}
}
var nav20=document.createElement('div');nav20.id='nav20';nav20.setAttribute('role','navigation');nav20.setAttribute('aria-label','Tab Dashboard');document.body.appendChild(nav20);bar20();
"""


def valid_quick(text):
    if len(text)>2048:
        return False
    try:
        rows=json.loads(text)
        return (isinstance(rows,list) and 1<=len(rows)<=6 and
                all(isinstance(v,list) and len(v)==2 and isinstance(v[0],str) and
                    0<len(v[0])<=300 and type(v[1]) is bool for v in rows) and
                len(set(v[0] for v in rows))==len(rows))
    except (ValueError,RecursionError):
        return False


def check_grid(grid):
    if grid is None:
        return
    if not isinstance(grid,list) or not 1<=len(grid)<=18:
        raise ValueError
    for i,t in enumerate(grid):
        if (not isinstance(t,dict) or set(t)!=set('x y w h kind text ref color alpha font radius'.split())
            or t['kind'] not in ('quick','notices','analog','photo','pv','weather','calendar','cam','cards','clock','health','chart','device','note')
            or not isinstance(t['text'],str) or len(t['text'])>180
            or not isinstance(t['ref'],str)
            or (t['kind']=='photo' and (len(t['ref'])>200000 or not re.fullmatch('data:image/jpeg;base64,[A-Za-z0-9+/]+={0,2}',t['ref'])))
            or (t['kind'] not in ('photo','quick') and len(t['ref'])>256)
            or (t['kind']=='quick' and not valid_quick(t['ref']))
            or not isinstance(t['color'],str) or not re.fullmatch('#[0-9a-fA-F]{6}',t['color'])
            or any(type(t[k]) is not int for k in ('x','y','w','h','alpha','font','radius'))
            or not (0<=t['x']<=24-t['w'] and 0<=t['y']<=16-t['h'] and t['w']>=4 and t['h']>=2
                    and 12<=t['font']<=60 and 30<=t['alpha']<=100 and 0<=t['radius']<=36)):
            raise ValueError
        for q in grid[:i]:
            if t['kind']==q['kind'] and (t['kind'] in ('pv','weather','calendar','cam','cards') or
                                         t['kind']=='device' and t['ref']==q['ref']):
                raise ValueError
            if (t['x']<q['x']+q['w'] and q['x']<t['x']+t['w'] and
                t['y']<q['y']+q['h'] and q['y']<t['y']+t['h']):
                raise ValueError


def check_tabs(rows):
    original=rows
    if isinstance(rows,dict):
        if set(rows)!={'tabs','home'}:
            raise ValueError
        check_grid(rows['home'])
        rows=rows['tabs']
    if not isinstance(rows,list) or len(rows)>12:
        raise ValueError
    for p in rows:
        if (not isinstance(p,dict) or set(p)-{'grid'}!={'name','type','filter','size','cols'} or
                not isinstance(p['name'],str) or not p['name'].strip() or len(p['name'])>32 or
                p['type'] not in ('devices','solar','watch','date','energy') or
                not isinstance(p['filter'],str) or len(p['filter'])>120 or
                type(p['size']) is not int or p['size'] not in (40,50,60,70) or
                type(p['cols']) is not int or not 1<=p['cols']<=4):
            raise ValueError
        check_grid(p.get("grid"))
    return original


def store_tabs(path,rows):
    import tempfile
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        try:
            f.write(json.dumps(check_tabs(rows)).encode())
            f.flush()
            os.fsync(f.fileno())
            os.replace(f.name,path)
        finally:
            Path(f.name).unlink(missing_ok=True)


def session():
    try:
        return json.loads(SESSION.read_text())
    except FileNotFoundError:
        return {}


def headers(cookie):
    return {'Origin':CLOUD,'Referer':CLOUD+'/', 'Cookie':cookie,'X-MQ':'1',
            'Content-Type':'text/plain;charset=UTF-8','User-Agent':'NVT-Home-Server/1.0.1'}


def masked_token(prompt='Gateway Token: '):
    import termios
    with open('/dev/tty', 'r+b', buffering=0) as tty:
        fd = tty.fileno()
        old = termios.tcgetattr(fd)
        mode = termios.tcgetattr(fd)
        mode[3] &= ~(termios.ECHO | termios.ICANON | termios.ECHONL)
        mode[3] |= termios.ISIG
        mode[6][termios.VMIN] = 1
        mode[6][termios.VTIME] = 0
        chars = []
        try:
            termios.tcsetattr(fd, termios.TCSANOW, mode)
            tty.write(prompt.encode())
            while True:
                ch = tty.read(1)
                if not ch or ch in (b'\x03', b'\x04'):
                    raise KeyboardInterrupt
                if ch in (b'\r', b'\n'):
                    return ''.join(chars)
                if ch in (b'\x08', b'\x7f', b'\x15'):
                    count = len(chars) if ch == b'\x15' else min(1, len(chars))
                    if count:
                        del chars[-count:]
                        tty.write(b'\b \b' * count)
                elif 32 <= ch[0] <= 126:
                    chars.append(chr(ch[0]))
                    tty.write(b'*')
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
            tty.write(b'\n')


async def pair(ipad,control):
    import ipaddress
    ip=ipaddress.IPv4Address(ipad)
    if not ip.is_private or ip.is_loopback:
        sys.exit('Cần IP Wi-Fi của iPad')
    code=re.sub(r'^Bearer\s+','',masked_token().strip(),flags=re.I)
    if len(code)<32:
        sys.exit('Token quá ngắn')
    async with ClientSession(timeout=ClientTimeout(total=25),cookie_jar=DummyCookieJar()) as client:
        async with client.post(CLOUD+'/pair',headers=headers(''),data=json.dumps({'code':code}),allow_redirects=False) as r:
            if r.status!=200 or not r.cookies:
                sys.exit('Ghép thất bại HTTP '+str(r.status))
            cookie='; '.join(k+'='+v.coded_value for k,v in r.cookies.items())
        async with client.get(CLOUD+'/state',headers=headers(cookie),allow_redirects=False) as r:
            if r.status!=200 or not isinstance((await r.json(content_type=None)).get('devices'),list):
                sys.exit('Không xác nhận được phiên Gateway')
    clients=dict(session().get('clients',{}))
    clients.pop(str(ip),None)
    save_session(dict(ip=str(ip),cookie=cookie,control=control,clients=clients))
    print('Đã ghép. Tải lại /dashboard trên iPad.')


def save_session(cfg):
    import tempfile
    with tempfile.NamedTemporaryFile(mode='w',dir=SESSION.parent,delete=False) as f:
        json.dump(cfg,f)
        st=SESSION.parent.stat()
        os.fchown(f.fileno(),st.st_uid,st.st_gid)
    os.replace(f.name,SESSION)


def device_ids(raw):
    ids=re.split(r'[,;\s]+',raw.strip())
    if len(set(ids))!=len(ids) or not all(re.fullmatch(r'(CHG|GTIL)[a-zA-Z0-9_-]+',v) for v in ids):
        raise ValueError('ID phải bắt đầu bằng CHG hoặc GTIL và không được trùng')
    return ids


async def setup_mq():
    cfg=session()
    if not cfg.get('cookie'):
        sys.exit('Cần ghép Gateway trước bằng lệnh pair')
    try:
        ids=device_ids(input('Device ID (CHG..., GTIL..., cách nhau bằng dấu phẩy): '))
    except ValueError as e:
        sys.exit(str(e))
    key=re.sub(r'^Bearer\s+','',masked_token('MQ Solar API Token: ').strip(),flags=re.I)
    if not key:
        sys.exit('Chưa nhập token MQ')
    async with ClientSession(timeout=ClientTimeout(total=26),cookie_jar=DummyCookieJar()) as http:
        async with http.post(CLOUD+'/mq-config',headers=headers(cfg['cookie']),
                             data=json.dumps({'key':key,'ids':','.join(ids)}),allow_redirects=False) as r:
            if r.status!=200:
                sys.exit('Không lưu được MQ, HTTP '+str(r.status))
            from http.cookies import SimpleCookie
            jar=SimpleCookie()
            jar.load(cfg['cookie'])
            jar.update(r.cookies)
            cookie='; '.join(k+'='+v.coded_value for k,v in jar.items() if v['max-age']!='0')
        async with http.get(CLOUD+'/state',headers=headers(cookie),allow_redirects=False) as r:
            if r.status!=200:
                sys.exit('Không xác nhận được phiên Gateway')
            state=await r.json(content_type=None)
            if not state.get('solarEnabled') or set(state.get('mqIds') or [])!=set(ids):
                sys.exit('Chưa xác nhận được danh sách MQ, giữ nguyên phiên cũ')
        if cfg!=session():
            sys.exit('Phiên Gateway đã thay đổi. Vui lòng thử lại.')
        save_session(dict(cfg,cookie=cookie,ids=ids))
        print('Đã lưu cấu hình MQ cho',len(ids),'thiết bị. Tải lại Dashboard.')


def access(cfg,ip):
    if not ip or not cfg.get('cookie'):
        return None
    if ip==cfg.get('ip'):
        return cfg.get('control') is True
    role=cfg.get('clients',{}).get(ip)
    return role=='control' if role in ('view','control') else None


def solar_cfg(cfg):
    return {k:cfg[k] for k in ('cookie','ids') if k in cfg}


class Solar:
    def __init__(self):
        self.reset({})

    def reset(self,cfg):
        self.cfg=cfg
        self.rows={}
        self.note='Đang kết nối MQ'
        self.sent=-100

    def accept(self,msg,nvt,now):
        if not isinstance(msg,dict):
            return
        if msg.get('error'):
            self.note='MQ từ chối · Kiểm tra token và ID'
            return
        ident=msg.get('id')
        data=msg.get('payload')
        if ident not in self.cfg.get('ids',[]) or not isinstance(data,dict):
            return
        # Only forward numeric values used by the widget.
        fields=('charge_power','pv_voltage','pv_current','bat_voltage','bat_current',
                'output_power','ac_voltage','limiter_power','limmiter_power',
                'today_kwh','energy_today','limiter_today','limmiter_today')
        values={k:data[k] for k in fields if type(data.get(k)) in (int,float) and -1e12<data[k]<1e12}
        if not values:
            return
        self.rows[ident]=(now,values)
        self.note='MQ đang nhận dữ liệu'
        chargers=[v for v in self.cfg['ids'] if v.startswith('CHG')]
        if not chargers or now-self.sent<2:
            return
        total=0
        for key in chargers:
            stamp,row=self.rows.get(key,(-100,{}))
            if now-stamp>=15 or row.get('charge_power',-1)<0:
                return
            total+=row['charge_power']
        if nvt.connected and nvt.client.publish('nvt/solar',json.dumps({'watts':total}),qos=1).rc==0:
            self.sent=now

    def snapshot(self,now):
        rows=[dict(id=k,age=int((now-t)*1000),payload=v) for k,(t,v) in self.rows.items() if now-t<15]
        return dict(rows=rows,note=self.note if rows or self.note!='MQ đang nhận dữ liệu' else 'MQ mất dữ liệu')

    async def run(self,http,nvt):
        delay=1
        while True:
            try:
                cfg=solar_cfg(session())
                if cfg!=self.cfg:
                    self.reset(cfg)
                    delay=1
                if not cfg.get('ids') or not cfg.get('cookie'):
                    await asyncio.sleep(2)
                    continue
                async with http.ws_connect(CLOUD.replace('https:','wss:')+'/solar',
                                           headers=headers(cfg['cookie']),heartbeat=20) as ws:
                    self.note='MQ · Chờ bản tin'
                    while True:
                        msg=await asyncio.wait_for(ws.receive(),25)
                        if cfg!=solar_cfg(session()) or msg.type!=WSMsgType.TEXT:
                            break
                        data=json.loads(msg.data)
                        self.accept(data,nvt,time.monotonic())
                        if self.snapshot(time.monotonic())['rows']:
                            delay=1
            except Exception as exc:
                self.note='MQ mất kết nối · Đang thử lại'
                print('MQ:',type(exc).__name__,flush=True)
            for _ in range(delay):
                await asyncio.sleep(1)
                try:
                    changed=self.cfg!=solar_cfg(session())
                except (OSError,ValueError):
                    break
                if changed:
                    break
            delay=min(30,delay*2)


LAN_UNIT="""[Unit]
Wants=nvt-wifi.service
[Service]
ExecStart=
ExecStart=/usr/bin/python3 /opt/nvt/lan.py serve
LoadCredential=webcert:/opt/nvt/dashboard.crt
LoadCredential=webkey:/opt/nvt/dashboard.key
NotifyAccess=main
WatchdogSec=60s
WatchdogSignal=SIGKILL
LogRateLimitIntervalSec=60s
LogRateLimitBurst=20
"""
WIFI_UNIT="""[Unit]
Description=NVT wlan0 reconnect
PartOf=nvt.service
After=network.target
[Service]
ExecStart=/usr/bin/python3 -I /opt/nvt/wifi_guard.py
Restart=on-failure
RestartSec=30
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
CapabilityBoundingSet=
RestrictAddressFamilies=AF_UNIX
"""
WIFI_SCRIPT="""import subprocess,time
from pathlib import Path

def run(*args):
    try:
        return subprocess.run(['wpa_cli','-i','wlan0',*args],capture_output=True,
                              text=True,timeout=4,check=True).stdout.splitlines()
    except (OSError,subprocess.SubprocessError,UnicodeError):
        return []

def disconnected():
    try:
        return Path('/sys/class/net/wlan0/carrier').read_text().strip()=='0'
    except OSError:
        return False

def check(count):
    if not disconnected():
        return 0
    if count<3:
        return count+1
    if 'wpa_state=DISCONNECTED' in run('status') and disconnected():
        run('reconnect')
    return 0

if __name__=='__main__':
    count=0
    while True:
        count=check(count)
        time.sleep(15)
"""
WIFI_PATH=Path('/etc/systemd/system/nvt-wifi.service')


def heartbeat():
    import socket
    path=os.getenv('NOTIFY_SOCKET')
    if path:
        with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as sock:
            sock.settimeout(.5)
            sock.sendto(b'WATCHDOG=1',('\0'+path[1:]) if path.startswith('@') else path)


def wireless():
    try:
        up=Path('/sys/class/net/wlan0/carrier').read_text().strip()=='1'
    except OSError:
        return None,None
    if up:
        try:
            for row in Path('/proc/net/wireless').read_text().splitlines():
                fields=row.split()
                if fields and fields[0]=='wlan0:':
                    signal=int(float(fields[3]))
                    if -120<=signal<0:
                        return up,signal
        except (OSError,ValueError,IndexError):
            pass
    return up,None


START_UNITS=('nvt','nvt-admin','nvt-camera','mosquitto','nvt-dashboard','nvt-wifi')

def startup_report():
    import subprocess
    try:
        result=subprocess.run(['systemctl','show','--no-pager','-p',
            'Id,UnitFileState,ActiveState,NRestarts,Wants',*[u+'.service' for u in START_UNITS]],
            capture_output=True,text=True,timeout=4,check=True)
    except (OSError,subprocess.SubprocessError):
        return []
    units={}
    for block in result.stdout.strip().split('\n\n'):
        fields=dict(line.split('=',1) for line in block.splitlines() if '=' in line)
        units[fields.get('Id','')]=fields
    rows=[]
    for name in START_UNITS:
        u=units.get(name+'.service',{})
        enabled=u.get('UnitFileState')=='enabled'
        if name=='nvt-wifi':
            main=units.get('nvt.service',{})
            enabled=enabled or (main.get('UnitFileState')=='enabled' and
                'nvt-wifi.service' in main.get('Wants','').split() and u.get('UnitFileState')=='static')
        retries=u.get('NRestarts','')
        rows.append(dict(name=name,active=u.get('ActiveState','unknown'),auto=enabled,
                         retries=int(retries) if retries.isdigit() else None))
    return rows


def read_journal(path):
    try:
        doc=json.loads(path.read_bytes())
        if not isinstance(doc,list):
            return []
        return [item for item in doc[:64] if isinstance(item,list) and len(item)==3
                and type(item[0]) is int and isinstance(item[1],str) and type(item[2]) is bool]
    except (OSError,ValueError):
        return []


def write_journal(path,rows):
    import tempfile
    temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
            temp=Path(f.name)
            f.write(json.dumps(rows,ensure_ascii=False).encode())
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp,path)
        return True
    except OSError:
        if temp:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass
        return False


class Monitor:
    def __init__(self):
        self.states={}
        self.events=[]
        self.wifi=(None,None)
        self.path=SESSION.parent/'incidents.json'
        self.archive=[]
        self.revision=0
        self.written=0
        self.disk_ok=None
        self.units=[]

    def add(self,row):
        self.archive.insert(0,row)
        del self.archive[64:]
        self.revision+=1

    async def flush(self):
        if self.written!=self.revision:
            rev=self.revision
            self.disk_ok=await asyncio.to_thread(write_journal,self.path,list(self.archive))
            if self.disk_ok:
                self.written=rev

    async def maintain(self):
        while True:
            await self.flush()
            self.units=await asyncio.to_thread(startup_report)
            await asyncio.sleep(60)

    def track(self,name,ok):
        if ok is None:
            self.states.pop(name,None)
            return
        prior=self.states.get(name)
        self.states[name]=ok
        if prior!=ok and (prior is not None or not ok):
            self.events.insert(0,[int(time.time()),name,ok])
            self.add(self.events[0])
            del self.events[32:]

    async def watch(self,nvt,solar,task):
        start=time.monotonic()
        while True:
            if task.done():
                return  # Stop notifying systemd if the collector dies.
            heartbeat()
            self.wifi=wireless()
            self.track('Wi-Fi',self.wifi[0])
            self.track('Lưu lịch sử Solar',getattr(nvt,'history_ok',None))
            self.track('MQTT',getattr(nvt,'connected',None))
            if hasattr(nvt,'preview'):
                cam=nvt.preview.stats()
                self.track('Camera',bool(cam['fps_5s']) if cam['active'] else None)
            if time.monotonic()-start>=20:
                self.track('MQ Solar',bool(solar.snapshot(time.monotonic())['rows']) if solar.cfg.get('ids') else None)
            await asyncio.sleep(5)


def health(nvt,solar,started,gateway):
    import shutil
    now=time.monotonic()
    def number(path,key='',scale=1):
        try:
            for line in Path(path).read_text().splitlines():
                if line.startswith(key):
                    return round(float(line[len(key):].split()[0])/scale,1)
        except (OSError,ValueError,IndexError):
            pass
    disk=shutil.disk_usage('/')
    snap=solar.snapshot(now)
    ids=solar.cfg.get('ids',[])
    def count(prefix):
        return [sum(r['id'].startswith(prefix) for r in snap['rows']),
                sum(k.startswith(prefix) for k in ids)]
    sample=nvt.sample
    return dict(uptime=number('/proc/uptime'),service=int(now-started),
        temp=number('/sys/class/thermal/thermal_zone0/temp',scale=1000),
        ram=number('/proc/meminfo','MemAvailable:',1024),
        free=round(disk.free/2**30,2),disk_pct=round(100*disk.free/disk.total,1),
        mqtt=nvt.connected,ring=nvt.ring or None,
        solar_age=max(0,int(time.time()-sample[0])) if sample else None,
        chg=count('CHG'),inv=count('GTIL'),solar=snap['note'] if ids else 'Chưa cấu hình',
        gateway_age=int(now-gateway[0]) if gateway[0] is not None else None,
        gateway_status=gateway[1],camera=nvt.preview.stats())


HEALTH="""<!doctype html><html lang="vi"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>TX3 · Trạng thái máy chủ</title><style>
body{margin:5vh auto;padding:0 5%;max-width:880px;background:#091725;color:#eff7ff;font:16px -apple-system,sans-serif}
a,b{color:#70e4cf}a{float:right}h1{font-size:28px;margin:25px 0 5px}
p,small{color:#acc4d9}main{display:grid;grid-template-columns:1fr 1fr;grid-gap:14px;margin:24px 0}
section{padding:19px;background:#142d41;border-radius:16px;line-height:1.6}strong{display:block;font-size:21px;margin:5px 0}
.warn strong,#err{color:#ffca76}@media(max-width:580px){main{grid-template-columns:1fr}}
</style><a href="/dashboard">Dashboard ↗</a><a href="/admin" style="margin-right:18px">Quản trị</a><b>NVT / TX3 MINI</b>
<h1>Trạng thái máy chủ</h1><small id="stamp">Đang đọc dữ liệu…</small>
<div id="err" role="alert"></div><main id="cards"></main><section><b>Khởi động cùng TX3</b><div id="units"></div><p>Kiểm tra mỗi phút · Số lần systemd tự khởi động lại trong phiên này</p></section>
<section style="margin-top:14px"><b>Nhật ký gần nhất · 64 sự kiện</b><div id="eventsNote"></div><div id="events" style="max-height:280px;overflow:auto"></div></section>
<p>Gateway ghi nhận các lần Dashboard đọc trạng thái. Khi iPad ngủ, số giây có thể tăng.</p>
<script>
function el(k){return document.getElementById(k)}
function fmt(x,u){return x==null?'—':x+u}
function duration(t){return t==null?'—':Math.floor(t/3600)+' giờ '+Math.floor(t/60)%60+' phút'}
function show(s){
 var c=s.camera,g=s.gateway_age,m=el('cards');m.textContent='';
 function card(label,value,detail,warn){
  var n=document.createElement('section');n.className=warn?'warn':'';
  ['small','strong','span'].forEach(function(tag,i){var a=document.createElement(tag);a.textContent=[label,value,detail][i];n.appendChild(a)});m.appendChild(n)
 }
 card('TX3 · Thời gian chạy',duration(s.uptime),'Dịch vụ NVT · '+duration(s.service),false)
 card('Nhiệt độ · RAM khả dụng',fmt(s.temp,' °C')+' · '+fmt(s.ram,' MiB'),'Ổ hệ thống còn '+s.free+' GiB ('+s.disk_pct+'%)',s.disk_pct<10||s.temp>=80)
 card('MQ Solar',s.solar,'Trong 15 giây · MPPT '+s.chg.join('/')+' · Inverter '+s.inv.join('/'),s.chg[0]<s.chg[1])
 card('MQTT · Chuông cửa',s.mqtt?'Đã kết nối':'Mất kết nối','Chuông gần nhất · '+(s.ring?new Date(s.ring*1000).toLocaleString():'Chưa ghi nhận'),!s.mqtt)
 card('Công suất tổng qua MQTT',s.solar_age==null?'Chưa có mẫu':s.solar_age+' giây trước','Cần đủ dữ liệu từ các MPPT',s.solar_age==null||s.solar_age>=15)
 card('Gateway · Lần đọc thành công',g==null?'Chưa ghi nhận':g+' giây trước','Lần hỏi gần nhất · '+(s.gateway_status||'Chưa hỏi'),!!s.gateway_status&&s.gateway_status!=='HTTP 200')
 card('Camera · Xem nhanh',c.active?c.fps_5s+' fps':'Đang nghỉ',c.active?'Tuổi ảnh · '+fmt(c.jpeg_age_ms,' ms'):'Mở camera để đo tốc độ',c.active&&!c.fps_5s)
 card('Wi-Fi · wlan0',s.wifi[0]==null?'Không đọc được':s.wifi[0]?'Đã kết nối':'Mất liên kết',s.wifi[1]==null?'Chưa có số đo tín hiệu':s.wifi[1]+' dBm',s.wifi[0]===false)
 card('Watchdog · NVT',s.watchdog?'Đã cấu hình':'Chưa bật','Giới hạn 60 giây',!s.watchdog)
 card('Lưu lịch sử Solar',s.history_ok==null?'Chờ kiểm tra':s.history_ok?'Có thể ghi':'Lỗi ghi · Thử lại sau 15 giây',s.history_last?'Mẫu đã lưu · '+new Date(s.history_last*1000).toLocaleString():'Chưa lưu mẫu',s.history_ok===false)
 el('units').textContent=s.units.length?'':'Chưa đọc được cấu hình systemd';
 s.units.forEach(function(u){
  var row=document.createElement('div');row.style.padding='7px 0';
  var running=u.active==='active';
  row.style.color=running&&u.auto?'#a3efdc':'#ffca76';
  row.textContent=u.name+' · '+(running?'Đang chạy':u.active)+' · '+(u.auto?(u.name==='nvt-wifi'?'Theo NVT':'Tự khởi động'):'Kiểm tra tự khởi động')+' · '+fmt(u.retries,' lần');
  el('units').appendChild(row)
 })
 el('eventsNote').textContent=s.journal_ok===false?'Lỗi lưu nhật ký · Chỉ còn trong RAM':'Ghi thay đổi mỗi phút';
 var events=el('events'),pos=events.scrollTop;
 events.textContent=s.journal.length?'':'Chưa có sự kiện';
 s.journal.forEach(function(e){var row=document.createElement('div');row.textContent=new Date(e[0]*1000).toLocaleString()+' · '+e[1]+(e[1]==='Khởi động dịch vụ NVT'?'':e[2]?' · Đã phục hồi':' · Gián đoạn');events.appendChild(row)})
 events.scrollTop=pos;
 el('stamp').textContent='v2.3.0 · Cập nhật lúc '+new Date().toLocaleTimeString();el('err').textContent=''
}
var busy=false;
function read(){
 if(document.hidden||busy)return;
 busy=true;var x=new XMLHttpRequest();x.open('GET','/api/health');x.timeout=4500;
 x.onloadend=function(){busy=false;try{if(x.status!==200)throw Error();show(JSON.parse(x.responseText))}
 catch(e){el('err').textContent='Không đọc được TX3. Dữ liệu dưới đây có thể đã cũ.'}};x.send()
}
read();setInterval(read,5000);document.addEventListener('visibilitychange',read)
</script></html>"""


# Account-only HTTPS surface. The LAN and admin handlers remain separate.
import secrets, hashlib, ssl
COOKIE22='__Host-nvt22'
HEAD22={'Cache-Control':'private, no-store','X-Frame-Options':'SAMEORIGIN','Referrer-Policy':'no-referrer',
        'X-Content-Type-Options':'nosniff','Content-Security-Policy':"frame-ancestors 'self'; base-uri 'none'; form-action 'self'; object-src 'none'"}
VIEWS22=('phone','tablet','desktop','wall')
def database22():
    path=SESSION.parent/'members.json'
    return json.loads(path.read_text()) if path.exists() else {'users':{},'host':''}

def session_path22(token):
    return SESSION.parent/('login-'+hashlib.sha256(token.encode()).hexdigest()+'.json')

def member22(token,db,host):
    if not token:
        return None
    try:
        record=json.loads(session_path22(token).read_text())
        u=db['users'][record['name']]
        if record['expires']>time.time() and record['epoch']==u['epoch'] and record['host']==host:
            return dict(u,name=record['name'])
    except (KeyError,OSError,ValueError,TypeError):
        pass

def remember22(user,host,label,ttl):
    now=int(time.time())
    live=[]
    for path in SESSION.parent.glob('login-*.json'):
        try:
            row=json.loads(path.read_text())
            if row['expires']<=now or (row['name']==user['name'] and user['epoch']!=row['epoch']):
                path.unlink(missing_ok=True)
            elif row['name']==user['name']:
                live.append((row['expires'],path))
        except (ValueError,OSError,KeyError):
            continue
    for _,path in sorted(live)[:-9]:
        path.unlink(missing_ok=True)
    token=secrets.token_urlsafe(32)
    record=dict(epoch=user['epoch'],name=user['name'],host=host,label=label,id=secrets.token_hex(16),expires=now+ttl)
    with session_path22(token).open('x') as f:
        os.fchmod(f.fileno(),0o600)
        json.dump(record,f)
    return token

def can22(u,platform,device,cap):
    if u['scope']=='all':
        return True
    code=hashlib.sha256(json.dumps([platform,device,cap]).encode()).hexdigest()
    return u['scope']=='select' and code in u['allowed']

def command22(u,raw):
    d=json.loads(raw)
    if (not isinstance(d,dict) or not set(d)<=set(('platform','deviceId','capability','value','gate')) or
        not all(isinstance(d.get(k),str) and d[k] for k in ('platform','deviceId','capability')) or
        type(d.get('gate',False)) is not bool or
        not (type(d.get('value')) is bool or d.get('value') in ('open','close','stop')) or
        not can22(u,d['platform'],d['deviceId'],d['capability'])):
        raise web.HTTPForbidden()
    return json.dumps(d).encode()

def profile22(u,view):
    if view not in VIEWS22 or not re.fullmatch('[0-9a-f]{32}',u['uid']):
        raise web.HTTPBadRequest()
    return SESSION.parent/('profile-'+u['uid']+'-'+view+'.json')

def write_profile22(path,record):
    import tempfile
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        try:
            f.write(json.dumps(record,ensure_ascii=False).encode())
            f.flush()
            os.fsync(f.fileno())
            os.replace(f.name,path)
        finally:
            Path(f.name).unlink(missing_ok=True)

def account_app22(ip,html,handler):
    app=web.Application(client_max_size=1100000)
    failures=[]
    login_lock=asyncio.Lock()
    dummy=secrets.token_bytes(48)
    local=ip+':8446'
    async def dispatch(req):
        db=database22()
        host=req.host.lower()
        if host!=local and (not db['host'] or host!=db['host']):
            raise web.HTTPForbidden()
        if req.headers.get('Origin','https://'+host)!='https://'+host:
            raise web.HTTPForbidden()
        path=req.path
        post=req.method=='POST'
        if req.method not in ('GET','POST') or (post and req.headers.get('Origin')!='https://'+host):
            raise web.HTTPForbidden()
        token=req.cookies.get(COOKIE22,'')
        u=member22(token,db,host)
        def page22(content):
            return web.Response(text=content,content_type='text/html',headers=HEAD22)
        def result(**data):
            return web.json_response(data,headers=HEAD22)
        if path=='/login' and post:
            if req.content_type!='application/json' or (req.content_length or 0)>2048:
                raise web.HTTPBadRequest()
            now=time.monotonic()
            failures[:]=[t for t in failures if now-t<60]
            if login_lock.locked() or len(failures)>=10:
                raise web.HTTPTooManyRequests()
            async with login_lock:
                try:
                    raw=await req.read()
                    if len(raw)>2048:raise web.HTTPBadRequest()
                    d=json.loads(raw)
                    name=d['name'].strip().lower()
                    password=d['password']
                    if not isinstance(password,str) or not 8<=len(password)<=128:
                        raise ValueError
                except (TypeError,KeyError,ValueError,AttributeError):
                    raise web.HTTPBadRequest()
                info=db['users'].get(name)
                auth=bytes.fromhex(info['auth']) if info else dummy
                digest=await asyncio.to_thread(hashlib.pbkdf2_hmac,'sha256',password.encode(),auth[:16],600000,32)
                if not hmac.compare_digest(digest,auth[16:]) or not info or database22()['users'].get(name)!=info:
                    failures.append(now)
                    raise web.HTTPUnauthorized()
                persist=d.get('remember') is True
                ttl=30*86400 if persist else 8*3600
                label=next((v for v in ('iPad','iPhone','Android','Windows','Macintosh','Linux') if v in req.headers.get('User-Agent','')),'Web')
                fresh=remember22(dict(info,name=name),host,label,ttl)
                if u:
                    session_path22(token).unlink(missing_ok=True)
                response=result(ok=True)
                response.set_cookie(COOKIE22,fresh,secure=True,httponly=True,samesite='Strict',path='/',max_age=ttl if persist else None)
                return response
        if path=='/logout' and post:
            if u:
                session_path22(token).unlink(missing_ok=True)
            response=result(ok=True)
            response.set_cookie(COOKIE22,'',max_age=0,path='/',secure=True,httponly=True,samesite='Strict')
            return response
        if not u:
            if path=='/' and not post:
                return page22(LOGIN22)
            raise web.HTTPUnauthorized()
        if req.headers.get('X-Account',u['uid'])!=u['uid']:
            raise web.HTTPUnauthorized()
        if path=='/me' and not post:
            return result(uid=u['uid'])
        if path=='/' and not post:
            view=req.query.get('view','')
            if not view:
                return page22(REDIRECT22)
            record=profile22(u,view)
            data=json.loads(record.read_text()) if record.exists() else {}
            return page22(personal22(html,u,view,data))
        if path=='/profile' and post:
            if req.headers.get('X-Account')!=u['uid'] or not u['edit'] or req.content_type!='application/json':
                raise web.HTTPForbidden()
            record=profile22(u,req.query.get('view'))
            try:
                data=await req.json()
                if not isinstance(data,dict) or set(data)!={'rev','layout','settings','idle'}:
                    raise ValueError
                check_tabs(data['layout'])
                prefs=data['settings']
                if (not isinstance(prefs,dict) or set(prefs)-set('androidLayout title city lat lon x y z c cal face cols height zoom timeout dim mode theme seconds tone6 showDate names hidden widths order extras8 mq gate roller'.split())
                    or not isinstance(prefs.get('title'),str) or not isinstance(prefs.get('names'),dict)
                    or not isinstance(prefs.get('order'),list) or data['idle'] not in (0,1,3,5)):
                    raise ValueError
            except (ValueError,TypeError,RecursionError):
                raise web.HTTPBadRequest()
            if not member22(token,database22(),host):
                raise web.HTTPUnauthorized()
            previous=json.loads(record.read_text()) if record.exists() else {}
            if previous.get('rev',0)!=data['rev']:
                raise web.HTTPConflict()
            data['rev']=secrets.token_hex(12)
            write_profile22(record,data)
            return result(rev=data['rev'])
        if path=='/profile' and not post:
            record=profile22(u,req.query.get('view'))
            return result(rev=json.loads(record.read_text())['rev'] if record.exists() else 0)
        if post:
            if req.headers.get('X-Account')!=u['uid'] or path!='/lan/command' or len(await req.read())>4096:
                raise web.HTTPForbidden()
        elif path not in mq_house.IMAGES and path not in ('/lan/state','/lan/solar','/api/history','/api/health','/api/status','/camera.jpg'):
            raise web.HTTPForbidden()
        if path in ('/camera.jpg','/api/status') and not u['camera']:
            raise web.HTTPForbidden()
        req['member22']=u
        response=await handler(req)
        if path=='/api/health':
            health=json.loads(response.body)
            return result(**{k:health.get(k) for k in ('temp','ram','mqtt','journal','free','history_ok')})
        if not member22(token,database22(),host):
            raise web.HTTPUnauthorized()
        return response
    app.router.add_route('*','/{tail:.*}',dispatch)
    return app

LOGIN22="""<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Đăng nhập · NVT Home</title><style>
*{box-sizing:border-box}body{background:radial-gradient(ellipse at top left,#165168,#081523 75%);margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;font:16px -apple-system,Segoe UI,sans-serif;color:#ebf5ff}
form{width:92%;max-width:410px;border-radius:24px;padding:30px;background:#112b3ee6;border:1px solid #ffffff26;box-shadow:0 25px 70px #0004}
h1{font-size:26px;margin:14px 0 25px}small{color:#78ead2;letter-spacing:3px}input,button{font:inherit}input:not([type=checkbox]),button{display:block;padding:14px;margin:8px 0 19px;width:100%;border-radius:12px;border:1px solid #36546c;background:#091c2b;color:white}button{background:#7aebd4;color:#082436;font-weight:bold;margin:24px 0 0;cursor:pointer}#err{color:#ffc594}label{color:#c7dae6}
</style><form id="login" method="post" action="/login"><small>NVT HOME · TX3</small><h1>Đăng nhập Dashboard</h1>
<label>Tài khoản<input required autocomplete="username" name="user" autocapitalize="none" maxlength="32"></label>
<label>Mật khẩu<input type="password" required autocomplete="current-password" name="pass" maxlength="128"></label>
<label><input type="checkbox" name="keep"> Ghi nhớ 30 ngày trên máy riêng</label>
<button>Đăng nhập</button><p id="err" role="alert"></p></form><script>
document.getElementById('login').onsubmit=function(e){
 e.preventDefault();var f=this,b=f.querySelector('button'),err=document.getElementById('err');b.disabled=true;err.textContent='Đang đăng nhập…';
 fetch('/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:f.user.value,password:f.pass.value,remember:f.keep.checked})}).then(function(r){
 if(r.ok){location.replace('/');return}err.textContent=r.status===429?'Thử lại sau 60 giây.':'Kiểm tra tài khoản và mật khẩu.';b.disabled=false;f.pass.value=''
 }).catch(function(){err.textContent='Mất kết nối TX3.';b.disabled=false})
};</script></html>"""
REDIRECT22="""<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><body style="background:#091727"><script>
var view=localStorage.getItem('view22');if(['phone','tablet','desktop','wall'].indexOf(view)<0)view=Math.min(innerWidth,innerHeight)<600?'phone':innerWidth<1200||navigator.maxTouchPoints>1?'tablet':'desktop';
location.replace('/?view='+view)
</script>"""

STYLE22="""
#brief22{position:absolute;top:0;left:0;right:0;height:76px;padding:12px 0;border-radius:16px;background:linear-gradient(110deg,#165064,#16324b);display:flex;align-items:center}
#brief22 span{flex:1;text-align:center;color:#c6d9e8;font-size:12px}
#brief22 b{display:block;margin-top:5px;color:#87eed4;font-size:17px}
#brief22[hidden]{display:none}
#member22{font-weight:700;min-width:42px;padding:9px;white-space:nowrap}
#preview22{position:fixed;top:0;left:0;right:0;bottom:0;background:#05131ff5;z-index:14;text-align:center;overflow:auto}
#preview22 iframe{display:block;margin:8px auto;border:1px solid #7899a6;border-radius:12px}
#menu22 button{margin:4px;min-height:44px}
#menu22 select{font:inherit;padding:12px;border-radius:10px;background:#193a53;color:white}
#push20,#pull20,#cloud7,#logout,#sync,#learn,#setupMQ,#pin{display:none!important}
body.noEdit22 #gear,body.noCam22 #build11,body.noCam22 #camera5,body.noCam22 #cam{display:none!important}
@media(max-width:820px){
header #title,header #date,header #build11{display:none!important}
header #clock{font-size:19px}header button{min-width:40px;font-size:13px;padding:8px!important}
header{display:flex!important;align-items:center;justify-content:space-between;overflow:auto}
#gear,#pick8,#member22{white-space:nowrap}#badge{max-width:90px;overflow:hidden;font-size:11px}
#nav20 button{min-width:76px;font-size:14px;padding:8px 12px}
#board #cards{grid-template-columns:minmax(0,1fr)!important}#cards article{grid-column:1!important}
#modal .box:not(.cameraBox){width:96vw;max-height:94vh;overflow:auto;padding:13px}
#modal input,#modal select{max-width:100%;font-size:16px}
#tools21{overflow-x:auto}#board .mask21 span{font-size:11px}
}
"""
SCRIPT22=r"""
var person22=DATA22,rev22=person22.saved.rev||0,cache22={},dirty22=false,saving22=false,conflict22=false,saveTimer22,ready22=false;
var store22={getItem:function(k){return cache22[k]||null},setItem:function(k,v){cache22[k]=v;if(ready22&&['mq49','nvt.pages20','nvt.return20'].indexOf(k)>=0)changed22()},removeItem:function(k){delete cache22[k]}};
if(person22.saved.settings)cache22.mq49=JSON.stringify(person22.saved.settings);
if(person22.saved.layout)cache22['nvt.pages20']=JSON.stringify(person22.saved.layout);
cache22['nvt.return20']=String(person22.saved.idle||0);
if(!person22.camera)store22.nvtBell='off';
function brief22(){
 var bar=$('brief22');if(!bar||bar.hidden)return;
 var s=lastMQ&&Date.now()-lastMQ<15000&&state.solar||{};
 ['solar','home','grid'].forEach(function(k){var v=s[k]&&s[k].p;$('watts22'+k).textContent=typeof v==='number'&&isFinite(v)?Math.round(v)+' W':'—'})
}
setInterval(brief22,3000);
if(!person22.edit)document.body.classList.add('noEdit22');
if(!person22.camera)document.body.classList.add('noCam22');
function changed22(){
 if(!person22.edit)return;dirty22=true;clearTimeout(saveTimer22);saveTimer22=setTimeout(sync22,350)
}
function sync22(){
 if(!dirty22||saving22||conflict22)return;
 var payload={layout:bundle21(pages20,home21),settings:prefsData7(cfg),idle:idle20,rev:rev22};
 saving22=true;dirty22=false;
 fetch('/profile?view='+person22.view,{method:'POST',headers:{'Content-Type':'application/json','X-Account':person22.uid},body:JSON.stringify(payload)}).then(function(r){
 if(r.status===401){expired22();return}
 if(r.status===409){conflict22=true;throw Error('Bố cục đã đổi trên máy khác. Tải lại để nhận bản mới.')}
 if(!r.ok)throw Error('Chưa lưu được. Kiểm tra kết nối hoặc giảm dung lượng ảnh.');
 return r.json()
 }).then(function(x){saving22=false;if(!x)return;rev22=x.rev;if(dirty22)sync22();else msg('Đã lưu trên TX3')}).catch(function(e){dirty22=true;saving22=false;msg(e.message)})
}
function expired22(){dirty22=saving22=false;work21=null;document.body.textContent='Phiên đã kết thúc';location.replace('/')}
function check22(){
 if(document.hidden)return;
 fetch('/me').then(function(r){if(r.status===401){expired22();return}return r.json()}).then(function(u){
 if(!u)return;if(u.uid!==person22.uid){expired22();return}
 if(dirty22||saving22||work21||editing||pop)return;
 fetch('/profile?view='+person22.view).then(function(r){return r.json()}).then(function(x){if(x.rev!==rev22&&!work21&&!editing&&!dirty22&&!saving22&&!pop)location.reload()}).catch(function(){})
 }).catch(function(){})
}
window.addEventListener('pageshow',function(e){if(e.persisted)location.reload()});
document.addEventListener('visibilitychange',check22);setInterval(check22,20000);
window.addEventListener('beforeunload',function(e){if(dirty22||saving22||work21){e.preventDefault();e.returnValue=''}});
function menuAccount22(){
 var choices={phone:'Điện thoại',tablet:'Máy tính bảng',desktop:'Máy tính',wall:'Màn hình treo tường'};
 modal('account22','<div id=menu22><div class=row><h2>'+esc(person22.name)+'</h2><button onclick="closeBox()">Đóng</button></div><p>'+choices[person22.view]+' · '+(person22.edit?'Tự lưu bố cục theo tài khoản':'Không có quyền lưu bố cục')+'</p><select id=choose22></select><button id=switch22>Mở</button><button id=auto22>Tự nhận diện</button><button id=demo22>Xem trước và chỉnh</button><p id=state22></p><button id=try22>Lưu lại</button><button id=exit22>Đăng xuất</button></div>');
 Object.keys(choices).forEach(function(k){$('choose22').add(new Option(choices[k],k))});$('choose22').value=person22.view;
 $('state22').textContent=conflict22?'Có bản mới trên máy khác. Tải lại trang để đồng bộ.':dirty22||saving22?'Đang chờ lưu lên TX3.':'';
 $('try22').hidden=!dirty22||conflict22;$('try22').onclick=sync22;
 $('switch22').onclick=function(){localStorage.setItem('view22',$('choose22').value);location.href='/'};
 $('auto22').onclick=function(){localStorage.removeItem('view22');location.href='/'};
 $('demo22').hidden=window.self!==window.top||!person22.edit||innerWidth<850;
 $('demo22').onclick=function(){
 var k=$('choose22').value,wh={phone:[390,844],tablet:[1024,768],desktop:[1440,900],wall:[1024,768]}[k];closeBox();
 var wrap=make21(document.body,'div','');wrap.id='preview22';var quit=make21(wrap,'button','','Đóng bản xem trước');
 var frame=make21(wrap,'iframe','');frame.width=wh[0];frame.height=wh[1];frame.src='/?view='+k;
 quit.onclick=function(){if(frame.contentWindow.work21||frame.contentWindow.dirty22||frame.contentWindow.saving22)return alert('Hãy lưu hoặc hủy thay đổi trước.');wrap.remove();check22()}
 };
 $('exit22').onclick=function(){fetch('/logout',{method:'POST'}).then(function(r){if(r.ok){dirty22=saving22=false;location.replace('/')}})}
}
"""
def personal22(html,u,view,record):
    info=dict(view=view,uid=u['uid'],name=u['name'],edit=u['edit'],camera=u['camera'],saved=record)
    script=SCRIPT22.replace('DATA22',json.dumps(info).replace('<',r'\u003c'))
    result=html.replace('localStorage','store22').replace('</style>',STYLE22+'</style>',1)
    result=result.replace('</header>','<button id=member22 aria-label="Tài khoản">☰</button></header>',1)
    result=result.replace("'use strict';","'use strict';"+script,1)
    result=result.replace("if(job)job.x=x;", "x.setRequestHeader('X-Account',person22.uid);if(job)job.x=x;")
    result=result.replace("function base21(){","function base21(){if(person22.view==='phone'&&!active20)return [item21('cards',0,0,24,16)];")
    result=result.replace("x.onload=function(){if(job&&", "x.onload=function(){if(x.status===401){check22()}if(job&&")
    result=result.replace("b.disabled=!state.lanControl||!!test", "b.disabled=window.self!==window.top||!!(a&&!a[1].can22)||!state.lanControl||!!test")
    result=result.replace('function offer7(){','function offer7(){return;')
    result=result.replace("function camera(bell,test){","function camera(bell,test){if(!person22.camera)return msg('Chưa có quyền camera.');")
    result=result.replace("function frame(){","function frame(){if(!person22.camera)return;")
    result=result.replace("function send(d,c,value){","function send(d,c,value){if(window.top!==window.self||!c.can22)return msg('Kênh này chỉ được xem.');")
    result=result.replace("function btn(v,label,cl,disabled){","function btn(v,label,cl,disabled){if(!c.can22||window.top!==window.self)disabled=true;")
    result=result.replace("function settings(){","function settings(){if(!person22.edit)return;")
    result=result.replace("function editor20(a,idle){","function editor20(a,idle){if(!person22.edit)return;")
    result=result.replace("<main id=board>","<main id=board><div id=brief22 hidden><span>Mặt trời<b id=watts22solar>—</b></span><span>Tiêu thụ<b id=watts22home>—</b></span><span>Điện lưới<b id=watts22grid>—</b></span></div>",1)
    result=result.replace("function place20(){","""function place20(){
 $('brief22').hidden=true;
 if(!active20&&!activeGrid21()&&person22.view==='phone'&&!editing){
   ['pv','cam','calendar','weather'].forEach(function(id){$(id).style.display='none'});$('cam').hidden=true;
   var e=$('cards');e.style.display='';e.hidden=false;e.style.left='0px';e.style.top='86px';e.style.width='100%';e.style.height='calc(100% - 86px)';$('brief22').hidden=false;brief22();$('pick8').style.display='';return
 }""")
    result=result.replace('var nav20=document.createElement',"""if(!person22.saved.layout&&person22.view==='phone'){
 pages20=[{name:'Điện mặt trời',type:'solar',filter:'',cols:1,size:60},{name:'Lịch',type:'date',filter:'',cols:1,size:50}];
 if(person22.camera)pages20.push({name:'Camera',type:'watch',filter:'',cols:1,size:50})
 }
 if(!person22.saved.settings&&person22.view==='desktop')cfg.cols=2;
 if(!person22.camera)cfg.mode='calendar';
 if(!person22.saved.settings&&person22.view==='wall')idle20=1;
 $('member22').onclick=menuAccount22;ready22=true;
 var nav20=document.createElement""")
    result=result.replace("msg('Đã lưu tab trên máy này.')","msg('Đang đồng bộ với TX3…')")
    result=result.replace('<h3>Bản dùng chung trên TX3</h3>','<div hidden><h3>Bản dùng chung trên TX3</h3>').replace('Tải từ TX3</button>', 'Tải từ TX3</button></div>')
    return result

def application(nvt,ip,html):
    started=time.monotonic()
    gateway=[None,None]
    monitor=Monitor()
    solar=Solar()
    app=web.Application(client_max_size=2**20)
    origin='http://'+ip+':8080'
    common={'Cache-Control':'no-store','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer'}
    async def startup(app):
        nonlocal client
        async with ClientSession(timeout=ClientTimeout(total=25),cookie_jar=DummyCookieJar()) as client:
            if os.getenv('STATE_DIRECTORY'):
                monitor.archive=await asyncio.to_thread(read_journal,monitor.path)
                monitor.add([int(time.time()),'Khởi động dịch vụ NVT',True])
                maintenance=asyncio.create_task(monitor.maintain())
            else:
                maintenance=None
            task=asyncio.create_task(solar.run(client,nvt))
            watcher=asyncio.create_task(monitor.watch(nvt,solar,task))
            try:
                yield
            finally:
                if maintenance:
                    maintenance.cancel()
                    await asyncio.gather(maintenance,return_exceptions=True)
                    await monitor.flush()
                watcher.cancel()
                task.cancel()
                await asyncio.gather(task,watcher,return_exceptions=True)
    client=None
    app.cleanup_ctx.append(startup)

    async def handle(req):
        member=req.get('member22')
        auth=nvt.token.decode() if member else req.headers.get('Authorization','')
        path=req.path
        if not member and (path.startswith('/lan/') or path.startswith('/dashboard')):
            if req.headers.get('Host')!=origin[7:] or req.headers.get('Origin',origin)!=origin:
                raise web.HTTPForbidden()
        if not hmac.compare_digest(auth.encode(),nvt.token):
            raise web.HTTPUnauthorized(headers={'WWW-Authenticate':'Basic realm="NVT"'})
        if path=='/admin' and req.method=='GET':
            raise web.HTTPFound(location='https://'+ip+':8445/admin')
        if path in ('/health','/api/health') and req.method=='GET':
            if path=='/health':
                return web.Response(text=HEALTH,content_type='text/html',headers=common)
            report=health(nvt,solar,started,gateway)
            report.update(units=monitor.units,journal=monitor.archive,journal_ok=monitor.disk_ok,
                          history_ok=getattr(nvt,'history_ok',None),history_last=getattr(nvt,'history_last',None))
            report.update(wifi=monitor.wifi,events=monitor.events,watchdog=bool(os.getenv('WATCHDOG_USEC')))
            return web.json_response(report,headers=common)
        if path in mq_house.IMAGES and req.method in ('GET','HEAD'):
            return mq_house.image_response(ROOT,path)
        if path in ('/dashboard','/dashboard/'):
            return web.Response(text=html,content_type='text/html',headers=common)
        if path.startswith('/lan/'):
            cfg=session()
            permission=member['scope']!='view' if member and cfg.get('cookie') else access(cfg,req.remote)
            if permission is None:
                return web.json_response(dict(error='ip' if cfg.get('cookie') else 'unpaired',
                                               ip=req.remote),status=401,headers=common)
            route=path[4:]
            h=headers(cfg['cookie'])
            if req.headers.get('X-MQ')!='1':
                raise web.HTTPForbidden()
            if route=='/tabs':
                path=SESSION.parent/'dashboard-tabs.json'
                try:
                    if req.method=='GET':
                        return web.json_response(check_tabs(json.loads(path.read_text())),headers=common)
                    if req.method!='POST' or not permission or req.headers.get('Origin')!=origin:
                        raise web.HTTPForbidden()
                    payload=await req.read()
                    if len(payload)>1048576 or session()!=cfg:
                        raise web.HTTPForbidden()
                    store_tabs(path,json.loads(payload))
                    return web.json_response(dict(saved=True),headers=common)
                except FileNotFoundError:
                    raise web.HTTPNotFound()
                except (ValueError,RecursionError):
                    raise web.HTTPBadRequest()
            if req.method=='GET' and route=='/solar':
                if solar_cfg(cfg)!=solar.cfg:
                    return web.json_response(dict(rows=[],note='Đang đổi phiên MQ'),headers=common)
                return web.json_response(solar.snapshot(time.monotonic()),headers=common)
            if req.method=='GET' and route=='/state':
                try:
                    async with client.get(CLOUD+route,headers=h,allow_redirects=False) as r:
                        if r.status!=200:
                            monitor.track('Gateway',False)
                            gateway[1]="HTTP "+str(r.status)
                            return web.json_response({},status=r.status,headers=common)
                        data=await r.json(content_type=None)
                        monitor.track('Gateway',True)
                        gateway[:]=[time.monotonic(),"HTTP 200"]
                        latest=session()
                        permission=member['scope']!='view' if member else access(latest,req.remote)
                        if permission is None:
                            return web.json_response(dict(error='ip',ip=req.remote),status=401,headers=common)
                        if latest.get('cookie')!=cfg.get('cookie'):
                            return web.json_response({},status=409,headers=common)
                        if member:
                            if not member['camera']:
                                data.pop('ring',None)
                            for device in data.get('devices',[]):
                                for cap in device.get('caps',[]):
                                    cap['can22']=can22(member,device['platform'],device['id'],cap['id'])
                        data['lanControl']=permission
                        return web.json_response(data,headers=common)
                except (asyncio.TimeoutError,OSError,ValueError,ClientError):
                    monitor.track('Gateway',False)
                    gateway[1]="Lỗi kết nối hoặc dữ liệu"
                    return web.json_response({},status=502,headers=common)
            if req.method!='POST' or (not member and req.headers.get('Origin')!=origin):
                raise web.HTTPForbidden()
            if route not in ('/prefs','/sync','/command'):
                raise web.HTTPForbidden()
            data=await req.read()
            if member:
                try:
                    data=command22(member,data)
                except (ValueError,KeyError,TypeError,RecursionError):
                    raise web.HTTPBadRequest()
                if not member22(req.cookies.get(COOKIE22),database22(),req.host.lower()):
                    raise web.HTTPUnauthorized()
            if not permission:
                if route!='/prefs':
                    raise web.HTTPForbidden()
                try:
                    if json.loads(data)!={'action':'read'}:
                        raise web.HTTPForbidden()
                except (ValueError,RecursionError):
                    raise web.HTTPForbidden()
                data=b'{"action":"read"}'
            if session()!=cfg:
                raise web.HTTPForbidden()
            async with client.post(CLOUD+route,headers=h,data=data,allow_redirects=False) as r:
                return web.Response(body=await r.read(),status=r.status,content_type='application/json',headers=common)
        if req.method=='POST' and path in ('/api/solar','/api/doorbell'):
            role=access(session(),req.remote)
            if role is False or (role is None and req.remote!=ip):
                raise web.HTTPForbidden()
        if req.content_length and req.content_length>4096:
            raise web.HTTPRequestEntityTooLarge(max_size=4096,actual_size=req.content_length)
        data=await req.read()
        env={'PATH_INFO':path,'REQUEST_METHOD':req.method,'HTTP_AUTHORIZATION':auth,
             'CONTENT_LENGTH':str(len(data)),'wsgi.input':io.BytesIO(data)}
        result={}
        def start(status,headers):
            result.update(status=int(status[:3]),headers=headers)
        body=await asyncio.to_thread(nvt.app,env,start)
        if isinstance(body,list):
            return web.Response(body=b''.join(body),**result)
        response=web.StreamResponse(**result)
        try:
            await response.prepare(req)
            while True:
                chunk=await asyncio.to_thread(next,body,None)
                if chunk is None:
                    break
                await response.write(chunk)
        finally:
            body.close()
        return response
    async def https22(app):
        cred=Path(os.environ['CREDENTIALS_DIRECTORY'])
        runner=web.AppRunner(account_app22(ip,html,handle),access_log=None)
        try:
            ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(cred/'webcert',cred/'webkey')
            await runner.setup()
            await web.TCPSite(runner,ip,8446,ssl_context=ctx).start()
        except (OSError,ValueError) as exc:
            print('HTTPS 8446:',type(exc).__name__,flush=True)
        try:
            yield
        finally:
            await runner.cleanup()
    app.router.add_route('*','/{path:.*}',handle)
    if os.getenv('CREDENTIALS_DIRECTORY') and (Path(os.environ['CREDENTIALS_DIRECTORY'])/'webcert').exists():
        app.cleanup_ctx.append(https22)
    return app


def install_lan(uuid):
    import install
    install.check(uuid)
    if not (ROOT/'dashboard.py').is_file():
        sys.exit('Cần cài Dashboard HTTPS trước')
    page((ROOT/'dashboard.html').read_text())
    mq_house.install_images(ROOT,CLOUD,install.write)
    unit=Path('/etc/systemd/system/nvt.service.d')
    unit.mkdir(exist_ok=True)
    override=unit/'90-lan.conf'
    dest=ROOT/'lan.py'
    helper=ROOT/'wifi_guard.py'
    old={p:p.read_bytes() if p.exists() else None for p in [override,dest,helper,WIFI_PATH]}
    try:
        install.write(dest,Path(__file__).read_bytes(),0o644)
        install.write(helper,WIFI_SCRIPT,0o644)
        install.write(WIFI_PATH,WIFI_UNIT,0o644)
        install.write(override,LAN_UNIT,0o644)
        install.run('systemctl','daemon-reload')
        install.run('systemctl','restart','nvt')
        time.sleep(4)
        install.run('systemctl','is-active','nvt')
        ip=json.loads((ROOT/'nvt.json').read_text())['ip']
        import http.client
        conn=http.client.HTTPConnection(ip,8080,timeout=5)
        conn.request('GET','/dashboard')
        if conn.getresponse().status!=401:
            raise RuntimeError('Dashboard chưa sẵn sàng')
        print('http://'+ip+':8080/dashboard')
    except BaseException:
        if old[WIFI_PATH] is None and WIFI_PATH.exists():
            os.spawnlp(os.P_WAIT,'systemctl','systemctl','stop','nvt-wifi.service')
        for p,content in old.items():
            if content is None:
                p.unlink(missing_ok=True)
            else:
                install.write(p,content,0o644)
        install.run('systemctl','daemon-reload')
        install.run('systemctl','restart','nvt')
        raise


if __name__=='__main__':
    import uuid
    if sys.argv[1:]==['serve']:
        import server
        cfg=json.loads((Path(os.environ['CREDENTIALS_DIRECTORY'])/'config').read_text())
        server.token=b'Basic '+base64.b64encode(('admin:'+cfg['password']).encode())
        server.init()
        server.client=server.mqtt_start()
        html=page((ROOT/'dashboard.html').read_text())
        web.run_app(application(server,cfg['ip'],html),host=cfg['ip'],port=8080,access_log=None)
    elif os.geteuid():
        sys.exit('Cần sudo')
    elif len(sys.argv)==3 and sys.argv[1]=='setup':
        try:
            current=session()
            if not current.get('cookie'):
                asyncio.run(pair(sys.argv[2],False))
            elif current.get('ip')!=sys.argv[2]:
                sys.exit('IP hiện tại khác phiên đã lưu. Kiểm tra bằng lan.py status')
            else:
                print('Giữ phiên Gateway hiện có.')
            if not session().get('ids'):
                asyncio.run(setup_mq())
            else:
                print('MQ đã cấu hình. Dùng lan.py mq để thay đổi.')
        except KeyboardInterrupt:
            sys.exit('Đã hủy')
    elif sys.argv[1:]==['mq']:
        try:
            asyncio.run(setup_mq())
        except KeyboardInterrupt:
            sys.exit('Đã hủy')
    elif sys.argv[1:]==['status']:
        cfg=session()
        print('Gateway đã lưu cho '+cfg['ip'] if cfg else 'Chưa ghép Gateway')
        print('Thiết bị MQ đã lưu:',len(cfg.get('ids',[])))
    elif len(sys.argv)==3 and sys.argv[1]=='install':
        install_lan(str(uuid.UUID(sys.argv[2])))
    elif len(sys.argv)==3 and sys.argv[1] in ('pair','pair-control'):
        try:
            asyncio.run(pair(sys.argv[2],sys.argv[1]=='pair-control'))
        except KeyboardInterrupt:
            sys.exit('Đã hủy ghép Gateway.')
    elif sys.argv[1:]==['remove']:
        import install
        if WIFI_PATH.exists():
            install.run('systemctl','stop','nvt-wifi.service')
            WIFI_PATH.unlink()
            (ROOT/'wifi_guard.py').unlink(missing_ok=True)
        Path('/etc/systemd/system/nvt.service.d/90-lan.conf').unlink(missing_ok=True)
        SESSION.unlink(missing_ok=True)
        install.run('systemctl','daemon-reload')
        install.run('systemctl','restart','nvt')
    else:
        sys.exit('install UUID | pair IP | pair-control IP | remove')

