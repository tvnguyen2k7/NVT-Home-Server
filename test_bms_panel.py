"""Standalone local integration test. Pass path to a checkout of NVT-BMS-Monitor."""
import sys,threading,time,hashlib,asyncio,tempfile,json
from pathlib import Path
from types import SimpleNamespace
from aiohttp import web
from aiohttp.test_utils import TestClient,TestServer
import bms_panel as panel
from http.server import ThreadingHTTPServer
from unittest.mock import patch

async def run(bms):
    bid='AA:BB:CC:DD:EE:FF|0'
    sample=dict(soc=60,remaining=60,capacity=100,voltage=26,current=3,temp2=27,cells=[dict(n=1,v=3.25,r=.001)],password='private')
    def view():
        v=bms.build_view([dict(bms_id=bid,online=True,observed=time.monotonic(),data=sample,id='esp',name='JK')],{}, {})
        v.update(history_packs={bid:'Storage'},gateways=[dict(ip='private')])
        return v
    service=SimpleNamespace(view=view,widget_token_hash=hashlib.sha256(b'x'*32).digest(),history=lambda b,h:[dict(soc=60)],sessions=SimpleNamespace(authorized=lambda t:False))
    server=ThreadingHTTPServer(('127.0.0.1',0),bms.handler_for(service))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        with tempfile.TemporaryDirectory() as folder,patch.object(panel,'ORIGIN','http://127.0.0.1:'+str(server.server_port)),patch.object(panel.bms_widget,'credential',return_value='x'*32):
            who=dict(name='nvthiem',uid='1'*32)
            async def handler(req):
                return await panel.dispatch(req,who,'token',Path(folder),lambda p,d:p.write_text(json.dumps(d)))
            app=web.Application()
            app.router.add_route('*','/{tail:.*}',handler)
            async with TestClient(TestServer(app)) as c:
                h={'X-MQ':'1','X-NVT-Request':'1'}
                path='/api/bms?monitor=live'
                assert (await c.get(path)).status==403
                data=await (await c.get(path,headers=h)).json()
                assert 'private' not in str(data) and data['packs'][0]['cells'][0]['v']==3.25
                assert (await c.get('/api/bms',params=dict(monitor='history',bms=bid),headers=h)).status==200
                assert (await c.get('/?bms=manage')).status==403
                assert (await c.get('/bms-control/api/session')).status==403
                assert (await c.post('/bms-control/limits',headers=h,json={})).status==403
                who.update(bms33=False)
                assert (await c.get(path,headers=h)).status==403
                who.update(name='@admin',uid='0'*32)
                assert (await c.get('/bms-control/api/session')).status==200
                assert (await c.post('/bms-control/api/pack/write',headers=h)).status==403
                for limits,status in [({'minV':4,'maxV':2},400),({'soc':10},200)]:
                    assert (await c.post('/bms-control/limits',headers=h,json=dict(pack=bid,limits=limits))).status==status
                assert (await (await c.get(path,headers=h)).json())['packs'][0]['limits']=={'soc':10}
    finally:
        server.shutdown();server.server_close()
if __name__=='__main__':
    sys.path.insert(0,sys.argv[1])
    import tx3_multi_bms
    asyncio.run(run(tx3_multi_bms))
    print('Read-only BMS proxy, history, permissions and alerts OK')
