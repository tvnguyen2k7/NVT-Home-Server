const {chromium}=require('playwright');const fs=require('fs');
(async()=>{
const browser=await chromium.launch({headless:true,args:['--no-sandbox']});const page=await browser.newPage({viewport:{width:450,height:650}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
await page.setContent('<style>'+fs.readFileSync('bms_widget.css','utf8')+'</style><div id="tile" style="width:420px;height:415px"></div><div id="popup"></div>');
await page.evaluate(()=>{window.pop='';window.modal=(id,s)=>{window.pop=id;document.getElementById('popup').innerHTML=s};window.closeBox=()=>{window.pop='';document.getElementById('popup').textContent=''}});
await page.addScriptTag({content:fs.readFileSync('bms_widget.js','utf8')});
await page.evaluate(()=>{
 bmsCache={status:'online',online_packs:3,expected_packs:3,soc_percent:78,voltage_v:26.4,current_a:-22.5,power_w:-594,capacity_ah:300,remaining_ah:234,remaining_kwh_estimate:5.99,nominal_kwh_estimate:7.68,packs:[0,1,2].map(i=>({id:'P'+i,name:'Pack '+(i+1),online:true,soc_percent:82-i*4,voltage_v:26.4,current_a:-7.5,power_w:-198,capacity_ah:100,remaining_ah:82-i*4,temperature_c:28+i,cell_delta_mv:12,bms_uptime_s:100000}))};
 bmsNext=Date.now()+100000;bmsDraw(document.getElementById('tile'));
});
if(await page.locator('.bms-pack').count()!==3)throw Error('Pack count');
if(await page.locator('.bms-soc strong').textContent()!=='78%')throw Error('SOC');
await page.locator('.bms-pack').nth(1).click();
if(await page.locator('#nvt-bms-name').textContent()!=='Pack 2')throw Error('Pack detail');
if(!(await page.locator('#nvt-bms-detail').textContent()).includes('29.0 °C'))throw Error('Temperature');
await page.getByRole('button',{name:'Đóng',exact:true}).click();
for(const [w,h] of [[420,415],[290,390],[220,230],[150,140]]){
 const x=await page.evaluate(([w,h])=>{let e=document.getElementById('tile');e.style.width=w+'px';e.style.height=h+'px';bmsDraw(e);let r=e.querySelector('.nvt-bms-widget');return r.scrollWidth-r.clientWidth},[w,h]);
 if(x>2)throw Error('Horizontal overflow '+w+'x'+h+': '+x)
}
await page.evaluate(()=>{bmsCache={status:'partial',online_packs:2,expected_packs:3,warning:'Thiếu pack',packs:bmsCache.packs.map((p,i)=>i===2?{id:p.id,name:p.name,online:false}:p)};bmsPaint()});
if(await page.locator('.bms-soc strong').textContent()!=='—%'||await page.locator('[data-offline=true]').count()!==1)throw Error('Partial');
if(errors.length)throw Error(errors.join('; '));
await browser.close();console.log('PASS: responsive BMS widget, detail, no false total SOC, offline pack');
})().catch(e=>{console.error(e);process.exit(1)});
