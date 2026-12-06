"""Drive Gate's real broker selection and handshake through an outage and recovery."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class GateBrokerRetry(unittest.TestCase):
    def test_recovery_without_counter_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for name in ('traffic/Firmware.h', 'freertos/FreeRTOS.h', 'freertos/task.h'):
                stub = base / name
                stub.parent.mkdir(parents=True, exist_ok=True)
                stub.touch()
            # The deployment's private networks and credentials are unnecessary.
            (base / 'secrets.h').write_text(''.join(
                f'#define secret_ssid_AP_{i} "ap{i}"\n#define secret_pass_AP_{i} "test"\n'
                for i in range(1, 6)))
            exe = base / 'broker_retry'
            subprocess.run(['g++', '-std=c++17', '-Wall', '-Wextra', '-Werror',
                            '-I' + str(base), '-I' + str(ROOT / 'include'),
                            str(ROOT / 'tests/gate_broker_retry_test.cpp'), '-o', str(exe)],
                           check=True)
            for scenario in ('park', 'primary', 'third', 'single', 'allocation', 'subscribe'):
                with self.subTest(scenario=scenario):
                    proc = subprocess.run([str(exe), scenario], cwd=base,
                                          capture_output=True, text=True, timeout=5)
                    self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
