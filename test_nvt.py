import tempfile
import json
import unittest
from pathlib import Path
import server as s
import install


class Tests(unittest.TestCase):
    def test_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            s.DB = str(Path(tmp)/'db')
            s.init()
            for data in [b'{}', b'bad', b'{"watts":NaN}', b'{"watts":true}', b'{"watts":-1}']:
                s.ingest('nvt/solar', data, 120)
                self.assertIsNone(s.sample)
            for t in (120, 121, 180):
                s.ingest('nvt/solar', b'{"watts":400}', t)
            with s.closing(s.sqlite3.connect(s.DB)) as db:
                self.assertEqual(db.execute('select count(*) from solar').fetchone()[0], 2)
            s.ingest('nvt/solar',b'{"watts":0}',3000000)
            with s.closing(s.sqlite3.connect(s.DB)) as db:
                self.assertEqual(db.execute('select count(*) from solar').fetchone()[0],1)
            s.token = b'Basic test'
            statuses = []
            env = dict(PATH_INFO='/api/status')
            def request():
                return s.app(env, lambda status, headers: statuses.append(status))[0]
            request()
            self.assertEqual(statuses[-1], '401 Unauthorized')
            env['HTTP_AUTHORIZATION'] = 'Basic test'
            self.assertEqual(json.loads(request())['watts'],0)
            env['PATH_INFO'] = '/api/history'
            self.assertEqual(json.loads(request()),[])
            env['PATH_INFO'] = '/'
            self.assertIn(b'NVT Home Server',request())

    def test_ingress(self):
        from io import BytesIO
        from unittest.mock import Mock
        s.token = b'Basic test'
        s.client = Mock()
        s.client.publish.return_value.rc = 0
        s.connected = True
        statuses = []
        for payload in [b'0', b'1']:
            env = dict(PATH_INFO='/api/doorbell', REQUEST_METHOD='POST',
                       HTTP_AUTHORIZATION='Basic test', CONTENT_LENGTH='1')
            env['wsgi.input'] = BytesIO(payload)
            s.app(env, lambda status, headers: statuses.append(status))
        self.assertEqual(statuses, ['400 Bad Request','202 Accepted'])
        s.client.publish.assert_called_once_with('nvt/doorbell', b'1', qos=1)

    def test_storage_guard(self):
        from unittest.mock import patch
        with patch('install.platform.system', return_value='Linux'), patch(
            'install.platform.machine', return_value='aarch64'), patch(
            'install.Path.exists',return_value=True), patch(
            'install.output',side_effect=['arm64','/dev/mmcblk0p2','mmcblk0']), patch(
            'install.Path.read_text',return_value='MMC'):
            with self.assertRaises(SystemExit):
                install.check()

    def test_preview(self):
        from unittest.mock import patch
        camera = s.Preview()
        camera.frames = lambda: iter([b'jpeg-test'])
        env = dict(PATH_INFO='/camera.mjpg', REQUEST_METHOD='GET')
        statuses = []
        def start(status, headers):
            statuses.append(status)
        with patch.object(s, 'preview', camera), patch.object(s, 'token', b'Basic test', create=True):
            s.app(env, start)
            env['HTTP_AUTHORIZATION'] = 'Basic test'
            streams = [s.app(env, start) for _ in range(3)]
            self.assertEqual([x[:3] for x in statuses], ['401','200','200','503'])
            for stream in streams[:2]:
                self.assertIn(b'Content-Length: 9\r\n\r\njpeg-test\r\n', next(stream))
                stream.close()
            self.assertTrue(camera.slots.acquire(False))
            self.assertTrue(camera.slots.acquire(False))

    def test_latest_jpeg(self):
        from unittest.mock import patch
        camera = s.Preview()
        camera.running = True
        env = dict(PATH_INFO='/camera.jpg', REQUEST_METHOD='GET')
        results = []
        def start(status, headers):
            results.append(status[:3])
        with patch.object(s, 'preview', camera), patch.object(s, 'token', b'Basic test', create=True):
            s.app(env, start)
            env['HTTP_AUTHORIZATION'] = 'Basic test'
            camera.latest = (s.time.monotonic()-3, b'old')
            self.assertNotIn(b'old', s.app(env, start))
            camera.latest = (s.time.monotonic(), b'new')
            self.assertEqual(s.app(env, start), [b'new'])
            self.assertEqual(results, ['401', '503', '200'])

    def test_preview_diagnostics(self):
        from unittest.mock import patch
        camera = s.Preview()
        camera.decoded_times.extend([91, 98, 99, 100])
        camera.times = [90, 99, 100]
        camera.latest = (99.8, b'private')
        with patch.object(s.time, 'monotonic', return_value=100):
            data = camera.stats()
            self.assertEqual(data['fps_5s'], .4)
            self.assertEqual(data['jpeg_age_ms'], 200)
            self.assertEqual(data['decoded_fps_5s'], .6)
            self.assertEqual(data['max_gap_ms'], 1000)
            self.assertEqual(data['mode'], 'idle')
            self.assertNotIn('private', json.dumps(data))
            self.assertFalse(camera.running)

    def test_preview_sources(self):
        from unittest.mock import patch
        url = 'rtsp://user:dummy@localhost:554/main?test=1'
        cfg = json.dumps({'paths':{'c1c':{'source':url}}})
        with patch('builtins.print'), patch.dict(s.os.environ, CREDENTIALS_DIRECTORY='/unused'), patch.object(Path,'read_text',return_value=cfg):
            for index in range(3):
                camera = s.Preview()
                camera.until = s.time.monotonic()+5
                with patch.object(camera,'read_source', side_effect=[OSError]*index+[[b'image']]) as read:
                    self.assertEqual(list(camera.frames()), [b'image'])
                    self.assertEqual(read.call_args.args[0], [
                        'rtsp://user:dummy@localhost:554/Streaming/Channels/102',
                        'rtsp://user:dummy@localhost:554/h264/ch1/sub/av_stream',url][index])

    def test_ring(self):
        self.assertTrue(s.ingest('nvt/doorbell', b'1', 100))
        self.assertFalse(s.ingest('nvt/doorbell', b'1', 101))
        self.assertFalse(s.ingest('nvt/doorbell', b'0', 105))


if __name__ == '__main__':
    unittest.main()
