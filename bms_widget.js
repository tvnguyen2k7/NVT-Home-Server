// ES5-compatible with the existing iPad Mini 2 dashboard.
var bmsCache=null,bmsXHR=null,bmsNext=0,bmsSelected=null,bmsLast=0;
function bmsEl(parent,tag,cls,text){
 var e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;parent.appendChild(e);return e
}
function bmsNum(v,n,u){return typeof v==='number'&&isFinite(v)?v.toFixed(n)+(u?' '+u:''):'—'}
function bmsDir(v){return typeof v!=='number'?'Chờ dữ liệu':v>.1?'Đang sạc':v<-.1?'Đang xả':'Đang nghỉ'}
function bmsSet(e,v){if(e.textContent!==v)e.textContent=v}
function bmsMetric(parent,label){var e=bmsEl(parent,'div','bms-metric');bmsEl(e,'small','',label);return bmsEl(e,'b','','—')}
function bmsLine(parent,label,cls){var e=bmsEl(parent,'div','bms-line'+(cls?' '+cls:''));bmsEl(e,'span','',label);return bmsEl(e,'b','','—')}
function bmsCreate(host){
 var r=bmsEl(host,'div','nvt-bms-widget'),head=bmsEl(r,'div','bms-head');bmsEl(head,'b','','Pin lưu trữ');r.status=bmsEl(head,'span','bms-status','Chờ dữ liệu');
 var summary=bmsEl(r,'div','bms-summary'),soc=bmsEl(summary,'div','bms-soc');
 r.soc=bmsEl(soc,'strong','','—%');bmsEl(soc,'small','','SOC tổng');
 var rem=bmsEl(summary,'div','bms-remaining');r.direction=bmsEl(rem,'div','bms-direction','Chờ dữ liệu');
 r.energy=bmsLine(rem,'Năng lượng');var track=bmsEl(rem,'div','bms-track');r.bar=bmsEl(track,'span','');
 r.ah=bmsLine(rem,'Dung lượng');r.time=bmsLine(rem,'Ước tính','bms-time');
 var metrics=bmsEl(r,'div','bms-metrics');r.voltage=bmsMetric(metrics,'Điện áp');r.current=bmsMetric(metrics,'Dòng điện');r.power=bmsMetric(metrics,'Công suất');
 r.packs=bmsEl(r,'div','bms-packs');r.warning=bmsEl(r,'div','bms-warning','');r.packNodes=Object.create(null);host._bmsWidget=r;return r
}
function bmsPack(root,p){
 var b=bmsEl(root.packs,'button','bms-pack');b.type='button';
 b.onclick=function(){bmsSelected=p.id;bmsOpenDetail()};
 var body=bmsEl(b,'span','bms-body');b.fill=bmsEl(body,'span','bms-fill');
 var label=bmsEl(body,'span','bms-body-text');b.current=bmsEl(label,'span','bms-current','—');b.soc=bmsEl(label,'strong','','—%');b.volt=bmsEl(label,'span','bms-volt','—');
 b.name=bmsEl(b,'span','bms-pack-label');b.ah=bmsEl(b,'span','bms-ah','—');return b
}
function bmsDraw(host){
 var r=host._bmsWidget;if(!r||r.parentNode!==host)r=bmsCreate(host);
 r.classList.toggle('bms-small',host.clientHeight<250);
 r.classList.toggle('bms-tiny',host.clientHeight<150);
 r.classList.toggle('bms-narrow',host.clientWidth<200);
 var d=bmsCache||{status:'unavailable',packs:[],warning:'Chờ dữ liệu BMS'};
 if(r._data===d)return;r._data=d;
 bmsSet(r.status,d.status==='unavailable'?'Mất dữ liệu':(d.online_packs||0)+'/'+(d.expected_packs||0)+' online');
 r.status.classList.toggle('bad',d.status!=='online');bmsSet(r.direction,bmsDir(d.current_a));
 bmsSet(r.soc,bmsNum(d.soc_percent,0,'')+'%');r.bar.style.width=(typeof d.soc_percent==='number'?Math.max(0,Math.min(100,d.soc_percent)):0)+'%';
 bmsSet(r.energy,typeof d.remaining_kwh_estimate==='number'?bmsNum(d.remaining_kwh_estimate,2,'')+(typeof d.nominal_kwh_estimate==='number'?' / '+bmsNum(d.nominal_kwh_estimate,2,''):'')+' kWh':'—');
 bmsSet(r.ah,typeof d.remaining_ah==='number'?bmsNum(d.remaining_ah,1,'')+' / '+bmsNum(d.capacity_ah,0,'Ah'):'—');
 var hours=typeof d.current_a==='number'&&Math.abs(d.current_a)>.1&&typeof d.remaining_ah==='number'&&typeof d.capacity_ah==='number'?(d.current_a<0?d.remaining_ah:Math.max(0,d.capacity_ah-d.remaining_ah))/Math.abs(d.current_a):null;
 bmsSet(r.time,hours!=null?bmsNum(hours,1,'giờ'):'—');bmsSet(r.voltage,bmsNum(d.voltage_v,2,'V'));bmsSet(r.current,bmsNum(d.current_a,1,'A'));bmsSet(r.power,bmsNum(d.power_w,0,'W'));
 bmsSet(r.warning,d.warning||'');
 var seen=Object.create(null);(d.packs||[]).forEach(function(p){
  var b=r.packNodes[p.id]||(r.packNodes[p.id]=bmsPack(r,p));seen[p.id]=true;
  b.setAttribute('data-offline',p.online?'false':'true');b.setAttribute('aria-label',p.name+' · '+(p.online?bmsNum(p.soc_percent,0,'%'):'Mất kết nối'));
  b.fill.style.height=(p.online&&typeof p.soc_percent==='number'?Math.max(0,Math.min(100,p.soc_percent)):0)+'%';
  bmsSet(b.soc,p.online?bmsNum(p.soc_percent,0,'%'):'—%');bmsSet(b.current,p.online?bmsNum(p.current_a,1,'A'):'—');bmsSet(b.volt,p.online?bmsNum(p.voltage_v,2,'V'):'Offline');bmsSet(b.name,p.name);
  bmsSet(b.ah,p.online?bmsNum(p.remaining_ah,0,'')+' / '+bmsNum(p.capacity_ah,0,'Ah'):'Mất dữ liệu');
 });
 Object.keys(r.packNodes).forEach(function(id){if(!seen[id]){r.packNodes[id].remove();delete r.packNodes[id]}});
}
function bmsOpenDetail(){
 if(typeof work21!=='undefined'&&work21&&!preview21)return;
 modal('nvtBms','<div class="row"><h2 id="nvt-bms-name">Pack pin</h2><button onclick="closeBox()">Đóng</button></div><p id="nvt-bms-state"></p><div id="nvt-bms-detail"></div>');
 bmsDetail()
}
function bmsDetail(){
 var detail=document.getElementById('nvt-bms-detail');if(!detail||pop!=='nvtBms')return;
 var p=(bmsCache&&bmsCache.packs||[]).filter(function(row){return row.id===bmsSelected})[0];
 bmsSet(document.getElementById('nvt-bms-name'),p?p.name:'Pack pin');
 bmsSet(document.getElementById('nvt-bms-state'),p&&p.online?bmsDir(p.current_a):'Mất dữ liệu');
 detail.textContent='';
 if(!p||!p.online)return;
 [['SOC',bmsNum(p.soc_percent,0,'%')],['Điện áp',bmsNum(p.voltage_v,2,'V')],['Dòng điện',bmsNum(p.current_a,1,'A')],['Công suất',bmsNum(p.power_w,0,'W')],['Dung lượng',bmsNum(p.remaining_ah,1,'')+' / '+bmsNum(p.capacity_ah,1,'Ah')],['Nhiệt độ pin',bmsNum(p.temperature_c,1,'°C')],['Δ Cell',bmsNum(p.cell_delta_mv,1,'mV')],['Thời gian sử dụng',typeof p.bms_uptime_s==='number'?Math.floor(p.bms_uptime_s/86400)+' ngày '+Math.floor(p.bms_uptime_s/3600)%24+'h':'—']].forEach(function(row){var box=bmsEl(detail,'div','');bmsEl(box,'small','',row[0]);bmsEl(box,'b','',row[1])})
}
function bmsPaint(){Array.prototype.forEach.call(document.querySelectorAll('.nvt-bms-widget'),function(r){if(r.offsetWidth&&r.offsetHeight)bmsDraw(r.parentNode)});bmsDetail()}
function bmsTick(){
 if(document.hidden||bmsXHR||Date.now()<bmsNext)return;
 var visible=Array.prototype.some.call(document.querySelectorAll('.nvt-bms-widget'),function(r){return r.offsetWidth&&r.offsetHeight});
 if(!visible&&!document.getElementById('nvt-bms-detail'))return;
 var x=bmsXHR=new XMLHttpRequest();x.open('GET','/api/bms');x.setRequestHeader('X-MQ','1');
 if(typeof person22!=='undefined'&&person22.uid)x.setRequestHeader('X-Account',person22.uid);
 x.timeout=4000;x.onloadend=function(){
  if(bmsXHR!==x)return;bmsXHR=null;var ok=false,parsed=false;
  try{if(x.status===200){var d=JSON.parse(x.responseText);if(!d||!Array.isArray(d.packs))throw Error('schema');bmsCache=d;parsed=true;ok=d.status!=='unavailable'}}catch(ignore){}
  if(!parsed)bmsCache={status:'unavailable',packs:[],warning:'Không kết nối được BMS Monitor'};
  bmsLast=Date.now();bmsNext=bmsLast+(ok?850:2500);bmsPaint()
 };x.send()
}
setInterval(bmsTick,250);document.addEventListener('visibilitychange',function(){if(!document.hidden){if(Date.now()-bmsLast>5000){bmsCache=null;bmsPaint()}bmsNext=0;bmsTick()}});
