import base64
import hmac
import pathlib
import tempfile
import time
import unittest
from unittest.mock import patch
from aiohttp.test_utils import TestClient, TestServer
from nvt_remote_admin import bridge, Sessions, otp_step, password_hash, permitted, COOKIE, source_bucket, valid_password

HOST='nvt-admin.example.workers.dev'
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
        self.cfg=dict(host=HOST,edge='a'*64,ip='192.168.1.20',cert='b'*64,seed=SEED,
                      enrolled_step=-1,salt='00'*16,password_hash=password_hash(PASSWORD,bytes(16)))
        self.sessions=Sessions(self.cfg,self.state)
        self.called=[]
        async def upstream(req,data):
            self.called.append((req.method,data))
            if req.method=='GET':
                return 200,{'Content-Type':'text/html','Content-Security-Policy':"script-src 'nonce-test'"},b'<html><p>Admin</p></html>'
            return 200,{'Content-Type':'application/json'},b'{"ok":true}'
        self.client=TestClient(TestServer(bridge(self.cfg,self.sessions,upstream)))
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
        for path in ['/api/bms','/admin?x=1','/lan/state','/admin/']:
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
        self.assertIn('Thoat Remote Admin',await r.text())
        for d in [{'action':'cloud31','enable':False},{'action':'ops4'},{'action':'tool','id':'tailscaled','op':'stop'}]:
            self.assertEqual((await self.client.post('/admin',headers=h,json=d)).status,403)
        data={'action':'tool','id':'tailscaled','op':'restart','password':'local-admin'}
        self.assertEqual((await self.client.post('/admin',headers=h,json=data)).status,200)
        self.assertEqual(self.called[-1],('POST',data))
        self.assertEqual((await self.client.post('/logout',headers=h,allow_redirects=False)).status,303)
        self.assertEqual((await self.client.post('/admin',headers=h,json=data)).status,401)
        self.assertEqual((await self.login(otp=otp)).status,401)
        self.assertEqual(Sessions(self.cfg,self.state).last,self.sessions.last)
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
