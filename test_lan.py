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
