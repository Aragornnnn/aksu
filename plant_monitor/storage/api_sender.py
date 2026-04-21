"""
API Sender Module
=================
Sends JSON sensor payloads to a remote REST API endpoint via HTTP POST.

Features
--------
* Configurable endpoint URL, authentication token, and timeout
* Automatic retry with exponential back-off on transient HTTP errors
* Falls back gracefully when the network is unavailable
* Uses only the Python standard library (urllib) — no third-party deps needed.
  If 'requests' is installed it is preferred for better TLS handling.
"""

import json
import logging
import time
import urllib.error
import urllib.request
from typing import Any, Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
_requests: Any = None
try:
    import requests as _requests  # type: ignore  # noqa: N811
except ImportError:
    pass  # fall back to urllib — that is fine


class APISender:
    """
    Send sensor payloads to a remote HTTP endpoint.

    Parameters
    ----------
    endpoint_url : str
        Full URL, e.g. "https://myserver.com/api/v1/readings"
    auth_token : str, optional
        Bearer token for Authorization header.
    timeout : float
        Request timeout in seconds.
    max_retries : int
        How many times to retry on connection/5xx errors.
    retry_backoff : float
        Base back-off time (seconds); doubles on each retry.
    """

    def __init__(
        self,
        endpoint_url: str,
        auth_token: Optional[str] = None,
        timeout: float = 10.0,
        max_retries: int = 3,
        retry_backoff: float = 2.0,
    ) -> None:
        self.endpoint_url = endpoint_url
        self.auth_token = auth_token
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_backoff = retry_backoff

    # ------------------------------------------------------------------
    def send(self, payload: dict) -> bool:
        """
        POST *payload* as JSON to the configured endpoint.

        Returns
        -------
        bool
            True if the server returned 2xx, False otherwise.
        """
        body = json.dumps(payload, default=str).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"

        delay = self.retry_backoff
        for attempt in range(1, self.max_retries + 1):
            try:
                success = (
                    self._send_requests(body, headers)
                    if _requests is not None
                    else self._send_urllib(body, headers)
                )
                if success:
                    logger.info(
                        "Payload sent to %s (attempt %d).", self.endpoint_url, attempt
                    )
                    return True
            except Exception as exc:
                logger.warning(
                    "API send error (attempt %d/%d): %s",
                    attempt,
                    self.max_retries,
                    exc,
                )

            if attempt < self.max_retries:
                logger.debug("Retrying in %.1f s …", delay)
                time.sleep(delay)
                delay *= 2  # exponential back-off

        logger.error("Failed to send payload after %d attempts.", self.max_retries)
        return False

    # ------------------------------------------------------------------
    def _send_requests(self, body: bytes, headers: dict) -> bool:
        """Send using the 'requests' library."""
        assert _requests is not None
        resp = _requests.post(
            self.endpoint_url,
            data=body,
            headers=headers,
            timeout=self.timeout,
        )
        if resp.status_code >= 400:
            logger.warning(
                "API responded with HTTP %d: %s", resp.status_code, resp.text[:200]
            )
            return False
        return True

    # ------------------------------------------------------------------
    def _send_urllib(self, body: bytes, headers: dict) -> bool:
        """Send using the standard-library urllib (no extra dependencies)."""
        req = urllib.request.Request(
            self.endpoint_url,
            data=body,
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                status: int = resp.status
                if status >= 400:
                    logger.warning("API responded with HTTP %d", status)
                    return False
                return True
        except urllib.error.HTTPError as exc:
            logger.warning("HTTPError %d: %s", exc.code, exc.reason)
            return False
