import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from devpilot import lab_incremental as inc, lab_cases as cases, lab_review


class Repairs(unittest.TestCase):
    def row(self, *failed):
        return dict(score=dict(failed=list(failed)),folder="child",status="rejected",
                    monitor_error=False,transport_failures=0)

    def test_strict_progress(self):
        for failures,keep in [(("a",),True),(("b","a"),False),(("c",),False)]:
            row=self.row(*failures)
            inc.record(row,dict(failed=["a","b"]),"old")
            self.assertEqual(row["best"],"child" if keep else "old")
            self.assertEqual(row["regressions"],sorted(set(failures)-{"a","b"}))

    def test_caps_and_errors(self):
        row=dict(self.row("a"),improved=True)
        self.assertEqual([inc.next_budget([row]*n) for n in range(5)],[12,24,24,24,None])
        self.assertIsNone(inc.next_budget([row]+[dict(row,improved=False)]*2))
        for status in ("pass","budget_exhausted","resource_pressure","no_verified_edit"):
            bad=dict(row,status=status)
            self.assertIsNone(inc.next_budget([bad]))
        self.assertIsNone(inc.next_budget([dict(row,monitor_error=True)]))

    def test_parent_replayed_and_hash_bound(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(cases,"check"), patch.object(
                lab_review,"score",return_value=dict(failed=["future"])):
            root=Path(tmp)
            folder=root/"child"
            folder.mkdir(mode=0o700)
            inputs=({cases.UI:b"base\n","test":b"protected\n"},
                    dict(allowed_paths=[cases.UI],objective="fix"),"test")
            ws=folder/"workspace"
            cases.materialize(inputs[0],ws)
            (ws/cases.UI).write_bytes(b"partial\n")
            lab_review.evaluate(folder,"120",inputs,ws)
            row=dict(self.row("future"),digest=inc.digest(folder),best="child",improved=True)
            args=(root,"120",inputs,[row],dict(failed=["zero","future"]))
            seed,_,_=inc.prepare(*args)
            self.assertEqual(seed[0][cases.UI],b"partial\n")
            self.assertIn("future",seed[1]["objective"])
            self.assertNotIn("zero",seed[1]["objective"])
            (ws/cases.UI).write_bytes(b"other\n")
            with self.assertRaises(ValueError):
                inc.prepare(*args)
            (ws/"test").write_bytes(b"forged\n")
            with self.assertRaises(ValueError):
                inc.prepare(*args)
