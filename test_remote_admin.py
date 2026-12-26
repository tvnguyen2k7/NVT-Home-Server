import base64
import hashlib
import hmac
import pathlib
import tempfile
import time
import unittest
from unittest.mock import patch
from aiohttp.test_utils import TestClient, TestServer
from nvt_remote_admin import bridge, Sessions, otp_step, password_hash, permitted, COOKIE

HOST='nvt-admin.example.workers.dev'
PASSWORD='test-only-long-password'
SEED=base64.b32encode(b'01234567890123456789').decode()
IDENTITY=('admin@example.test','subject')
def code(step):
    d=hmac.digest(base64.b32decode(SEED), step.to_bytes(8,'big'),'sha1')
    i=d[-1]&15
    return '%06d'%((int.from_bytes(d[i:i+4],'big')&0x7fffffff)%1000000)
class Auth:
    async def verify(self, token):
        return IDENTITY if token=='valid' else None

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
        self.client=TestClient(TestServer(bridge(self.cfg,Auth(),self.sessions,upstream)))
        await self.client.start_server()
        self.headers={'X-NVT-Admin-Edge':self.cfg['edge'],'X-NVT-Admin-Site':HOST,
                      'X-NVT-Admin-Origin':'https://'+HOST,'X-NVT-Admin-JWT':'valid'}
    async def asyncTearDown(self):
        await self.client.close()
        self.tmp.cleanup()
    async def login(self, **extra):
        d=dict(password=PASSWORD,otp=code(int(time.time())//30));d.update(extra)
        return await self.client.post('/login',data=d,headers=self.headers,allow_redirects=False)
    async def test_denied_without_edge_jwt_or_origin(self):
        for k in self.headers:
            h=dict(self.headers);h[k]='wrong'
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
        r=await self.login()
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
        self.assertEqual((await self.login()).status,401)
        self.assertEqual(Sessions(self.cfg,self.state).last,self.sessions.last)
    async def test_throttle_and_identity_expiry(self):
        for _ in range(5):
            self.assertEqual((await self.login(password='invalid-password')).status,401)
        self.assertEqual((await self.login()).status,429)
        self.sessions.live['token']=(IDENTITY,time.monotonic()-1)
        self.assertFalse(self.sessions.allowed('token',IDENTITY))
        self.sessions.live['token']=(IDENTITY,time.monotonic()+100)
        self.assertFalse(self.sessions.allowed('token',('x','y')))
    def test_totp(self):
        stamp=1700000000; step=stamp//30
        self.assertEqual(otp_step(SEED,code(step),-1,stamp),step)
        self.assertIsNone(otp_step(SEED,code(step),step,stamp))
        self.assertIsNone(otp_step(SEED,'abc',-1,stamp))

class AccessTest(unittest.IsolatedAsyncioTestCase):
    async def test_signed_access_token_and_wrong_audience(self):
        import jwt
        from cryptography.hazmat.primitives.asymmetric import rsa
        from types import SimpleNamespace
        from nvt_remote_admin import Access
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        auth=Access({'iss':'https://test.cloudflareaccess.com','aud':'admin-aud','emails':[IDENTITY[0]]})
        auth.jwk=SimpleNamespace(get_signing_key_from_jwt=lambda _:SimpleNamespace(key=key.public_key()))
        claims={'iss':'https://test.cloudflareaccess.com','aud':'admin-aud','exp':int(time.time())+100,
                'email':IDENTITY[0],'sub':IDENTITY[1]}
        for changes,expected in [({},IDENTITY),({'aud':'dashboard-aud'},None),({'email':'other@example.test'},None),
                                  ({'exp':int(time.time())-1},None),({'iss':'https://other.test'},None)]:
            token=jwt.encode({**claims,**changes},key,algorithm='RS256')
            self.assertEqual(await auth.verify(token),expected)
        self.assertIsNone(await auth.verify(jwt.encode(claims,'not-rsa'*6,algorithm='HS256')))
