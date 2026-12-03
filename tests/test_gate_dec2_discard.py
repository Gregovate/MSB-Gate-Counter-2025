"""Exercise the December 3 boot discard, including power loss on both banks."""
import base64
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
# Two field markers tie the one-time operation to the actual repaired generation.
MARKERS = [
    'SkJTTbMMAAACAAAAAAAAAHPqNvFeyg1ryld5AmkOAADnAQAAggwAAOsbAACCDQAACDoAAAAAAAAAAAAAAAAAAAEAAAABAAAAAAEAAEAMAAAyQlNNZxAAAAopNQEBAQAAQQwAAAopNQEAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAEAAAAAAAAAAAAAAAEAAAABAAAAAgAAAAAAAAAAAAAAAwAAAGsAAAB6AAAAHQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAGoAAAB6AAAAHQAAAAAAAAAAAAAAAAAAAAAAAAABAAAABXCKLRcTOt9USU1D//////////8=',
    'SkJTTeQPAAACAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAMAAAAAAAAAAAAAAAAAAAAyQlNNmxMAAFMpNQEAAAAAVA8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABAAAAqbvFAGS7Z9xUSU1D//////////8=',
]


class BootDiscard(unittest.TestCase):
    def test_discard_and_power_loss(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            markers = tmp / 'markers.bin'
            markers.write_bytes(b''.join(map(base64.b64decode, MARKERS)))
            binary = tmp / 'discard'
            subprocess.run(['g++', '-std=c++17', '-O2', '-Wall', '-Wextra', '-Werror',
                            '-I'+str(ROOT/'include'), str(ROOT/'tests/gate_dec2_discard_test.cpp'),
                            '-o', str(binary)], check=True)
            subprocess.run([str(binary), str(markers)], check=True)
            image = os.environ.get('GATE_DEC2_TEST_IMAGE')
            if image:
                self.assertEqual(hashlib.sha256(Path(image).read_bytes()).hexdigest(),
                                 'd9a8aa88c43713b73155b2bde7a0438b8df42d088df43ea1ed2f8a6064346c0c')
                subprocess.run([str(binary), str(markers), image], check=True)
