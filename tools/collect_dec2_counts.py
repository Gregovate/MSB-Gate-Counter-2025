"""Collect top-level Dec 2 evidence only; build an offline comparison for each device."""
import csv
import hashlib
import json
from pathlib import Path
import struct
import sys
from urllib.parse import quote
from urllib.request import urlopen
from export_traffic_journal import fnv

DAY = '2026-12-02'


def get(base, route):
    with urlopen(base + route, timeout=60) as response:
        return response.read()


def buckets(hourly):
    return [*hourly[17:21], sum(hourly[21:])]


def compare(folder, log):
    report = {}
    with (folder / log).open(encoding='utf-8-sig', newline='') as source:
        reader = csv.reader(source, skipinitialspace=True)
        header = next(reader)
        if header[0].strip() != 'DateTime':
            raise ValueError(f'Unexpected {log} header')
        rows = [row for row in reader if row and row[0].strip().startswith(DAY + ' ')]
    hourly = [0] * 24
    jumps = []
    previous = None
    with (folder / 'dec2-passages.csv').open('x', newline='') as output:
        writer = csv.writer(output)
        writer.writerow(header)
        for row in rows:
            writer.writerow(row)
            hour = int(row[0].strip()[11:13])
            hourly[hour] += 1
            ordinal = int(row[2])
            if previous is not None and ordinal != previous + 1:
                jumps.append([row[0], previous, ordinal])
            previous = ordinal
    report['passage_rows_by_hour'] = hourly
    report['passage_rows_in_five_buckets'] = buckets(hourly)
    report['recorded_rows'] = len(rows)
    report['ordinal_discontinuities'] = jumps
    for name in ['ShowSummaryBuckets.csv', 'ShowSummary.csv']:
        with (folder / name).open(encoding='utf-8-sig', newline='') as source:
            report[name] = [r for r in csv.DictReader(source) if r.get('Date') == DAY]
    closed = folder / 'ClosedCounts-20261202.bin'
    if closed.exists():
        raw = closed.read_bytes()
        words = struct.unpack('<56I', raw)
        if (words[0] != 0x4d534232 or not words[1] or words[2] != 20261202
                or words[5] not in (0, 20261202) or words[54] > 1
                or any(x > 0x7fffffff for x in (*words[3:5], *words[6:54]))
                or fnv(raw[:220]) != words[55]):
            raise ValueError('Invalid dated closing snapshot; retain for review')
        report['closed_snapshot'] = dict(daily=words[3], season=words[4],
            official_complete=bool(words[54]), official_buckets=buckets(words[30:54]),
            official_total=sum(words[30:54]))
    return report


def collect(folder, base, device, season, log):
    folder.mkdir()
    status = get(base, '/storageStatus')
    (folder / 'status.json').write_bytes(status)
    info = json.loads(status)
    if info['device'] != device or info['seasonFolder'] != season or not info['sdAvailable']:
        raise ValueError(f'Expected {device} with available SD and {season}')
    ack = get(base, '/changeDirectory?dir=' + quote(season, safe='')).decode().strip()
    if ack != 'Changed directory to ' + season:
        raise ValueError(ack)
    listing = get(base, '/listFiles').decode()
    (folder / 'listing.txt').write_text(listing)
    lines = listing.splitlines()
    if lines[0] != f'Files in {season}:':
        raise ValueError('Unexpected listing')
    files = {}
    for line in lines[2:]:
        name, size, stamp = line.split('\t')
        if not size.isdigit():
            continue
        if (name == log or 'HourlyData.csv' in name or name.startswith(('ShowSummary',
                'CountState.', 'PassageDebug', 'ClosedCounts-2026120'))):
            if Path(name).name != name or '/' in name or '\\' in name or ':' in name:
                raise ValueError('Unexpected filename')
            data = get(base, '/download?filename=' + quote(name, safe=''))
            if len(data) != int(size):
                raise ValueError('Size changed: ' + name)
            (folder / name).write_bytes(data)
            files[name] = dict(size=len(data), sha256=hashlib.sha256(data).hexdigest(), timestamp=stamp)
    (folder / 'files.json').write_text(json.dumps(files, indent=2))
    return compare(folder, log)


if __name__ == '__main__':
    root = Path(sys.argv[1])
    root.mkdir(parents=True, exist_ok=False)
    reports = {}
    for key, ip, identity, season, log in [
            ('Gate', '30', 'espGateCounter', '/GC/2026', 'ExitLog.csv'),
            ('Car', '31', 'espCarCounter', '/CC/2026', 'EnterLog.csv')]:
        try:
            reports[key] = collect(root / key, 'http://192.168.3.' + ip, identity, season, log)
        except Exception as error:
            reports[key] = {'collection_error': str(error)}
    output = json.dumps(reports, indent=2)
    (root / 'comparison.json').write_text(output)
    print(output)
    sys.exit(int(any('collection_error' in result for result in reports.values())))
