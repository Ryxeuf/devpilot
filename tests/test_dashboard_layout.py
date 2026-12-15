import unittest
from devpilot.dashboard_layout import navigation,shell,overview,screen,runs_panel,publications_panel
from devpilot.dashboard_views import board,filters

class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.run={"id":"a"*32,"ticket_id":"<script>test</script>","status":"validated","review":"approved","started_at":"2026-12-15T10:00:00+00:00","finished_at":"2026-12-15T10:01:00+00:00"}
        self.data={"service":{"status":"ok"},"queue":[],"runs":[self.run],"publications":[]}
    def test_nav_routes(self):
        html=navigation("runs")
        for path in ("/","/projects/archipel","/runs","/publications","/statistics","/administration"):
            self.assertIn('href="'+path+'"',html)
        self.assertEqual(html.count('aria-current="page"'),1)
        self.assertIn('href="/runs" aria-current="page"',html)
    def test_shell_escapes(self):
        html=shell("<script>","safe",project="<bad>")
        self.assertNotIn("<script>",html)
        self.assertIn("&lt;bad&gt;",html)
    def test_overview_bounded(self):
        self.data["runs"]=[dict(self.run,ticket_id="Ticket-"+str(i)) for i in range(10)]
        html=overview(self.data)
        self.assertIn("Ticket-3",html)
        self.assertNotIn("Ticket-4",html)
    def test_overview_no_fake_liveness(self):
        self.assertIn("Dernière observation",overview(self.data))
        self.assertIn("ne prouve pas",overview(self.data))
    def test_runs_escape(self):
        html=runs_panel([self.run])
        self.assertIn("&lt;script&gt;",html)
        self.assertNotIn("<script>",html)
        self.assertIn("60.0 s",html)
    def test_empty_runs(self):
        self.assertIn("Aucun run",runs_panel([]))
    def test_empty_publications(self):
        self.assertIn("Aucune publication",publications_panel([]))
    def test_screens(self):
        for name in ("runs","publications","stats"):
            self.assertIn("<main>",screen(self.data,name))
        with self.assertRaises(ValueError):
            screen(self.data,"unsupported")
    def test_empty_lanes_collapsed(self):
        html=board([],filters(""))
        self.assertIn('<details class="lane">',html)
        self.assertNotIn('<details class="lane" open>',html)
    def test_populated_lane_open(self):
        html=board([{"number":1,"priority":5,"status":"done"}],filters(""))
        self.assertEqual(html.count('<details class="lane" open>'),1)
