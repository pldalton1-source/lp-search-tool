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


# ---------------------------------------------------------------------------
# Tests for get_wantlist_wants()
# ---------------------------------------------------------------------------

def _make_want(release_id, title, artist, year=1970, label="Blue Note", thumb="http://t.jpg"):
    return {
        "basic_information": {
            "id": release_id,
            "title": title,
            "artists": [{"name": artist}],
            "year": year,
            "labels": [{"name": label}],
            "thumb": thumb,
        }
    }


@patch("tracker.wantlist_client._get_with_retry")
def test_returns_list_of_dicts(mock_get, client):
    mock_get.return_value = _mock_response({
        "wants": [_make_want(101, "Kind of Blue", "Miles Davis", year=1959, label="Columbia")],
        "pagination": {"pages": 1, "page": 1},
    })
    result = client.get_wantlist_wants()
    assert isinstance(result, list)
    assert len(result) == 1


@patch("tracker.wantlist_client._get_with_retry")
def test_extracts_release_id(mock_get, client):
    mock_get.return_value = _mock_response({
        "wants": [_make_want(101, "Kind of Blue", "Miles Davis")],
        "pagination": {"pages": 1, "page": 1},
    })
    result = client.get_wantlist_wants()
    assert result[0]["release_id"] == 101


@patch("tracker.wantlist_client._get_with_retry")
def test_extracts_title_and_artist(mock_get, client):
    mock_get.return_value = _mock_response({
        "wants": [_make_want(101, "Kind of Blue", "Miles Davis")],
        "pagination": {"pages": 1, "page": 1},
    })
    result = client.get_wantlist_wants()
    assert result[0]["title"] == "Kind of Blue"
    assert result[0]["artist"] == "Miles Davis"


@patch("tracker.wantlist_client._get_with_retry")
def test_extracts_year_label_thumb(mock_get, client):
    mock_get.return_value = _mock_response({
        "wants": [_make_want(101, "Kind of Blue", "Miles Davis", year=1959, label="Columbia", thumb="http://x.jpg")],
        "pagination": {"pages": 1, "page": 1},
    })
    result = client.get_wantlist_wants()
    assert result[0]["year"] == 1959
    assert result[0]["label"] == "Columbia"
    assert result[0]["thumb"] == "http://x.jpg"


@patch("tracker.wantlist_client._get_with_retry")
def test_handles_missing_optional_fields(mock_get, client):
    mock_get.return_value = _mock_response({
        "wants": [{"basic_information": {"id": 999, "title": "Unknown", "artists": []}}],
        "pagination": {"pages": 1, "page": 1},
    })
    result = client.get_wantlist_wants()
    assert result[0]["release_id"] == 999
    assert result[0]["year"] is None
    assert result[0]["label"] is None
    assert result[0]["artist"] is None


@patch("tracker.wantlist_client._get_with_retry")
def test_paginates_all_pages(mock_get, client):
    mock_get.side_effect = [
        _mock_response({
            "wants": [_make_want(1, "A", "A")],
            "pagination": {"pages": 2, "page": 1},
        }),
        _mock_response({
            "wants": [_make_want(2, "B", "B")],
            "pagination": {"pages": 2, "page": 2},
        }),
    ]
    result = client.get_wantlist_wants()
    assert len(result) == 2
    assert {r["release_id"] for r in result} == {1, 2}


@patch("tracker.wantlist_client._get_with_retry")
def test_skips_want_with_no_basic_information(mock_get, client):
    mock_get.return_value = _mock_response({
        "wants": [
            {"basic_information": None},
            _make_want(101, "Kind of Blue", "Miles Davis"),
        ],
        "pagination": {"pages": 1, "page": 1},
    })
    result = client.get_wantlist_wants()
    assert len(result) == 1
    assert result[0]["release_id"] == 101


@patch("tracker.wantlist_client._get_with_retry")
def test_returns_empty_list_on_404(mock_get, client):
    r = MagicMock()
    r.status_code = 404
    mock_get.return_value = r
    result = client.get_wantlist_wants()
    assert result == []
