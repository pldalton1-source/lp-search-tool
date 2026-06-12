"""Tests for the nav bar."""
import unittest
from unittest.mock import patch


class TestNavDropdown(unittest.TestCase):
    def setUp(self):
        from tracker.web import app
        app.config["TESTING"] = True
        self.client = app.test_client()

    def _get_index(self):
        with patch("tracker.web.db") as mock_db:
            # Mock the db.conn() context manager
            mock_cursor = mock_db.conn.return_value.__enter__.return_value

            # Create mock result objects that support iteration and fetchone()
            class MockResult:
                def __init__(self, data):
                    self.data = data
                def __iter__(self):
                    return iter(self.data)
                def fetchone(self):
                    return self.data[0] if self.data else None

            # Execute returns different mocks based on the SQL query
            def execute_side_effect(sql, params=None):
                if "SELECT COUNT(*)" in sql:
                    return MockResult([(0,)])
                else:
                    # Main SELECT
                    return MockResult([])

            mock_cursor.execute.side_effect = execute_side_effect
            return self.client.get("/")

    def test_genre_dropdown_not_present(self):
        """Genre dropdown has been removed from the nav bar."""
        r = self._get_index()
        self.assertEqual(r.status_code, 200)
        self.assertNotIn(b'class="genre-dropdown"', r.data)

    def test_old_flat_tabs_gone(self):
        """The old .tabs div is no longer rendered."""
        r = self._get_index()
        self.assertNotIn(b'class="tabs"', r.data)

    def test_tools_link_in_nav_bar(self):
        """Tools link appears in the nav bar (not as an orange pill)."""
        r = self._get_index()
        self.assertIn(b"/tools", r.data)
        self.assertNotIn(b'class="tools-btn"', r.data)

    def test_refresh_button_in_nav_bar(self):
        """Refresh button is present in the nav bar."""
        r = self._get_index()
        self.assertIn(b"doTrackerRefresh", r.data)

    def test_filter_bar_present(self):
        """Filter/sort bar renders with Best deal and Lowest price options."""
        r = self._get_index()
        self.assertIn(b"Best deal", r.data)
        self.assertIn(b"Lowest price", r.data)
        self.assertNotIn(b"Priority", r.data)

    def test_filter_active_link_uses_underline_class(self):
        """Active filter link uses new underline style class, not black pill."""
        r = self._get_index()
        self.assertIn(b'class="filter-active"', r.data)
