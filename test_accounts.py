import unittest, tempfile, hashlib, json
from pathlib import Path
from unittest.mock import patch
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
import admin,lan

class AccountTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root=Path(folder.name)
        for ctx in (patch.object(admin,'STATE',root),patch.object(lan,'SESSION',root/'session')):
            ctx.start()
            self.addCleanup(ctx.stop)
        secret=b'x'*16+admin.key('admin-secret',b'x'*16)
        self.manage=lambda d:admin.manage_account(d,secret,'old-web-pass')
        self.body=dict(name='guest',new='guest123',confirm='guest123',camera=False,edit=False,scope='view',allowed=[])
        self.manage(dict(self.body,op='create'))
        async def handler(req):
            return web.json_response({'camera':req['member22']['camera']})
        self.client=TestClient(TestServer(lan.account_app22('127.0.0.1','',handler)))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)
        self.headers={'Host':'127.0.0.1:8446','Origin':'https://127.0.0.1:8446'}

    async def login(self):
        resp=await self.client.post('/login',headers=self.headers,json=dict(name='guest',password='guest123',remember=True))
        self.assertEqual(resp.status,200)
        cookie=resp.cookies[lan.COOKIE22]
        self.assertTrue(cookie['secure'] and cookie['httponly'] and cookie['samesite']=='Strict')
        self.headers.update(Cookie=lan.COOKIE22+'='+cookie.value)
        r=await self.client.get('/me',headers=self.headers)
        self.headers['X-Account']=(await r.json())['uid']

    async def test_limits(self):
        c=self.client
        self.assertEqual((await c.get('/me',headers=self.headers)).status,401)
        self.assertEqual((await c.post('/login',headers=self.headers,json=dict(name='guest',password='wrongpass'))).status,401)
        await self.login()
        for path in ('/camera.jpg','/api/status','/admin','/lan/tabs','/api/doorbell'):
            self.assertEqual((await c.get(path,headers=self.headers)).status,403)
        self.assertEqual((await c.post('/profile?view=phone',json={},headers=self.headers)).status,403)
        self.assertEqual((await c.get('/me',headers=dict(self.headers,Origin='https://other.invalid'))).status,403)
        sid=admin.account_view()['sessions'][0]['id']
        self.manage(dict(op='kick',id=sid))
        self.assertEqual((await c.get('/me',headers=self.headers)).status,401)

    async def test_profiles(self):
        self.manage(dict(self.body,op='edit',camera=True,edit=True))
        await self.login()
        payload=dict(rev=0,layout=[],idle=0,settings=dict(names={},title='home',order=[]))
        c=self.client
        self.assertEqual((await c.get('/camera.jpg',headers=self.headers)).status,200)
        for expected in (200,409):
            self.assertEqual((await c.post('/profile?view=phone',headers=self.headers,json=payload)).status,expected)
        self.assertEqual((await c.get('/profile?view=desktop',headers=self.headers)).status,200)
        self.assertEqual((await (await c.get('/profile?view=desktop',headers=self.headers)).json())['rev'],0)
        self.assertEqual((await c.get('/profile?view=none',headers=self.headers)).status,400)
        self.manage(dict(op='kickAll',name='guest'))
        self.assertEqual((await c.get('/me',headers=self.headers)).status,401)

    def test_selection(self):
        code=hashlib.sha256(json.dumps(['demo','lamp','a']).encode()).hexdigest()
        user=dict(scope='select',allowed=[code])
        body=dict(platform='demo',deviceId='lamp',capability='a',value=True)
        self.assertEqual(json.loads(lan.command22(user,json.dumps(body))),body)
        for changed in (dict(capability='b'),dict(deviceId='other'),dict(extra=True)):
            with self.assertRaises(web.HTTPForbidden):
                lan.command22(user,json.dumps(dict(body,**changed)))
        with self.assertRaises(web.HTTPForbidden):
            lan.command22(dict(scope='view'),json.dumps(body))
