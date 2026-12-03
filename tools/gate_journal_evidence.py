"""Capture Gate flash over USB or inspect a journal copy without opening it in firmware."""
import argparse
import csv
import hashlib
import json
import re
from pathlib import Path
import shutil
import struct
import subprocess
import sys

from export_traffic_journal import decode, fnv

BANK = 512 * 1024
HEADER = 4096
RECORD = 320
COMMIT = 0x434D4954


def digest(data):
    return hashlib.sha256(data).hexdigest()


def journal_offset(image):
    # The production ESP32 Arduino layout uses the default partition-table sector.
    table = image[0x8000:0x9000]
    partitions = []
    for pos in range(0, len(table), 32):
        entry = table[pos:pos + 32]
        if entry[:16] == b'\xeb\xeb' + b'\xff' * 14:
            if entry[16:] != hashlib.md5(table[:pos]).digest():
                raise ValueError('Partition table MD5 mismatch')
            break
        magic, kind, sub, start, size, name, flags = struct.unpack('<HBBII16sI', entry)
        if magic != 0x50aa or not size or start < 0x9000 or start + size > len(image):
            raise ValueError('Unrecognized or out-of-bounds partition table')
        partitions.append((start, start + size, kind, sub, name.rstrip(b'\0'), flags))
    else:
        raise ValueError('Missing partition table checksum')
    ordered = sorted(partitions)
    if any(a[1] > b[0] for a, b in zip(ordered, ordered[1:])):
        raise ValueError('Overlapping partitions')
    for subtype in (0x10, 0x11):
        if sum(p[2:4] == (0, subtype) for p in ordered) != 1:
            raise ValueError('Missing or ambiguous OTA partition')
    matches = [p for p in ordered if p[2:5] == (1, 0x82, b'spiffs')]
    if len(matches) != 1:
        raise ValueError('Missing or ambiguous journal partition')
    start, end, _, _, _, flags = matches[0]
    if flags or start % HEADER or end % HEADER or end - start < 2 * BANK:
        raise ValueError('Unapproved journal partition layout')
    return start


def capture(port, folder):
    esptool = Path.home() / '.platformio/packages/tool-esptoolpy/esptool.py'
    if not esptool.is_file():
        raise ValueError(f'Missing PlatformIO esptool at {esptool}')
    folder.mkdir(parents=True, exist_ok=False)
    files = [folder / name for name in ('flash-first.bin', 'flash-second.bin')]
    args = [sys.executable, str(esptool), '--chip', 'esp32', '--port', port,
            '--baud', '460800', '--after', 'no_reset']
    identity = subprocess.check_output([*args, 'flash_id'], text=True)
    print(identity)
    (folder / 'flash-id.txt').write_text(identity)
    detected = re.search(r'Detected flash size:\s*(\d+)\s*MB', identity, re.I)
    if not detected:
        raise ValueError('Could not confirm physical flash size')
    size = int(detected.group(1)) * 1024 * 1024
    for path in files:
        # PlatformIO espressif32 6.9.0 uses esptool v4. Keep the app stopped between reads.
        subprocess.run([*args, 'read_flash', '0', hex(size), str(path)], check=True)
    first, second = (p.read_bytes() for p in files)
    hashes = {p.name: digest(data) for p, data in zip(files, (first, second))}
    print(json.dumps(hashes, indent=2))
    if first != second or len(first) != size:
        raise ValueError('Full flash reads differ or are empty. Keep both for review.')
    offset = journal_offset(first)
    journal = first[offset:offset + 2 * BANK]
    original = folder / 'gate-journal-original.bin'
    original.write_bytes(journal)
    hashes[original.name] = digest(journal)
    (folder / 'manifest.json').write_text(json.dumps(dict(
        flash_bytes=len(first), journal_offset=hex(offset), sha256=hashes), indent=2))
    shutil.copyfile(original, folder / 'gate-journal-working.bin')
    print('Two matching full reads. Gate journal SHA-256:', digest(journal))


def inspect(source, folder):
    data = source.read_bytes()
    if len(data) != 2 * BANK:
        raise ValueError('Expected a 1 MiB journal copy')
    folder.mkdir(parents=True, exist_ok=False)
    summary = dict(sha256=digest(data), banks=[], duplicate_sequences=[], overlap=False)
    sequences = set()
    rows = []
    for bank in range(2):
        base = bank * BANK
        header = struct.unpack_from('<8I', data, base)
        stats = dict(header_valid=header == (0x4D534248, 1, BANK, RECORD, bank, 0,
                     fnv(data[base:base + 24]), COMMIT), valid=0, torn=0, invalid=0,
                     erased=0, out_of_order=0, minimum=None, maximum=None)
        summary['banks'].append(stats)
        previous = 0
        bankdir = folder / 'GC' / f'bank-{bank}'
        bankdir.mkdir(parents=True)
        for slot in range((BANK - HEADER) // RECORD):
            offset = base + HEADER + slot * RECORD
            raw = data[offset:offset + RECORD]
            if raw == b'\xff' * RECORD:
                stats['erased'] += 1
                continue
            path = bankdir / f'slot-{slot:04d}.bin'
            path.write_bytes(raw)
            if int.from_bytes(raw[308:312], 'little') != COMMIT:
                stats['torn'] += 1
                continue
            try:
                row, _ = decode(path)
                seq = row['sequence']
                if row['countDate'] and not 2026 <= row['countDate'] // 10000 <= 2099:
                    raise ValueError('Count date outside firmware range')
                if not seq or (raw[8:12] == b'\x01\0\0\0' and any(raw[12:16])):
                    raise ValueError('Invalid sequence or legacy reserved field')
            except (ValueError, OverflowError, OSError):
                stats['invalid'] += 1
                continue
            if seq in sequences:
                summary['duplicate_sequences'].append(seq)
            sequences.add(seq)
            stats['valid'] += 1
            stats['out_of_order'] += int(seq <= previous)
            previous = seq
            stats['minimum'] = min(stats['minimum'] or seq, seq)
            stats['maximum'] = max(stats['maximum'] or seq, seq)
            rows.append(dict(bank=bank, slot=slot, **row))
    a, b = summary['banks']
    if a['valid'] and b['valid']:
        summary['overlap'] = max(a['minimum'], b['minimum']) <= min(a['maximum'], b['maximum'])
    if rows:
        with (folder / 'records.csv').open('x', newline='') as output:
            writer = csv.DictWriter(output, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(sorted(rows, key=lambda row: row['sequence']))
    report = json.dumps(summary, indent=2)
    (folder / 'report.json').write_text(report)
    print(report)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    read = commands.add_parser('capture')
    read.add_argument('port')
    scan = commands.add_parser('inspect')
    scan.add_argument('source', type=Path)
    for command in (read, scan):
        command.add_argument('folder', type=Path)
    args = parser.parse_args()
    if args.command == 'capture':
        capture(args.port, args.folder)
    else:
        inspect(args.source, args.folder)
