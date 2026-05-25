import pytest
from unittest.mock import patch, MagicMock
from tracker.wantlist_client import WantlistClient, get_wantlist_ids


@pytest.fixture
def client():
    return WantlistClient(token="test-token", username="testuser")


def _mock_response(json_data: dict, status_code: int = 200) -> MagicMock:
    r = MagicMock()
    r.status_code = status_code
    r.json.return_value = json_data
    r.raise_for_status = MagicMock()
    return r


def test_get_wantlist_ids_single_page(client):
    page1 = {
        "wants": [
            {"basic_information": {"id": 111}},
            {"basic_information": {"id": 222}},
        ],
        "pagination": {"pages": 1, "page": 1, "items": 2},
    }
    with patch("tracker.wantlist_client.requests.get", return_value=_mock_response(page1)):
        ids = client.get_wantlist_ids()
    assert ids == {111, 222}


def test_get_wantlist_ids_multiple_pages(client):
    page1 = {
        "wants": [{"basic_information": {"id": 111}}],
        "pagination": {"pages": 2, "page": 1, "items": 2},
    }
    page2 = {
        "wants": [{"basic_information": {"id": 222}}],
        "pagination": {"pages": 2, "page": 2, "items": 2},
    }
    with patch("tracker.wantlist_client.requests.get", side_effect=[_mock_response(page1), _mock_response(page2)]):
        ids = client.get_wantlist_ids()
    assert ids == {111, 222}


def test_add_to_wantlist_returns_true_on_201(client):
    r = _mock_response({}, status_code=201)
    with patch("tracker.wantlist_client.requests.put", return_value=r):
        result = client.add_to_wantlist(release_id=12345)
    assert result is True


def test_add_to_wantlist_returns_false_on_error(client):
    r = MagicMock()
    r.status_code = 500
    r.raise_for_status.side_effect = Exception("server error")
    with patch("tracker.wantlist_client.requests.put", return_value=r):
        result = client.add_to_wantlist(release_id=12345)
    assert result is False


def test_get_vinyl_versions_returns_release_ids(client):
    page1 = {
        "versions": [
            {"id": 101, "format": "LP"},
            {"id": 102, "format": '12"'},
        ],
        "pagination": {"pages": 1, "page": 1, "items": 2},
    }
    with patch("tracker.wantlist_client.requests.get", return_value=_mock_response(page1)):
        ids = client.get_vinyl_versions(master_id=999)
    assert ids == [101, 102]


def test_get_vinyl_versions_empty_on_404(client):
    r = MagicMock()
    r.status_code = 404
    with patch("tracker.wantlist_client.requests.get", return_value=r):
        ids = client.get_vinyl_versions(master_id=999)
    assert ids == []


def test_get_wantlist_ids_convenience(client):
    page1 = {
        "wants": [{"basic_information": {"id": 111}}],
        "pagination": {"pages": 1, "page": 1, "items": 1},
    }
    with patch("tracker.wantlist_client.requests.get", return_value=_mock_response(page1)):
        ids = get_wantlist_ids(client)
    assert ids == {111}
