import asyncio
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from aiohttp.test_utils import TestClient,TestServer
from aiohttp import web
import bms_widget as b
import install_bms_widget as install

ROOT=Path(__file__).resolve().parent

def patched_lan():
    import types
    lane=types.ModuleType("lan_bms_test")
    lane.__file__=str(ROOT/"lan.py")
    exec(compile(install.patch_lan((ROOT/"lan.py").read_bytes()),lane.__file__,"exec"),lane.__dict__)
    return lane

def payload(status="online"):
    return {"schema_version":1,"status":status,"partial":status=="partial","soc_percent":78,"voltage_v":26.4,"current_a":-22.5,"power_w":-594,"capacity_ah":300,"remaining_ah":234,"nominal_kwh_estimate":7.68,"remaining_kwh_estimate":5.99,"packs":[{"id":"A","name":"Pin 1","online":True,"soc_percent":78,"age_seconds":.5,"temperature_c":28,"cell_delta_mv":12,"bms_uptime_s":10000}]}

class Widget(unittest.IsolatedAsyncioTestCase):
    def test_patch(self):
        original=(ROOT/"lan.py").read_bytes();after=install.patch_lan(original)
        self.assertEqual(install.patch_lan(after),after)
        self.assertIn(b"'bms','quick'",after)
        self.assertIn(b"'/api/bms',",after)
        lane=patched_lan()
        tile=dict(kind='bms',x=0,y=0,w=12,h=16,ref='',text='',color='#193b54',font=16,alpha=100,radius=18)
        lane.check_grid([tile])
        with self.assertRaises(ValueError):lane.check_grid([dict(tile,kind='fake')])
        self.assertIn("bms:'BMS · Pin lưu trữ'",b.decorate("<style></style><script>"+lane.TABS_JS+"</script>"))
        self.assertIn("if(k==='bms')bmsDraw(e)",b.decorate("<style></style><script>"+lane.TABS_JS+"</script>"))
        self.assertRaises(RuntimeError,install.patch_lan,b'not the correct source')
    def test_payload(self):
        d=b.sanitize(payload());self.assertEqual(d["soc_percent"],78);self.assertEqual(d["packs"][0]["temperature_c"],28)
        d=b.sanitize(payload("partial"));self.assertIsNone(d["soc_percent"])
        raw=payload();raw["packs"][0]["age_seconds"]=18
        d=b.sanitize(raw);self.assertFalse(d["packs"][0]["online"]);self.assertIsNone(d["packs"][0]["soc_percent"]);self.assertIsNone(d["soc_percent"])
        self.assertNotIn("token",b.sanitize(dict(payload(),token="SECRET")))
        self.assertRaises(ValueError,b.sanitize,{})
        self.assertEqual(b.token_from("NVT_BMS_WIDGET_TOKEN="+"x"*32+"\n"),"x"*32)
    async def test_cache(self):
        bridge=b.Bridge();calls=[]
        async def read():
            calls.append(1);await asyncio.sleep(.03);return b.sanitize(payload())
        with patch.object(bridge,"read",side_effect=read):
            values=await asyncio.gather(*[bridge.snapshot() for _ in range(8)])
            self.assertEqual(len(calls),1);self.assertEqual(values[0]["soc_percent"],78)
            bridge.next_at=0;await bridge.snapshot();self.assertEqual(len(calls),2)
    async def test_acl(self):
        lane=patched_lan()
        with tempfile.TemporaryDirectory() as tmp,patch.object(lane,"SESSION",Path(tmp)/"session"),patch.object(lane,"session",return_value={"cookie":"demo","ip":"127.0.0.1","control":False}),patch.object(b.Bridge,"read",return_value=b.sanitize(payload())):
            async with TestClient(TestServer(lane.application(SimpleNamespace(token=b"Basic test"),"127.0.0.1","ok"))) as c:
                h={"Host":"127.0.0.1:8080","Authorization":"Basic test","X-MQ":"1","Origin":"http://127.0.0.1:8080"}
                self.assertEqual((await c.get("/api/bms")).status,401)
                self.assertEqual((await c.post("/api/bms",headers=h)).status,403)
                self.assertEqual((await c.get("/api/bms",headers=dict(h,Origin="https://evil.invalid"))).status,403)
                response=await c.get("/api/bms",headers=h)
                self.assertEqual(response.status,200)
                self.assertEqual((await response.json())["soc_percent"],78)
    async def test_member(self):
        lane=patched_lan()
        import admin
        with tempfile.TemporaryDirectory() as tmp,patch.object(admin,"STATE",Path(tmp)),patch.object(lane,"SESSION",Path(tmp)/"session"):
            secret=b'x'*16+admin.key('admin-secret',b'x'*16)
            admin.manage_account(dict(name='guest',new='guest123',confirm='guest123',camera=False,edit=False,scope='view',allowed=[],op='create'),secret,'old-web-pass')
            async def handler(req):return web.json_response(b.sanitize(payload()))
            async with TestClient(TestServer(lane.account_app22("127.0.0.1","",handler))) as c:
                h={"Host":"127.0.0.1:8446","Origin":"https://127.0.0.1:8446","X-MQ":"1"}
                self.assertEqual((await c.get("/api/bms",headers=h)).status,401)
                r=await c.post("/login",headers=h,json=dict(name="guest",password="guest123",remember=True))
                self.assertEqual(r.status,200)
                h["Cookie"]=lane.COOKIE22+"="+r.cookies[lane.COOKIE22].value
                r=await c.get("/api/bms",headers=h)
                self.assertEqual(r.status,200);self.assertEqual((await r.json())["soc_percent"],78)
                self.assertEqual((await c.post("/api/bms",headers=h,json={})).status,403)

if __name__=="__main__":unittest.main()
