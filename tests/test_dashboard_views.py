import json
import unittest
from devpilot.dashboard_views import filters,select,board,statistics,duration,budget_panel

class ViewTests(unittest.TestCase):
    def setUp(self):
        self.rows=[{"number":5,"priority":60,"status":"done","payload":json.dumps({"ticket":{"id":"ATLAS-001","objective":"<script>Atlas</script>"}})},
                   {"number":2,"priority":30,"status":"pending","payload":json.dumps({"ticket":{"id":"NAV-001","objective":"Navigation"}})}]
    def test_search(self):
        self.assertEqual([x["number"] for x in select(self.rows,filters("q=atlas"))],[5])
    def test_status(self):
        self.assertEqual([x["number"] for x in select(self.rows,filters("status=pending"))],[2])
    def test_priority(self):
        self.assertEqual([x["number"] for x in select(self.rows,filters("priority=50"))],[5])
    def test_invalid_filters(self):
        for query in ("priority=-1","priority=101","status=unknown","q=a&q=b","other=x","q="+"a"*121):
            with self.assertRaises(ValueError):
                filters(query)
    def test_board_escaping(self):
        self.assertIn("Livrés 1/1",board(self.rows,filters("")))
        html=board(self.rows,filters(""))
        self.assertIn("&lt;script&gt;Atlas",html)
        self.assertNotIn("<script>",html)
        self.assertIn("Terminés",html)
    def test_project_route(self):
        self.assertIn('action="/projects/demo"',board(self.rows,filters(""),"demo"))
    def test_stats_denominator(self):
        rows=[{"status":"validated"},{"status":"rejected"},{"status":"failed"}]
        self.assertEqual(statistics(rows)["validation_rate"],50.0)
        self.assertIsNone(statistics([])["validation_rate"])
    def test_duration(self):
        row={"started_at":"2026-12-15T10:00:00+00:00","finished_at":"2026-12-15T10:00:30+00:00"}
        self.assertEqual(duration(row),30)
        self.assertIsNone(duration(dict(row,finished_at=None)))
        self.assertIsNone(duration(dict(row,finished_at="2026-12-15T09:00:00+00:00")))
    def test_reserved_budget(self):
        html=budget_panel({"validation.json":json.dumps({"shared_budget":{"calls":2,"max_calls":8,"reserved":2048,"token_budget":8192}})})
        self.assertIn("2048 / 8192",html)
        self.assertIn("pas une mesure",html)
    def test_missing_budget(self):
        self.assertIn("non enregistré",budget_panel({}))
        self.assertIn("indisponible",budget_panel({"validation.json":"broken"}))
