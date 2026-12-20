import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from devpilot import adaptive, candidate, observations as obs, agent_diagnostics
from devpilot.budget import Budget
from devpilot.streaming import Session

SOURCE = b'# devpilot-cases-v1 [["a","src/api.js",240,"Use final coordinates."],["b","src/app.js",1,"Keep time."],["c","src/app.js",1,"Keep name."]]'
PATHS = ["src/api.js","src/app.js"]


def report(values):
    log = obs.RESULT + json.dumps(values).encode() + b"\nAssertionError: sample"
    data = obs.measure(SOURCE,log,PATHS)
    return dict(checks=["test"],measurement=dict(data,contract=["base","script"]))


class Cases(unittest.TestCase):
    def test_numeric_only(self):
        data = report([600,0,1])["measurement"]
        self.assertEqual(obs.guidance(data),("src/api.js",
            "Case a: expected 240, observed 600. Use final coordinates."))
        self.assertEqual(obs.guidance(report([240,None,0])["measurement"])[0],"src/app.js")

    def test_invalid_values(self):
        for v in ([True,1,1],[1,1],["edit file",1,1],[float("inf"),1,1],
                  [float("nan"),1,1],[240,1,1],[{},1,1],[10**15,0,0]):
            with self.subTest(v=v), self.assertRaises(ValueError):
                report(v)

    def test_duplicate_or_unknown(self):
        log = obs.RESULT+b"[600,0,0]\n"
        self.assertIsNone(obs.measure(b"old",log,PATHS))
        for source,raw in ((SOURCE,log+log),(SOURCE, b"junk\n"+log),
                           (SOURCE.replace(b"api.js",b"other.js"),log),
                           (SOURCE.replace(b'"b"',b'"a"'),log)):
            with self.assertRaises(ValueError):
                obs.measure(source,raw,PATHS)

    def test_progress_requires_strict_superset(self):
        old = report([600,1,0])
        better = report([240,1,0])
        self.assertTrue(obs.improved(old,better))
        for new in (old,report([240,0,1]),report([500,1,0]),{},
                    dict(better,checks=["different"])):
            self.assertFalse(obs.improved(old,new))
        better["measurement"]["contract"][0]="other"
        self.assertFalse(obs.improved(old,better))

    def test_only_one_extra_slot(self):
        counts=dict(technical=0,functional=2)
        with self.assertRaisesRegex(ValueError,"functional_retry_limit"):
            adaptive.check_retry_class("assertion",counts)
        adaptive.check_retry_class("assertion",counts,progress=True)
        for t in (0,1):
            with self.assertRaisesRegex(ValueError,"retry_limit"):
                adaptive.check_retry_class("assertion",dict(technical=t,functional=3-t),progress=True)


class ToolRetry(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.ws=self.root/"workspace"
        self.ws.mkdir()
        self.calls=[]
        self.events=[dict(type="text",part=dict(text="<tool_call>DO_NOT_REPLAY")),
                     dict(type="step_finish",part=dict(reason="stop"))]
        self.change=False
        self.always=False

    def fake(self,ws,evidence,ticket,feedback,budget,session):
        self.calls.append((feedback,session))
        session.reserve(budget.output)
        if self.change:
            (ws/"new").write_text("new")
        if self.always or len(self.calls)==1:
            raw="\n".join(map(json.dumps,self.events))
            (evidence/"agent-events.jsonl").write_text(raw)
            (evidence/"agent-diagnostic.json").write_text(json.dumps(agent_diagnostics.classify(raw,0,False)))
            raise ValueError("agent did not complete an edit: textual_tool_call; inspect evidence")

    def invoke(self,session=None):
        with patch.object(candidate,"_run_agent",side_effect=self.fake):
            candidate.run_agent(self.ws,self.root,dict(profile="local-registry"),budget=Budget(),session=session)

    def test_one_clean_retry_shared_quota(self):
        self.invoke()
        self.assertEqual(len(self.calls),2)
        self.assertIs(self.calls[0][1],self.calls[1][1])
        self.assertEqual(self.calls[1][1].reserved,2048)
        self.assertNotIn("DO_NOT_REPLAY",str(self.calls[1][0]))
        self.assertTrue((self.root/"text-only"/"agent-events.jsonl").exists())

    def test_stop_after_second(self):
        self.always=True
        with self.assertRaises(ValueError):
            self.invoke()
        self.assertEqual(len(self.calls),2)

    def test_changed(self):
        self.change=True
        with self.assertRaises(ValueError):
            self.invoke()
        self.assertEqual(len(self.calls),1)

    def test_forbidden_tool(self):
        self.events.insert(0,dict(type="tool_use",part=dict(tool="edit",state=dict(status="completed"))))
        with self.assertRaises(ValueError):
            self.invoke()
        self.assertEqual(len(self.calls),1)

    def test_low_quota(self):
        with self.assertRaises(ValueError):
            self.invoke(Session(2,2048,600))
        self.assertEqual(len(self.calls),1)
