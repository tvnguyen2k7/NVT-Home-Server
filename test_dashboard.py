import unittest
import base64
import dashboard


class Dashboard(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        try:
            from aiohttp.test_utils import TestClient, TestServer
        except ImportError:
            self.skipTest('python3-aiohttp')
        self.client=TestClient(TestServer(dashboard.application('127.0.0.1','dummy','test')))
        await self.client.start_server()
        self.headers={'Host':'127.0.0.1:8443','Authorization':'Basic '+base64.b64encode(b'admin:dummy').decode()}

    async def asyncTearDown(self):
        await self.client.close()

    async def test_boundaries(self):
        self.assertEqual((await self.client.get('/',headers={'Host':'127.0.0.1:8443'})).status,401)
        self.assertEqual((await self.client.get('/',headers=dict(self.headers,Origin='https://example.org'))).status,403)
        self.assertEqual((await self.client.post('/api/doorbell',headers=self.headers)).status,404)
        self.assertEqual((await self.client.get('/solar',headers=self.headers)).status,403)
        res=await self.client.get('/',headers=self.headers)
        self.assertEqual(await res.text(),'test')
        cookie=res.cookies['__Host-nvtSession']
        self.assertTrue(cookie['secure'] and cookie['httponly'])
        h=dict(self.headers,Cookie='__Host-nvtSession='+cookie.value)
        self.assertEqual((await self.client.get('/state',headers=h)).status,401)
        self.assertEqual((await self.client.post('/command',headers=h)).status,403)

    async def test_reject_changed_page(self):
        with self.assertRaises(ValueError):
            dashboard.build(b'unverified')


if __name__=='__main__':
    unittest.main()
