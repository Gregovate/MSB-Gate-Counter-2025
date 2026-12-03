"""Apply the approved December 2 Gate journal repair and verify it before restart."""
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from tempfile import mkdtemp
from urllib.error import URLError
from urllib.request import urlopen

from gate_journal_evidence import journal_offset
from prepare_dec2_gate_repair import EXPECTED, ORIGINAL, checked, check_live

ADDRESS = 0x290000
LENGTH = 0x100000
FLASH_SIZE = 0x400000
GATE_ID = '140c14c7d96e72ca0804f2e7d7ca235ac41503a476cacd8127cf063e1c13ce50'
PORT = 'COM7'


def status():
    with urlopen('http://192.168.3.30/storageStatus', timeout=4) as response:
        return json.load(response)


def repair(root, esptool):
    if not esptool.is_file():
        raise ValueError('PlatformIO esptool missing')
    image = checked(root / 'Gate-Dec2-journal-reconciled.bin', EXPECTED)
    if len(image) != LENGTH:
        raise ValueError('Unexpected repair image length')
    info = status()
    if info['device'] != 'espGateCounter' or info['firmware'] != '26.12.03.1':
        raise ValueError('Unexpected online device or firmware')
    check_live()
    run = Path(mkdtemp(prefix='Gate-journal-apply-', dir=root))
    print('Private local verification files:', run, flush=True)
    staged = run / 'repair.bin'
    staged.write_bytes(image)
    args = [sys.executable, str(esptool), '--chip', 'esp32', '--port', PORT,
            '--baud', '460800', '--after']

    # Hold Gate in download mode through both full-chip reads and the one write.
    identity = subprocess.check_output([*args, 'no_reset', 'flash_id'], text=True)
    mac = re.search(r'^MAC:\s*([0-9a-f:]{17})\s*$', identity, re.I | re.M)
    if not mac or hashlib.sha256(mac[1].lower().encode()).hexdigest() != GATE_ID:
        raise ValueError('COM7 identity differs from the physical Gate captured earlier')
    if not re.search(r'Detected flash size:\s*4\s*MB\b', identity, re.I):
        raise ValueError('Gate flash size changed')

    def frozen_flash(name):
        path = run / name
        subprocess.run([*args, 'no_reset', 'read_flash', '0', hex(FLASH_SIZE), str(path)], check=True)
        data = path.read_bytes()
        if len(data) != FLASH_SIZE or journal_offset(data) != ADDRESS:
            raise ValueError('Live Gate partition table or read length mismatch')
        return data

    before = frozen_flash('before.bin')
    end = ADDRESS + LENGTH
    if hashlib.sha256(before[ADDRESS:end]).hexdigest() != ORIGINAL:
        raise ValueError('Frozen source journal changed. No write issued.')
    checked(staged, EXPECTED)
    print('Frozen Gate journal verified. Writing its 1 MiB region only.', flush=True)
    subprocess.run([*args, 'no_reset', 'write_flash', hex(ADDRESS), str(staged)], check=True)
    after = frozen_flash('after.bin')
    if after != before[:ADDRESS] + image + before[end:]:
        raise ValueError('Full-chip readback mismatch. Gate left in bootloader; keep verification files.')
    print('Full-chip readback verified. Restarting Gate.', flush=True)
    subprocess.run([*args, 'hard_reset', 'read_mac'], check=True)

    deadline = time.monotonic() + 90
    last = {}
    while time.monotonic() < deadline:
        time.sleep(2)
        try:
            last = status()
        except (URLError, OSError, ValueError):
            continue
        if all(last.get(k) == v for k, v in dict(
                device='espGateCounter', firmware='26.12.03.1', journalHealth='OK',
                sdAvailable=True, countsReady=True, beamCaptureHealth='OK',
                daily=0, show=3924).items()) and last.get('journalFreeRecords', 0) > 0:
            print('GATE REPAIR VERIFIED', json.dumps(last))
            return
    raise RuntimeError('Readback passed; live status still needs review. Do not repeat the write. '
                       + json.dumps(last))


if __name__ == '__main__':
    repair(Path(os.environ['LOCALAPPDATA']) / 'MSB-Recovery',
           Path.home() / '.platformio/packages/tool-esptoolpy/esptool.py')
