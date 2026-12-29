"""NVT 50. Editable details tile, daily BMS energy and local weather icons."""
import runpy,sys,subprocess,os,stat,fcntl,json,time
from pathlib import Path
release=runpy.run_path(str(Path(__file__).resolve().with_name('dashboard49.py')))
previous=release['previous']
ensure,root,put,digest,bridge,sub=[release[k] for k in ('ensure','root','put','digest','bridge','sub')]
backup=Path('/root/nvt-dashboard50')
mark='nvtRelease50'
CSS=release['CSS']+"""
.stage46 .tile46.detail50{cursor:pointer;line-height:1.2;border-color:#87dfffc9;font-weight:bold}
.editor46 .tile46.detail50{cursor:move}
.stage46 .tile46.detail50 b{color:inherit;font-size:1em}
.stage46 .tile46.detail50 span{display:none}
#energy36 .battery36{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));padding:12px 4px;text-align:center}
#energy36 .battery36 .metric36{font-size:14px;padding:4px;line-height:1.35}
#energy36 .battery36 .metric36+.metric36{border-left:1px solid #456078}
#energy36 .battery36 .metric36 b{font-size:21px;white-space:nowrap;color:white}
#energy36 .battery36 .out5036{color:#ffcc82}
@media(max-width:860px){#energy36 .battery36 .metric36{font-size:12px}#energy36 .battery36 .metric36 b{font-size:16px}}
@media(max-width:660px){#energy36 .battery36{grid-template-columns:repeat(6,1fr);grid-row-gap:7px;padding:5px 0}
#energy36 .battery36 .metric36{grid-column:span 2}#energy36 .battery36 .metric36:nth-child(n+4){grid-column:span 3}
#energy36 .battery36 .metric36:nth-child(4){border:0}}
#weather svg.wx50{display:inline-block!important;position:static!important;width:1.22em!important;height:1.22em!important;vertical-align:middle;line-height:1;pointer-events:none}
"""
JS=release['JS']
def patch(old,new):
    global JS
    JS=sub(JS,old,new)

patch("ac:['AC OUT',","detail:['Chi tiết',63,22,12,10,11,'#e5faff'],ac:['AC OUT',")
patch("var detail47,adjust47,frame47;","var frame47;")
patch(JS[JS.index('  if(stage===main){'):JS.index('  keys.forEach(function(k){\n   var t=v.tiles')],"")
patch("var a=out[k],f=", "var a=k==='detail'?['Chi tiết ›']:out[k],f=")
patch("var n=nodes[k]=el(stage,'div','tile46 '+k+'46');","var n=nodes[k]=el(stage,'div','tile46 '+(k==='detail'?'detail50':k+'46'));")
patch(JS[JS.index("  var detail=detail47="):JS.index("  new MutationObserver(function(){if(main.parentNode")],"""
  var link=main.nodes.detail;
  link.setAttribute('role','button');link.setAttribute('aria-label','Chi tiết năng lượng');link.tabIndex=0;
  link.onclick=function(e){
   e.stopPropagation();
   if(work21||editing||pop)return;
   var summary=$('summary36'),target=summary&&summary.querySelector('button');
   if(target)target.click()
  };
  link.onkeydown=function(e){if(e.key==='Enter'||e.key===' '){e.preventDefault();link.onclick(e)}};
  if(person22.edit&&document.addEventListener){
   function menu50(){
    var anchor=$('layout38')||$('optSwitch35')||$('design21');
    if(!anchor||!anchor.parentNode||anchor.parentNode.querySelector('.solarMenu50'))return;
    var b=document.createElement('button');b.type='button';b.className='solarMenu50';
    b.textContent='Chỉnh sơ đồ năng lượng';
    b.onclick=function(){if(!person22.edit||work21||editing)return;if(pop)closeBox();edit()};
    anchor.parentNode.insertBefore(b,anchor)
   }
   document.addEventListener('click',function(){setTimeout(menu50,0)},true)
  }
""")
patch("live.soc=saved.soc!==false;", """if(!saved.tiles||!saved.tiles.detail){
    var rect=live.tiles.detail,choices=[[63,22],[24,22],[3,48],[83,48],[4,85],[65,85]];
    for(var ci=0;ci<choices.length;ci++){
     var x=choices[ci][0],y=choices[ci][1];
     if(!keys.some(function(k){var t=live.tiles[k];return k!=='house'&&k!=='detail'&&t[7]&&x<t[0]+t[2]&&x+rect[2]>t[0]&&y<t[1]+t[3]&&y+rect[3]>t[1]})){rect[0]=x;rect[1]=y;break}
    }
   }
   live.soc=saved.soc!==false;""")

ENERGY=r"""
 var next50=0,busy50=false,key50='',version50=0;
 function sum50(rows,start,end){
  var p=null,t=null,c=0,d=0,coverage=0;
  for(var i=0;i<rows.length;i++){
   var row=rows[i]||{},q=row.power,u=Date.parse(String(row.time).replace(/(\.\d{3})\d+/,'$1').replace(/\+00:00$/,'Z'));
   if(typeof q!=='number'||!isFinite(q)||Math.abs(q)>450000||!isFinite(u)){t=null;continue}
   if(t!==null&&u>t&&u-t<=360000&&u>start&&t<end){
    var lo=Math.max(t,start),hi=Math.min(u,end),dt=(hi-lo)/1000;
    var a=p+(q-p)*(lo-t)/(u-t),b=p+(q-p)*(hi-t)/(u-t);
    coverage+=dt;
    if(a>=0&&b>=0)c+=(a+b)*dt/2;
    else if(a<=0&&b<=0)d-=(a+b)*dt/2;
    else{
     var pos=Math.max(a,b),neg=-Math.min(a,b);
     c+=pos*pos*dt/(2*(pos+neg));d+=neg*neg*dt/(2*(pos+neg))
    }
   }
   t=u;p=q
  }
  return coverage?[c/3600000,d/3600000,coverage]:null
 }
 function daily50(b){
  var now=Date.now(),start=Math.floor((now+25200000)/86400000)*86400000-25200000;
  var ids=(b.packs||[]).map(function(pack){return pack.id}).sort(),key=JSON.stringify([start,ids]);
  function display(c,d){
   fields.in50.textContent=c;fields.out50.textContent=d
  }
  if(key!==key50){
   version50++;key50=key;next50=0;busy50=false;display('—','—')
  }
  if(!ids.length||busy50||now<next50||b.partial||ids.some(function(id){return !id}))return;
  var generation=version50,charge=0,discharge=0,partial=false;
  busy50=true;next50=now+60000;
  function load(i){
   if(generation!==version50)return;
   if(sheet.hidden||document.hidden){busy50=false;next50=0;return}
   if(i===ids.length){
    busy50=false;
    if(Date.now()>=start+86400000){display('—','—');return}
    if(partial){display('—','—');return}
    display('≈ '+value(charge,'kWh',2),'≈ '+value(discharge,'kWh',2));return
   }
   var x=new XMLHttpRequest();
   x.open('GET','/api/bms?monitor=history&hours=24&bms='+encodeURIComponent(ids[i]));
   x.setRequestHeader('X-MQ','1');x.timeout=9500;
   if(typeof person22!=='undefined'&&person22.uid)x.setRequestHeader('X-Account',person22.uid);
   x.onloadend=function(){
    if(generation!==version50)return;
    var result=null;
    try{
     if(x.status===200){
      var rows=JSON.parse(x.responseText).samples;
      if(Array.isArray(rows))result=sum50(rows,start,now)
     }
    }catch(ignore){}
    if(!result){busy50=false;display('—','—');return}
    charge+=result[0];discharge+=result[1];partial=partial||result[2]*1000<(now-start)*.95;
    load(i+1)
   };
   x.send()
  }
  load(0)
 }
"""
base36=runpy.run_path(str(Path(__file__).with_name('dashboard36.py')))
OLD=base36['DASH_JS']
DETAIL=sub(OLD," function update(){",ENERGY+" function update(){")
DETAIL=sub(DETAIL,"metric(bottom,'amp','Dòng điện');","""metric(bottom,'amp','Dòng điện');
   metric(bottom,'in50','Tổng sạc hôm nay');metric(bottom,'out50','Tổng xả hôm nay');""")
DETAIL=sub(DETAIL,"clock.textContent=s?'MQ Solar · '+new Date(lastMQ).toLocaleTimeString('vi-VN'):'MQ Solar · Chờ dữ liệu'", """daily50(b);
  clock.textContent=s?new Date(lastMQ).toTimeString().slice(0,8):'--:--:--'""")
WEATHER=r"""
;(function(){
 var groups=[
  ['storm','⛈🌩⚡'],['rain','🌧🌦☔💧🌂'],['snow','🌨❄☃⛄'],['fog','🌫🌁'],
  ['wind','🌬💨🌪'],['part','🌤🌥⛅'],['cloud','☁'],['sun','☀🌞🔆'],['moon','🌙🌛🌜🌕']
 ];
 function weatherType(s){
  var plain=s.replace(/[\uFE0E\uFE0F\s]/g,'');
  if(!plain||plain.length>2)return '';
  for(var i=0;i<groups.length;i++)if(groups[i][1].indexOf(plain)>=0)return groups[i][0];
  return ''
 }
 function icon(kind){
  var ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');
  function add(tag,attrs){
   var n=document.createElementNS(ns,tag);
   Object.keys(attrs).forEach(function(key){n.setAttribute(key,attrs[key])});
   svg.appendChild(n)
  }
  function stroke(d,color){add('path',{d:d,stroke:color,'stroke-width':4,'stroke-linecap':'round',fill:'none'})}
  svg.setAttribute('viewBox','0 0 72 72');svg.setAttribute('class','wx50');svg.setAttribute('role','img');
  svg.setAttribute('aria-label',({sun:'Nắng',moon:'Trời quang',part:'Nắng có mây',cloud:'Nhiều mây',rain:'Mưa',storm:'Dông',snow:'Tuyết',fog:'Sương mù',wind:'Gió'})[kind]);
  if(kind==='sun'||kind==='part'){
   var x=kind==='sun'?36:27,y=kind==='sun'?36:27,r=kind==='sun'?19:14;
   add('circle',{cx:x,cy:y,r:r,fill:'#ffcc45'});
   for(var j=0;j<8;j++){var dx=Math.cos(j*Math.PI/4),dy=Math.sin(j*Math.PI/4);
    stroke('M'+(x+dx*(r+5))+' '+(y+dy*(r+5))+'l'+dx*6+' '+dy*6,'#ffda65')}
  }
  if(kind==='moon')add('path',{d:'M41 6A29 29 0 1 0 66 45A26 26 0 0 1 41 6',fill:'#ffedac'});
  if(kind==='wind')stroke('M5 22H38a9 9 0 1 0-9-9M8 36H57a8 8 0 1 0-8-8M5 50H40a8 8 0 1 1-8 8','#c6efff');
  if(kind!=='sun'&&kind!=='moon'&&kind!=='wind'){
   add('path',{d:'M18 49a12 12 0 0 1 0-24a18 18 0 0 1 35 1a12 12 0 1 1 0 23Z',fill:'#eef9ff',stroke:'#c1e5fa','stroke-width':1,transform:kind==='part'?'translate(8 11) scale(.91)':'translate(0 0)'});
   if(kind==='rain')stroke('M22 55l-4 8M37 55l-4 8M52 55l-4 8','#74d9ff');
   if(kind==='storm')add('path',{d:'M34 39h13L36 52h9L24 70l6-15h-6Z',fill:'#ffbc32'});
   if(kind==='fog')stroke('M12 55h45M21 63h41','#c8e9fa');
   if(kind==='snow')stroke('M19 57v3M35 61v3M52 57v3','#fff')
  }
  return svg
 }
 function start(){
  var root=document.getElementById('weather');if(!root||!root.querySelectorAll)return;
  function fix(){
   var walker=document.createTreeWalker(root,4,null,false),t,found=[];
   while((t=walker.nextNode())){
    var k=weatherType(t.nodeValue);if(k)found.push([t,k])
   }
   found.forEach(function(pair){
    var node=pair[0];if(node.parentNode)node.parentNode.replaceChild(icon(pair[1]),node)
   })
  }
  var queued=false;
  new MutationObserver(function(){if(!queued){queued=true;requestAnimationFrame(function(){fix();queued=false})}}).observe(root,{subtree:true,childList:true,characterData:true});
  fix()
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start()
})();
"""
JS+=WEATHER
def build(name,raw):
    ensure(mark.encode() not in raw,'Already installed')
    if b'nvtRelease49' not in raw:raw=release['build'](name,raw)
    s=raw.decode()
    if name=='lan.py':
        s=sub(s,'house pvday feed buy usage solar grid battery home ac','house pvday feed buy usage solar grid battery home ac detail')
        s=sub(s,repr(release['JS']),repr(JS))
        s=sub(s,repr(release['CSS']),repr(CSS))
        s=sub(s,repr(OLD),repr(DETAIL))
    s+='\n# nvtRelease50\n'
    compile(s,name,'exec')
    return s.encode()
def restart(ip,installed,paths,active):
    # Rollback may restore a pre-38 or mixed source set. Verify actual version
    # of this transaction, without assuming all previous patches were present.
    previous['previous']['restart'](ip,b'#hero36' in (root/'admin.py').read_bytes())
    if active:
        subprocess.run(['systemctl','restart','nvt-cloud.service'],check=True,timeout=90)
        time.sleep(2)
        subprocess.run(['systemctl','is-active','--quiet','nvt-cloud.service'],check=True)
    for p in paths.values():
        ensure((mark.encode() in p.read_bytes())==installed,'Incomplete update: '+p.name)
def main(op):
    ensure(op in ['check','install','rollback'],'check | install | rollback')
    ensure(os.geteuid()==0,'Use sudo')
    lock=open('/root/.nvt-cloud.lock','a')
    fcntl.flock(lock,fcntl.LOCK_EX)
    ip=json.loads((root/'nvt.json').read_bytes())['ip']
    paths={n:root/n for n in previous['names']}
    if bridge.exists():paths[bridge.name]=bridge
    names=list(paths)
    active=bridge.name in paths and subprocess.run(['systemctl','is-active','--quiet','nvt-cloud.service'],timeout=10).returncode==0
    old={};mode={}
    for n in names:
        p=paths[n]
        ensure(p.resolve()==p and p.is_file() and p.stat().st_uid==0 and not p.stat().st_mode&0o022,'Check '+n)
        old[n]=p.read_bytes();mode[n]=stat.S_IMODE(p.stat().st_mode)
    undo=op=='rollback'
    if undo:
        hashes=json.loads((backup/'manifest.json').read_bytes())
        ensure(set(hashes)==set(names),'Components changed since installation')
        new={n:(backup/n).read_bytes() for n in names}
        for n in names:
            ensure([digest(new[n]),digest(old[n])] == hashes[n],'Files changed since install: '+n)
    else:
        if all(mark.encode() in v for v in old.values()):return print('NVT 50 already installed')
        new={n:build(n,old[n]) for n in names}
        ensure(not backup.exists(),'Backup exists. Check /root/nvt-dashboard50 before proceeding')
        if op=='check':return print('NVT 50 compatible')
        backup.mkdir(mode=0o700)
        for n in names:put(backup/n,old[n])
        put(backup/'manifest.json',json.dumps({n:[digest(old[n]),digest(new[n])] for n in names}).encode())
    try:
        for n in names:put(paths[n],new[n],mode[n])
        restart(ip,not undo,paths,active)
    except BaseException:
        for n in names:put(paths[n],old[n],mode[n])
        restart(ip,undo,paths,active)
        if not undo:backup.rename(backup.with_name(backup.name+'-failed-'+str(time.time_ns())))
        raise
    if undo:backup.rename(backup.with_name(backup.name+'-old-'+str(time.time_ns())))
    print('Restored' if undo else 'NVT 50 OK')
if __name__=='__main__':
    try:main(sys.argv[1] if len(sys.argv)==2 else 'check')
    except (RuntimeError,OSError,subprocess.SubprocessError) as e:sys.exit(str(e))
