"""Read the temporary Gate diagnostic's journal twice, then inspect a working copy."""
import argparse
import json
from pathlib import Path
from urllib.request import urlopen

from gate_journal_evidence import BANK, digest, inspect


def capture(folder, base_url):
    folder.mkdir(parents=True, exist_ok=False)
    with urlopen(base_url + '/identity', timeout=15) as response:
        if response.read(128).strip() != b'espGateCounter-journal-readback-1':
            raise ValueError('Gate readback application identity mismatch')
    hashes = {}
    for name in ('gate-journal-original.bin', 'gate-journal-second.bin'):
        # Preserve each raw response, including partial output on network failure.
        with urlopen(base_url + '/gate-journal.bin', timeout=30) as response:
            if int(response.headers.get('Content-Length', -1)) != 2 * BANK:
                raise ValueError('Unexpected journal response length')
            path = folder / name
            with path.open('xb') as out:
                while chunk := response.read(65536):
                    out.write(chunk)
        data = path.read_bytes()
        if len(data) != 2 * BANK:
            raise ValueError(f'Incomplete download: {path}')
        hashes[name] = digest(data)
    original = (folder / 'gate-journal-original.bin').read_bytes()
    if data != original:
        raise ValueError('Gate journal reads differ. Keep both downloads for review.')
    (folder / 'manifest.json').write_text(json.dumps(dict(
        source=base_url, journal_bytes=len(original), sha256=hashes), indent=2))
    working = folder / 'gate-journal-working.bin'
    working.write_bytes(original)
    inspect(working, folder / 'analysis')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--url', default='http://192.168.3.30')
    args = parser.parse_args()
    capture(args.folder, args.url.rstrip('/'))
