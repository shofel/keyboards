#!/usr/bin/env python3
"""Small isolated stdlib tests: no browser profile or real user files touched."""
import http.client
import importlib.util
import json
from pathlib import Path
import tempfile
import threading
import subprocess
import sys
import time
import socket
import unittest
from unittest.mock import patch

import gen_trainer_layout
import ru_trainer as trainer


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = trainer.Server(('127.0.0.1', 0))
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def request(self, path, method='GET', headers=None, body=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=2)
        conn.request(method, path, body=body, headers=headers or {})
        response = conn.getresponse()
        result = response.status, response.read(), dict(response.getheaders())
        conn.close()
        return result

    def test_assets_and_security_headers(self):
        for path in ['/', '/app.mjs', '/core.mjs', '/style.css', '/layout.json', '/guide.html', '/icon.svg', '/reference.html']:
            status, body, headers = self.request(path)
            self.assertEqual(status, 200, path)
            self.assertTrue(body)
            self.assertIn("frame-ancestors 'none'", headers['Content-Security-Policy'])
        self.assertIn('text/javascript', self.request('/app.mjs')[2]['Content-Type'])

    def test_no_directory_listing_or_source_exposure(self):
        for path in ['/../README.md', '/%2e%2e/README.md', '/tools/ru_trainer.py', '/core.test.mjs', '/.git/config', '/']:
            status, _, _ = self.request(path)
            self.assertEqual(status, 200 if path == '/' else 404)

    def test_host_origin_and_heartbeat(self):
        self.assertEqual(self.request('/', headers={'Host':'evil.example'})[0],403)
        self.assertEqual(self.request('/heartbeat', 'POST', {'Origin':'https://evil.example'})[0],403)
        self.assertEqual(self.request('/heartbeat', 'POST', {'Sec-Fetch-Site':'cross-site'})[0],403)
        self.assertEqual(self.request('/heartbeat', 'POST', body=b'private text')[0],400)
        previous=self.server.last_seen
        self.assertEqual(self.request('/heartbeat', 'POST', body=b'')[0],200)
        self.assertGreater(self.server.last_seen, previous)
        self.assertEqual(trainer.health(self.port)['app'], trainer.IDENTITY)

    def test_localhost_redirects_to_loopback_ip(self):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=2)
        conn.request('GET', '/app.mjs', headers={'Host': f'localhost:{self.port}'})
        response = conn.getresponse()
        status, location = response.status, response.getheader('Location')
        conn.close()
        self.assertEqual((status, location), (301, f'http://127.0.0.1:{self.port}/app.mjs'))

    def test_reference_is_generated_not_copied(self):
        source=(trainer.ROOT/'docs/reference.md').read_text()
        self.assertIn('L_RU_OPT', source)
        status, body, _=self.request('/reference.html')
        self.assertEqual(status,200)
        self.assertIn(b'id="leader-sequences"',body)
        self.assertIn(b'L_RU_OPT',body)


class ToolTests(unittest.TestCase):
    def test_mapping_drift(self):
        self.assertEqual(gen_trainer_layout.OUTPUT.read_text(),gen_trainer_layout.generate())
        model=json.loads(gen_trainer_layout.generate())
        self.assertEqual(sum(k['simulatable'] for k in model['keys']),30)

    def test_desktop_install_is_user_local_and_refuses_unrelated_entry(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict('os.environ',{'XDG_DATA_HOME':temp}):
            trainer.install_desktop()
            path=Path(temp)/'applications/cantor-ru-trainer.desktop'
            contents=path.read_text()
            self.assertIn('X-Cantor-Trainer=true',contents)
            self.assertIn('Terminal=false',contents)
            self.assertIn(str(trainer.ROOT),contents)
            trainer.install_desktop()
            path.write_text('[Desktop Entry]\nName=Other\n')
            with self.assertRaises(RuntimeError):trainer.install_desktop()

    def test_idle_server_exits_without_a_service(self):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port=sock.getsockname()[1]
        process=subprocess.Popen([sys.executable,str(Path(trainer.__file__)), '--serve', '--port', str(port), '--idle-seconds', '.5'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            line=process.stdout.readline().decode()
            self.assertIn(f':{port}/',line)
            self.assertIsNotNone(trainer.health(port))
            self.assertEqual(process.wait(timeout=4),0)
            self.assertIsNone(trainer.health(port))
        finally:
            if process.poll() is None:
                process.terminate();process.wait(timeout=2)
            process.stdout.close();process.stderr.close()

    def test_launcher_refuses_another_checkout_without_opening_browser(self):
        with patch.object(trainer,'browser_command',return_value=['browser']), patch.object(trainer,'health',return_value={'app':trainer.IDENTITY,'root':'/another/checkout'}), patch.object(trainer.subprocess,'Popen') as spawn:
            with self.assertRaises(RuntimeError):trainer.launch()
            spawn.assert_not_called()

    def test_launcher_rechecks_checkout_after_startup_race(self):
        with patch.object(trainer,'browser_command',return_value=['browser']), patch.object(trainer,'health',side_effect=[None,{'app':trainer.IDENTITY,'root':'/another/checkout'}]), patch.object(trainer.subprocess,'Popen') as spawn:
            spawn.return_value.poll.return_value=None
            with self.assertRaises(RuntimeError):trainer.launch()
            self.assertEqual(spawn.call_count,1)
            spawn.return_value.terminate.assert_called_once()

    def test_exec_quoting(self):
        self.assertEqual(trainer.desktop_quote('/a b/%test'), '"/a b/%%test"')

    def test_browser_command_uses_isolated_chromium_profile_without_disabling_sandbox(self):
        with patch('shutil.which',side_effect=lambda name: '/bin/chromium' if name=='chromium' else None):
            args=trainer.browser_command('http://127.0.0.1:48917/')
        self.assertTrue(any(x.startswith('--user-data-dir=') for x in args))
        self.assertNotIn('--no-sandbox',args)
        with patch('shutil.which',return_value=None):
            with self.assertRaises(RuntimeError):trainer.browser_command('http://127.0.0.1:48917/')


if __name__ == '__main__':
    unittest.main()
