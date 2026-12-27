import os
import sys
import threading
import time
import unittest
from unittest import mock

import gpu_hud


class OllamaHostTests(unittest.TestCase):
    def test_wildcard_host_is_local_only_for_child(self):
        output = 'NAME ID SIZE PROCESSOR\nmodel:latest id 5 GB 100% GPU\n'
        with mock.patch.dict(os.environ, {'OLLAMA_HOST': 'http://0.0.0.0:11434'}, clear=False):
            with mock.patch.object(gpu_hud, 'run_cmd', return_value=output) as run:
                models = gpu_hud.get_ollama_models()
            self.assertIn('model:latest', models[0])
            self.assertEqual(run.call_args.kwargs['env']['OLLAMA_HOST'], 'http://127.0.0.1:11434')
            self.assertEqual(os.environ['OLLAMA_HOST'], 'http://0.0.0.0:11434')

    def test_remote_host_is_not_rewritten(self):
        with mock.patch.dict(os.environ, {'OLLAMA_HOST': 'http://example.test:11434'}, clear=False):
            with mock.patch.object(gpu_hud, 'run_cmd', return_value='NAME ID SIZE\n') as run:
                self.assertEqual(gpu_hud.get_ollama_models(), [])
            self.assertEqual(run.call_args.kwargs['env']['OLLAMA_HOST'], 'http://example.test:11434')

    def test_wildcards_preserve_configured_port_and_scheme(self):
        cases = {
            '0.0.0.0:12345': '127.0.0.1:12345',
            'https://0.0.0.0:443/path': 'https://127.0.0.1:443/path',
            '[::]:11434': '[::1]:11434',
            'http://[::]:12345': 'http://[::1]:12345',
        }
        for configured, expected in cases.items():
            with self.subTest(configured=configured), mock.patch.dict(os.environ, {'OLLAMA_HOST': configured}):
                with mock.patch.object(gpu_hud, 'run_cmd', return_value='NAME\n') as run:
                    gpu_hud.get_ollama_models()
                self.assertEqual(run.call_args.kwargs['env']['OLLAMA_HOST'], expected)

    def test_unset_host_remains_unset(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with mock.patch.object(gpu_hud, 'run_cmd', return_value='NAME\n') as run:
                gpu_hud.get_ollama_models()
            self.assertNotIn('OLLAMA_HOST', run.call_args.kwargs['env'])

    def test_unavailable_is_distinct_from_empty(self):
        with mock.patch.object(gpu_hud, 'run_cmd', return_value=''):
            self.assertIsNone(gpu_hud.get_ollama_models())


@unittest.skipUnless(sys.platform == 'win32', 'The HUD is a Windows desktop app')
class WindowTests(unittest.TestCase):
    def test_models_render_while_gpu_query_is_blocked(self):
        import tkinter as tk
        gate = threading.Event()
        def delayed_gpu():
            gate.wait(5)
            return None
        with mock.patch.object(gpu_hud, 'get_gpu_stats', delayed_gpu), \
             mock.patch.object(gpu_hud, 'get_top_processes', return_value=[]), \
             mock.patch.object(gpu_hud, 'get_gpu_name', return_value='Test GPU'), \
             mock.patch.object(gpu_hud, 'get_ollama_models', return_value=['model:latest 123 5 GB 100% GPU']):
            root = tk.Tk()
            root.withdraw()
            app = gpu_hud.GpuHud(root, use_tray=False, use_taskbar=False)
            try:
                root.update()
                app.toggle_models()
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline:
                    root.update()
                    if 'model:latest' in app.proc_text.get('1.0', 'end'):
                        break
                    time.sleep(0.02)
                self.assertIn('model:latest', app.proc_text.get('1.0', 'end'))
                self.assertEqual(app.warn_label.cget('text'), 'WAITING FOR GPU')
            finally:
                gate.set()
                app.quit_app()

    def test_gpu_and_processes_render_while_ollama_query_is_blocked(self):
        import tkinter as tk
        gate = threading.Event()
        def delayed_models():
            gate.wait(5)
            return []
        stats = {'util': 25, 'temp': 40, 'mem_used': 500, 'mem_total': 8000, 'clock': 1000, 'power': 10.0}
        with mock.patch.object(gpu_hud, 'get_gpu_stats', return_value=stats), \
             mock.patch.object(gpu_hud, 'get_top_processes', return_value=['worker.exe: 123 MiB']), \
             mock.patch.object(gpu_hud, 'get_gpu_name', return_value='Test GPU'), \
             mock.patch.object(gpu_hud, 'get_ollama_models', delayed_models):
            root = tk.Tk()
            root.withdraw()
            app = gpu_hud.GpuHud(root, use_tray=False, use_taskbar=False)
            try:
                root.update()
                app.toggle_models()
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline:
                    root.update()
                    if 'worker.exe' in app.proc_text.get('1.0', 'end') and app.util_text.cget('text') == 'GPU Utilization: 25%':
                        break
                    time.sleep(0.02)
                self.assertEqual(app.util_text.cget('text'), 'GPU Utilization: 25%')
                self.assertIn('worker.exe', app.proc_text.get('1.0', 'end'))
                self.assertIn('(Checking...)', app.proc_text.get('1.0', 'end'))
            finally:
                gate.set()
                app.quit_app()


if __name__ == '__main__':
    unittest.main()
