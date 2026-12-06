from datetime import datetime
from pathlib import Path
import sys
import tempfile
import unittest
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from extract_dec5_broker_log import extract, park_time


class BrokerLog(unittest.TestCase):
    def filtered(self, lines, encoding="utf-8"):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            source = base / "Mosquitto (1).log"
            data = "\n".join(lines).encode(encoding)
            source.write_bytes(data)
            bundle, summary = extract(source, base / "results")
            self.assertEqual(source.read_bytes(), data)
            with ZipFile(bundle) as report:
                self.assertIsNone(report.testzip())
                self.assertEqual(report.read("coverage.txt").decode(), summary)
                return summary, report.read("counter-events.txt").decode()

    def test_mixed_clients_and_precise_time_window(self):
        lines = [
            "2026-12-05 12:49:59: Client espGateCounter disconnected.",
            "2026-12-05 12:50:00: New connection from 192.168.3.30:45000 on port 1883.",
            "2026-12-05 13:00:43: Client espGateCounter has exceeded timeout, disconnecting.",
            "2026-12-05 13:01:00: Client nodered123 [172.30.32.1:50000] disconnected: not authorised.",
            "2026-12-05 13:01:01: New connection from 127.0.0.1:38385 on port 1883.",
            "2026-12-05 13:01:02: New connection from 192.168.3.310:50001 on port 1883.",
            "2026-12-05 13:01:03: Client espGateCounterBackup disconnected.",
            "2026-12-05 13:03:00: Client espCarCounter disconnected.",
            "2026-12-05 13:04:00: mosquitto version 2.0.21 starting",
            "2026-12-05 18:17:20: New client connected from 192.168.3.30 as espGateCounter.",
            "2026-12-06T00:17:29.123Z: Received PUBLISH from espGateCounter (d0, q0, r1, m0, 'msb/traffic/GateCounter/System/heartbeat', ...)",
            "2026-12-05 18:31:00: Client espCarCounter disconnected.",
        ]
        summary, events = self.filtered(lines, "utf-16")
        self.assertIn("EXPORT SPANS BOTH ENDS", summary)
        self.assertEqual(events.splitlines(), [f"{i + 1}\t{lines[i]}" for i in (1, 2, 7, 8, 9, 10)])

    def test_tail_only_and_no_evidence_are_explicit(self):
        summary, events = self.filtered(["2026-12-05 22:31:02: Client 127.0.0.1 disconnected."])
        self.assertIn("NO DATED ROWS IN THE REQUESTED WINDOW", summary)
        self.assertIn("Earliest dated line in export: 2026-12-05 22:31:02", summary)
        self.assertEqual(events, "")
        summary, events = self.filtered(["startup pending", "2026-12-05 18:15:00: Client unrelated disconnected."])
        self.assertIn("PARTIAL TIME RANGE", summary)
        self.assertIn("Undated rows skipped across export: 1", summary)
        self.assertEqual(events, "")

    def test_timestamp_formats(self):
        local = datetime(2026, 12, 5, 13, 0, 43)
        self.assertEqual(park_time("2026-12-05T19:00:43+00:00 broker"), local)
        unix = int(datetime.fromisoformat("2026-12-05T19:00:43+00:00").timestamp())
        self.assertEqual(park_time(f"{unix}: Client espGateCounter disconnected."), local)
