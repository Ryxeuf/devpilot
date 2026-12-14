import json
import unittest
from devpilot.opencode_compat import normalize, diagnostic
from devpilot.opencode_lab import config,verify_events
from devpilot.relay import MODEL

class OpenCodeTests(unittest.TestCase):
    def body(self,**kw):
        return json.dumps({"model":MODEL,"stream":True,"messages":[{"role":"user","content":"hello"}],**kw}).encode()

    def test_normalize(self):
        obj=normalize(self.body(max_tokens=999999,tools=[{"type":"function"}]))
        self.assertEqual(obj["max_tokens"],128)
        self.assertNotIn("tools",obj)

    def test_wrong_model(self):
        with self.assertRaises(ValueError):
            normalize(self.body(model="other"))

    def test_unknown_field(self):
        with self.assertRaises(ValueError):
            normalize(self.body(url="https://example.com"))

    def test_permission(self):
        self.assertEqual(config()["permission"],{"*":"deny"})

    def test_events(self):
        self.assertTrue(verify_events('{"type":"text","part":{"text":"DEVPILOT_OK"}}'))
        self.assertFalse(verify_events('{"type":"tool_use"}'))
        self.assertFalse(verify_events('{"type":"error"}'))

    def test_text_parts(self):
        obj=normalize(self.body(messages=[{"role":"user","content":[{"type":"text","text":"a"},{"type":"text","text":"b"}]}],parallel_tool_calls=False))
        self.assertEqual(obj["messages"],[{"role":"user","content":"ab"}])

    def test_image_rejected(self):
        with self.assertRaises(ValueError):
            normalize(self.body(messages=[{"role":"user","content":[{"type":"image_url","image_url":{"url":"https://example.com"}}]}]))

    def test_diagnostic_no_content(self):
        result=json.dumps(diagnostic(self.body(messages=[{"role":"user","content":"SECRET"}],user="SECRET")))
        self.assertNotIn("SECRET",result)
        self.assertIn("content_type",result)
