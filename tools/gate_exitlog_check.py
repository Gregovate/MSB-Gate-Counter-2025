"""Read back Greg's December 2 Gate exit log and optionally install the verified rebuild."""
import argparse
import hashlib
import json
import sys
import time
import uuid
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

GATE = "http://192.168.3.30"
DIRECTORY = "/GC/2026"
LIVE = "ExitLog.csv"
OLD_SHA = "c7f91d1f5782ca969621cf5f0be782b98d66ba05cda170c281b167267f6c0c93"
NEW_SHA = "c12055346b29f04ccc03da8b1143966c563f03f20c525332216d331869609f84"
NEW_SIZE = 193410
OPENER = build_opener(ProxyHandler({}))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def request(route, params=None, body=None, headers=None):
    query = "?" + urlencode(params) if params else ""
    req = Request(GATE + route + query, data=body, headers=headers or {})
    with OPENER.open(req, timeout=60) as response:
        return response.read()


def select_gate():
    status = json.loads(request("/storageStatus"))
    if status.get("device") != "espGateCounter" or status.get("seasonFolder") != DIRECTORY or status.get("sdAvailable") is not True:
        raise ValueError("The expected Gate and its mounted 2026 SD folder could not be confirmed.")
    if request("/changeDirectory", {"dir": DIRECTORY}).decode().strip() != "Changed directory to " + DIRECTORY:
        raise ValueError("Gate did not confirm the season directory.")


def read_sd(name):
    try:
        return request("/download", {"filename": name, "check": time.time_ns()})
    except HTTPError as err:
        if err.code == 404 and err.read().strip() == b"File not found":
            return None
        raise


def state(data):
    if data is None:
        return "MISSING"
    if not data:
        return "EMPTY"
    if sha(data) == NEW_SHA:
        return "VERIFIED"
    if len(data) > NEW_SIZE and sha(data[:NEW_SIZE]) == NEW_SHA:
        return "VERIFIED WITH LATER DATA"
    if sha(data) == OLD_SHA:
        return "ORIGINAL"
    return "OTHER DATA"


def describe(data):
    if data is None:
        return "MISSING"
    return f"{state(data)} | {len(data):,} bytes | SHA-256 {sha(data)}"


def local_source(path):
    if path:
        paths = [path]
    else:
        paths = []
        for folder in (Path(__file__).resolve().parent, Path.home() / "Downloads"):
            paths.extend(sorted(folder.glob("ExitLog*.csv")))
    for candidate in paths:
        if candidate.is_file() and candidate.stat().st_size == NEW_SIZE:
            data = candidate.read_bytes()
            if sha(data) == NEW_SHA:
                return data
    raise ValueError("Could not find the verified rebuilt CSV. Put it beside this script or supply its path with --file.")


def upload_stage(name, data):
    boundary = uuid.uuid4().hex
    header = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
              'Content-Type: text/csv\r\n\r\n').encode("ascii")
    body = header + data + f"\r\n--{boundary}--\r\n".encode("ascii")
    try:
        request("/upload", body=body, headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    except (OSError, HTTPException) as err:
        # A lost HTTP reply can follow a completed SD write. The readback decides.
        print(f"Upload reply: {err}", flush=True)
    if read_sd(name) != data:
        raise ValueError(f"Temporary file {name} did not verify. Live filename untouched.")


def rename(old, new):
    # Installed Gate rejects rename when the destination exists.
    try:
        request("/rename", {"old": old, "new": new})
    except (OSError, HTTPException) as err:
        print(f"Rename reply for {old}: {err}. Checking the SD card.", flush=True)


def run(restore, path):
    select_gate()
    before = read_sd(LIVE)
    print("Gate ExitLog.csv:", describe(before), flush=True)
    if state(before) in ("VERIFIED", "VERIFIED WITH LATER DATA") or not restore:
        return
    if state(before) == "OTHER DATA":
        raise ValueError("Gate has unrecognized or newer data. Preserve this file for comparison.")
    rebuilt = local_source(path)
    tag = uuid.uuid4().hex[:12]
    stage = f"Dec2-stage-{tag}.csv"
    backup = f"Dec2-saved-{tag}.csv"
    if read_sd(stage) is not None or read_sd(backup) is not None:
        raise ValueError("Temporary names already exist. Run again to choose fresh names.")
    print(f"Uploading {stage} and verifying its contents before changing the live name.", flush=True)
    upload_stage(stage, rebuilt)
    select_gate()
    if read_sd(LIVE) != before:
        raise ValueError("Gate's live file changed during the transfer. Both files are preserved.")
    if before is not None:
        print(f"Preserving the existing file as {backup}.", flush=True)
        rename(LIVE, backup)
        saved = read_sd(backup)
        if saved != before or read_sd(LIVE) is not None:
            if saved is not None and read_sd(LIVE) is None:
                rename(backup, LIVE)
            raise ValueError(f"Could not confirm the rename. Inspect {LIVE}, {backup} and {stage}.")
    rename(stage, LIVE)
    actual = read_sd(LIVE)
    print("Gate ExitLog.csv:", describe(actual), flush=True)
    if state(actual) not in ("VERIFIED", "VERIFIED WITH LATER DATA"):
        if actual is None and before is not None:
            rename(backup, LIVE)
            print("Rollback readback:", describe(read_sd(LIVE)), flush=True)
        raise ValueError(f"Installation unconfirmed. Preserve {backup} and {stage} if present.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--restore", action="store_true", help="Install only over an empty, missing, or exact original log, before new official exits.")
    parser.add_argument("--file", type=Path, help="Path to the reconstructed CSV if stored elsewhere.")
    args = parser.parse_args()
    try:
        run(args.restore, args.file)
    except (OSError, ValueError, EOFError, HTTPException) as err:
        print(f"STOP: {err}", file=sys.stderr)
        sys.exit(1)
