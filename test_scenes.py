import unittest,tempfile,time,json
from pathlib import Path
from unittest.mock import patch,AsyncMock
import admin as a

class TestScenes(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        p=patch.multiple(a,ROOT=root,SESSION=root/'session')
        p.start()
        self.addCleanup(p.stop)
        a.SESSION.write_text(json.dumps({'cookie':'demo'}))
        self.r=dict(days=list(range(7)),name='Đèn',when='time',at=time.strftime('%H:%M',time.gmtime(time.time()+25200)),watts=500,target='x:1/a',on=True)
        self.state=dict(now=40000,sources={'x':dict(ok=True,time=40000)},devices=[dict(platform='x',id='1',time=40000,online=True,name='Đèn',caps=[dict(type='bool',id='a',value=False)])])

    def test_channel(self):
        self.assertFalse(a.channels(self.state,{'gate':'x:1/a'}))
        self.state['now']=90000
        self.assertFalse(a.channels(self.state,{})['x:1/a']['ready'])
        self.state['devices'][0]['name']='Cổng'
        self.assertFalse(a.channels(self.state,{}))

    def test_triggers(self):
        st={}
        self.r.update(when='above',armed=999)
        sample=dict(age=1,watts=501)
        self.assertFalse(a.due(self.r,st,sample,1000))
        self.assertFalse(a.due(self.r,st,dict(sample,age=20),1030))
        self.assertFalse(a.due(self.r,st,sample,1040))
        self.assertTrue(a.due(self.r,st,sample,1070))
        self.assertFalse(a.due(self.r,st,sample,1071))
        self.r.update(when='bell')
        self.assertFalse(a.due(self.r,st,dict(ring=998),1000))
        self.assertTrue(a.due(self.r,st,dict(ring=1000),1001))

    async def test_lifecycle(self):
        engine=a.Scenes()
        out=await engine.manage(dict(op='save',rule=dict(self.r,enabled=True)))
        self.assertFalse(out['rules'][0]['enabled'])
        i=out['rules'][0]['id']
        with patch.object(a,'gateway',new_callable=AsyncMock) as send,patch.object(a,'switches',return_value=a.channels(self.state,{})):
            await engine.manage(dict(op='toggle',id=i,enabled=True))
            await engine.tick('local','dummy')
            await a.Scenes().tick('local','dummy')
            send.assert_awaited_once_with('demo','/command',dict(platform='x',deviceId='1',capability='a',gate=False,value=True))
            await engine.manage(dict(op='delete',id=i))
            self.assertFalse(a.Scenes().rules)

    def test_fixed_tools(self):
        with self.assertRaises(ValueError):
            a.tool_action('ssh','stop')
        with patch.object(a,'catalogue',return_value=[dict(id='vnstat',ops=['install'])]),patch.object(a.subprocess,'run') as ctl:
            a.tool_action('vnstat','install')
            self.assertEqual(ctl.call_args.args[0],['systemctl','start','nvt-tool-vnstat-install.service'])
            with self.assertRaises(ValueError):
                a.tool_action('vnstat','remove')

    def test_monday_only(self):
        self.r.update(days=[0],at='07:00')
        self.assertTrue(a.due(self.r,{}, {},4*86400))
        self.assertFalse(a.due(self.r,{}, {},5*86400))

    def test_corrupt_config(self):
        (a.ROOT/'scenes.json').write_text('{')
        engine=a.Scenes()
        self.assertTrue(engine.view()['warning'])
        with self.assertRaises(ValueError):
            engine.save({})

    async def test_delayed_steps(self):
        import asyncio
        engine=a.Scenes()
        rule=dict(self.r,extra=[dict(target='x:1/a',on=False,delay=0)],
                  guards=[dict(target='x:1/a',on=False)],match='all')
        out=await engine.manage(dict(op='save',rule=rule))
        i=out['rules'][0]['id']
        off=a.channels(self.state,{})
        on={'x:1/a':dict(off['x:1/a'],value=True)}
        with patch.object(a,'gateway',new_callable=AsyncMock) as send,patch.object(a,'switches',side_effect=[off,off,on]):
            await engine.manage(dict(op='toggle',id=i,enabled=True))
            await engine.tick('home','stub')
            await asyncio.wait_for(engine.running[i],1)
            self.assertEqual([call.args[2]['value'] for call in send.await_args_list],[True,False])
            self.assertIn('2 bước',engine.rules[i]['result'])

    async def test_disable_cancels_wait(self):
        import asyncio
        engine=a.Scenes()
        rule=dict(self.r,extra=[dict(target='x:1/a',on=False,delay=60)])
        out=await engine.manage(dict(op='save',rule=rule))
        i=out['rules'][0]['id']
        with patch.object(a,'gateway',new_callable=AsyncMock) as send,patch.object(a,'switches',return_value=a.channels(self.state,{})):
            await engine.manage(dict(op='toggle',id=i,enabled=True))
            await engine.tick('home','stub')
            task=engine.running[i]
            await engine.manage(dict(op='toggle',id=i,enabled=False))
            await asyncio.sleep(0)
            self.assertTrue(task.cancelled())
            self.assertEqual(send.await_count,1)

    def test_conditions(self):
        ch=a.channels(self.state,{})
        r=dict(self.r,labels={'x:1/a':'Đèn · a'},guards=[dict(target='x:1/a',on=x) for x in (True,False)],match='any')
        self.assertTrue(a.guards_ok(r,ch))
        self.assertFalse(a.guards_ok(dict(r,match='all'),ch))
        ch['x:1/a']['ready']=False
        self.assertFalse(a.guards_ok(r,ch))
        self.assertFalse(a.valid_rule(dict(r,extra=[dict(target='x',on=True,delay=-1)])))
