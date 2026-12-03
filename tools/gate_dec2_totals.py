"""Apply the December 2 D3 reconciliation to Gate's three reports and season baseline."""
import argparse
import json
import os
import struct
import sys
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request

import gate_exitlog_check as gate


DAY = b"2026-12-02"
TODAY = 20261203
OLD, NEW = 3924, 3992
TOPIC = "msb/traffic/GateCounter/Config/countCorrection"
CLOSED = "ClosedCounts-20261202.bin"
CLOSED_SHA = "ea04ea11af08ccc5ca31e9ebc1a62a6325bfcae3b21dbb46173a23d83d1a6ca0"
# This one-time correction is issued on December 3, when Central is UTC-6.
CENTRAL = timezone(timedelta(hours=-6))
REPORTS = {
    "GateHourlyData.csv": ("hour", [f"Hr {h:02}" for h in range(24)],
                          [0]*17 + [89,113,108,0,5,0,0], [0]*17 + [89,113,112,58,11,0,0]),
    "ShowSummary.csv": ("summary", ["Before5","6PM","7PM","8PM","9PM","After9PM","DailyTotal","ShowTotal"],
                        [0,89,202,310,310,315,315,3924], [0,89,202,314,372,383,383,3992]),
    "ShowSummaryBuckets.csv": ("buckets", ["6PM","7PM","8PM","9PM","After9PM","DailyTotal","ShowTotal"],
                               [89,113,108,0,5,315,3924], [89,113,112,58,11,383,3992]),
}


def local_time():
    return datetime.now(CENTRAL)


def check_window():
    now = local_time()
    # Gate accepts an absolute season value. Issue it only before tonight's public traffic.
    if now.strftime("%Y%m%d") != str(TODAY) or (now.hour, now.minute) >= (16, 30):
        raise ValueError("The December 3 pre-show correction window has ended. Preserve later counts.")


def fixed_report(name, data):
    if not data or len(data) > 65536:
        raise ValueError(f"{name}: missing, empty or oversized report.")
    lines = data.splitlines(keepends=True)
    header = lines[0].strip().decode("ascii").split(",")
    if header[0] != "Date" or len(set(header)) != len(header):
        raise ValueError(f"{name}: ambiguous header.")
    _, keys, before, after = REPORTS[name]
    idx = [header.index(key) for key in keys]
    matches = [i for i, line in enumerate(lines) if line.startswith(DAY+b",")]
    if len(matches) != 1:
        raise ValueError(f"{name}: expected exactly one December 2 row.")
    i = matches[0]
    line = lines[i].rstrip(b"\r\n")
    cells = line.split(b",")
    if len(cells) != len(header):
        raise ValueError(f"{name}: malformed December 2 row.")
    values = [int(cells[j]) for j in idx]
    if values == after:
        return data
    if values != before:
        raise ValueError(f"{name}: December 2 figures differ from the verified original and rebuild.")
    for j, value in zip(idx, after):
        cells[j] = str(value).encode("ascii")
    lines[i] = b",".join(cells) + lines[i][len(line):]
    return b"".join(lines)


@dataclass(frozen=True)
class Checkpoint:
    sequence: int
    daily: int
    season: int
    reset: int
    hours: tuple
    official: tuple


def decode_checkpoint(data):
    if not data or len(data) != 224:
        return None
    words = struct.unpack("<56I", data)
    checksum = 2166136261
    for value in data[:-4]:
        checksum = ((checksum ^ value) * 16777619) & 0xffffffff
    if (words[0] != 0x4d534232 or words[1] == 0 or words[2] != TODAY
            or words[-1] != checksum or words[-2] != 1 or words[5] not in (0,TODAY)):
        return None
    return Checkpoint(words[1], words[3], words[4], words[5], words[6:30], words[30:54])


def current():
    # Read the newest checksum-valid current-day SD checkpoint alongside live RAM.
    for attempt in range(3):
        states = [decode_checkpoint(gate.read_sd("CountState."+slot)) for slot in ("a","b")]
        states = [s for s in states if s is not None]
        status = json.loads(gate.request("/storageStatus"))
        if (status.get("device") != "espGateCounter" or status.get("seasonFolder") != "/GC/2026"
                or not status.get("countsReady") or not status.get("sdAvailable")
                or status.get("journalHealth") != "OK"):
            raise ValueError("Gate's current count, journal or SD health is unavailable.")
        if len(states) == 2 and states[0].sequence == states[1].sequence and states[0] != states[1]:
            raise ValueError("Gate's current checkpoints conflict.")
        state = max(states, key=lambda s:s.sequence) if states else None
        if state and (state.season,state.daily) == (status["show"],status["daily"]):
            if state.season not in (OLD,NEW) or any(state.official):
                raise ValueError("Gate has a different season baseline or has started December 3 official counting.")
            return state
        if attempt < 2:
            time.sleep(1)
    raise ValueError("Current December 3 SD checkpoint and live counts could not be reconciled.")


def write_window_and_state():
    check_window()
    return current()


def guard_daily(before, after):
    # Off-hours passages may legitimately arrive during the repair.
    if (after.reset != before.reset or after.daily < before.daily or after.sequence < before.sequence
            or after.official != before.official
            or any(a < b for a,b in zip(after.hours,before.hours))):
        raise ValueError("December 3 daily counts, reset state or hourly counts require review.")


@dataclass
class Plan:
    name: str
    backup: str
    source: bytes
    fixed: bytes
    missing: bool
    stage: str = ""


def plan_one(name):
    key = REPORTS[name][0]
    backup = "D2-original-"+key+".csv"
    live = gate.read_sd(name)
    # A restart between the two SD renames can leave just the preserved original.
    if live is None:
        saved = gate.read_sd(backup)
        if saved is None:
            raise ValueError(f"{name} is absent and no correction backup was found.")
        return Plan(name,backup,saved,fixed_report(name,saved),True)
    return Plan(name,backup,live,fixed_report(name,live),False)


def install(plan):
    if not plan.stage:
        return
    check_window()
    live = gate.read_sd(plan.name)
    if live == plan.fixed:
        return
    if live != (None if plan.missing else plan.source):
        raise ValueError(f"{plan.name} changed while it was staged. Rerun to merge the latest file.")
    if live is not None:
        if gate.read_sd(plan.backup) is not None:
            # Preserve both copies if the firmware restored its own earlier version.
            raise ValueError(f"{plan.backup} already exists alongside another uncorrected file. Preserve both for review.")
        gate.rename(plan.name,plan.backup)
    backup = gate.read_sd(plan.backup)
    if backup != plan.source or gate.read_sd(plan.name) is not None:
        if backup is not None and gate.read_sd(plan.name) is None:
            gate.rename(plan.backup,plan.name)
        raise ValueError(f"{plan.name}: the preserved backup or destination changed. No promotion.")
    gate.rename(plan.stage,plan.name)
    installed = gate.read_sd(plan.name)
    if installed != plan.fixed:
        if installed is None:
            gate.rename(plan.backup,plan.name)
        raise ValueError(f"{plan.name}: final readback failed. Backup is {plan.backup}.")
    print("Verified on Gate:",plan.name,flush=True)


def wait_for_season():
    deadline = time.monotonic()+75
    while time.monotonic() < deadline:
        status = json.loads(gate.request("/storageStatus"))
        if status.get("device") != "espGateCounter":
            raise ValueError("Gate identity changed.")
        if status["show"] == NEW:
            if (gate.read_sd("SHOWTOT.txt") or b"").strip() == b"3992":
                return
        elif status["show"] != OLD:
            raise ValueError("Season changed unexpectedly. No further command sent.")
        time.sleep(2)
    raise ValueError("Gate did not confirm 3992. Re-run to recheck; an accepted correction is skipped.")


def set_season(before, use_ha=True):
    if before.season == NEW and (gate.read_sd("SHOWTOT.txt") or b"").strip() == b"3992":
        print("Gate already holds and has exported 3992. No MQTT correction needed.",flush=True)
        return
    token = (os.environ.get("HA_TOKEN") or os.environ.get("HASS_TOKEN")) if use_ha else None
    if not token:
        print("\nIn MQTT Explorer, select raw/text, QoS 0, Retain OFF. Use this topic:\n"+TOPIC,flush=True)
        input("Press Enter here when the Publish panel is ready: ")
    # Check again after any operator wait. The accepted command uses Gate's existing 60-second expiry.
    state = write_window_and_state()
    guard_daily(before,state)
    if state.season == NEW and (gate.read_sd("SHOWTOT.txt") or b"").strip() == b"3992":
        return
    stamp = (local_time()-timedelta(seconds=2)).strftime("%Y%m%d%H%M%S")
    payload = f"{stamp},show,{NEW}"
    if token:
        body = json.dumps({"topic":TOPIC,"payload":payload,"qos":0,"retain":False}).encode()
        req = Request("http://192.168.3.20:8123/api/services/mqtt/publish",data=body,
                      headers={"Content-Type":"application/json"})
        req.add_unredirected_header("Authorization","Bearer "+token)
        # Never replay an uncertain send. Always consult the actual Gate afterwards.
        try:
            with gate.OPENER.open(req,timeout=12) as response:
                response.read()
        except HTTPError as exc:
            if exc.code in (401,403):
                print("Home Assistant declined the saved login. Use the open MQTT Explorer session.",flush=True)
                return set_season(write_window_and_state(),use_ha=False)
            print("Home Assistant publish response:",exc,flush=True)
        except (OSError,HTTPException) as exc:
            print("Home Assistant publish response:",exc,flush=True)
    else:
        print("Publish this payload once now (valid for about 58 seconds):\n"+payload,flush=True)
    print("Waiting for the Gate season total...",flush=True)
    wait_for_season()


def run(apply):
    gate.select_gate()
    before = write_window_and_state()
    exits = gate.read_sd("ExitLog.csv")
    if gate.state(exits) != "VERIFIED":
        raise ValueError("Expected the 193,410-byte D3-rebuilt exit log before official December 3 traffic.")
    closed = gate.read_sd(CLOSED)
    if closed is None or gate.sha(closed) != CLOSED_SHA:
        raise ValueError("The December 2 closed snapshot differs from the preserved evidence.")
    plans = [plan_one(name) for name in REPORTS]
    print(f"Gate preflight: daily {before.daily}, season {before.season}, December 3 official {sum(before.official)}.",flush=True)
    if not apply:
        for p in plans:
            print(p.name, "ready" if p.fixed==p.source and not p.missing else "requires December 2 correction")
        return
    root = Path(os.getenv("LOCALAPPDATA") or Path.home())/"MSB-Recovery"/"Gate-Dec2-totals"
    receipt = root/(local_time().strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8])
    receipt.mkdir(parents=True)
    print("Laptop evidence:",receipt,flush=True)
    (receipt/CLOSED).write_bytes(closed)
    for p in plans:
        (receipt/("before-"+p.name)).write_bytes(p.source)
        if p.source == p.fixed and not p.missing:
            continue
        check_window()
        p.stage = "D2-stage-"+uuid.uuid4().hex[:12]+".csv"
        if gate.read_sd(p.stage) is not None:
            raise ValueError("Unexpected staging-name collision.")
        gate.upload_stage(p.stage,p.fixed)
    # Verify *all* staged files before changing the first active filename.
    gate.select_gate()
    guard_daily(before,write_window_and_state())
    for p in plans:
        install(p)
    for p in plans:
        body = gate.read_sd(p.name)
        if body != p.fixed:
            raise ValueError(f"{p.name}: readback changed. Rerun using the latest files.")
    set_season(write_window_and_state())
    after = current()
    guard_daily(before,after)
    if after.season != NEW or (gate.read_sd("SHOWTOT.txt") or b"").strip() != b"3992":
        raise ValueError("The season correction is not yet confirmed in RAM, the SD checkpoint and SHOWTOT.txt. Recheck before acting.")
    if gate.read_sd(CLOSED) != closed:
        raise ValueError("The historical closed snapshot changed independently during verification.")
    for p in plans:
        body = gate.read_sd(p.name)
        if body != p.fixed:
            raise ValueError(f"{p.name} changed after correction. Rerun to verify the current row and preserve any new data.")
        (receipt/("after-"+p.name)).write_bytes(body)
    summary = {"dec2_buckets":[89,113,112,58,11],"dec2_official":383,"season":after.season,
               "dec3_daily_before":before.daily,"dec3_daily_after":after.daily,
               "dec3_official":sum(after.official),"checkpoint_sequence":after.sequence,
               "files":{p.name:gate.sha(p.fixed) for p in plans}}
    (receipt/"verified.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf-8")
    print(f"GATE TOTALS VERIFIED | Dec 2 = 383 | season = {after.season} | Dec 3 daily = {after.daily}",flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply",action="store_true",help="Apply the approved one-time correction; default is read-only.")
    try:
        run(parser.parse_args().apply)
    except (OSError,ValueError,EOFError,HTTPException) as error:
        print("STOP:",error,file=sys.stderr)
        sys.exit(1)
