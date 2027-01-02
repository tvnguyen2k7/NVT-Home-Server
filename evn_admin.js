function evn52show(d,op){
 var box=el('evn52summary');box.textContent='';
 if(op==='status'||op==='save'||op==='disable'){
  el('evn52user').value=d.username||'';el('evn52cust').value=d.customer||'';el('evn52share').value=d.share||'';el('evn52interval').value=String(d.interval||180)
 }
 el('evn52pw').value='';
 var list=el('evn52customers');list.textContent='';(d.customers||[]).forEach(function(code){var o=document.createElement('option');o.value=code;list.appendChild(o)});
 el('evn52note').textContent=(!d.configured?'Chưa kết nối EVN':d.error|| (d.running||d.pending?'Đang chờ/đọc EVN. Bấm Trạng thái sau ít phút.':d.updated?'Đồng bộ '+d.updated:'Đã lưu, chờ đồng bộ'))+(op==='refresh'?' · Đã yêu cầu đồng bộ (tối thiểu 60 giây giữa yêu cầu).':'');
 function line(t){var p=document.createElement('p');p.textContent=t;box.appendChild(p)}
 var v=d.data;if(v){line('Ngày gần nhất: '+(v.last?v.last.day+' · '+v.last.kwh+' kWh':'—'));line('Tháng '+v.monthLabel+': '+(v.month==null?'—':v.month+' kWh')+' · '+v.monthDays+' ngày');line('Hóa đơn gần nhất: '+(v.bills[0]&&v.bills[0].total!=null?v.bills[0].total.toLocaleString('vi-VN')+' đ':'—'));line('Tiền nợ: '+(v.debt==null?'—':v.debt.toLocaleString('vi-VN')+' đ'))}
}
el('evn52save').onclick=function(){run('evn52',{op:'save',username:el('evn52user').value,evnPassword:el('evn52pw').value,customer:el('evn52cust').value,share:el('evn52share').value,interval:Number(el('evn52interval').value)})};
el('evn52status').onclick=function(){run('evn52',{op:'status'})};
el('evn52refresh').onclick=function(){run('evn52',{op:'refresh'})};
el('evn52disable').onclick=function(){if(confirm('Ngắt liên kết EVN và xóa thông tin đăng nhập? Lịch sử trên TX3 vẫn giữ.'))run('evn52',{op:'disable'})};
