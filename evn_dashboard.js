;(function(){
 var evn=null,next=0,busy=false,dialog=null;
 function num(v,u,d){return typeof v==='number'&&isFinite(v)?v.toLocaleString('vi-VN',{maximumFractionDigits:d})+' '+u:'—'}
 function node(p,tag,t,cl){var e=document.createElement(tag);if(t!=null)e.textContent=t;if(cl)e.className=cl;p.appendChild(e);return e}
 function sub(){return !evn?'Đang đọc dữ liệu…':!evn.available?'Chưa được cấp quyền hoặc chưa cấu hình':evn.error?evn.error:evn.pending||evn.running?'Đang đồng bộ EVN…':evn.updated?'EVN · '+evn.updated.slice(0,16).replace('T',' '):'Chưa có số liệu'}
 function refresh(force){
  if(busy||(!force&&Date.now()<next)||document.hidden)return;busy=true;next=Date.now()+60000;
  var x=new XMLHttpRequest();x.open('GET','/lan/solar?evn52=1');x.setRequestHeader('X-Account',person22.uid);x.timeout=7000;
  x.onloadend=function(){busy=false;try{evn=x.status===200?JSON.parse(x.responseText):null}catch(e){evn=null}
   if(!evn)next=Date.now()+15000;
   try{window.updateEVN52();if(dialog)details()}catch(e){}
  };x.send()
 }
 function details(){
  if(!dialog)return;
  var body=dialog.querySelector('.evn52body');body.textContent='';
  node(body,'p',sub(),'evn52status');
  var d=evn&&evn.data;if(!d)return;
  var grid=node(body,'div',null,'evn52metrics');
  function metric(label,val){var el=node(grid,'div',null,'evn52metric');node(el,'small',label);node(el,'strong',val)}
  metric(d.last?'Ngày '+d.last.day:'Ngày gần nhất',num(d.last&&d.last.kwh,'kWh',2));
  metric('Tháng '+d.monthLabel+' · '+d.monthDays+' ngày có dữ liệu',num(d.month,'kWh',2));
  metric('Hóa đơn gần nhất',num(d.bills[0]&&d.bills[0].total,'đ',0));
  metric('Tiền còn nợ',num(d.debt,'đ',0));
  metric('Chỉ số công tơ',num(d.reading,'kWh',2));
  if(d.period)metric('Kỳ chốt '+d.period.start+' – '+d.period.end,num(d.period.kwh,'kWh',2));
  node(body,'p','EVN cung cấp số điện đã chốt, không phải công suất tức thời. Tháng này chỉ cộng ngày có dữ liệu.');
  node(body,'h3','Sản lượng theo ngày');
  var max=Math.max.apply(null,[1].concat(d.days.map(function(r){return r.kwh||0})));
  d.days.slice().reverse().forEach(function(row){var line=node(body,'div',null,'evn52bar');node(line,'span',row.day.slice(5));var track=node(line,'div');var fill=node(track,'i');fill.style.width=Math.max(0,Math.min(100,100*(row.kwh||0)/max))+'%';node(line,'b',num(row.kwh,'kWh',2))});
  node(body,'h3','Hóa đơn');
  d.bills.forEach(function(row){var line=node(body,'div',null,'evn52row');node(line,'span',row.month+'/'+row.year+' · '+num(row.kwh,'kWh',2));node(line,'b',num(row.total,'đ',0));node(line,'small',row.status==='DATT'?'Đã thanh toán':row.status==='CHUATT'?'Chưa thanh toán':row.status==='TTOANMOTPHAN'?'Thanh toán một phần':'Chưa rõ')});
  node(body,'h3','Lịch ngừng cấp điện');
  if(!d.outageChecked)node(body,'p','Chưa có dữ liệu lịch ngừng cấp điện.');
  else if(!d.outages.length)node(body,'p','Chưa có lịch tương lai trong dữ liệu gần nhất.');
  d.outages.forEach(function(r){node(body,'p',r.start.replace('T',' ')+' – '+r.end.replace('T',' '))});
 }
 window.openEVN52=function(){
  if(dialog||work21||editing||pop)return;
  dialog=node(document.body,'section',null,'evn52dialog');dialog.setAttribute('role','dialog');dialog.setAttribute('aria-label','Điện EVN');
  var top=node(dialog,'div',null,'evn52top'),back=node(top,'button','‹ Quay lại');back.onclick=function(){dialog.remove();dialog=null};
  node(top,'strong','Điện EVN');var retry=node(top,'button','Làm mới');retry.onclick=function(){refresh(true)};
  node(dialog,'div',null,'evn52body');details();refresh(true);back.focus()
 };
 window.updateEVN52=function(){
  var g=activeGrid21();if(!g)return;
  g.forEach(function(t,i){
   if(t.kind!=='evn52')return;var e=widget21(t,i);if(!e)return;
   refresh(false);
   var d=evn&&evn.data;
   var str=JSON.stringify([sub(),d&&d.last,d&&d.month]);if(e._evn52===str)return;e._evn52=str;
   e.textContent='';e.classList.add('evn52tile');
   node(e,'small','Điện EVN');node(e,'strong',num(d&&d.last&&d.last.kwh,'kWh',2));node(e,'small',d&&d.last?d.last.day+' · tháng '+num(d.month,'kWh',1):sub());
   if(d&&(evn.error||evn.running))node(e,'small',sub());
   var b=node(e,'button','Chi tiết ›');b.onclick=function(){window.openEVN52()}
  })
 };
 function mount(){
  var sheet=document.getElementById('energy36');if(!sheet)return;
  var top=sheet.querySelector('.head36');if(!top||top.querySelector('.evn52link'))return;
  var b=node(top,'button','Điện EVN','evn52link');b.onclick=function(){window.openEVN52()}
 }
 function start(){if(document.body)new MutationObserver(mount).observe(document.body,{childList:true,subtree:true});mount()}
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start()
})();
