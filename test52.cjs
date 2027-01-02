const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict')
class N{
 constructor(tag){this.tagName=tag;this.children=[];this._text='';this.className='';this.style={};this.classList={add:c=>this.className+=' '+c}}
 appendChild(n){n.parentNode=this;this.children.push(n);return n}
 remove(){this.parentNode.children=this.parentNode.children.filter(n=>n!==this)}
 set textContent(t){this._text=String(t);this.children=[]}
 get textContent(){return this._text+this.children.map(n=>n.textContent).join(' ')}
 querySelector(sel){return this.children.find(n=>sel[0]==='.'&&n.className.split(' ').includes(sel.slice(1)))||this.children.map(n=>n.querySelector(sel)).find(Boolean)}
 setAttribute(){}
 focus(){}
}
const body=new N('body'),tile=body.appendChild(new N('div')),sheet=body.appendChild(new N('section'));sheet.id='energy36'
const top=sheet.appendChild(new N('div'));top.className='head36'
const data={last:{day:'2027-01-01',kwh:8.5},month:8.5,monthDays:1,monthLabel:'2027-01',days:[{day:'2027-01-01',kwh:8.5}],bills:[{year:2026,month:12,kwh:200,total:600000,status:'DATT'}],outages:[],debt:0,reading:1234,outageChecked:'2027-01-02'}
let response={available:true,data,updated:'2027-01-02T05:00:00'},queue=[]
const ctx={document:{body,hidden:false,readyState:'complete',createElement:t=>new N(t),getElementById:id=>id==='energy36'?sheet:null},MutationObserver:class{observe(){}},XMLHttpRequest:class{open(m,url){assert.equal(m,'GET');assert.equal(url,'/lan/solar?evn52=1')}setRequestHeader(k,v){assert.equal(v,'id')}send(){queue.push(()=>{this.status=200;this.responseText=JSON.stringify(response);this.onloadend()})}},person22:{uid:'id'},work21:null,editing:false,pop:'',activeGrid21:()=>[{kind:'evn52'}],widget21:()=>tile}
ctx.window=ctx;vm.runInNewContext(fs.readFileSync('evn_dashboard.js','utf8'),ctx)
ctx.updateEVN52();queue.shift()();assert.match(tile.textContent,/8,5 kWh/)
const detail=tile.children.find(n=>n.tagName==='button');detail.onclick();queue.shift()()
let dialog=body.children.find(n=>n.className==='evn52dialog')
assert.match(dialog.textContent,/600.000 đ/);assert.match(dialog.textContent,/Sản lượng theo ngày/)
dialog.children[0].children[0].onclick();assert(!body.children.includes(dialog))
top.children[0].onclick();queue.shift()();dialog=body.children.find(n=>n.className==='evn52dialog')
response={available:false};dialog.children[0].children[2].onclick();queue.shift()()
assert.match(dialog.textContent,/Chưa được cấp quyền/);assert(!dialog.textContent.includes('600.000'))
console.log('Widget, navigation, detail, revoked access, refresh JS tests passed')
