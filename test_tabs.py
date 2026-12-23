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

    def test_custom_grids(self):
        import lan
        tile=dict(kind='cards',x=0,y=0,w=12,h=16,ref='',text='',color='#193b54',font=16,alpha=100,radius=18)
        note=dict(tile,kind='note',x=12,text='Ghi chú')
        tab=dict(name='Nhà',type='devices',filter='',cols=2,size=60,grid=[tile,note])
        payload=dict(tabs=[tab],home=[tile,note])
        self.assertEqual(lan.check_tabs(payload),payload)
        for invalid in [dict(note,x=11),dict(note,w=13),dict(note,kind='cards'),
                        dict(note,kind='photo',ref='https://example.com/'),
                        dict(note,alpha=0),dict(note,color='url(fake)'),dict(note,x=True)]:
            with self.assertRaises(ValueError):
                lan.check_tabs(dict(payload,home=[tile,invalid]))
        with self.assertRaises(ValueError):
            lan.check_tabs([dict(tab,grid=[])])
        self.assertEqual(lan.check_tabs([]),[])
