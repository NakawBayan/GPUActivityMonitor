import unittest
from unittest import mock

import gpu_hud
import windows_gpu_memory as memory


class AdapterTests(unittest.TestCase):
    def test_selects_nvidia_by_name_without_guessing_ambiguous_adapters(self):
        adapters = [('NVIDIA GeForce RTX 4070 Laptop GPU', (0, 100)),
                    ('NVIDIA GeForce RTX 4080 Laptop GPU', (0, 200))]
        self.assertEqual(memory.select_adapter(adapters, 'RTX 4070'), (0, 100))
        self.assertIsNone(memory.select_adapter(adapters, 'RTX 40'))
        self.assertIsNone(memory.select_adapter(adapters, ''))

    def test_one_nvidia_adapter_can_be_used_if_name_is_unavailable(self):
        self.assertEqual(memory.select_adapter([('NVIDIA GPU', (0, 5))], ''), (0, 5))

    def test_filters_integrated_gpu_and_preserves_distinct_processes(self):
        rows = [(10, (0, 100), 3 * 1048576), (11, (0, 200), 99 * 1048576),
                (10, (0, 100), 1048576), (12, (0, 100), 1)]
        with mock.patch.object(memory, 'nvidia_adapters', return_value=[('RTX 4070', (0, 100))]), \
             mock.patch.object(memory, 'process_counters', return_value=rows), \
             mock.patch.object(memory, 'process_name', side_effect=lambda pid: f'proc{pid}.exe'):
            self.assertEqual(memory.get_process_memory('RTX 4070'),
                             [(10, 'proc10.exe', 4 * 1048576), (12, 'proc12.exe', 1)])


class ProcessListTests(unittest.TestCase):
    def test_windows_values_override_nvidia_na_and_include_other_processes(self):
        nvidia = '10, C:\\models\\llama-server.exe, [N/A]\n12, other.exe, [N/A]\n'
        rows = [(10, 'llama-server.exe', 5636 * 1048576), (11, 'graphics.exe', 500)]
        with mock.patch.object(gpu_hud, 'run_cmd', return_value=nvidia), \
             mock.patch.object(memory, 'get_process_memory', return_value=rows):
            result = gpu_hud.get_top_processes('RTX 4070')
        self.assertEqual(result, ['llama-server.exe (PID 10): 5636 MiB',
                                  'graphics.exe (PID 11): <1 MiB',
                                  'other.exe (PID 12): VRAM unavailable'])

    def test_falls_back_when_windows_counter_unavailable(self):
        with mock.patch.object(gpu_hud, 'run_cmd', return_value='10, app.exe, [N/A]\n'), \
             mock.patch.object(memory, 'get_process_memory', return_value=None):
            self.assertEqual(gpu_hud.get_top_processes('RTX 4070'), ['app.exe (PID 10): VRAM unavailable'])

    def test_explicitly_reports_unavailable_counters(self):
        with mock.patch.object(gpu_hud, 'run_cmd', return_value=''), \
             mock.patch.object(memory, 'get_process_memory', return_value=None):
            self.assertEqual(gpu_hud.get_top_processes('RTX 4070'), ['Windows GPU process counters unavailable'])

    def test_inaccessible_process_name_is_not_repeated(self):
        with mock.patch.object(gpu_hud, 'run_cmd', return_value=''), \
             mock.patch.object(memory, 'get_process_memory', return_value=[(4, 'PID 4', 1048576)]):
            self.assertEqual(gpu_hud.get_top_processes('RTX 4070'), ['PID 4: 1 MiB'])

    def test_counter_failure_keeps_nvidia_fallback(self):
        with mock.patch.object(gpu_hud, 'run_cmd', return_value='10, app.exe, [N/A]\n'), \
             mock.patch.object(memory, 'get_process_memory', side_effect=RuntimeError('counter error')):
            self.assertEqual(gpu_hud.get_top_processes('RTX 4070'), ['app.exe (PID 10): VRAM unavailable'])


if __name__ == '__main__':
    unittest.main()
