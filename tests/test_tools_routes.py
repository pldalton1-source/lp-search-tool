"""Integration tests for /tools/* routes."""
import sys
import unittest
from unittest.mock import patch, MagicMock


class TestToolsNav(unittest.TestCase):
    def setUp(self):
        from tracker.web import app
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_tools_redirects_to_seller_match(self):

        r = self.client.get("/tools")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/tools/seller-match", r.headers["Location"])

    def test_seller_match_page_loads(self):
        r = self.client.get("/tools/seller-match")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"Seller Match", r.data)
        self.assertIn(b"seller", r.data)

    def test_cart_analyze_page_loads(self):
        r = self.client.get("/tools/cart-analyze")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"Cart Analyze", r.data)

    def test_store_guide_page_loads(self):
        r = self.client.get("/tools/store-guide")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"Store Guide", r.data)


class TestCartAnalyzeRoutes(unittest.TestCase):
    def setUp(self):
        from tracker.web import app
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_preflight_returns_seller_list(self):
        from tracker.cart_analysis import Package
        fake_packages = [
            Package(seller="funkymann", items=[], shipping=None),
            Package(seller="RecordTownTX", items=[], shipping=None),
        ]
        with patch("tracker.web.fetch_cart_html", return_value="<html/>"), \
             patch("tracker.web._parse_cart", return_value=fake_packages):
            r = self.client.get("/tools/cart-analyze/preflight")
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assertEqual(data["sellers"], ["funkymann", "RecordTownTX"])

    def test_preflight_error_returns_500(self):
        with patch("tracker.web.fetch_cart_html", side_effect=Exception("boom")):
            r = self.client.get("/tools/cart-analyze/preflight")
        self.assertEqual(r.status_code, 500)

    def test_run_returns_sse_content_type(self):
        import io
        with patch("tracker.tools_runner.subprocess.Popen") as mock_popen:
            mock_proc = MagicMock()
            mock_proc.stdout = io.StringIO("")
            mock_proc.wait.return_value = None
            mock_proc.returncode = 0
            mock_popen.return_value = mock_proc
            r = self.client.post("/tools/cart-analyze/run", data={
                "seller_funkymann_shipping": "6.0",
                "sellers": "funkymann",
            })
        self.assertEqual(r.content_type, "text/event-stream")


class TestStoreGuideRoutes(unittest.TestCase):
    def setUp(self):
        from tracker.web import app
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_store_guide_page_has_two_action_buttons(self):
        r = self.client.get("/tools/store-guide")
        self.assertIn(b"Refresh Prices", r.data)
        self.assertIn(b"Generate Guide", r.data)

    def test_refresh_prices_returns_sse(self):
        import io
        with patch("tracker.tools_runner.subprocess.Popen") as mock_popen:
            mock_proc = MagicMock()
            mock_proc.stdout = io.StringIO("")
            mock_proc.wait.return_value = None
            mock_proc.returncode = 0
            mock_popen.return_value = mock_proc
            r = self.client.post("/tools/store-guide/refresh-prices")
        self.assertEqual(r.content_type, "text/event-stream")

    def test_generate_returns_sse(self):
        import io
        with patch("tracker.tools_runner.subprocess.Popen") as mock_popen:
            mock_proc = MagicMock()
            mock_proc.stdout = io.StringIO("")
            mock_proc.wait.return_value = None
            mock_proc.returncode = 0
            mock_popen.return_value = mock_proc
            r = self.client.post("/tools/store-guide/generate")
        self.assertEqual(r.content_type, "text/event-stream")


class TestTrackerRefreshRoute(unittest.TestCase):
    def setUp(self):
        from tracker.web import app
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_refresh_returns_sse(self):
        import io
        with patch("tracker.tools_runner.subprocess.Popen") as mock_popen:
            mock_proc = MagicMock()
            mock_proc.stdout = io.StringIO("")
            mock_proc.wait.return_value = None
            mock_proc.returncode = 0
            mock_popen.return_value = mock_proc
            r = self.client.get("/tracker/refresh")
        self.assertEqual(r.content_type, "text/event-stream")


class TestBundleFinderRoutes(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        import tracker.db as db_module

        self._tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._orig_path = db_module.DB_PATH
        db_module.DB_PATH = Path(self._tmp.name)
        db_module.init_db()

        # Seed one seller with 3 qualifying records
        with db_module.conn() as c:
            c.execute("INSERT INTO releases(id,title,artist,sales_median) VALUES (1,'Kind of Blue','Miles Davis',25.0)")
            c.execute("INSERT INTO releases(id,title,artist,sales_median) VALUES (2,'A Love Supreme','John Coltrane',40.0)")
            c.execute("INSERT INTO releases(id,title,artist,sales_median) VALUES (3,'Head Hunters','Herbie Hancock',30.0)")
            c.execute("INSERT INTO listings(id,release_id,price,total,seller,media_condition,sleeve_condition,dismissed,url) VALUES (1,1,20.0,27.0,'BundleSeller','Very Good Plus (VG+)','Very Good (VG)',0,'http://a')")
            c.execute("INSERT INTO listings(id,release_id,price,total,seller,media_condition,sleeve_condition,dismissed,url) VALUES (2,2,35.0,42.0,'BundleSeller','Very Good (VG)','Good (G)',0,'http://b')")
            c.execute("INSERT INTO listings(id,release_id,price,total,seller,media_condition,sleeve_condition,dismissed,url) VALUES (3,3,28.0,35.0,'BundleSeller','Near Mint (NM or M-)','Very Good Plus (VG+)',0,'http://c')")

        from tracker.web import app
        app.config["TESTING"] = True
        self.client = app.test_client()

    def tearDown(self):
        import tracker.db as db_module
        from pathlib import Path
        db_module.DB_PATH = self._orig_path
        Path(self._tmp.name).unlink(missing_ok=True)

    def test_bundle_finder_page_loads(self):
        r = self.client.get("/tools/bundle-finder")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"Bundle Finder", r.data)

    def test_bundle_finder_has_tab_links(self):
        r = self.client.get("/tools/bundle-finder")
        self.assertIn(b"Seller Match", r.data)
        self.assertIn(b"Cart Analyze", r.data)
        self.assertIn(b"Store Guide", r.data)

    def test_results_returns_200_with_seller(self):
        r = self.client.get("/tools/bundle-finder/results")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"BundleSeller", r.data)

    def test_results_empty_state_when_no_bundles(self):
        import tracker.db as db_module
        with db_module.conn() as c:
            c.execute("DELETE FROM listings")
        r = self.client.get("/tools/bundle-finder/results")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"No sellers found", r.data)
