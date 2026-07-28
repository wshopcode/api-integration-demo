import logging
import time
from typing import Iterator, Optional

import requests

logger = logging.getLogger(__name__)


class TokenBucket:
    """Proactive client-side limiter: tracks a rolling per-minute request
    count and sleeps before the *next* request if it would push over the
    configured limit, so the client stays well within the CRM's cap
    without unnecessary slowdowns in the common case. The server-side 429
    + backoff in CrmClient is the safety net for whatever this doesn't
    catch (e.g. the limit being lowered mid-run, or other traffic sharing
    the same CRM account)."""

    def __init__(self, limit_per_min: int):
        self.limit_per_min = limit_per_min
        self._timestamps: list[float] = []

    def wait_for_slot(self) -> None:
        now = time.monotonic()
        self._timestamps = [t for t in self._timestamps if now - t < 60]
        if len(self._timestamps) >= self.limit_per_min:
            sleep_for = 60 - (now - self._timestamps[0]) + 0.05
            if sleep_for > 0:
                logger.info("Approaching CRM rate limit, pausing %.2fs", sleep_for)
                time.sleep(sleep_for)
            now = time.monotonic()
            self._timestamps = [t for t in self._timestamps if now - t < 60]
        self._timestamps.append(now)


class CrmClient:
    """Thin wrapper around the mock CRM's REST API: OAuth2 client-credentials
    auth, pagination, and exponential backoff on 429s / transient network
    errors."""

    def __init__(self, base_url: str, client_id: str, client_secret: str,
                 rate_limit_per_min: int = 1000, max_retries: int = 5, page_size: int = 100):
        self.base_url = base_url.rstrip("/")
        self.client_id = client_id
        self.client_secret = client_secret
        self.max_retries = max_retries
        self.page_size = page_size
        self._bucket = TokenBucket(rate_limit_per_min)
        self._token: Optional[str] = None
        self._token_expiry = 0.0
        self.request_count = 0

    def _get_token(self) -> str:
        if self._token and time.time() < self._token_expiry - 30:
            return self._token
        resp = requests.post(f"{self.base_url}/oauth/token", data={
            "grant_type": "client_credentials",
            "client_id": self.client_id,
            "client_secret": self.client_secret,
        }, timeout=10)
        resp.raise_for_status()
        body = resp.json()
        self._token = body["access_token"]
        self._token_expiry = time.time() + body["expires_in"]
        return self._token

    def _request_with_retry(self, method: str, path: str, **kwargs) -> requests.Response:
        attempt = 0
        while True:
            self._bucket.wait_for_slot()
            headers = {"Authorization": f"Bearer {self._get_token()}"}
            try:
                self.request_count += 1
                resp = requests.request(method, f"{self.base_url}{path}", headers=headers, timeout=10, **kwargs)
            except requests.RequestException as exc:
                attempt += 1
                if attempt > self.max_retries:
                    raise
                backoff = min(2 ** attempt, 30)
                logger.warning("Network error (%s), retrying in %.1fs (attempt %d/%d)",
                                exc, backoff, attempt, self.max_retries)
                time.sleep(backoff)
                continue

            if resp.status_code == 429:
                attempt += 1
                if attempt > self.max_retries:
                    resp.raise_for_status()
                retry_after = float(resp.headers.get("Retry-After", 2 ** attempt))
                backoff = min(max(retry_after, 2 ** attempt * 0.5), 30)
                logger.warning("Rate limited (429), retrying in %.1fs (attempt %d/%d)",
                                backoff, attempt, self.max_retries)
                time.sleep(backoff)
                continue

            resp.raise_for_status()
            return resp

    def fetch_since(self, object_type: str, since: Optional[str]) -> Iterator[dict]:
        """Yields every record of object_type modified after `since`
        (fetches all records when `since` is None), transparently
        paginating through the CRM's page/has_more response shape."""
        page = 1
        while True:
            resp = self._request_with_retry("GET", f"/{object_type}", params={
                "since": since,
                "page": page,
                "page_size": self.page_size,
            })
            body = resp.json()
            for record in body["results"]:
                yield record
            if not body.get("has_more"):
                return
            page += 1
