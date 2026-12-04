"""Rehearse the one-time Gate correction on copies of the verified SD checkpoints."""
import base64
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class GateDec4Season(unittest.TestCase):
    def test_field_repair(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            for name, data in json.loads((ROOT/'tests/fixtures/gate-dec4-before.json').read_text()).items():
                (folder/name).write_bytes(base64.b64decode(data, validate=True))
            exe = folder/'field-repair'
            subprocess.run(['g++','-std=c++17','-Wall','-Wextra','-Werror',
                            '-I'+str(ROOT/'tests/count_stubs'),'-I'+str(ROOT/'include'),
                            str(ROOT/'tests/gate_dec4_season_test.cpp'),'-o',str(exe)], check=True)
            for case in ['normal','patrol','export-failure','cutoff','foreign','new-count','official','stale-text']:
                with self.subTest(case=case):
                    subprocess.run([exe,folder,case],check=True)
