"""Test the laptop reconciliation without a park network or writable device."""
import io
import json
import os
import struct
import sys
import tempfile
import unittest
from contextlib import ExitStack, redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import gate_dec2_totals as fix


def checkpoint(daily, show, seq=40):
    words = [0x4d534232,seq,20261203,daily,show,0] + [0]*24 + [0]*24 + [1]
    words[6+15] = daily
    raw = struct.pack("<55I",*words)
    checksum = 2166136261
    for value in raw:
        checksum = ((checksum ^ value)*16777619) & 0xffffffff
    return raw+struct.pack("<I",checksum)


class Dec2Totals(unittest.TestCase):
    def setUp(self):
        self.files = {"ExitLog.csv":b"fixture exit log", fix.CLOSED:b"fixture closed record",
                      "CountState.b":checkpoint(10,3924), "SHOWTOT.txt":b"3924"}
        for name,(_,cols,old,_) in fix.REPORTS.items():
            # Other days and unowned cells must survive byte-for-byte, including line endings.
            header = ",".join(["Date",*cols,"OtherField"])
            self.files[name] = (header+"\r\n2026-12-01,"+",".join(["0"]*len(cols))+",previous\n"
                                +"2026-12-02,"+",".join(map(str,old))+",48.2\n"
                                +"2026-12-03,"+",".join(["0"]*len(cols))+",current\r\n").encode()
        self.original = self.files.copy()
        self.sent = []
        self.calls = ExitStack()
        self.addCleanup(self.calls.close)
        self.temp = self.calls.enter_context(tempfile.TemporaryDirectory())
        self.calls.enter_context(patch.dict(os.environ,{"LOCALAPPDATA":self.temp,"HA_TOKEN":"test"}))
        self.calls.enter_context(patch.object(fix,"local_time",return_value=datetime(2026,12,3,15,7,tzinfo=fix.CENTRAL)))
        self.calls.enter_context(patch.object(fix,"CLOSED_SHA",fix.gate.sha(self.files[fix.CLOSED])))
        self.calls.enter_context(patch.object(fix.gate,"NEW_SHA",fix.gate.sha(self.files["ExitLog.csv"])))
        self.calls.enter_context(patch.object(fix.gate,"select_gate"))
        self.calls.enter_context(patch.object(fix.gate,"read_sd",side_effect=self.files.get))
        self.calls.enter_context(patch.object(fix.gate,"upload_stage",side_effect=self.stage))
        self.calls.enter_context(patch.object(fix.gate,"rename",side_effect=self.rename))
        self.calls.enter_context(patch.object(fix.gate,"request",side_effect=self.status))
        self.calls.enter_context(patch.object(fix.gate.OPENER,"open",side_effect=self.publish))
        self.calls.enter_context(redirect_stdout(io.StringIO()))

    def stage(self,name,data):
        self.assertNotIn(name,self.files)
        self.files[name]=data

    def rename(self,old,new):
        if new not in self.files and old in self.files:
            self.files[new]=self.files.pop(old)

    def status(self,url):
        self.assertEqual(url,"/storageStatus")
        state=fix.decode_checkpoint(self.files["CountState.b"])
        return json.dumps(dict(device="espGateCounter",seasonFolder="/GC/2026",countsReady=True,
                               sdAvailable=True,journalHealth="OK",daily=state.daily,show=state.season))

    def publish(self,req,timeout):
        body=json.loads(req.data)
        self.assertEqual(body,{"topic":fix.TOPIC,"payload":"20261203150658,show,3992","qos":0,"retain":False})
        self.sent.append(body)
        self.files["CountState.b"]=checkpoint(11,3992,42)
        self.files["SHOWTOT.txt"]=b"3992"
        return io.BytesIO(b"[]")

    def test_apply_preserves_other_days_and_retry_skips_command(self):
        fix.run(True)
        fixed=self.files.copy()
        fix.run(True)
        self.assertEqual(len(self.sent),1)
        self.assertEqual(fixed,self.files)
        for name,(key,_,_,_) in fix.REPORTS.items():
            self.assertEqual(self.files[name],fix.fixed_report(name,self.original[name]))
            self.assertEqual(self.files["D2-original-"+key+".csv"],self.original[name])
            old=self.original[name].splitlines(True)
            new=self.files[name].splitlines(True)
            self.assertEqual(old[:2]+old[3:],new[:2]+new[3:])
        self.assertEqual(self.files[fix.CLOSED],self.original[fix.CLOSED])
        self.assertEqual(self.files["ExitLog.csv"],self.original["ExitLog.csv"])
        self.assertEqual(fix.decode_checkpoint(self.files["CountState.b"]).daily,11)

    def test_resume_after_rename_before_promotion(self):
        self.rename("GateHourlyData.csv","D2-original-hour.csv")
        fix.run(True)
        self.assertEqual(self.files["GateHourlyData.csv"],fix.fixed_report("GateHourlyData.csv",self.original["GateHourlyData.csv"]))

    def test_preflight_failure_before_any_write(self):
        self.files["ShowSummary.csv"]=b"Date\n"
        before=self.files.copy()
        with self.assertRaises(ValueError): fix.run(True)
        self.assertEqual(self.files,before)
        self.assertFalse(self.sent)

    def test_current_day_edit_and_promotion_failure(self):
        plan=fix.plan_one("GateHourlyData.csv")
        plan.stage="staged.csv"
        self.files[plan.stage]=plan.fixed
        self.files[plan.name]+=b"concurrent data"
        with self.assertRaises(ValueError): fix.install(plan)
        self.assertTrue(self.files[plan.name].endswith(b"concurrent data"))
        self.files[plan.name]=plan.source
        def fail_promotion(old,new):
            if old!=plan.stage: self.rename(old,new)
        with patch.object(fix.gate,"rename",side_effect=fail_promotion):
            with self.assertRaises(ValueError): fix.install(plan)
        self.assertEqual(self.files[plan.name],plan.source)

    def test_read_only_and_cutoff(self):
        before=self.files.copy()
        fix.run(False)
        self.assertEqual(self.files,before)
        with patch.object(fix,"local_time",return_value=datetime(2026,12,3,16,30,tzinfo=fix.CENTRAL)):
            with self.assertRaises(ValueError): fix.run(True)
        self.assertEqual(self.files,before)

    def test_existing_official_traffic_or_other_total(self):
        self.files["CountState.b"]=checkpoint(10,3925)
        with self.assertRaises(ValueError): fix.run(True)
        self.assertFalse(self.sent)

    def test_manual_publish_uses_an_expiring_show_only_payload(self):
        captured=io.StringIO()
        def observe():
            self.assertIn("20261203150658,show,3992",captured.getvalue())
            self.files["CountState.b"]=checkpoint(10,3992,41)
            self.files["SHOWTOT.txt"]=b"3992"
        with patch.dict(os.environ,{"HA_TOKEN":"","HASS_TOKEN":""}), patch("builtins.input",return_value=""), \
             patch.object(fix,"wait_for_season",side_effect=observe), redirect_stdout(captured):
            fix.run(True)
        self.assertIn(fix.TOPIC,captured.getvalue())
        self.assertIn("GATE TOTALS VERIFIED",captured.getvalue())

    def test_bad_checkpoint_checksum(self):
        data=self.files["CountState.b"]
        self.assertIsNone(fix.decode_checkpoint(data[:-1]+bytes([data[-1]^1])))


if __name__=="__main__":
    unittest.main()
