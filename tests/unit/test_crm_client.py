from unittest.mock import MagicMock, patch

import requests

from syncer.crm_client import CrmClient, TokenBucket


def _mock_response(status_code, json_body, headers=None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_body
    resp.headers = headers or {}
    if status_code < 400:
        resp.raise_for_status.return_value = None
    else:
        resp.raise_for_status.side_effect = requests.HTTPError(f"{status_code}")
    return resp


@patch("syncer.crm_client.time.sleep", return_value=None)
@patch("syncer.crm_client.requests.request")
@patch("syncer.crm_client.requests.post")
def test_fetch_since_paginates(mock_post, mock_request, mock_sleep):
    mock_post.return_value = _mock_response(200, {"access_token": "tok", "expires_in": 3600})
    mock_request.side_effect = [
        _mock_response(200, {"results": [{"id": "c_1"}], "has_more": True}),
        _mock_response(200, {"results": [{"id": "c_2"}], "has_more": False}),
    ]

    client = CrmClient(base_url="http://mock", client_id="x", client_secret="y")
    records = list(client.fetch_since("contacts", since=None))

    assert [r["id"] for r in records] == ["c_1", "c_2"]
    assert mock_request.call_count == 2


@patch("syncer.crm_client.time.sleep", return_value=None)
@patch("syncer.crm_client.requests.request")
@patch("syncer.crm_client.requests.post")
def test_retries_on_429_then_succeeds(mock_post, mock_request, mock_sleep):
    mock_post.return_value = _mock_response(200, {"access_token": "tok", "expires_in": 3600})
    mock_request.side_effect = [
        _mock_response(429, {"error": "rate_limited"}, headers={"Retry-After": "1"}),
        _mock_response(200, {"results": [], "has_more": False}),
    ]

    client = CrmClient(base_url="http://mock", client_id="x", client_secret="y")
    records = list(client.fetch_since("contacts", since=None))

    assert records == []
    assert mock_request.call_count == 2
    mock_sleep.assert_called()


@patch("syncer.crm_client.time.sleep", return_value=None)
@patch("syncer.crm_client.requests.request")
@patch("syncer.crm_client.requests.post")
def test_gives_up_after_max_retries(mock_post, mock_request, mock_sleep):
    mock_post.return_value = _mock_response(200, {"access_token": "tok", "expires_in": 3600})
    mock_request.return_value = _mock_response(429, {"error": "rate_limited"}, headers={"Retry-After": "1"})

    client = CrmClient(base_url="http://mock", client_id="x", client_secret="y", max_retries=2)
    try:
        list(client.fetch_since("contacts", since=None))
        assert False, "expected an HTTPError"
    except requests.HTTPError:
        pass
    assert mock_request.call_count == 3  # initial attempt + 2 retries


def test_token_bucket_allows_within_limit_without_sleeping():
    bucket = TokenBucket(limit_per_min=5)
    with patch("syncer.crm_client.time.sleep") as mock_sleep:
        for _ in range(5):
            bucket.wait_for_slot()
        mock_sleep.assert_not_called()
