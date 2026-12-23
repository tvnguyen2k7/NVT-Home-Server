import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

class Tabs(unittest.IsolatedAsyncioTestCase):
    async def test_sharing(self):
        import lan
        from aiohttp.test_utils import TestClient,TestServer
        with tempfile.TemporaryDirectory() as tmp,patch.object(lan,'SESSION',Path(tmp)/'session'):
            acl={'cookie':'demo','ip':'127.0.0.1','control':False}
            items=[dict(name='Đèn',type='devices',filter='@Sân',cols=3,size=60)]
            h={'Host':'127.0.0.1:8080','Authorization':'Basic test','X-MQ':'1','Origin':'http://127.0.0.1:8080'}
            with patch.object(lan,'session',return_value=acl):
                async with TestClient(TestServer(lan.application(SimpleNamespace(token=b'Basic test'),'127.0.0.1','ok'))) as c:
                    async def post(payload):
                        return (await c.post('/lan/tabs',headers=h,json=payload)).status
                    self.assertEqual(await post(items),403)
                    acl['control']=True
                    self.assertEqual(await post(items),200)
                    self.assertEqual(await post(items*13),400)
                    self.assertEqual(await post([dict(items[0],type='bad')]),400)
                    self.assertEqual(await post([dict(items[0],pin='1234')]),400)
                    acl['control']=False
                    self.assertEqual(await (await c.get('/lan/tabs',headers=h)).json(),items)
                    acl['cookie']=''
                    self.assertEqual((await c.get('/lan/tabs',headers=h)).status,401)
