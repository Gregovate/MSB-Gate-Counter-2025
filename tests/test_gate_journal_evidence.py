"""Exercise the Gate capture and salvage path using synthetic ESP32 flash bytes."""
import contextlib
import csv
import hashlib
import io
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import gate_journal_evidence as gate


def synthetic_flash():
    image = bytearray(b'\xff' * 0x400000)
    offset = 0x290000
    table = b''.join(struct.pack('<HBBII16sI', 0x50aa, *fields, 0) for fields in (
        (0, 16, 0x10000, 0x140000, b'app0'), (0, 17, 0x150000, 0x140000, b'app1'),
        (1, 0x82, offset, 2 * gate.BANK, b'spiffs')))
    table += b'\xeb\xeb' + b'\xff' * 14 + hashlib.md5(table).digest()
    image[0x8000:0x8000 + len(table)] = table
    for bank, sequences in enumerate(((12, 14), (13,))):
        base = offset + bank * gate.BANK
        header = struct.pack('<6I', 0x4d534248, 1, gate.BANK, gate.RECORD, bank, 0)
        image[base:base + 32] = header + struct.pack('<2I', gate.fnv(header), gate.COMMIT)
        for slot, seq in enumerate(sequences):
            words = [0] * 80
            words[:4] = [0x4d53424a, seq, 2, 0]
            words[16] = 3
            words[20:26] = [0x4d534232, seq, 20261202, 316, 3924, 20261202]
            words[67:72] = [89, 113, 108, 0, 5]
            words[74] = 1
            words[75] = gate.fnv(struct.pack('<55I', *words[20:75]))
            words[76] = gate.fnv(struct.pack('<76I', *words[:76]))
            words[77] = gate.COMMIT
            pos = base + gate.HEADER + slot * gate.RECORD
            image[pos:pos + gate.RECORD] = struct.pack('<80I', *words)
    return bytes(image)


class Recovery(unittest.TestCase):
    def test_capture_and_salvage_copy(self):
        import json
        image = synthetic_flash()
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            root = Path(tmp)
            tool = root / '.platformio/packages/tool-esptoolpy/esptool.py'
            tool.parent.mkdir(parents=True)
            tool.touch()

            def read(args, check):
                self.assertEqual(args[-4:-1], ['read_flash', '0', hex(len(image))])
                Path(args[-1]).write_bytes(image)

            dest = root / 'capture'
            with patch.object(Path, 'home', return_value=root), patch.object(
                    gate.subprocess, 'check_output', return_value='Detected flash size: 4MB'), patch.object(
                    gate.subprocess, 'run', side_effect=read):
                gate.capture('COM-test', dest)
            work = dest / 'gate-journal-working.bin'
            gate.inspect(work, dest / 'analysis')
            self.assertEqual(work.read_bytes(), (dest / 'gate-journal-original.bin').read_bytes())
            report = json.loads((dest / 'analysis/report.json').read_text())
            self.assertTrue(report['overlap'])
            self.assertTrue(all(bank['header_valid'] for bank in report['banks']))
            with (dest / 'analysis/records.csv').open() as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual([int(r['sequence']) for r in rows], [12, 13, 14])
            self.assertEqual([int(rows[-1][f'official{h:02d}']) for h in range(17, 22)],
                             [89, 113, 108, 0, 5])
            self.assertEqual((rows[-1]['daily'], rows[-1]['show']), ('316', '3924'))
            with self.assertRaises(FileExistsError):
                gate.inspect(work, dest / 'analysis')

    def test_reject_bad_table(self):
        image = bytearray(synthetic_flash())
        image[0x8000 + 12] ^= 1
        with self.assertRaisesRegex(ValueError, 'MD5'):
            gate.journal_offset(image)
