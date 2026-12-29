import unittest, time, json, threading, http.client, contextlib, hashlib
from email.message import Message
from unittest.mock import Mock,patch
import center as c
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

class EdgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        cls.cfg=c.edge_settings('hub.example.workers.dev','test','a'*64,'owner@example.org')
    def token(self,**kwargs):
        claims=dict(iss=self.cfg['issuer'],sub='owner',aud=[self.cfg['aud']],email=self.cfg['email'],iat=int(time.time()),exp=int(time.time())+3600,type='app')
        claims.update(kwargs)
        return jwt.encode(claims,self.key,algorithm='RS256',headers={'kid':'fixture'})
    def access(self):
        a=c.EdgeAccess(self.cfg);a.keys=Mock();a.keys.get_signing_key_from_jwt.return_value.key=self.key.public_key();return a
    def test_access_claims(self):
        a=self.access();h=Message();h['X-NVT-Site']=self.cfg['host']
        self.assertFalse(a.allowed(h))
        for kw in [dict(email='other@example.org'),dict(aud=['b'*64]),dict(iss='https://other.example.org'),dict(exp=1),dict(type='service'),{}]:
            del h['X-NVT-Access'];h['X-NVT-Access']=self.token(**kw)
            self.assertEqual(a.allowed(h),not kw)
        h['X-NVT-Site']='other.example.org';self.assertFalse(a.allowed(h))
    def test_bad_signature(self):
        a=self.access();h=Message();h['X-NVT-Site']=self.cfg['host'];h['X-NVT-Access']=self.token()
        a.keys.get_signing_key_from_jwt.return_value.key=rsa.generate_private_key(public_exponent=65537,key_size=2048).public_key()
        self.assertFalse(a.allowed(h))
    def test_http(self):
        salt=b'x'*16
        auth=dict(edge=self.cfg,salt=salt.hex(),hash=hashlib.pbkdf2_hmac('sha256',b'sample-secret',salt,310000).hex())
        with c.ThreadingHTTPServer(('127.0.0.1',0),c.EdgeHandler) as srv:
            srv.host=self.cfg['host'];srv.channel='cloudflare';srv.auth=auth;srv.sessions=c.Sessions();srv.access=self.access()
            threading.Thread(target=srv.serve_forever,daemon=True).start()
            h={'X-NVT-Access':self.token(),'X-NVT-Site':srv.host}
            def req(path,headers,body=None):
                with contextlib.closing(http.client.HTTPConnection('127.0.0.1',srv.server_port,timeout=3)) as conn:
                    conn.request('POST' if body else 'GET',path,body,headers)
                    r=conn.getresponse();return r.status,r.getheader('Set-Cookie'),r.read()
            try:
                self.assertEqual(req('/api/status',{})[0],403)
                self.assertEqual(req('/api/hub',h)[0],401)
                self.assertEqual(req('/lan-ca.crt',h)[0],404)
                h.update({'Origin':'https://'+srv.host,'X-NVT-Request':'1','Content-Type':'application/json'})
                body=json.dumps({'password':'sample-secret'})
                self.assertEqual(req('/api/login',dict(h,Origin='https://other.example.org'),body)[0],403)
                status,cookie,_=req('/api/login',h,body);self.assertEqual(status,200)
                h['Cookie']=cookie.split(';')[0]
                self.assertEqual(req('/api/hub',h)[0],200)
                with patch.object(c,'rpc',return_value={'accepted':True}) as rpc:
                    self.assertEqual(req('/api/action',h,json.dumps({'op':'check','target':'all'}))[0],202)
                    rpc.assert_called_once()
                del h['X-NVT-Access'];self.assertEqual(req('/api/hub',h)[0],403)
            finally:srv.shutdown()
    def test_links(self):
        auth={'edge':self.cfg,'host':'dummy.team.ts.net:9444','hub':{'cloud':{'bms':'https://bms.example.workers.dev/web/'}}}
        rows=c.hub_catalog(auth)['services']
        self.assertEqual(rows[3]['remote'][0]['url'],'https://hub.example.workers.dev/')
        self.assertIn('.ts.net:',rows[3]['remote'][1]['url'])
        self.assertTrue(rows[2]['remote'][0]['url'].endswith('.dev/web/'))
        self.assertNotIn(self.cfg['email'],json.dumps(rows))
    def test_direct(self):
        salt=b'x'*16
        auth=dict(salt=salt.hex(),hash=hashlib.pbkdf2_hmac('sha256',b'local-password',salt,310000).hex())
        host='hub.example.workers.dev'
        with patch.object(c.getpass,'getpass',return_value='x'*7):
            with self.assertRaises(c.Error):c.direct_settings(host,auth)
        with patch.object(c.getpass,'getpass',return_value='local-password'):
            with self.assertRaises(c.Error):c.direct_settings(host,auth)
        with patch.object(c.getpass,'getpass',return_value='x'*8):
            auth['edge']=c.direct_settings(host,auth)
        lan=c.Sessions()
        with patch.object(c,'EDGE_PORT',0),c.edge_server(auth,lan) as srv:
            threading.Thread(target=srv.serve_forever,daemon=True).start()
            def req(path,site=host,pw=None,cookie=None):
                h={'X-NVT-Site':site,'Origin':'https://'+host,'Content-Type':'application/json','X-NVT-Request':'1'}
                if cookie:h['Cookie']=cookie
                with contextlib.closing(http.client.HTTPConnection('127.0.0.1',srv.server_port,timeout=3)) as conn:
                    conn.request('POST' if pw else 'GET',path,json.dumps({'password':pw}) if pw else None,h)
                    r=conn.getresponse();return r.status,r.getheader('Set-Cookie'),r.read()
            try:
                self.assertEqual(req('/api/hub','wrong')[0],403)
                for path in ['/api/hub','/api/status','/api/history']:
                    self.assertEqual(req(path)[0],401)
                self.assertEqual(req('/api/action',pw='x')[0],401)
                self.assertEqual(req('/api/login',pw='local-password')[0],401)
                self.assertFalse(lan.attempts)
                code,cookie,_=req('/api/login',pw='x'*8)
                self.assertEqual(code,200)
                self.assertEqual(req('/api/hub',cookie=cookie.split(';')[0])[0],200)
                self.assertFalse(lan.tokens)
                self.assertNotIn('hash',json.dumps(c.hub_catalog(auth)))
                for _ in range(5):self.assertEqual(req('/api/login',pw='wrong')[0],401)
                self.assertNotEqual(req('/api/login',pw='x'*8)[0],200)
                self.assertTrue(lan.login('local-password',auth))
            finally:srv.shutdown()
