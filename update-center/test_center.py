import contextlib
import hashlib
import http.client
import io
import json
import tempfile
import tarfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import center as c

REL={'version':'36','commit':'a'*40,'installer':'dashboard36.py','notes':'Test'}

class CatalogTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(c.validate_release('home',REL),REL)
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
        self.w.state['candidates']['home']=dict(REL,result='available',epoch=time.time())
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

if __name__=='__main__':unittest.main()
