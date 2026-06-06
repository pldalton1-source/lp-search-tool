"""Tests for the genre-dropdown nav bar."""
import unittest
from unittest.mock import patch


class TestNavDropdown(unittest.TestCase):
    def setUp(self):
        from tracker.web import app
        app.config["TESTING"] = True
        self.client = app.test_client()

    def _get_index(self, source=None):
        url = f"/?source={source}" if source else "/"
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
                elif "SELECT DISTINCT source_file" in sql:
                    return MockResult([
                        ("jazz_vinyl_collection",),
                        ("reggae_vinyl_classics",),
                        ("soul_vinyl_classics",),
                    ])
                else:
                    # Main SELECT
                    return MockResult([])

            mock_cursor.execute.side_effect = execute_side_effect
            return self.client.get(url)

    def test_genre_dropdown_button_present(self):
        """Nav bar has a <details> dropdown element."""
        r = self._get_index()
        self.assertEqual(r.status_code, 200)
        self.assertIn(b'class="genre-dropdown"', r.data)

    def test_all_genres_option_present(self):
        """Dropdown contains an 'All genres' option."""
        r = self._get_index()
        self.assertIn(b"All genres", r.data)

    def test_sources_listed_in_dropdown(self):
        """Each source appears as visible link text in the genre menu."""
        r = self._get_index()
        # Check source names appear as link text (between > and <), not just in hrefs
        self.assertIn(b">jazz_vinyl_collection<", r.data)
        self.assertIn(b">reggae_vinyl_classics<", r.data)
        self.assertIn(b">soul_vinyl_classics<", r.data)

    def test_active_source_shown_in_button_label(self):
        """Selected genre name appears in the summary button, not just in the menu."""
        r = self._get_index(source="jazz_vinyl_collection")
        # The source should appear in the <summary> label (between summary tags, before the chevron span)
        self.assertIn(b"jazz_vinyl_collection\n      <span class=\"chevron\">", r.data)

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
        """Filter/sort bar still renders."""
        r = self._get_index()
        self.assertIn(b"Best deal", r.data)
        self.assertIn(b"Lowest price", r.data)
        self.assertIn(b"Priority", r.data)

    def test_filter_active_link_uses_underline_class(self):
        """Active filter link uses new underline style class, not black pill."""
        r = self._get_index()
        self.assertIn(b'class="filter-active"', r.data)
