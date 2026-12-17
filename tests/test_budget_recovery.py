import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from devpilot import budget_recovery as recovery

class BudgetRecoveryTests(unittest.TestCase):
    def test_archive_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            run="a"*32
            directory=root/"runs"/run
            directory.mkdir(parents=True,mode=0o700)
            attempt=directory/"attempt-01"
            attempt.mkdir(mode=0o700)
            file=attempt/"metrics.jsonl"
            file.write_text("{}\n")
            old={"repo":"/repo","digest":"b"*64}
            row={"number":49,"digest":old["digest"],"policy_sha256":"c"*64}
            previous={"base":"d"*40}
            with sqlite3.connect(root/"queue.sqlite3") as db:
                recovery.tables(db)
                db.execute("INSERT INTO budget_recoveries VALUES(?,?,?,?,?,?)",(49,run,json.dumps(old),json.dumps(recovery.manifest(directory)),json.dumps(previous),row["policy_sha256"]))
            with patch.object(recovery.prepublication,"snapshot",return_value=(None,None)) as remote:
                recovery.verify_archive(root,row,previous)
                with self.assertRaises(ValueError):
                    recovery.verify_archive(root,row,None)
                with self.assertRaises(ValueError):
                    recovery.verify_archive(root,dict(row,policy_sha256="e"*64),previous)
                remote.return_value=("f"*40,12)
                with self.assertRaises(ValueError):
                    recovery.verify_archive(root,row,previous)
                remote.return_value=(None,None)
                file.write_text("changed")
                with self.assertRaises(ValueError):
                    recovery.verify_archive(root,row,previous)

    def test_symlink_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            attempt=root/"attempt-01"
            attempt.mkdir()
            (attempt/"metrics.jsonl").symlink_to("/dev/null")
            with self.assertRaises(ValueError):
                recovery.manifest(root)
