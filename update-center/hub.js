'use strict';
const $ = id => document.getElementById(id);
const viaCloud=location.hostname.endsWith('.workers.dev');
const CACHE_KEY = 'nvt-hub-catalog-v1';
const MODE_KEY = 'nvt-hub-mode-v1';
const services = {
  dashboard: ['D', 'NVT Dashboard', 'Nhà thông minh · Camera · Solar'],
  admin: ['A', 'NVT Admin', 'Tài khoản · Thiết bị · Bố cục Dashboard'],
  bms: ['B', 'NVT BMS Monitor', 'Pin · Pack · ESP32 OTA'],
  update: ['↻', 'NVT Update Center', 'Kiểm tra · Cập nhật · Khôi phục']
};
const read = key => {if(viaCloud)return null;try {return localStorage.getItem(key);} catch (_) {return null;}};
function save(key,value) {if(viaCloud)return false;try {localStorage.setItem(key,value);return localStorage.getItem(key)===value;} catch (_) {return false;}}
function validURL(value) {
  if (typeof value !== 'string' || value.length > 512) return false;
  try {
    const u=new URL(value);
    return (u.protocol==='https:' || u.protocol==='http:') && !u.username && !u.password && !u.search && !u.hash;
  } catch (_) {return false;}
}
function clean(data) {
  if (!data || data.schema!==1 || !Array.isArray(data.services)) return null;
  const output=[];
  for (const id of Object.keys(services)) {
    const row=data.services.find(r=>r && r.id===id);
    if (!row) return null;
    const result={id};
    for(const m of ['lan','remote']) {
      if (!Array.isArray(row[m]) || row[m].length>4) return null;
      if (row[m].some(v=>!v || typeof v.label!=='string' || v.label.length>100 || !validURL(v.url))) return null;
      result[m]=row[m].map(({label,url})=>({label,url}));
    }
    output.push(result);
  }
  return {schema:1,services:output};
}
let catalog=null, saved=false, swReady=false, promptEvent=null;
try {catalog=clean(JSON.parse(read(CACHE_KEY)));saved=!!catalog;} catch (_) {}
let mode=viaCloud?'remote':read(MODE_KEY)==='remote'?'remote':read(MODE_KEY)==='lan'?'lan':location.hostname.endsWith('.ts.net')?'remote':'lan';
function node(tag,text,cls) {const p=document.createElement(tag);if(text!==undefined)p.textContent=text;if(cls)p.className=cls;return p;}
function feedback(text) {$('feedback').textContent=text;}
function paint() {
  $('lan').setAttribute('aria-pressed',String(mode==='lan'));$('remote').setAttribute('aria-pressed',String(mode==='remote'));
  $('mode-hint').textContent=mode==='lan'?'Dùng Wi-Fi nhà, không cần Tailscale.':'Cloudflare dùng Internet; nút Tailscale cần bật Tailscale.';
  $('setup').hidden=!!catalog;$('services').replaceChildren();
  if(catalog) for(const row of catalog.services) {
    const [icon,title,description]=services[row.id], card=node('article',undefined,'service');
    card.dataset.id=row.id;
    const head=node('div',undefined,'top'), text=node('div');
    head.append(node('span',icon,'service-icon'),text);text.append(node('h2',title),node('p',description));
    card.append(head);const links=node('div',undefined,'linkset');
    for(const [i,entry] of row[mode].entries()) {
      const a=node('a',undefined,i===0?'primary':'subtle');a.href=entry.url;a.target='_blank';a.rel='noopener noreferrer';
      a.append(node('span',entry.label),node('span','↗'));links.append(a);
    }
    if(!row[mode].length) links.append(node('p','Chưa thiết lập địa chỉ cho chế độ này.'));

    card.append(links);$('services').append(card);
  }
  const ready=swReady&&saved;
  $('offline-dot').classList.toggle('waiting',!ready);
  $('offline-status').textContent=ready?'Sẵn sàng mở trang khi đổi mạng':swReady?'Chưa lưu danh sách liên kết':'Chưa xác nhận bộ nhớ ngoại tuyến';
  $('offline-detail').textContent=ready?'Danh sách được lưu trên thiết bị này. Dịch vụ vẫn cần mạng tương ứng.':'Đăng nhập Update Center, đồng bộ liên kết rồi kiểm tra trạng thái trước khi thêm vào màn hình chính.';
  $('forget').disabled=!catalog;
  if(viaCloud){
    $('forget').hidden=true;
    $('offline-status').textContent='Cloudflare Access';
    $('offline-detail').textContent='Danh sách được tải trực tiếp từ TX3 sau khi đăng nhập.';
    $('setup-note').textContent='Đăng nhập Update Center rồi nhấn Mở NVT Hub.';
    $('offline-dot').classList.toggle('waiting',!catalog);
  }
}
function choose(next) {mode=next;save(MODE_KEY,mode);paint();}
async function sync(show=false) {
  if(show) feedback('Đang đồng bộ…');
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),3500);
  try {
    const r=await fetch('/api/hub',{credentials:'same-origin',cache:'no-store',signal:controller.signal,redirect:'error'});
    if(r.status===401) {
      if(viaCloud)catalog=null;
      if(show||!catalog)feedback('Mở Update Center để đăng nhập lại, sau đó mở NVT Hub.');
      return;
    }
    if(!r.ok)throw Error('network');
    const newer=clean(await r.json());if(!newer)throw Error('catalog');
    catalog=newer;saved=save(CACHE_KEY,JSON.stringify(catalog));
    if(viaCloud)feedback('');else if(show||!saved)feedback(saved?'Đã đồng bộ liên kết.':'Thiết bị không cho phép lưu liên kết. Chưa thể dùng ngoại tuyến.');
  } catch(_) {
    if(viaCloud){catalog=null;feedback('Phiên Access hết hạn hoặc mất kết nối. Tải lại trang để kết nối.');return;}
    if(show||!catalog)feedback(catalog?'Không kết nối được TX3; tiếp tục dùng danh sách đã lưu.':'Chưa kết nối được TX3. Hãy về mạng LAN hoặc bật Tailscale nếu mở qua địa chỉ Tailscale.');
  } finally {clearTimeout(timer);paint();}
}
$('lan').addEventListener('click',()=>choose('lan'));
$('remote').addEventListener('click',()=>choose('remote'));
$('refresh').addEventListener('click',()=>sync(true));
$('retry').addEventListener('click',()=>sync(true));
$('forget').addEventListener('click',()=>{
  if(!confirm('Xóa danh sách liên kết đã lưu trên điện thoại này?'))return;
  try {localStorage.removeItem(CACHE_KEY);}catch(_){}
  catalog=null;saved=false;paint();feedback('Đã xóa danh sách trên thiết bị.');
});
if(!viaCloud && 'serviceWorker' in navigator) {
  navigator.serviceWorker.register('/hub/sw.js',{scope:'/hub/',updateViaCache:'none'}).then(()=>navigator.serviceWorker.ready).then(async reg=>{
    if(!reg.active)return;
    const cache=await caches.open('nvt-hub-shell-v3');
    swReady=!!(await cache.match('/hub/')) && !!(await cache.match('/hub/app.js')) && !!(await cache.match('/hub/style.css'));
    paint();
  }).catch(()=>{paint();});
}
window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();promptEvent=e;$('install').hidden=false;});
$('install').addEventListener('click',async()=>{if(!promptEvent)return;await promptEvent.prompt();promptEvent=null;$('install').hidden=true;});
window.addEventListener('appinstalled',()=>{$('install').hidden=true;feedback('Đã thêm NVT Hub vào điện thoại.');});
paint();sync();
