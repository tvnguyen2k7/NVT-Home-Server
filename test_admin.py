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
        p=patch.multiple(admin,STATE=root,SESSION=root/'session',CAM=root/'cam',LAN=root/'lan')
        p.start()
        self.addCleanup(p.stop)
        admin.LAN.write_bytes(Path(__file__).with_name('lan.py').read_bytes())
        admin.CAM.write_text(json.dumps({'paths':{'c1c':{'source':'rtsp://192.168.1.20/stream'}}}))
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
        with patch('admin.latest',return_value=('f'*40,new)),patch('admin.install_changes') as change:
            self.assertTrue((await (await self.post('check')).json())['newer'])
            self.assertEqual((await self.post('update',sha='e'*40)).status,409)
            change.assert_not_called()
            self.assertEqual((await self.post('update',sha='f'*40)).status,200)
