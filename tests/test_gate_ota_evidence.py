"""Verify the OTA collector against HTTP responses without contacting a counter."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import capture_gate_journal_ota as ota


def response(data, length=None):
    body = io.BytesIO(data)
    body.headers = {'Content-Length': str(len(data) if length is None else length)}
    return body


class Capture(unittest.TestCase):
    identity = b'espGateCounter-journal-readback-1'
    raw = b'\xff' * (2 * ota.BANK)

    def test_matching(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            output = Path(tmp) / 'capture'
            with patch.object(ota, 'urlopen', side_effect=[
                    response(self.identity), response(self.raw), response(self.raw)]):
                ota.capture(output, 'http://gate')
            h = hashlib.sha256(self.raw).hexdigest()
            self.assertEqual(json.loads((output / 'analysis/report.json').read_text())['sha256'], h)
            self.assertEqual((output / 'gate-journal-original.bin').read_bytes(), self.raw)

    def test_reject(self):
        for replies in ([response(b'espGateCounter')],
                        [response(self.identity), response(b'x', len(self.raw))],
                        [response(self.identity), response(self.raw), response(bytes(len(self.raw)))]):
            with tempfile.TemporaryDirectory() as tmp, patch.object(ota, 'urlopen', side_effect=replies):
                output = Path(tmp) / 'capture'
                with self.assertRaises(ValueError):
                    ota.capture(output, 'http://gate')
                self.assertFalse((output / 'gate-journal-working.bin').exists())
