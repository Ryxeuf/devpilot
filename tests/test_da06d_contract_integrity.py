import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from devpilot import merge_intent, provenance


class ContractIntegrityTests(unittest.TestCase):
    def test_merge_intent_persists_and_binds_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)
            p=dict(run_id="a"*32,branch="devpilot/"+"a"*32,
                   commit_sha="b"*40,base_sha="c"*40,pr_number=6)
            with self.assertRaises(ValueError):
                merge_intent.require(state,p)
            merge_intent.record(state,p)
            merge_intent.record(state,p)
            merge_intent.require(state,p)
            for key,value in (("commit_sha","d"*40),("pr_number",7),("base_sha","e"*40)):
                with self.subTest(key=key):
                    changed=dict(p,**{key:value})
                    with self.assertRaises(ValueError):
                        merge_intent.require(state,changed)
                    with self.assertRaises(ValueError):
                        merge_intent.record(state,changed)

    def test_stale_provenance_only_allows_base(self):
        def signed(data):
            return dict(data,provenance_sha256=provenance.sha256(provenance.canonical(data).encode()))
        old=dict(base="a"*40,body_sha256="body",author_id="owner",trust_sha256="trust")
        previous=signed(old)
        row=dict(base=old["base"])
        base="b"*40
        current=signed(dict(old,base=base))
        with patch.object(provenance,"inspect",return_value=current):
            self.assertEqual(provenance.revalidate_stale(None,row,previous,base),current)
            with self.assertRaises(ValueError):
                provenance.revalidate(None,row,previous)
        for key in ("body_sha256","author_id","trust_sha256"):
            with patch.object(provenance,"inspect",return_value=signed(dict(old,base=base,**{key:"changed"}))):
                with self.assertRaises(ValueError):
                    provenance.revalidate_stale(None,row,previous,base)
        with patch.object(provenance,"inspect",side_effect=ValueError("edited issue")):
            with self.assertRaises(ValueError):
                provenance.revalidate_stale(None,row,previous,base)
