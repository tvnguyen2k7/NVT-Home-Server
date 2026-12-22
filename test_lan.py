import unittest
from unittest.mock import patch
from types import SimpleNamespace


class LanTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        try:
            from aiohttp.test_utils import TestClient,TestServer
            import lan
        except ImportError:
            self.skipTest('python3-aiohttp')
        self.c=TestClient(TestServer(lan.application(SimpleNamespace(token=b'Basic test'),'127.0.0.1','ok')))
        await self.c.start_server()
        self.h={'Host':'127.0.0.1:8080','Authorization':'Basic test','X-MQ':'1','Origin':'http://127.0.0.1:8080'}

    async def asyncTearDown(self):
        await self.c.close()

    async def test_dashboard_auth(self):
        r=await self.c.get('/dashboard',headers={'Host':self.h['Host']})
        self.assertEqual(r.status,401)
        r=await self.c.get('/dashboard',headers=self.h)
        self.assertEqual(await r.text(),'ok')

    async def test_access(self):
        with patch('lan.session',return_value={'ip':'127.0.0.1','cookie':'dummy','control':False}):
            for path in ('command','pair','mq-config','learn'):
                r=await self.c.post('/lan/'+path,headers=self.h,json={})
                self.assertEqual(r.status,403)
            r=await self.c.post('/lan/prefs',headers=self.h,json={'action':'write'})
            self.assertEqual(r.status,403)
        with patch('lan.session',return_value={'ip':'192.168.0.2','cookie':'dummy','control':True}):
            r=await self.c.post('/lan/command',headers=self.h,json={})
            self.assertEqual(r.status,401)
        r=await self.c.post('/lan/command',headers=dict(self.h,Origin='https://example.org'))
        self.assertEqual(r.status,403)

    async def test_house_images(self):
        from pathlib import Path
        import tempfile
        import lan
        with tempfile.TemporaryDirectory() as folder, patch.object(lan,'ROOT',Path(folder)):
            for name in ('mq-day.png','mq-night.png'):
                (Path(folder)/name).write_bytes(b'image')
                url='/'+name+'?v=1.0.0'
                r=await self.c.get(url)
                self.assertEqual(r.status,401)
                r=await self.c.get(url,headers=self.h)
                self.assertEqual(r.content_type,'image/png')
                self.assertEqual(await r.read(), b'image')


class MaskedTokenTests(unittest.TestCase):
    def test_terminal(self):
        import os, pty, select, sys
        for data, expected in [(b'sampleX\x7f123\r', 'sample123'),
                               (b'ab\x15XYZ\r', 'XYZ'), (b'xyz\x03', None)]:
            pid, fd = pty.fork()
            if not pid:
                os.execl(sys.executable, sys.executable, '-c', """
import termios, lan
old = termios.tcgetattr(0)
try:
    value = lan.masked_token()
except KeyboardInterrupt:
    value = None
assert termios.tcgetattr(0) == old
assert value == """ + repr(expected))
            try:
                self.assertTrue(select.select([fd], [], [], 5)[0])
                self.assertEqual(os.read(fd,1024), b'Gateway Token: ')
                os.write(fd,data)
                buf=b''
                while select.select([fd], [], [], 5)[0]:
                    try:
                        block=os.read(fd,1024)
                    except OSError:
                        break
                    if not block:
                        break
                    buf+=block
                self.assertEqual(os.waitpid(pid,0)[1],0)
                self.assertFalse(buf.strip(b'*\r\n\b '))
                if expected:
                    self.assertEqual(buf.count(b'*'),sum(32<=b<=126 for b in data))
            finally:
                os.close(fd)
