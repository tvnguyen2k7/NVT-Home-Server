import unittest, tempfile, json, base64
from pathlib import Path
from unittest.mock import patch

class AdminTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        try:
            import admin, cryptography
            from aiohttp.test_utils import TestClient,TestServer
        except ImportError:
            self.skipTest('aiohttp and cryptography required')
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root=Path(folder.name)
        p=patch.multiple(admin,ARCHIVE=root/'archive',STATE=root,SESSION=root/'session',CAM=root/'cam',LAN=root/'lan')
        p.start()
        self.addCleanup(p.stop)
        admin.LAN.write_bytes(Path(__file__).with_name('lan.py').read_bytes())
        admin.CAM.write_text(json.dumps({'authInternalUsers':[{'user':'admin','permissions':[]}],'paths':{'c1c':{'source':'rtsp://192.168.1.20/stream'}}}))
        admin.SESSION.write_text(json.dumps(dict(cookie='session=private',ip='192.168.1.6',control=True)))
        self.a=admin
        self.pw='local-testing-pass'
        salt=b'x'*16
        self.h={'Host':'192.168.1.2:8445','Origin':'https://192.168.1.2:8445'}
        self.c=TestClient(TestServer(admin.app('192.168.1.2','dummy',salt+admin.key(self.pw,salt))))
        await self.c.start_server()
        self.addAsyncCleanup(self.c.close)

    async def post(self,action,**extra):
        return await self.c.post('/admin',headers=self.h,json=dict({'action':action,'password':self.pw},**extra))

    async def test_boundaries(self):
        self.assertEqual((await self.post('restart',password='bad')).status,401)
        self.assertEqual((await self.post('restart',name='ssh')).status,400)
        self.h['Origin']='https://other.invalid'
        self.assertEqual((await self.post('backup')).status,403)

    async def test_backup_restore(self):
        p='backup-test-phrase'
        blob=await (await self.post('backup',passphrase=p)).read()
        self.assertTrue(blob.startswith(b'NVT9'))
        self.assertNotIn(b'session=private',blob)
        payload=base64.b64encode(blob).decode()
        old=self.a.snapshot()
        self.a.SESSION.unlink()
        with patch('admin.restart') as mock,patch('http.client.HTTPConnection') as http:
            http.return_value.getresponse.return_value.status=401
            self.assertEqual((await self.post('restore',passphrase=p+'x',data=payload)).status,400)
            self.assertFalse(self.a.SESSION.exists())
            mock.assert_not_called()
            self.assertEqual((await self.post('restore',passphrase=p,data=payload)).status,200)
            self.assertEqual(old,self.a.snapshot())

    async def test_revert(self):
        old=self.a.LAN.read_bytes()
        with patch('admin.restart',side_effect=RuntimeError),patch('admin.ctl'):
            with self.assertRaises(RuntimeError):
                self.a.install_changes({self.a.LAN:b'bad'},['nvt'],'192.168.1.2')
        self.assertEqual(old,self.a.LAN.read_bytes())

    async def test_check(self):
        new=self.a.LAN.read_bytes().replace(self.a.tag(self.a.LAN.read_bytes()).encode(),b'99.9.9')
        with patch('admin.latest',return_value=('f'*40,new)),patch('admin.install_changes') as change,patch('admin.runtime_files',return_value={self.a.LAN:new,self.a.ROOT/'dashboard.py':b'demo'}),patch('admin.read',side_effect=lambda p:b'demo' if p.name=='dashboard.py' else p.read_bytes()):
            self.assertTrue((await (await self.post('check')).json())['newer'])
            self.assertEqual((await self.post('update',sha='e'*40)).status,409)
            change.assert_not_called()
            self.assertEqual((await self.post('update',sha='f'*40)).status,200)

    async def test_monitor(self):
        a=self.a
        with patch('admin.overview',return_value={}),patch('admin.service_status',return_value={'nvt':'active'}):
            status=await (await self.post('status')).json()
            self.assertEqual(len(status['archives']),1)
            self.assertEqual(len(status['history']),1)
            ticket=status['ticket']
            self.assertEqual((await self.post('status',password='',ticket=ticket)).status,200)
            self.assertEqual((await self.post('restart',name='nvt',password='',ticket=ticket)).status,401)
            self.assertNotIn('session=private',str(status))
            self.assertEqual(a.local_data(status['archives'][0]),a.snapshot())
            self.assertNotIn(b'session=private',(a.ARCHIVE/status['archives'][0]).read_bytes())

    async def test_cameras(self):
        a=self.a
        with patch('admin.restart'):
            r=await self.post('camera',camera='cam2',source='rtsp://192.168.1.33/live')
            self.assertEqual(r.status,200)
            self.assertEqual(a.cameras()['c1c'],'rtsp://192.168.1.20/stream')
            self.assertTrue(a.obj(a.CAM)['paths']['cam2']['sourceOnDemand'])
            self.assertEqual((await self.post('camera',camera='cam3',source='rtsp://example.org/live')).status,400)
            self.assertEqual((await self.post('camera',camera='cam2',remove=True)).status,200)
            self.assertEqual(list(a.cameras()),['c1c'])

    async def test_metrics(self):
        p,_=self.a.metrics(None)
        _,row=self.a.metrics((p[0]-100,p[1]-70))
        self.assertTrue(0<=row[1]<=100 and 0<row[2]<=100)

    async def test_pairing(self):
        a=self.a
        from aiohttp.test_utils import TestServer
        app=a.web.Application()
        async def worker(request):
            if request.path=='/state':
                self.assertIn('key=mock',request.headers['Cookie'])
                return a.web.json_response(dict(devices=[],solarEnabled=True,mqIds=['CHG1']))
            r=a.web.json_response({})
            r.set_cookie('key','mock')
            return r
        app.router.add_route('*','/{path}',worker)
        async with TestServer(app) as server:
            with patch.object(a,'WORKER',str(server.make_url('/')).rstrip('/')):
                r=await self.post('configure',gateway='test',mq='test',ids='CHG1',control=False,ipad='192.168.1.7')
                self.assertEqual(r.status,200)
                saved=a.obj(a.SESSION)
                self.assertEqual(saved['ids'],['CHG1'])
                self.assertFalse(saved['control'])
                r=await self.post('configure',gateway='test',mq='test',ids='CHG2',control=True,ipad='192.168.1.8')
                self.assertEqual(r.status,400)
                self.assertEqual(a.obj(a.SESSION),saved)

    async def test_device_permissions(self):
        a=self.a
        s=a.obj(a.SESSION)
        ip='192.168.1.10'
        for bad in (s['ip'],'192.168.1.2','127.0.0.1','8.8.8.8','192.168.1.10/24'):
            self.assertEqual((await self.post('access',address=bad,role='control')).status,400)
        self.assertEqual((await self.post('access',address=ip,role='view')).status,200)
        self.assertEqual(a.obj(a.SESSION),dict(s,clients={ip:'view'}))
        self.assertEqual((await self.post('access',address=ip,role='control')).status,400)
        r=await self.post('access',address=ip,role='control',previous='view')
        self.assertEqual((await r.json())['clients'][ip],'control')
        a.validate(a.snapshot())
        r=await self.post('access',address=ip,role='remove',previous='control')
        self.assertEqual((await r.json())['clients'],{})
        self.assertEqual(a.obj(a.SESSION)['cookie'],s['cookie'])

    def test_password_limits(self):
        import install
        a=self.a
        for size in (7,129):
            with self.assertRaises(ValueError):
                a.key('x'*size,b'a'*16)
        for size in (8,12,128):
            pw='x'*size
            self.assertEqual(a.crypt(pw,a.crypt(pw,b'test'),True),b'test')
        with patch('builtins.input',side_effect=['1234567','Abcd1234','Abcd1234']),patch('builtins.print'):
            self.assertEqual(install.ask_password(),'Abcd1234')

    def test_password_change(self):
        a=self.a
        root=a.CAM.parent
        auth=root/'admin.auth'
        auth.write_bytes(b'y'*16+a.key('original-admin',b'y'*16))
        (root/'nvt.json').write_text(json.dumps(dict(password='previous-web')))
        config=a.obj(a.CAM)
        config['authInternalUsers'][0]['pass']='previous-web'
        a.CAM.write_text(json.dumps(config))
        with patch.multiple(a,ROOT=root,AUTH=auth),patch('admin.ctl') as ctl,patch('admin.time.sleep'),patch('builtins.print'):
            with patch('lan.masked_token',return_value='Admin123'):
                a.change_password('admin')
                self.assertEqual(auth.read_bytes()[16:],a.key('Admin123',auth.read_bytes()[:16]))
            with patch('lan.masked_token',return_value='Web12345'):
                a.change_password('web')
            self.assertEqual(a.obj(root/'nvt.json')['password'],'Web12345')
            self.assertEqual(a.obj(a.CAM)['authInternalUsers'][0]['pass'],'Web12345')
            self.assertEqual(a.obj(a.CAM)['paths'],config['paths'])
            ctl.side_effect=[RuntimeError,None]
            with patch('lan.masked_token',return_value='Other123'),self.assertRaises(RuntimeError):
                a.change_password('web')
            self.assertEqual(a.obj(root/'nvt.json')['password'],'Web12345')

    async def test_https_password(self):
        a=self.a
        root=a.CAM.parent
        auth=root/'admin.auth'
        auth.write_bytes(b'x'*16+a.key(self.pw,b'x'*16))
        (root/'nvt.json').write_text(json.dumps(dict(password='dummy')))
        cam=a.obj(a.CAM)
        cam['authInternalUsers'][0]['pass']='dummy'
        a.CAM.write_text(json.dumps(cam))
        with patch.multiple(a,ROOT=root,AUTH=auth),patch('admin.ctl') as ctl,patch('admin.time.sleep'):
            async def change(pw,new,kind='admin',confirm=None):
                return (await self.post('passwd',password=pw,kind=kind,new=new,confirm=confirm or new)).status
            self.assertEqual(await change('incorrect','Valid123'),401)
            self.assertEqual(await change(self.pw,'short12'),400)
            self.assertEqual(await change(self.pw,'Valid123',confirm='mismatch'),400)
            self.assertEqual(await change(self.pw,'Valid123'),200)
            ctl.assert_not_called()
            self.assertEqual(await change(self.pw,'Other123'),401)
            self.assertEqual(await change('Valid123','Other123','web'),200)
            self.assertNotIn('nvt-admin.service',ctl.call_args_list[0].args)
            self.assertEqual(a.obj(a.CAM)['authInternalUsers'][0]['pass'],'Other123')
