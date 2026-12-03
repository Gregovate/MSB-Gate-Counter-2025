"""Rebuild offline December 2 study copies from the verified Gate SD download."""

import argparse
import csv
import hashlib
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory


DATE = "2026-12-02"
EVIDENCE = Path(__file__).resolve().parents[1] / "docs" / "recovery-20261202-d3"
ORIGINAL = {
    "ExitLog.csv": "c7f91d1f5782ca969621cf5f0be782b98d66ba05cda170c281b167267f6c0c93",
    "GateHourlyData.csv": "e80718df0cc58564142580047be98b7920bcd526fd55991f398b0f392fe109cc",
    "ShowSummary.csv": "91831513ec9ca75d4ff7c95e8aa0d38ac4fe4f9ef9295f6544612f424a93f835",
    "ShowSummaryBuckets.csv": "9cdbcde51b3ab3ae707876fc742d85bb8bc95df132c4b52b22a620608c7f2a1a",
}


def rebuild_exits(source, ledger):
    # Work from original lines so measured beam times and occupancy survive verbatim.
    extra = [row for row in ledger if row["Evidence"] == "D3_RECOVERED"]
    updated = []
    for line in source.splitlines(keepends=True):
        if line.startswith(DATE + " "):
            fields = line.split(",")
            ordinal = int(fields[2])
            if ordinal == 311:
                for row in extra:
                    updated.append(f"{row['ExitDateTime']}, , {row['RebuiltExitOrdinal']}, , , \r\n")
            if ordinal >= 311:
                fields[2] = f" {ordinal + len(extra)}"
                line = ",".join(fields)
        updated.append(line)
    rows = [row for row in csv.reader(updated, skipinitialspace=True) if row[0].startswith(DATE)]
    if [int(row[2]) for row in rows] != list(range(1, 384)):
        raise ValueError("December 2 exit ordinals do not run from 1 through 383.")
    times = [row[0] for row in rows]
    if times != sorted(times) or len(set(times)) != len(times):
        raise ValueError("December 2 timestamps must be ordered and unique.")
    return "".join(updated), Counter(int(t[11:13]) for t in times)


def rebuild_report(source, changes):
    lines = source.splitlines(keepends=True)
    header = lines[0].strip().split(",")
    matches = [i for i, line in enumerate(lines) if line.startswith(DATE + ",")]
    if len(matches) != 1:
        raise ValueError("Expected exactly one December 2 row.")
    index = matches[0]
    original = lines[index]
    data = original.rstrip("\r\n").split(",")
    for key, value in changes.items():
        data[header.index(key)] = str(value)
    lines[index] = ",".join(data) + original[len(original.rstrip("\r\n")):]
    return "".join(lines)


def rebuild(source, destination):
    if destination.exists():
        raise ValueError("Choose a new output directory. Existing copies are preserved.")
    originals = {}
    for name, expected in ORIGINAL.items():
        raw = (source / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError(f"{name} does not match the verified December 3 morning backup.")
        originals[name] = raw.decode("ascii")
    with (EVIDENCE / "passages.csv").open(newline="") as stream:
        ledger = list(csv.DictReader(stream))
    exits, hours = rebuild_exits(originals["ExitLog.csv"], ledger)
    if hours != {17: 89, 18: 113, 19: 112, 20: 58, 21: 11}:
        raise ValueError(f"Unexpected hourly totals: {hours}")
    total = sum(hours.values())
    totals = {"DailyTotal": total, "ShowTotal": 3609 + total}
    labels = ["6PM", "7PM", "8PM", "9PM", "After9PM"]
    buckets = {label: hours[17+i] for i, label in enumerate(labels)}
    running = {label: sum(hours[h] for h in range(17, 18+i)) for i, label in enumerate(labels)}
    changes = {
        "GateHourlyData.csv": {f"Hr {h:02d}": hours[h] for h in range(24)},
        "ShowSummaryBuckets.csv": {**buckets, **totals},
        "ShowSummary.csv": {**running, **totals},
    }
    output = {"ExitLog.csv": exits}
    for name, fields in changes.items():
        output[name] = rebuild_report(originals[name], fields)

    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as staging:
        # Publish the complete set together after all four inputs and derived rows pass.
        result = Path(staging) / "csv"
        result.mkdir()
        for name, body in output.items():
            (result / name).write_bytes(body.encode("ascii"))
        result.rename(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Verified case folder's SD/Gate directory")
    parser.add_argument("destination", type=Path, help="New local output directory")
    args = parser.parse_args()
    rebuild(args.source, args.destination)
    print(f"Wrote four reconstructed CSVs to {args.destination}")
