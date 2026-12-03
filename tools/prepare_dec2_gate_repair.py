"""Read the saved December 2 Gate evidence and prepare the tested image on the laptop."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
from urllib.error import HTTPError
from urllib.request import urlopen

from export_traffic_journal import fnv

BANK = 512 * 1024
SLOTS = 1625
RECORD = 320
ORIGINAL = 'f9476d83eaac69913be54e4eeada7703c6a0159f3946ff1e7367c55e04adf7c7'
CLOSED = 'ea04ea11af08ccc5ca31e9ebc1a62a6325bfcae3b21dbb46173a23d83d1a6ca0'
TODAY = 'c70104ddac361dc43cd6f279eeb06cdb2c3fd985b37899fe1f500fe0e81a2d63'
# Compared against append(), open() and replay() from the candidate C++ firmware.
EXPECTED = 'd9a8aa88c43713b73155b2bde7a0438b8df42d088df43ea1ed2f8a6064346c0c'


def checked(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f'Unexpected bytes in {path.name}. Preserve for review.')
    return data


def prepare(case):
    original = checked(case / 'GateFlash/gate-journal-original.bin', ORIGINAL)
    sd = case / 'SD/Gate'
    closed = checked(sd / 'ClosedCounts-20261202.bin', CLOSED)
    checked(sd / 'CountState.a', CLOSED)
    today = checked(sd / 'CountState.b', TODAY)
    image = bytearray(b'\xff' * (2 * BANK))
    records = {}
    for bank in range(2):
        base = bank * BANK
        # Copy only the valid header. Old erase receipts identify the old bank layout.
        image[base:base + 32] = original[base:base + 32]
        for slot in range(SLOTS):
            offset = base + 4096 + slot * RECORD
            raw = original[offset:offset + RECORD]
            if raw != b'\xff' * RECORD:
                sequence, = struct.unpack_from('<I', raw, 4)
                records[sequence] = raw
    if sorted(records) != list(range(1626, 4067)):
        raise ValueError('Unexpected journal sequence set')
    last = struct.unpack('<80I', records[4066])
    for sequence, snapshot in [(4067, closed), (4068, today)]:
        # Snapshot events carry the pending total and correction nonce. A zero
        # event time deliberately assigns no fabricated vehicle passage time.
        words = [0] * 20
        words[:4] = [0x4d53424a, sequence, 2, last[3]]
        words[14], words[16] = last[14], 3
        payload = struct.pack('<20I', *words) + snapshot
        records[sequence] = payload + struct.pack('<4I', fnv(payload), 0x434d4954, 0xffffffff, 0xffffffff)
    for i, seq in enumerate(sorted(records)):
        bank, slot = divmod(i, SLOTS)
        offset = bank * BANK + 4096 + slot * RECORD
        image[offset:offset + RECORD] = records[seq]
    if hashlib.sha256(image).hexdigest() != EXPECTED:
        raise ValueError('Output differs from C++ replay-tested image')
    return image


def check_live():
    base = 'http://192.168.3.30'

    def read(route):
        with urlopen(base + route, timeout=15) as reply:
            return reply.read()

    status = json.loads(read('/storageStatus'))
    expected = dict(device='espGateCounter', seasonFolder='/GC/2026', sdAvailable=True,
                    countsReady=True, journalHealth='CORRUPT_PRESERVED', daily=0, show=3924)
    for key, value in expected.items():
        if status.get(key) != value:
            raise ValueError(f'Gate {key} has changed: {status.get(key)!r}. Preserve and review.')
    season = '/GC/2026'
    if read('/changeDirectory?dir=/GC/2026').decode().strip() != 'Changed directory to ' + season:
        raise ValueError('Could not select Gate season')
    for name, expected_hash in [('ClosedCounts-20261202.bin', CLOSED),
                                ('CountState.a', CLOSED), ('CountState.b', TODAY)]:
        if hashlib.sha256(read('/download?filename=' + name)).hexdigest() != expected_hash:
            raise ValueError(f'Gate {name} differs from the captured baseline')
    # Probe two exact identities. Never enumerate the season archive.
    for sequence in (4067, 4068):
        name = f'TrafficJournal/{sequence:010}.bin'
        try:
            read('/download?filename=' + name)
        except HTTPError as error:
            if error.code != 404 or error.read().strip() != b'File not found':
                raise
        else:
            raise ValueError(f'Existing archive {name} needs comparison before use')
    print('Live Gate count files match; archive reports both new sequence names absent.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', type=Path)
    parser.add_argument('--check-live', action='store_true')
    args = parser.parse_args()
    image = prepare(args.case)
    if args.check_live:
        check_live()
    output = Path(os.environ['LOCALAPPDATA']) / 'MSB-Recovery' / 'Gate-Dec2-journal-reconciled.bin'
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        checked(output, EXPECTED)
    else:
        with output.open('xb') as stream:
            stream.write(image)
        checked(output, EXPECTED)
    print(f'Laptop image verified: {output}\nSHA-256: {EXPECTED}\nDevice untouched.')
