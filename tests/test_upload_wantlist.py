import pytest
from unittest.mock import MagicMock, patch
from tracker.parse_wishlist import WishlistItem
from upload_wantlist import (
    filter_uploadable,
    resolve_vinyl_ids,
    upload_item,
    UPLOADABLE_STATUSES,
    search_master,
    search_vinyl_releases,
)


def _item(status: str, priority: str = "must") -> WishlistItem:
    return WishlistItem(
        source_file="test.md",
        album="Kind of Blue",
        artist="Miles Davis",
        priority=priority,
        status=status,
    )


def test_filter_uploadable_excludes_owned():
    items = [_item("owned"), _item("want"), _item("searching"), _item("digital")]
    result = filter_uploadable(items, priority_filter="all")
    assert all(i.status != "owned" for i in result)
    assert len(result) == 3


def test_filter_uploadable_priority_must():
    items = [_item("want", "must"), _item("want", "essential"), _item("want", "normal")]
    result = filter_uploadable(items, priority_filter="must")
    assert len(result) == 1
    assert result[0].priority == "must"


def test_filter_uploadable_priority_essential():
    items = [_item("want", "must"), _item("want", "essential"), _item("want", "normal")]
    result = filter_uploadable(items, priority_filter="essential")
    assert len(result) == 2


def test_resolve_vinyl_ids_uses_master_versions():
    mock_client = MagicMock()
    mock_client.get_vinyl_versions.return_value = [101, 102, 103]
    mock_search = MagicMock(return_value={"id": 42, "master_id": 42, "type": "master"})

    with patch("upload_wantlist.search_master", mock_search):
        ids = resolve_vinyl_ids(mock_client, album="Kind of Blue", artist="Miles Davis")

    mock_client.get_vinyl_versions.assert_called_once_with(master_id=42)
    assert ids == [101, 102, 103]


def test_resolve_vinyl_ids_falls_back_to_release_search():
    mock_client = MagicMock()
    mock_search_master = MagicMock(return_value=None)
    mock_search_releases = MagicMock(return_value=[201, 202])

    with patch("upload_wantlist.search_master", mock_search_master), \
         patch("upload_wantlist.search_vinyl_releases", mock_search_releases):
        ids = resolve_vinyl_ids(mock_client, album="Rare Album", artist="Unknown Artist")

    assert ids == [201, 202]


def test_upload_item_dry_run_skips_api():
    mock_client = MagicMock()
    result = upload_item(mock_client, release_ids=[111, 222], existing_ids=set(), dry_run=True)
    mock_client.add_to_wantlist.assert_not_called()
    assert result["added"] == 0
    assert result["would_add"] == 2


def test_upload_item_skips_existing():
    mock_client = MagicMock()
    mock_client.add_to_wantlist.return_value = True
    result = upload_item(mock_client, release_ids=[111, 222], existing_ids={111}, dry_run=False)
    mock_client.add_to_wantlist.assert_called_once_with(release_id=222)
    assert result["added"] == 1
    assert result["skipped"] == 1
