"""Extract evidence of the December 5 Gate reporting outage from a saved Mosquitto log."""
import argparse
import codecs
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import re
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED


# Both the park clock and the broker's unqualified timestamps were on CST on Dec 5.
CST = timezone(timedelta(hours=-6))
START = datetime(2026, 12, 5, 12, 50)
END = datetime(2026, 12, 5, 18, 31)  # Include the entire 18:30 minute.
STAMP = re.compile(r"\b\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d(?:[.,]\d+)?(?:Z|[+-]\d\d:?\d\d)?")
EPOCH = re.compile(r"^\s*(\d{10}):\s")
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
COUNTER = re.compile(r"(?<![\w.])(?:espGateCounter|espCarCounter|192\.168\.3\.(?:30|31))(?![\w.])", re.I)
SESSION = re.compile(r"connect|socket|keepalive|timed?\s*out|timeout|clos(?:e|ing)|error|denied|authori[sz]|protocol", re.I)
BROKER = re.compile(r"\bmosquitto version \S+ (?:starting|running|terminating)|"
                    r"\b(?:starting|stopping|restarting) mosquitto\b|"
                    r"\b(?:opening|closing) (?:ipv[46]|websockets?) listen", re.I)
LIVE_PUBLISH = re.compile(r"\bReceived PUBLISH from (?:espGateCounter|espCarCounter)\b.*?"
                          r"['\"]msb/traffic/(?:GateCounter|CarCounter)/(?:System/heartbeat|Cars/(?:EnterTotal|ExitTotal))['\"]", re.I)


def park_time(line):
    match = STAMP.search(line, 0, 120)
    if match:
        stamp = datetime.fromisoformat(match[0].replace("Z", "+00:00").replace(",", "."))
        return stamp.astimezone(CST).replace(tzinfo=None) if stamp.tzinfo else stamp
    match = EPOCH.match(line)
    if match:
        return datetime.fromtimestamp(int(match[1]), CST).replace(tzinfo=None)
    return None


def extract(source, destination):
    # PowerShell-redirected copies can be UTF-16. HA's downloaded text is UTF-8.
    with source.open("rb") as stream:
        prefix = stream.read(3)
    encoding = "utf-16" if prefix.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)) else "utf-8-sig"
    destination.mkdir(parents=True, exist_ok=True)
    first = last = None
    window_lines = matches = undated = 0
    minutes = set()
    with tempfile.NamedTemporaryFile(dir=destination, prefix="Gate-Mosquitto-Dec05-",
                                     suffix=".zip", delete=False) as output:
        bundle = Path(output.name)
    try:
        with source.open(encoding=encoding, errors="replace") as log, ZipFile(bundle, "w", ZIP_DEFLATED) as archive:
            with archive.open("counter-events.txt", "w", force_zip64=True) as events:
                for number, raw in enumerate(log, 1):
                    line = ANSI.sub("", raw).rstrip("\r\n")
                    stamp = park_time(line)
                    if stamp is None:
                        undated += 1
                        continue
                    first = min(first, stamp) if first else stamp
                    last = max(last, stamp) if last else stamp
                    if not START <= stamp < END:
                        continue
                    window_lines += 1
                    minutes.add((stamp.hour, stamp.minute))
                    if BROKER.search(line) or (COUNTER.search(line) and (SESSION.search(line) or LIVE_PUBLISH.search(line))):
                        events.write(f"{number}\t{line}\n".encode("utf-8"))
                        matches += 1
            if not window_lines:
                coverage = "NO DATED ROWS IN THE REQUESTED WINDOW"
            elif first > START or last < END - timedelta(seconds=1):
                coverage = "PARTIAL TIME RANGE"
            else:
                coverage = "EXPORT SPANS BOTH ENDS OF THE WINDOW"
            summary = (
                f"{coverage}\nRequested: December 5, 2026, 12:50 through 18:30 park local (CST).\n"
                f"Earliest dated line in export: {first or 'none'}\nLatest dated line in export: {last or 'none'}\n"
                f"Dated rows inside window: {window_lines}\nMinutes with dated rows: {len(minutes)} of {(END - START) // timedelta(minutes=1)}\n"
                f"Matching rows: {matches}\nUndated rows skipped across export: {undated}\n"
                "counter-events.txt uses original source line numbers. A time range alone cannot establish "
                "continuous logging. An empty match list does not establish a healthy MQTT session.\n"
            )
            archive.writestr("coverage.txt", summary)
    except BaseException:
        bundle.unlink(missing_ok=True)
        raise
    return bundle, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, help="Downloaded Mosquitto text log")
    args = parser.parse_args()
    source = args.source
    if source is None:
        from tkinter import Tk, filedialog
        root = Tk()
        root.withdraw()
        try:
            selected = filedialog.askopenfilename(title="Select the downloaded Mosquitto broker log",
                                                  initialdir=Path.home() / "Downloads")
        finally:
            root.destroy()
        if not selected:
            return
        source = Path(selected)
    destination = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "MSB-Recovery"
    bundle, summary = extract(source, destination)
    print(summary)
    print(f"ZIP to upload: {bundle}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from None
