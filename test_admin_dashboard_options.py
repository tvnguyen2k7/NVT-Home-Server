"""Tests for the incremental patch, not a substitute for TX3 UI3 preflight."""
import asyncio
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
import admin_dashboard_options as patch
import secrets

ADMIN_FIXTURE = """HTML='''<script>
"""+patch.OLD_LEAVE+"\nfunction next(){"+patch.OLD_NEXT+"""}
</script>'''
async def handler(req):
    if True:
        if True:
            if True:
                if action=='adminHome29':
                    return None
"""
LAN_FIXTURE = """def nvt3_record(p):return p
def nvt3_seed(d):return d
def personal22(html,u,view,record):
    result=html
    # @admin openNavUI3
    return result

def application(nvt):
    async def dispatch(req):
        if path=='/me' and not post:
            return None
"""
class PatchTests(unittest.TestCase):
    def test_patch_idempotent_and_precise(self):
        for name,raw in [('admin.py',ADMIN_FIXTURE),('lan.py',LAN_FIXTURE)]:
            new=patch.build(name,raw.encode())
            self.assertNotEqual(new,raw.encode())
            self.assertEqual(patch.build(name,new),new)
            compile(new,name,'exec')
        with self.assertRaises(RuntimeError):patch.build('admin.py',b'pass')
    def test_ui3_escaped_literal_regression(self):
        # UI3 stores the menu script as the replacement operand of a Python
        # HTML.replace() expression. Match this layout, not just a triple
        # quoted HTML fixture. The old patch inserted actual line breaks into
        # the single-line Python literal and failed compile().
        handler=ADMIN_FIXTURE[ADMIN_FIXTURE.index('async def handler'):]
        menu="\n<script>(function(){var example='old';"+patch.OLD_LEAVE+"})();</script>"
        first="<html><script>function next(){"+patch.OLD_NEXT+"}</script></html>"
        def literal(value,quote):
            return quote+value.replace('\\','\\\\').replace('\n','\\n').replace(quote,'\\'+quote)+quote
        expected=first.replace(patch.OLD_NEXT,patch.OLD_NEXT.replace("action==='adminHome29'","(action==='adminHome29'||action==='adminOther30')")).replace('</html>',menu.replace(patch.OLD_LEAVE,patch.CHOOSER)+'</html>')
        for quote in ("'", '"'):
            with self.subTest(quote=quote):
                raw='HTML='+literal(first,quote)+'.replace("</html>",'+literal(menu+'</html>',quote)+')\n'+handler
                compile(raw,'admin.py','exec')
                new=patch.build('admin.py',raw.encode())
                scope={}
                exec(new,scope)
                self.assertEqual(scope['HTML'],expected)
                self.assertEqual(patch.build('admin.py',new),new)
                self.assertIn("if action=='adminOther30':",new.decode())

    def test_terminal_confirmation(self):
        self.assertEqual(patch.parse_args(['--yes']),('',True))
        self.assertEqual(patch.parse_args(['--check']),('--check',False))
        self.assertEqual(patch.parse_args(['--rollback','--yes']),('--rollback',True))
        # Explicit flag does not attempt to decode/read terminal input.
        self.assertTrue(patch.confirm_install(False,True,stream=object()))
        with contextlib.redirect_stdout(io.StringIO()):
            for data,expected in [(b'YES\n',True),(b'YES\r\n',True),(b'YES\xff\n',False),(b'\xff',False),(b'no\n',False),(b'',False)]:
                self.assertEqual(patch.confirm_install(False,False,io.BytesIO(data)),expected)
    def test_render_admin_only(self):
        scope={}
        exec(patch.build('lan.py',LAN_FIXTURE.encode()),scope)
        render=scope['personal22']
        html='<body><header>NVT</header></body>'
        normal={'name':'nvthiem','uid':'1'*32}
        admin={'name':'@admin','uid':'0'*32}
        self.assertEqual(render(html,normal,'desktop',{}),html)
        self.assertEqual(render(html,dict(admin,studio=True),'desktop',{}),html)
        result=render(html,admin,'desktop',{})
        self.assertIn('adminCopyButton30',result)
        self.assertIn('adminCopyLayout30',result)

class RouteTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.admin={'name':'@admin','uid':'0'*32}
        self.user={'name':'nvthiem','uid':'1'*32}
        self.db={'users':{'nvthiem':self.user}}
        def profile22(owner,view):return self.root/(owner['uid']+'-'+view+'.json')
        def modern(p):return p.with_suffix('.ui3.json')
        self.target=modern(profile22(self.admin,'desktop'))
        self.source=modern(profile22(self.user,'desktop'))
        self.source_data={'layout':{'tabs':[1]},'settings':{'title':'source'},'rev':'source','idle':3}
        self.target_data={'layout':{'tabs':[2]},'settings':{'title':'admin'},'rev':'target','idle':1}
        self.source.write_text(json.dumps(self.source_data))
        self.target.write_text(json.dumps(self.target_data))
        def member(token,db,host):
            return {'admin':self.admin,'user':self.user,'studio':dict(self.admin,studio=True)}.get(token)
        def validate(layout,modern):
            if not modern or not isinstance(layout,dict) or 'tabs' not in layout:raise ValueError()
        def write(p,d):p.write_text(json.dumps(d))
        scope=dict(web=web,json=json,secrets=secrets,VIEWS22=('desktop','phone','tablet','wall'),profile22=profile22,nvt3_record=modern,nvt3_seed=lambda d:d,check_tabs=validate,database22=lambda:self.db,member22=member,write_profile22=write, db=self.db)
        snippet="""def make():
    async def handler(req):
        path=req.path
        post=req.method=='POST'
        token=req.headers.get('Session','')
        host=req.host
        u=member22(token,db,host)
        if not u:raise web.HTTPUnauthorized()
        result=lambda **kw:web.json_response(kw)
"""+patch.ROUTE+"        raise web.HTTPNotFound()\n    return handler\n"
        exec(snippet,scope)
        app=web.Application()
        app.router.add_route('*','/{path:.*}',scope['make']())
        self.client=TestClient(TestServer(app))
        await self.client.start_server()
    async def asyncTearDown(self):
        await self.client.close()
        self.tmp.cleanup()
    def headers(self, session):
        return {'Session':session,'X-Account':('1' if session=='user' else '0')*32}
    async def test_permissions(self):
        for who,code in [('user',403),('studio',403),('invalid',401)]:
            res=await self.client.get('/admin-layout-sources30?view=desktop',headers=self.headers(who))
            self.assertEqual(res.status,code)
            res=await self.client.post('/admin-layout-copy30?view=desktop',json={'source':'nvthiem','rev':'target'},headers=self.headers(who))
            self.assertEqual(res.status,code)
    async def test_copy_and_conflict(self):
        headers=self.headers('admin')
        res=await self.client.get('/admin-layout-sources30?view=desktop',headers=headers)
        self.assertEqual(await res.json(),{'sources':['nvthiem'],'rev':'target'})
        res=await self.client.get('/admin-layout-sources30?view=phone',headers=headers)
        self.assertEqual(await res.json(),{'sources':[],'rev':0})
        for source,rev,status in [('nvthiem','stale',409),('missing','target',404)]:
            res=await self.client.post('/admin-layout-copy30?view=desktop',headers=headers,json={'source':source,'rev':rev})
            self.assertEqual(res.status,status)
        res=await self.client.post('/admin-layout-copy30?view=desktop',headers=headers,json={'source':'nvthiem','rev':'target'})
        self.assertEqual(res.status,200)
        saved=json.loads(self.target.read_text())
        self.assertEqual(saved['layout'],self.source_data['layout'])
        self.assertEqual(saved['settings'],self.target_data['settings'])
        self.assertEqual(saved['idle'],1)
        self.assertNotEqual(saved['rev'],'target')
        self.assertEqual(json.loads(self.source.read_text()),self.source_data)
        self.assertEqual(json.loads(self.target.with_name('prev-'+self.target.name+'.admin-copy').read_text()),self.target_data)

if __name__=='__main__':
    unittest.main()
