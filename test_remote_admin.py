import base64
import hmac
import json
import pathlib
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
from aiohttp.test_utils import TestClient, TestServer
from nvt_remote_admin import bridge, Sessions, otp_step, password_hash, permitted, COOKIE, source_bucket, valid_password, remote_admin_html, dashboard_host_for, upgrade, remote_dashboard_html

HOST='nvt-admin.example.workers.dev'
DASHBOARD='nvt-home.example.workers.dev'
PASSWORD='eight123'
SEED=base64.b32encode(b'01234567890123456789').decode()
SOURCE='203.0.113.10'
def code(step):
    d=hmac.digest(base64.b32decode(SEED), step.to_bytes(8,'big'),'sha1')
    i=d[-1]&15
    return '%06d'%((int.from_bytes(d[i:i+4],'big')&0x7fffffff)%1000000)
class RemoteAdmin(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.state=pathlib.Path(self.tmp.name)/'last'
        self.cfg=dict(host=HOST,dashboard_host=DASHBOARD,edge='a'*64,ip='192.168.1.20',cert='b'*64,seed=SEED,
                      enrolled_step=-1,salt='00'*16,password_hash=password_hash(PASSWORD,bytes(16)))
        self.sessions=Sessions(self.cfg,self.state)
        self.called=[]
        async def upstream(req,data):
            self.called.append((req.method,data))
            if req.method=='GET':
                return 200,{'Content-Type':'text/html','Content-Security-Policy':"script-src 'nonce-test'"},b'<html><p>Admin</p><script>function leave(){run("adminHome29",{})}</script></html>'
            if data.get('action')=='adminHome29':
                if data.get('password')!='local-admin':
                    return 401,{'Content-Type':'application/json'},b'{}'
                return 200,{'Content-Type':'application/json','Set-Cookie':'__Host-nvt22='+('t'*43)+'; Secure; HttpOnly'},b'{"ok":true}'
            if req.path=='/recovery':
                if data.get('password')!='local-admin':
                    return 401,{},b'{}'
                if data['action']=='status':
                    return 200,{},json.dumps({'tools':[{'id':'tailscaled','state':'active','auto':True}],
                        'ops4':{'cloud31':{'ts':'Running','secret':'DO_NOT_RENDER'}},
                        'ticket':'DO_NOT_RENDER','ip':'DO_NOT_RENDER'}).encode()
                return 200,{},b'{"queued":true}'
            return 200,{'Content-Type':'application/json'},b'{"ok":true}'
        self.dash_called=[]
        self.profile={'rev':0,'layout':{'title':'Admin'},'settings':{'title':'Admin'},'idle':0}
        async def dashboard(path,ticket,query,data=None):
            self.dash_called.append((path,ticket,query,data))
            if path=='/profile':
                if dict(query).get('ui')!='3':
                    return 400,{},b''
                if data is not None:
                    if data['rev']!=self.profile['rev']:
                        return 409,{},b''
                    self.profile={**data,'rev':self.profile['rev']+1}
                return 200,{'Content-Type':'application/json'},json.dumps({'rev':self.profile['rev']}).encode()
            if path=='/admin-layout-sources30':
                return 200,{'Content-Type':'application/json'},json.dumps({'sources':['nvthiem'],'rev':self.profile['rev']}).encode()
            if path=='/admin-layout-copy30':
                if data['rev']!=self.profile['rev']:
                    return 409,{},b''
                self.profile.update(layout={'title':'nvthiem'},rev=self.profile['rev']+1)
                return 200,{'Content-Type':'application/json'},json.dumps({'ok':True,'rev':self.profile['rev']}).encode()
            if path=='/me':
                return 200,{'Content-Type':'application/json'},json.dumps({'uid':'0'*32}).encode()
            if path=='/':
                model={'name':'@admin','uid':'0'*32,'edit':True,'scope':'all','camera':True,'wall':True,'saved':self.profile}
                return 200,{'Content-Type':'text/html'},b'<html><header></header><script>var person22='+json.dumps(model).encode()+b';</script></html>'
            if path in ('/mq-day.png','/mq-night.png'):
                return 200,{'Content-Type':'image/png'},b'\x89PNG\r\n\x1a\nfixture'
            if path=='/lan/state':
                return 200,{'Content-Type':'application/json'},b'{"lanControl":true,"ring":1,"solar":42}'
            return 200,{'Content-Type':'application/json'},b'{"value":12}'
        self.client=TestClient(TestServer(bridge(self.cfg,self.sessions,upstream,dashboard)))
        await self.client.start_server()
        self.headers={'X-NVT-Admin-Edge':self.cfg['edge'],'X-NVT-Admin-Site':HOST,
                      'X-NVT-Admin-Origin':'https://'+HOST,'X-NVT-Admin-IP':SOURCE}
    async def asyncTearDown(self):
        await self.client.close()
        self.tmp.cleanup()
    async def login(self, **extra):
        d=dict(password=PASSWORD,otp=code(int(time.time())//30));d.update(extra)
        return await self.client.post('/login',data=d,headers=self.headers,allow_redirects=False)
    async def test_denied_without_edge_ip_or_origin(self):
        for k in self.headers:
            for value in ('wrong',None):
                h=dict(self.headers)
                if value is None:
                    h.pop(k)
                else:
                    h[k]=value
                r=await self.client.post('/admin',json={'action':'status'},headers=h)
                self.assertEqual(r.status,403)
        self.assertEqual(self.called,[])
    async def test_auth_required_and_route_limits(self):
        r=await self.client.get('/admin',headers=self.headers,allow_redirects=False)
        self.assertEqual(r.status,303)
        for path in ['/api/bms?bad=1','/admin?x=1','/camera.jpg','/admin/']:
            self.assertEqual((await self.client.get(path,headers=self.headers)).status,404)
        r=await self.client.post('/admin',headers=self.headers,json={'action':'status'})
        self.assertEqual(r.status,401)
        self.assertEqual(self.called,[])
    async def test_login_admin_logout_and_replay(self):
        self.assertEqual((await self.login(password='wrong')).status,401)
        self.assertEqual((await self.login(otp='bad')).status,401)
        otp=code(int(time.time())//30)
        r=await self.login(otp=otp)
        self.assertEqual(r.status,303)
        token=r.cookies[COOKIE].value
        self.assertTrue(r.cookies[COOKIE]['secure'])
        self.assertTrue(r.cookies[COOKIE]['httponly'])
        self.assertEqual(r.cookies[COOKIE]['samesite'],'Strict')
        h={**self.headers,'Cookie':COOKIE+'='+token}
        r=await self.client.get('/admin',headers=h)
        self.assertEqual(r.status,200)
        self.assertIn("nonce-test",r.headers['Content-Security-Policy'])
        html=await r.text()
        self.assertIn('Thoat Remote Admin',html)
        self.assertIn('Tiếp tục Dashboard admin',html)
        self.assertIn('Đăng nhập tài khoản khác',html)
        self.assertIn('href="https://'+DASHBOARD+'/"',html)
        for d in [{'action':'cloud31','enable':False},{'action':'ops4'},{'action':'adminOther30'},{'action':'tool','id':'tailscaled','op':'stop'}]:
            self.assertEqual((await self.client.post('/admin',headers=h,json=d)).status,403)
        data={'action':'tool','id':'tailscaled','op':'restart','password':'local-admin'}
        self.assertEqual((await self.client.post('/admin',headers=h,json=data)).status,200)
        self.assertEqual(self.called[-1],('POST',data))
        self.assertEqual((await self.client.post('/logout',headers=h,allow_redirects=False)).status,303)
        self.assertEqual((await self.client.post('/admin',headers=h,json=data)).status,401)
        self.assertEqual((await self.login(otp=otp)).status,401)
        self.assertEqual(Sessions(self.cfg,self.state).last,self.sessions.last)
    async def test_independent_recovery_requires_both_admin_auth_layers(self):
        r=await self.client.get('/recovery',headers=self.headers,allow_redirects=False)
        self.assertEqual(r.status,303)
        self.assertEqual((await self.client.post('/recovery',headers=self.headers,data={'op':'restart','password':'local-admin'})).status,401)
        r=await self.login()
        h={**self.headers,'Cookie':COOKIE+'='+r.cookies[COOKIE].value}
        r=await self.client.get('/recovery',headers=h)
        self.assertEqual(r.status,200)
        self.assertIn('Phục hồi Tailscale',await r.text())
        self.assertEqual(self.called,[])
        for form,status in [({'op':'status','password':'wrong-password'},401),
                            ({'op':'stop','password':'local-admin'},400),
                            ({'op':'restart','password':'local-admin','id':'nvt-link'},400)]:
            self.assertEqual((await self.client.post('/recovery',headers=h,data=form)).status,status)
        r=await self.client.post('/recovery',headers=h,data={'op':'status','password':'local-admin'})
        self.assertEqual(r.status,200)
        body=await r.text()
        self.assertIn('Đã kết nối',body)
        self.assertNotIn('DO_NOT_RENDER',body)
        self.assertNotIn('local-admin',body)
        self.assertNotIn('Set-Cookie',r.headers)
        for op in ('start','restart','auto'):
            r=await self.client.post('/recovery',headers=h,data={'op':op,'password':'local-admin'})
            self.assertEqual(r.status,200)
            self.assertIn('Chưa xác nhận kết nối thành công',await r.text())
            self.assertEqual(self.called[-1],('POST',{'action':'tool','id':'tailscaled','op':op,'password':'local-admin'}))
        before=len(self.called)
        self.assertEqual((await self.client.post('/recovery',headers={**h,'X-NVT-Admin-Origin':'https://evil.test'},data={'op':'restart','password':'local-admin'})).status,403)
        self.assertEqual((await self.client.get('/recovery?op=restart',headers=h)).status,404)
        self.assertEqual(len(self.called),before)
        self.assertEqual((await self.client.post('/admin',headers=h,json={'action':'tool','id':'nvt-link','op':'stop','password':'local-admin'})).status,403)
        self.assertEqual((await self.client.post('/admin',headers=h,json={'action':'restart','name':'cloudflared','password':'local-admin'})).status,403)
        await self.client.post('/logout',headers=h,allow_redirects=False)
        self.assertEqual((await self.client.post('/recovery',headers=h,data={'op':'restart','password':'local-admin'})).status,401)

    async def test_admin_dashboard_ticket_edit_and_revocation(self):
        r=await self.login()
        token=r.cookies[COOKIE].value
        h={**self.headers,'Cookie':COOKIE+'='+token}
        self.assertEqual((await self.client.get('/api/bms',headers=h)).status,401)
        self.assertEqual((await self.client.post('/profile?view=phone',headers=h,json={})).status,401)
        self.assertEqual((await self.client.post('/admin',headers=h,json={'action':'adminHome29','password':'wrong-password'})).status,401)
        self.assertEqual((await self.client.get('/dashboard',headers=h,allow_redirects=False)).status,303)
        r=await self.client.post('/admin',headers=h,json={'action':'adminHome29','password':'local-admin','ticket':'injected'})
        self.assertEqual(r.status,200)
        self.assertNotIn('Set-Cookie',r.headers)
        self.assertEqual(self.called[-1][1],{'action':'adminHome29','password':'local-admin'})
        self.assertEqual(self.sessions.dashboard[token],'t'*43)
        r=await self.client.get('/dashboard?view=phone&ui=3',headers=h)
        self.assertEqual(r.status,200)
        body=await r.text()
        self.assertIn('"edit": true',body)
        self.assertIn('"camera": false',body)
        self.assertIn('"scope": "all"',body)
        self.assertIn('id="remoteDesign33"',body)
        self.assertIn('id="remoteTabs33"',body)
        self.assertIn('id="remoteSettings33"',body)
        self.assertIn('id="remoteView33"',body)
        self.assertIn('Về Admin',body)
        self.assertNotIn('t'*43,body)
        r=await self.client.get('/dashboard?view=phone',headers=h)
        self.assertEqual(r.status,200)
        self.assertEqual(self.dash_called[-1],('/','t'*43,[('view','phone'),('ui','3')],None))
        r=await self.client.get('/lan/state',headers=h)
        self.assertEqual(await r.json(),{'lanControl':False,'solar':42})
        for path in ['/camera.jpg','/bms-control/api/session','/dashboard?ticket=x','/profile?view=phone&view=wall']:
            self.assertEqual((await self.client.get(path,headers=h)).status,404)
        for path in ['/lan/command','/admin-layout-sources30?view=phone','/profile?view=phone&ui=2']:
            self.assertEqual((await self.client.post(path,headers=h,json={})).status,404)
        save={'layout':{'title':'Remote'},'settings':{'title':'Admin'},'idle':0,'rev':0}
        self.assertEqual((await self.client.post('/profile?view=phone',headers=h,json={})).status,400)
        self.assertEqual((await self.client.post('/profile?view=phone',headers={**h,'X-NVT-Admin-Origin':'https://evil.test'},json=save)).status,403)
        self.assertEqual((await self.client.post('/profile?view=phone',headers={**self.headers,'Cookie':'__Host-nvt22=forged'},json=save)).status,401)
        r=await self.client.post('/profile?view=phone',headers=h,json=save)
        self.assertEqual(r.status,200)
        self.assertEqual(await r.json(),{'rev':1})
        self.assertEqual(self.dash_called[-1],('/profile','t'*43,[('view','phone'),('ui','3')],save))
        self.assertEqual(self.profile['layout'],save['layout'])
        # A concurrent local save changes the same profile revision.
        self.profile.update(rev=2,layout={'title':'Local'})
        self.assertEqual((await self.client.post('/profile?view=phone',headers=h,json=save)).status,409)
        self.assertEqual(self.profile['layout'],{'title':'Local'})
        r=await self.client.get('/dashboard?view=phone&ui=3',headers=h)
        self.assertIn('"title": "Local"',await r.text())
        r=await self.client.get('/profile?view=phone',headers=h)
        self.assertEqual(await r.json(),{'rev':2})
        r=await self.client.get('/admin-layout-sources30?view=phone',headers=h)
        self.assertEqual(await r.json(),{'sources':['nvthiem'],'rev':2})
        self.assertEqual((await self.client.post('/admin-layout-copy30?view=phone',headers=h,json={'source':'nvthiem','rev':1})).status,409)
        r=await self.client.post('/admin-layout-copy30?view=phone',headers=h,json={'source':'nvthiem','rev':2})
        self.assertEqual(await r.json(),{'ok':True,'rev':3})
        self.assertEqual(self.profile['layout'],{'title':'nvthiem'})
        self.assertEqual(self.profile['settings'],save['settings'])
        await self.client.post('/logout',headers=h,allow_redirects=False)
        self.assertEqual((await self.client.get('/api/bms',headers=h)).status,401)
        self.assertNotIn(token,self.sessions.dashboard)
        self.assertEqual((await self.client.post('/profile?view=phone',headers=h,json=save)).status,401)
    async def test_solar_images_with_version_query(self):
        for path in ('/mq-day.png','/mq-night.png'):
            self.assertEqual((await self.client.get(path+'?v=1.0.0',headers=self.headers)).status,401)
        r=await self.login()
        h={**self.headers,'Cookie':COOKIE+'='+r.cookies[COOKIE].value}
        self.assertEqual((await self.client.get('/mq-day.png?v=1.0.0',headers=h)).status,401)
        self.assertEqual((await self.client.post('/admin',headers=h,json={'action':'adminHome29','password':'local-admin'})).status,200)
        for path in ('/mq-day.png','/mq-night.png'):
            r=await self.client.get(path+'?v=1.0.0',headers=h)
            self.assertEqual(r.status,200)
            self.assertEqual(r.content_type,'image/png')
            self.assertEqual(await r.read(),b'\x89PNG\r\n\x1a\nfixture')
            self.assertEqual(self.dash_called[-1],(path,'t'*43,[('v','1.0.0')],None))
            self.assertEqual((await self.client.get(path,headers=h)).status,200)
            for query in ('?v=1.0.0&v=1.0.0','?v=1.0.1','?v=1.0.0&x=1','?x=1'):
                self.assertEqual((await self.client.get(path+query,headers=h)).status,404)
            self.assertEqual((await self.client.post(path+'?v=1.0.0',headers=h,json={})).status,404)
        self.assertEqual((await self.client.get('/api/bms?v=1.0.0',headers=h)).status,404)
        await self.client.post('/logout',headers=h,allow_redirects=False)
        self.assertEqual((await self.client.get('/mq-night.png?v=1.0.0',headers=h)).status,401)
    async def test_throttle_persists_and_session_expiry(self):
        for _ in range(5):
            self.assertEqual((await self.login(password='invalid-password')).status,401)
        self.assertEqual((await self.login()).status,429)
        restored=Sessions(self.cfg,self.state)
        self.assertEqual((await restored.login(PASSWORD,code(int(time.time())//30),SOURCE))[0],429)
        self.sessions.live['token']=time.monotonic()-1
        self.assertFalse(self.sessions.allowed('token'))
        self.sessions.live['token']=time.monotonic()+100
        self.assertTrue(self.sessions.allowed('token'))
        self.assertFalse(restored.allowed('token'))
    async def test_global_limit_and_ipv6_prefix(self):
        for i in range(20):
            self.assertEqual((await self.sessions.login('short','bad',f'203.0.113.{i+1}'))[0],401)
        self.assertEqual((await self.sessions.login(PASSWORD,'bad','198.51.100.1'))[0],429)
        self.assertEqual(source_bucket('2001:db8:1234:5678::1'),source_bucket('2001:db8:1234:5678::2'))
        self.assertEqual(source_bucket('::ffff:203.0.113.10'),SOURCE)
        self.assertNotIn('203.0.113.',self.sessions.rate_path.read_text())
        with patch('nvt_remote_admin.time.time',return_value=time.time()+61):
            self.assertEqual((await self.sessions.login('short','bad',SOURCE))[0],401)
    async def test_public_login_and_new_session_revokes_previous(self):
        self.assertEqual((await self.client.get('/',headers=self.headers)).status,200)
        # Forged dashboard cookie cannot authenticate a remote admin.
        h={**self.headers,'Cookie':'__Host-nvt32=anything'}
        self.assertEqual((await self.client.post('/admin',json={'action':'status'},headers=h)).status,401)
        self.sessions.live['old-session']=time.monotonic()+600
        r=await self.login()
        self.assertEqual(r.status,303)
        self.assertFalse(self.sessions.allowed('old-session'))
        self.assertTrue(self.sessions.allowed(r.cookies[COOKIE].value))
    def test_password_length_boundaries(self):
        for value in ('a'*8,'a'*128):
            self.assertTrue(valid_password(value))
        for value in ('a'*7,'a'*129,' '*8,None):
            self.assertFalse(valid_password(value))
    async def test_eight_character_password(self):
        r=await self.client.get('/',headers=self.headers)
        self.assertIn('minlength="8"',await r.text())
        self.assertEqual((await self.login(password='a'*7)).status,401)
        self.assertEqual((await self.login()).status,303)
    def test_totp(self):
        stamp=1700000000; step=stamp//30
        self.assertEqual(otp_step(SEED,code(step),-1,stamp),step)
        self.assertIsNone(otp_step(SEED,code(step),step,stamp))
        self.assertIsNone(otp_step(SEED,'abc',-1,stamp))
        rfc_seed=base64.b32encode(b'12345678901234567890').decode()
        self.assertEqual(otp_step(rfc_seed,'287082',-1,59),1)

class DashboardNavigation(unittest.TestCase):
    def test_remote_editor_buttons_and_existing_script(self):
        model={'name':'@admin','uid':'0'*32,'edit':True,'scope':'all','camera':True,'wall':True,'view':'desktop'}
        raw=('<html><style></style><header><button id="admin3">Menu</button></header>'
             '<script nonce="existing">var person22='+json.dumps(model)+';'
             'var work21=null,editing=false,pop=false;'
             'function start21(){calls.push("layout")}'
             'function editor20(){calls.push("tabs")}'
             'function settings(){calls.push("settings")}'
             '</script></html>').encode()
        out=remote_dashboard_html(raw).decode()
        self.assertIn('"scope": "all"',out)
        self.assertNotIn('#navAdmin3,#admin3',out)
        self.assertEqual(out.count('<script'),1)
        self.assertIn('<script nonce="existing">',out)
        self.assertIn('id="remoteDesign33"',out)
        denied=remote_dashboard_html(raw.replace(b'"edit": true',b'"edit": false')).decode()
        self.assertNotIn('id="remoteDesign33"',denied)
        with self.assertRaises(ValueError):
            remote_dashboard_html(raw.replace(b'@admin',b'nvthiem'))
        if not shutil.which('node'):
            return
        script=re.search(r'<script nonce="existing">(.*?)</script>',out,re.S).group(1)
        harness=r'''
const assert=require('node:assert/strict');
const calls=[],alerts=[],buttons={remoteDesign33:{},remoteTabs33:{},remoteSettings33:{},remoteView33:{}};
const visits=[],location={assign:x=>visits.push(x)};
let mount;
const document={readyState:'loading',getElementById:id=>buttons[id],addEventListener:(event,fn)=>{assert.equal(event,'DOMContentLoaded');mount=fn}};
const alert=s=>alerts.push(s);
'''+script+r'''
mount();
buttons.remoteDesign33.onclick();buttons.remoteTabs33.onclick();buttons.remoteSettings33.onclick();
assert.deepEqual(calls,['layout','tabs','settings']);
work21=[];buttons.remoteDesign33.onclick();assert.equal(calls.length,3);
work21=null;person22.edit=false;buttons.remoteTabs33.onclick();assert.equal(calls.length,3);
assert.equal(alerts.length,2);
person22.edit=true;buttons.remoteView33.value='phone';buttons.remoteView33.onchange();
assert.deepEqual(visits,['/dashboard?view=phone&ui=3']);
work21=[];buttons.remoteView33.value='wall';buttons.remoteView33.onchange();
assert.equal(visits.length,1);assert.equal(buttons.remoteView33.value,'desktop');
'''
        subprocess.run(['node','-e',harness],check=True,capture_output=True,text=True)
    def test_configured_dashboard_only_not_lan_ticket(self):
        body=(b'<html><script>function leave(){if(!password||busy)return;run("adminHome29",{})}'
              b"el('url22').href='https://'+location.hostname+':8446/';</script></html>")
        out=remote_admin_html(body,{'host':HOST,'dashboard_host':DASHBOARD})
        self.assertIn('Tiếp tục Dashboard admin'.encode(),out)
        self.assertIn(b'location.assign("https://nvt-home.example.workers.dev/")',out)
        self.assertIn(b"el('url22').href='https://nvt-home.example.workers.dev/';",out)
        self.assertNotIn(b':8446/',out)
        for bad in ('https://bad.example',HOST,'x.example.workers.dev/path','x.example.workers.dev"'):
            with self.assertRaises(ValueError):
                dashboard_host_for(HOST,bad)
    def test_upgrade_preserves_credentials_and_restores_on_failure(self):
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            cfg_path=root/'config.json'
            code=root/'code'
            unit=root/'unit'
            cloud=root/'cloud'
            config=dict(host=HOST,mode='personal',edge='a'*64,seed=SEED,ip='192.168.1.20',
                        cert='b'*64,salt='00'*16,password_hash='unchanged',enrolled_step=14)
            cfg_path.write_text(json.dumps(config));code.write_text('old');unit.write_text('unit')
            cloud.write_text(json.dumps({'host':DASHBOARD}))
            with patch.multiple('nvt_remote_admin',BASE=root,CODE=code,UNIT=unit,CLOUD_CONFIG=cloud,
                                probe=Mock(),system=Mock(),gateway_probe=Mock()),patch('builtins.input',return_value='YES'):
                upgrade()
                self.assertEqual(json.loads(cfg_path.read_text()),{**config,'dashboard_host':DASHBOARD})
                self.assertIn('def upgrade()',code.read_text())
            cfg_path.write_text(json.dumps(config));code.write_text('old')
            with patch.multiple('nvt_remote_admin',BASE=root,CODE=code,UNIT=unit,CLOUD_CONFIG=cloud,
                                probe=Mock(),system=Mock(),gateway_probe=Mock(side_effect=RuntimeError('fail'))),patch('builtins.input',return_value='YES'):
                with self.assertRaises(RuntimeError):
                    upgrade()
                self.assertEqual(json.loads(cfg_path.read_text()),config)
                self.assertEqual(code.read_text(),'old')
