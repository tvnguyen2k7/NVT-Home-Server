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

    async def test_health_auth(self):
        for path in ('/health','/api/health'):
            self.assertEqual((await self.c.get(path)).status,401)
        r=await self.c.get('/health',headers=self.h)
        self.assertEqual(r.status,200)
        self.assertEqual(r.headers['Cache-Control'],'no-store')

    async def test_health_private(self):
        import lan,time
        solar=lan.Solar()
        solar.reset(dict(cookie='private-cookie',ids=['CHGsecret','GTILsecret']))
        solar.rows['CHGsecret']=(time.monotonic(),{})
        nvt=SimpleNamespace(sample=None,connected=True,ring=0,preview=SimpleNamespace(stats=lambda:dict(active=False)))
        value=lan.health(nvt,solar,time.monotonic(),[None,None])
        self.assertEqual(value['chg'],[1,1])
        self.assertEqual(value['inv'],[0,1])
        self.assertNotIn('secret',str(value))
        self.assertNotIn('private-cookie',str(value))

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

    async def test_secondary_devices(self):
        import lan
        cfg=dict(ip='192.168.1.6',cookie='session=test',control=True,clients={'127.0.0.1':'view'})
        self.assertTrue(lan.access(cfg,cfg['ip']))
        self.assertIsNone(lan.access(cfg,'192.168.1.7'))
        with patch('lan.session',return_value=cfg):
            for path in ('/lan/command','/lan/logout','/lan/sync','/lan/prefs','/api/solar','/api/doorbell'):
                r=await self.c.post(path,headers=self.h,json={'action':'write'})
                self.assertEqual(r.status,403,path)
            self.assertFalse(lan.access(cfg,'127.0.0.1'))
            cfg['clients'].clear()
            r=await self.c.get('/lan/state',headers=dict(self.h,**{'X-Forwarded-For':cfg['ip']}))
            self.assertEqual(r.status,401)
            self.assertEqual(await r.json(),dict(error='ip',ip='127.0.0.1'))
            self.assertEqual(lan.solar_cfg(cfg),lan.solar_cfg(dict(cfg,clients={'192.168.1.10':'control'})))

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



class SolarTests(unittest.TestCase):
    def test_ids(self):
        import lan
        self.assertEqual(lan.device_ids('CHG1, CHG2;GTIL1'),['CHG1','CHG2','GTIL1'])
        for txt in ('CHG1 CHG1','','abc'):
            with self.assertRaises(ValueError):
                lan.device_ids(txt)

    def test_missing_inverter_and_stale_charger(self):
        from unittest.mock import Mock
        import lan
        nvt=Mock(connected=True)
        nvt.client.publish.return_value.rc=0
        s=lan.Solar()
        s.reset({'ids':['CHG1','CHG2','CHG3','GTIL1','GTIL2']})
        for i in (1,2,3):
            s.accept(dict(id='CHG'+str(i),payload=dict(charge_power=i,secret='x')),nvt,10)
        nvt.client.publish.assert_called_once_with('nvt/solar','{"watts": 6}',qos=1)
        self.assertNotIn('secret',str(s.snapshot(11)))
        s.accept(dict(id='CHG1',payload=dict(charge_power=0)),nvt,26)
        self.assertEqual(nvt.client.publish.call_count,1)
        self.assertEqual(len(s.snapshot(26)['rows']),1)
        for k in ('CHG2','CHG3'):
            s.accept(dict(id=k,payload=dict(charge_power=0)),nvt,27)
        nvt.client.publish.assert_called_with('nvt/solar','{"watts": 0}',qos=1)


class SetupTests(unittest.IsolatedAsyncioTestCase):
    async def test_session(self):
        import os,tempfile,lan
        from pathlib import Path
        from aiohttp import web
        from aiohttp.test_utils import TestServer
        app=web.Application()
        async def setup(req):
            assert req.cookies.get('gateway')=='demo'
            r=web.json_response({})
            r.set_cookie('mq','new',secure=True,httponly=True)
            return r
        async def state(req):
            enabled=req.cookies.get('mq')=='new' and req.cookies.get('gateway')=='demo'
            return web.json_response(dict(solarEnabled=enabled,mqIds=['CHG1']))
        app.router.add_post('/mq-config',setup)
        app.router.add_get('/state',state)
        async with TestServer(app) as test:
            with tempfile.TemporaryDirectory() as folder, patch.object(lan,'SESSION',Path(folder)/'session'), patch.object(lan,'CLOUD',str(test.make_url('/')).rstrip('/')), patch('builtins.input',return_value='CHG1'), patch.object(lan,'masked_token',return_value='dummy'),patch('builtins.print'):
                lan.save_session(dict(cookie='gateway=demo',control=False))
                await lan.setup_mq()
                self.assertFalse(lan.session()['control'])
                self.assertEqual(lan.session()['ids'],['CHG1'])
                self.assertEqual(os.stat(lan.SESSION).st_mode & 0o777,0o600)

class GuardTests(unittest.TestCase):
    def test_wireless_guard(self):
        import lan
        from unittest.mock import Mock
        scope={'__name__':'test'}
        exec(lan.WIFI_SCRIPT,scope)
        run=scope['run']=Mock(return_value=['wpa_state=DISCONNECTED'])
        scope['disconnected']=Mock(return_value=False)
        check=scope['check']
        self.assertEqual(check(3),0)
        run.assert_not_called()
        scope['disconnected'].return_value=True
        self.assertEqual(check(check(check(0))),3)
        run.assert_not_called()
        self.assertEqual(check(3),0)
        run.assert_called_with('reconnect')
        run.reset_mock()
        run.return_value=['wpa_state=COMPLETED']
        check(3)
        run.assert_called_once_with('status')
        run.reset_mock()
        scope['disconnected'].side_effect=[True,False]
        run.return_value=['wpa_state=DISCONNECTED']
        check(3)
        run.assert_called_once_with('status')

    def test_watchdog(self):
        import lan,socket,os
        for address in ('/run/systemd/notify','@test'):
            with patch.dict(os.environ,NOTIFY_SOCKET=address), patch('socket.socket') as mock:
                lan.heartbeat()
                mock.assert_called_once_with(socket.AF_UNIX,socket.SOCK_DGRAM)
                mock.return_value.__enter__.return_value.sendto.assert_called_once_with(
                    b'WATCHDOG=1',address.replace('@',chr(0)))

    def test_transitions(self):
        import lan
        m=lan.Monitor()
        for v in (True,False,False,True,True):
            m.track('MQTT',v)
        self.assertEqual([e[2] for e in m.events],[True,False])
        for i in range(100):
            m.track('Gateway',bool(i%2))
        self.assertEqual(len(m.events),32)

class WatchTests(unittest.IsolatedAsyncioTestCase):
    async def test_no_heartbeat_for_dead_collector(self):
        import lan
        with patch('lan.heartbeat') as notify:
            await lan.Monitor().watch(None,None,SimpleNamespace(done=lambda:True))
            notify.assert_not_called()

class RecoveryTests(unittest.IsolatedAsyncioTestCase):
    def test_dependencies(self):
        import lan
        s='Id=nvt.service\nActiveState=active\nUnitFileState=enabled\nWants=nvt-wifi.service\nNRestarts=2\n\nId=nvt-wifi.service\nUnitFileState=static\nActiveState=active'
        with patch('subprocess.run',return_value=SimpleNamespace(stdout=s)):
            rows=lan.startup_report()
        self.assertTrue(rows[0]['auto'] and rows[-1]['auto'])
        self.assertEqual(rows[0]['retries'],2)
        self.assertFalse(rows[1]['auto'])
        with patch('subprocess.run',side_effect=OSError):
            self.assertEqual(lan.startup_report(),[])

    async def test_events_restart(self):
        import lan,tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            m=lan.Monitor()
            m.path=Path(tmp)/'log.json'
            for i in range(80):
                m.track('MQTT',bool(i%2))
            with patch('lan.write_journal',return_value=False):
                await m.flush()
                self.assertFalse(m.disk_ok)
            await m.flush()
            self.assertEqual(len(lan.read_journal(m.path)),64)
            self.assertEqual(lan.read_journal(m.path),m.archive)
            with patch('lan.write_journal') as w:
                await m.flush()
                w.assert_not_called()
            m.path.write_text('{')
            self.assertEqual(lan.read_journal(m.path),[])

    def test_storage_recovery(self):
        import server as s, tempfile,queue,sqlite3
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp, patch.multiple(s,DB=str(Path(tmp)/'solar.db'),
            history_ok=None,history_last=None,sample=None,saved=None,ring=0,pending=queue.Queue(1)):
            s.init()
            with patch('sqlite3.connect',side_effect=sqlite3.OperationalError('database locked')) as connect:
                s.enqueue_sample(120,400)
                s.enqueue_sample(121,420)
                connect.assert_not_called()
                self.assertFalse(s.persist(s.pending.get_nowait()))
                self.assertFalse(s.history_ok)
                self.assertTrue(s.ingest('nvt/doorbell',b'1',122))
            self.assertTrue(s.persist(s.sample))
            self.assertTrue(s.history_ok)
            s.init()
            self.assertEqual(s.history_last,121)
            self.assertTrue(s.persist((122,410)))
            self.assertEqual(s.history_last,121)
