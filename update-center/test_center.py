import contextlib
import hashlib
import http.client
import io
import ipaddress
import ssl
import shutil
import json
import tempfile
import tarfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch,Mock
import center as c

REL={'version':'36','commit':'a'*40,'installer':'dashboard36.py','notes':'Test'}

class CatalogTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(c.validate_release('home',REL),dict(REL,worker='nvt_worker.js'))
    def test_reject_command_and_bad_ref(self):
        for vals in ({'installer':'../../bad.py'},{'commit':'main'},{'installer':'dashboard37.py'},{'notes':'x'*501},{'version':'36;id'},{'command':'bash'}):
            with self.subTest(vals=vals), self.assertRaises(c.Error):
                c.validate_release('home',dict(REL,**vals))
    def test_bms_only_fixed_adapter(self):
        self.assertRaises(c.Error,c.validate_release,'bms',dict(REL,installer='deploy.sh'))
        self.assertEqual(c.validate_release('bms',dict(REL,installer='update_tx3.sh'))['installer'],'update_tx3.sh')

class PrivateBMSTests(unittest.TestCase):
    def test_private_release_is_pinned_from_private_branch(self):
        with patch.object(c,'fetch') as f, patch.object(c,'git',side_effect=[b'c'*40+b'\n',b'    server_version="NVT-BMS/0.5.20"']):
            info=c.private_bms_release(None)
            self.assertEqual(info['commit'],'c'*40)
            self.assertEqual(info['version'],'0.5.20')
            f.assert_called_once_with('bms',None)
    def test_bad_private_version_rejected(self):
        with patch.object(c,'fetch'), patch.object(c,'git',side_effect=[b'c'*40+b'\n',b'unknown']):
            self.assertRaises(c.Error,c.private_bms_release,None)
    def test_public_catalog_excludes_private_bms_metadata(self):
        data=json.loads(Path(__file__).with_name('releases.json').read_text())
        self.assertEqual(set(data['releases']),{'home','remote'})

class OTAPreflightTests(unittest.TestCase):
    def test_legacy_requires_exact_version_and_no_ota_code_or_module(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(c,'bms_current',return_value=Path(tmp)),patch.object(c,'safe_file',side_effect=Path):
            source=Path(tmp)/'tx3_multi_bms.py'
            source.write_text('server_version="NVT-BMS/0.5.18"')
            self.assertTrue(c.legacy_bms_without_ota())
            (Path(tmp)/'ota_manager.py').touch()
            self.assertFalse(c.legacy_bms_without_ota())
            (Path(tmp)/'ota_manager.py').unlink()
            for extra in ('\nfrom ota_manager import OTA','\nroute="/api/ota/status"','\nroute="/api/esp/ota/start"'):
                source.write_text('server_version="NVT-BMS/0.5.18"'+extra)
                self.assertFalse(c.legacy_bms_without_ota())
            source.write_text('server_version="NVT-BMS/0.5.19"')
            self.assertFalse(c.legacy_bms_without_ota())
    def probe(self,responses,legacy=False):
        token='a'*64
        with patch.object(c.Path,'exists',return_value=True),patch.object(c,'safe_file') as f,patch.object(c,'legacy_bms_without_ota',return_value=legacy),patch.object(c,'http_json',side_effect=responses) as h:
            f.return_value.read_text.return_value='NVT_BMS_APP_GATE_TOKEN='+token
            c.ota_idle()
            self.assertEqual(h.call_args_list[0].args[1],'/api/ota/status')
            return h.call_args_list
    def test_authenticated_legacy_fallback(self):
        calls=self.probe([(404,{'error':'Không tìm thấy'},'NVT-BMS/0.5.18 Python/3.13'),(200,{'authenticated':True},'NVT-BMS/0.5.18 Python/3.13')],True)
        self.assertEqual(calls[1].args[1],'/api/session')
    def test_reject_404_from_modern_or_unverified_service(self):
        for legacy,server in [(False,'NVT-BMS/0.5.18'),(True,'NVT-BMS/0.5.19'),(True,'Other/0.5.18')]:
            with self.subTest(legacy=legacy,server=server),self.assertRaises(c.Error):
                self.probe([(404,{'error':'Không tìm thấy'},server)],legacy)
    def test_reject_auth_failure_and_other_http_errors(self):
        for http in (401,403,500):
            with self.subTest(http=http),self.assertRaises(c.Error):
                self.probe([(http,{},'NVT-BMS/0.5.18')],True)
        with self.assertRaises(c.Error):
            self.probe([(404,{'error':'Không tìm thấy'},'NVT-BMS/0.5.18'),(200,{'authenticated':False},'NVT-BMS/0.5.18')],True)
    def test_ota_guard_idle_or_terminal_only(self):
        for job in (None,{'state':'success'},{'state':'failed'}):
            self.probe([(200,{'job':job},'NVT-BMS/0.5.20')])
        for body in ({},{'job':{}},{'job':False},{'job':{'state':'unknown'}},{'job':{'state':'downloading'}}):
            with self.subTest(body=body),self.assertRaises(c.Error):
                self.probe([(200,body,'NVT-BMS/0.5.20')])

class ArchiveTests(unittest.TestCase):
    def run_archive(self,name,kind=tarfile.REGTYPE,link=''):
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/'stage';target.mkdir();buf=io.BytesIO()
            with tarfile.open(fileobj=buf,mode='w') as t:
                m=tarfile.TarInfo(name);m.type=kind;m.linkname=link
                if kind==tarfile.REGTYPE:m.size=3
                t.addfile(m,io.BytesIO(b'abc') if m.size else None)
            buf.seek(0)
            with tarfile.open(fileobj=buf,mode='r:') as t:c.archive_extract(t,target)
            return sorted(str(x.relative_to(target)) for x in target.rglob('*'))
    def test_regular(self):self.assertEqual(self.run_archive('installer.py'),['installer.py'])
    def test_bad_paths(self):
        for n in ('../outside','/absolute','.git/config','a/../../out'):
            with self.subTest(n=n), self.assertRaises(c.Error):self.run_archive(n)
    def test_no_symlink_or_hardlink(self):
        for t in (tarfile.SYMTYPE,tarfile.LNKTYPE,tarfile.FIFOTYPE):
            with self.subTest(t=t),self.assertRaises(c.Error):self.run_archive('a',t,'/etc/passwd')

class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.patch=patch.object(c,'DATA',Path(self.tmp.name));self.patch.start()
        self.w=c.Worker()
    def tearDown(self):self.patch.stop();self.tmp.cleanup()
    def test_wrong_commit_expired_or_confirmation(self):
        self.w.state['candidates']['home']=dict(REL,result='available',epoch=time.time(),cloud={'mode':'none'})
        for values in ({'commit':'b'*40,'confirm':True},{'commit':REL['commit'],'confirm':False},{'commit':REL['commit'],'confirm':True,'cmd':'id'}):
            with self.subTest(values=values),self.assertRaises(c.Error):self.w.request(dict(op='apply',target='home',**values))
        self.w.state['candidates']['home']['epoch']=time.time()-3601
        self.assertRaises(c.Error,self.w.request,dict(op='apply',target='home',commit=REL['commit'],confirm=True))
    def test_reject_simultaneous(self):
        self.w.state['job']={'state':'running'}
        self.assertRaises(c.Error,self.w.request,{'op':'check','target':'all'})
    def test_restart_blocks_interrupted(self):
        self.w.state['job']={'id':'test','target':'home','op':'apply','state':'running','events':[]};self.w.persist()
        w=c.Worker();self.assertTrue(w.state['blocked']);self.assertEqual(w.state['job']['state'],'interrupted')
        self.assertRaises(c.Error,w.request,{'op':'check','target':'home'})
    def test_apply_changed_baseline(self):
        self.w.state['candidates']['home']=dict(REL,baseline={'old':'test'})
        with patch.object(c,'fingerprint',return_value={'changed':'test'}):
            self.assertRaises(c.Error,self.w.apply,'home','job',None)
    def test_rollback_changed_baseline(self):
        self.w.state['rollback']['home']={'after':{'old':'x'}}
        with patch.object(c,'fingerprint',return_value={'new':'x'}):
            self.assertRaises(c.Error,self.w.rollback,'home','job',None)
    def test_unsupported_action(self):
        for op in ('exec','shell','restart','install','update'):
            self.assertRaises(c.Error,self.w.request,{'op':op,'target':'home'})

class AuthTests(unittest.TestCase):
    def setUp(self):
        salt=b'x'*16;self.auth={'salt':salt.hex(),'hash':hashlib.pbkdf2_hmac('sha256',b'a-long-password',salt,310000).hex()}
    def test_session_and_logout(self):
        s=c.Sessions();self.assertIsNone(s.login('wrong-password',self.auth))
        token=s.login('a-long-password',self.auth);self.assertTrue(s.valid(token));s.revoke(token);self.assertFalse(s.valid(token))
    def test_password_policy_boundaries(self):
        for length in (7,8,9,128,129):
            with self.subTest(length=length):
                pw='a'*length
                salt=b'x'*16
                auth={'salt':salt.hex(),'hash':hashlib.pbkdf2_hmac('sha256',pw.encode(),salt,310000).hex()}
                result=c.Sessions().login(pw,auth)
                self.assertEqual(bool(result),8<=length<=128)
    def test_new_auth_accepts_eight_and_rejects_invalid(self):
        with patch.object(c.getpass,'getpass',side_effect=['a123456b','a123456b']):
            auth=c.new_auth('test.example.ts.net:9444')
            self.assertTrue(c.Sessions().login('a123456b',auth))
            self.assertNotIn('a123456b',json.dumps(auth))
        for first,second in [('a'*7,'a'*7),('a'*129,'a'*129),('a'*8,'b'*8)]:
            with self.subTest(length=len(first)),patch.object(c.getpass,'getpass',side_effect=[first,second]):
                self.assertRaises(c.Error,c.new_auth,'test.example.ts.net:9444')
    def test_rate_limit(self):
        s=c.Sessions()
        for _ in range(5):s.login('bad',self.auth)
        self.assertRaises(c.Error,s.login,'a-long-password',self.auth)

class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.host='tx3.example.ts.net:9444';salt=b'x'*16
        self.server=c.ThreadingHTTPServer(('127.0.0.1',0),c.WebHandler)
        self.server.host=self.host;self.server.sessions=c.Sessions();self.server.auth={'salt':salt.hex(),'hash':hashlib.pbkdf2_hmac('sha256',b'a-long-password',salt,310000).hex()}
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join()
    def req(self,method,path,data=None,origin=None,cookie=None):
        headers={'Host':self.host}
        if origin:headers.update({'Origin':origin,'X-NVT-Request':'1','Content-Type':'application/json'})
        if cookie:headers['Cookie']=cookie
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=3)) as conn:
            conn.request(method,path,json.dumps(data) if data is not None else None,headers)
            r=conn.getresponse();return r.status,dict(r.getheaders()),json.loads(r.read())
    def test_requires_auth(self):
        self.assertEqual(self.req('GET','/api/status')[0],401)
        self.assertEqual(self.req('POST','/api/action',{'op':'apply'},'https://'+self.host)[0],401)
    def test_rejects_cross_origin(self):
        self.assertEqual(self.req('POST','/api/login',{'password':'a-long-password'},'https://evil.example')[0],403)
    def test_login_eight_character_password(self):
        password='a123456b';salt=b'x'*16
        self.server.auth={'salt':salt.hex(),'hash':hashlib.pbkdf2_hmac('sha256',password.encode(),salt,310000).hex()}
        self.assertEqual(self.req('POST','/api/login',{'password':password},'https://'+self.host)[0],200)
    def test_login_csrf_and_status(self):
        status,headers,data=self.req('POST','/api/login',{'password':'a-long-password'},'https://'+self.host)
        self.assertEqual(status,200);cookie=headers['Set-Cookie'];self.assertIn('Secure',cookie);self.assertIn('HttpOnly',cookie);cookie=cookie.split(';')[0]
        with patch.object(c,'rpc',return_value={'test':True}) as rpc:
            self.assertEqual(self.req('GET','/api/status',cookie=cookie)[0],200)
            self.assertEqual(self.req('POST','/api/action',{'op':'shell'},'https://'+self.host,cookie)[0],400)
            self.assertEqual(rpc.call_count,1)
        self.assertEqual(self.req('POST','/api/logout',{},'https://'+self.host,cookie)[0],200)
        self.assertEqual(self.req('GET','/api/status',cookie=cookie)[0],401)
    def test_hub_catalog_auth_required(self):
        self.assertEqual(self.req('GET','/api/hub')[0],401)
        login,headers,_=self.req('POST','/api/login',{'password':'a-long-password'},'https://'+self.host)
        self.assertEqual(login,200)
        cookie=headers['Set-Cookie'].split(';')[0]
        status,headers,data=self.req('GET','/api/hub',cookie=cookie)
        self.assertEqual(status,200);self.assertEqual(data['schema'],1)
        self.assertEqual(headers['Cache-Control'],'no-store')
        self.assertNotIn('hash',json.dumps(data))
        self.assertEqual(self.req('POST','/api/logout',{},'https://'+self.host,cookie)[0],200)
        self.assertEqual(self.req('GET','/api/hub',cookie=cookie)[0],401)


class HubTests(unittest.TestCase):
    def test_catalog_contains_correct_lan_and_tail_links(self):
        auth={'host':'tx3.example.ts.net:9444','lan':{'ip':'192.168.100.25','port':9445},
              'hub':{'tail_ip':'100.64.1.10','cloud':{'dashboard':'https://dashboard.example.org/','admin':'https://admin.example.org/','bms':'https://bms.example.org/'}},
              'hash':'must-not-leak','salt':'also-private'}
        catalog=c.hub_catalog(auth)
        rows={r['id']:r for r in catalog['services']}
        self.assertEqual(rows['dashboard']['lan'][0]['url'],'https://192.168.100.25:8446/')
        self.assertEqual(rows['admin']['lan'][0]['url'],'https://192.168.100.25:8445/admin')
        self.assertEqual(rows['admin']['remote'][1]['url'],'https://tx3.example.ts.net:9443/admin')
        self.assertEqual(rows['bms']['lan'][0]['url'],'http://192.168.100.25:8765/')
        self.assertEqual(rows['bms']['remote'][1]['url'],'http://100.64.1.10:8765/')
        self.assertEqual(rows['update']['lan'][0]['url'],'https://192.168.100.25:9445/')
        self.assertEqual(rows['update']['remote'][0]['url'],'https://tx3.example.ts.net:9444/')
        self.assertNotIn('must-not-leak',json.dumps(catalog));self.assertNotIn('also-private',json.dumps(catalog))
    def test_missing_routes_are_not_fabricated(self):
        rows=c.hub_catalog({})['services']
        self.assertTrue(all(not r['lan'] and not r['remote'] for r in rows))
    def test_reject_urls_with_credentials_tokens_or_unsafe_scheme(self):
        for bad in ('http://dashboard.example.org','javascript:alert(1)','https://u:p@dash.example.org','https://dash.example.org/?token=x','https://dash.example.org/#secret','https://dash.example.org:8080','https://dash.example.org/ a'):
            with self.subTest(bad=bad),self.assertRaises(c.Error):c.cloud_hub_url(bad)
        self.assertEqual(c.cloud_hub_url('https://dashboard.example.org'),'https://dashboard.example.org/')
    def test_configuration_keeps_existing_urls_and_tail_offline(self):
        from argparse import Namespace
        old={'hub':{'cloud':{'dashboard':'https://dashboard.example.org/','bms':'https://bms.example.org/'},'tail_ip':'100.64.1.10'}}
        with patch.object(c,'hub_tail_ip',side_effect=c.Error('offline')):
            result=c.configure_hub(Namespace(hub_cloud_admin='https://admin.example.org',hub_cloud_bms='off'),old)
        self.assertEqual(result['tail_ip'],'100.64.1.10')
        self.assertEqual(result['cloud'],{'dashboard':'https://dashboard.example.org/','admin':'https://admin.example.org/'})
        self.assertIn('bms',old['hub']['cloud'])
    def test_assets_manifest_scope_and_cache_allowlist(self):
        root=Path(c.__file__).parent
        manifest=json.loads((root/'hub.webmanifest').read_text())
        self.assertEqual(manifest['scope'],'/hub/')
        self.assertEqual(manifest['start_url'],'/hub/')
        for _,(file,kind) in c.HUB_ASSETS.items():self.assertTrue((root/file).is_file())
        sw=(root/'hub-sw.js').read_text()
        self.assertNotIn('/api/',sw)
        self.assertIn('ASSETS.includes(u.pathname)',sw)

class LanPolicyTests(unittest.TestCase):
    def test_rfc1918_only(self):
        self.assertEqual(str(c.private_lan('192.168.100.25','192.168.100.0/24')[0]),'192.168.100.25')
        for ip,network in [('100.64.1.10','100.64.0.0/10'),('8.8.8.8','8.8.8.0/24'),('192.168.100.25','192.168.99.0/24'),('10.0.0.0','10.0.0.0/24'),('10.0.0.255','10.0.0.0/24'),('127.0.0.1','127.0.0.0/8')]:
            with self.subTest(ip=ip,network=network),self.assertRaises(c.Error):c.private_lan(ip,network)
    def test_ip_must_be_assigned_to_lan_interface(self):
        data=[{'ifname':'eth0','addr_info':[{'local':'192.168.100.25','scope':'global','prefixlen':24}]}]
        with patch.object(c.shutil,'which',return_value='/usr/sbin/ip'),patch.object(c,'command',return_value=Mock(stdout=json.dumps(data).encode())):
            self.assertEqual(c.lan_configuration('192.168.100.25',9444),{'ip':'192.168.100.25','network':'192.168.100.0/24','port':9444})
            with self.assertRaises(c.Error):c.lan_configuration('192.168.100.26',9444)
            with self.assertRaises(c.Error):c.lan_configuration('192.168.100.25',0)
    def test_saved_tailnet_host_retained_when_tailscale_off(self):
        old={'host':'tx3.example.ts.net:9444','lan':{'ip':'192.168.100.25','network':'192.168.100.0/24','port':9444}}
        args=Mock(enable_lan=False,disable_lan=False,lan_ip=None,lan_port=None)
        with patch.object(c,'tailscale_host',side_effect=c.Error('offline')),patch.object(c,'lan_configuration',return_value=old['lan']):
            self.assertEqual(c.selected_access(args,old),(old['host'],old['lan']))
    def test_peer_rejected_before_tls(self):
        fake=object.__new__(c.LanHTTPServer);fake.network=ipaddress.IPv4Network('192.168.100.0/24');fake.ctx=Mock()
        raw=Mock()
        with patch.object(c.ThreadingHTTPServer,'get_request',return_value=(raw,('192.168.99.50',1234))):
            self.assertRaises(OSError,fake.get_request)
        raw.close.assert_called_once();fake.ctx.wrap_socket.assert_not_called()
    def test_sessions_scoped_by_origin(self):
        salt=b'x'*16;auth={'salt':salt.hex(),'hash':hashlib.pbkdf2_hmac('sha256',b'a123456b',salt,310000).hex()}
        s=c.Sessions();t=s.login('a123456b',auth,'192.168.100.25:9444')
        self.assertTrue(s.valid(t,'192.168.100.25:9444'));self.assertFalse(s.valid(t,'tx3.example.ts.net:9444'))
        s.revoke(t,'tx3.example.ts.net:9444');self.assertTrue(s.valid(t,'192.168.100.25:9444'))

@unittest.skipUnless(shutil.which('openssl'),'OpenSSL required for TLS integration tests')
class LanTLSTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory=tempfile.TemporaryDirectory();cls.path=Path(cls.directory.name)
        cls.lan={'ip':'127.0.0.1','network':'127.0.0.0/8','port':0}
        with patch.object(c,'CONF',cls.path),patch.object(c,'safe_file',side_effect=Path):
            values,created=c.prepare_lan_tls(cls.lan)
            assert created
            for p,raw in values.items():
                p.write_bytes(raw);p.chmod(0o600 if p.name==c.LAN_KEY else 0o644)
    @classmethod
    def tearDownClass(cls):cls.directory.cleanup()
    def setUp(self):
        salt=b'x'*16;self.host='tx3.example.ts.net:9444'
        self.auth={'host':self.host,'lan':self.lan,'salt':salt.hex(),'hash':hashlib.pbkdf2_hmac('sha256',b'a123456b',salt,310000).hex()}
        self.sessions=c.Sessions()
        tls=c.lan_tls_context(self.path/c.LAN_CERT,self.path/c.LAN_KEY)
        # Test TLS on loopback; production LanHTTPServer requires RFC1918.
        with patch.object(c,'private_lan',return_value=(ipaddress.IPv4Address('127.0.0.1'),ipaddress.IPv4Network('127.0.0.0/8'))):
            self.server=c.LanHTTPServer(self.lan,self.auth,self.sessions,tls)
        self.server.host='127.0.0.1:'+str(self.server.server_port)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join()
    def req(self,method,path,data=None,host=None,origin=None,cookie=None,context=None):
        headers={'Host':host or self.server.host}
        if origin:headers.update({'Origin':origin,'X-NVT-Request':'1','Content-Type':'application/json'})
        if cookie:headers['Cookie']=cookie
        ctx=context or ssl.create_default_context(cafile=str(self.path/c.LAN_CA))
        with contextlib.closing(http.client.HTTPSConnection('127.0.0.1',self.server.server_port,context=ctx,timeout=3)) as conn:
            conn.request(method,path,json.dumps(data) if data is not None else None,headers)
            r=conn.getresponse();return r.status,dict(r.getheaders()),json.loads(r.read())
    def test_real_tls_auth_and_actions(self):
        self.assertEqual(self.req('GET','/api/status')[0],401)
        st,heads,data=self.req('POST','/api/login',{'password':'a123456b'},origin='https://'+self.server.host)
        self.assertEqual(st,200);cookie=heads['Set-Cookie'].split(';')[0];self.assertIn('Secure',heads['Set-Cookie'])
        with patch.object(c,'rpc',return_value={'test':True}) as rpc:
            self.assertEqual(self.req('GET','/api/status',cookie=cookie)[0],200)
            self.assertEqual(self.req('POST','/api/action',{'op':'check','target':'home'},origin='https://'+self.server.host,cookie=cookie)[0],202)
            self.assertEqual(rpc.call_count,2)
        self.assertFalse(self.sessions.valid(cookie.split('=',1)[1],self.host))
    def test_origin_and_host_strict(self):
        self.assertEqual(self.req('POST','/api/login',{'password':'a123456b'},origin='https://'+self.host)[0],403)
        self.assertEqual(self.req('GET','/api/status',host=self.host)[0],403)
        self.assertEqual(self.req('GET','/lan-ca.crt')[0],404)
    def test_wrong_ca_rejected(self):
        with self.assertRaises(ssl.SSLCertVerificationError):
            self.req('GET','/api/status',context=ssl.create_default_context())
    def test_ca_reused_and_signing_key_not_saved(self):
        with patch.object(c,'CONF',self.path),patch.object(c,'safe_file',side_effect=Path):
            values,created=c.prepare_lan_tls(self.lan)
        self.assertFalse(created);self.assertEqual(values,{})
        self.assertEqual({p.name for p in self.path.iterdir()},{c.LAN_KEY,c.LAN_CERT,c.LAN_CA})
    def test_wrong_ip_certificate_rejected(self):
        with patch.object(c,'safe_file',side_effect=Path):
            self.assertFalse(c.cert_valid('192.168.100.25',self.path/c.LAN_CA,self.path/c.LAN_CERT,self.path/c.LAN_KEY))

class PasswordlessLANPolicyTests(unittest.TestCase):
    def test_direct_subnet_and_remote(self):
        from email.message import Message
        h=object.__new__(c.WebHandler);h.server=Mock()
        h.server.channel='lan';h.server.host='192.168.115.225:9444';h.server.network=ipaddress.IPv4Network('192.168.115.0/24')
        h.server.sessions.valid.return_value=False
        h.client_address=('192.168.115.37',1234)
        h.connection=Mock();h.connection.getsockname.return_value=('192.168.115.225',9444)
        h.headers=Message();h.headers['Host']=h.server.host
        self.assertTrue(h.authenticated())
        h.headers['X-Forwarded-For']='192.168.115.37';self.assertFalse(h.authenticated());del h.headers['X-Forwarded-For']
        h.client_address=('192.168.1.2',1234);self.assertFalse(h.authenticated())
        h.client_address=('127.0.0.1',1234);self.assertFalse(h.authenticated())
        h.client_address=('192.168.115.225',1234);self.assertFalse(h.authenticated())
        h.client_address=('192.168.115.37',1234)
        for channel in ('cloudflare','tailscale'):
            h.server.channel=channel;self.assertFalse(h.authenticated())
        h.server.channel='lan';h.headers.replace_header('Host','evil.example');self.assertFalse(h.authenticated())

if __name__=='__main__':unittest.main()

