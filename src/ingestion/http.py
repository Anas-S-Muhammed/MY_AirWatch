from __future__ import annotations

import logging
import random
import re
import time
from typing import Any
from urllib.parse import urlparse

import httpx

from ..settings import (
    DEFAULT_ALLOWED_PROVIDER_HOSTS,
    app_env,
    max_request_wall_clock_seconds,
    max_retries,
    request_timeout_seconds,
)

log = logging.getLogger("my_airwatch.ingestion.http")

USER_AGENT = "MY-AirWatch-Intelligence/1.0 (https://github.com/my-airwatch)"
RETRYABLE_STATUS_CODES = frozenset({429, 502, 503, 504})


class ProviderError(Exception):
    """Base exception for provider communication failures."""

    def __init__(self, message: str, code: str = "provider_error"):
        super().__init__(message)
        self.code = code
        self.message = message


class ProviderNetworkError(ProviderError):
    def __init__(self, message: str = "Network connectivity error"):
        super().__init__(message, code="network_error")


class ProviderTimeoutError(ProviderError):
    def __init__(self, message: str = "Provider request timed out"):
        super().__init__(message, code="timeout")


class ProviderRateLimitError(ProviderError):
    def __init__(self, message: str = "Provider rate limit exceeded", retry_after: float | None = None):
        super().__init__(message, code="rate_limited")
        self.retry_after = retry_after


class ProviderHttpError(ProviderError):
    def __init__(self, status_code: int, message: str | None = None):
        sanitized = message or f"Provider HTTP {status_code}"
        super().__init__(sanitized, code=f"http_{status_code}")
        self.status_code = status_code


class ProviderInvalidUrlError(ProviderError):
    def __init__(self, message: str = "Invalid or disallowed provider URL"):
        super().__init__(message, code="invalid_url")


def sanitize_url(url: str) -> str:
    """Strip credentials and query string for safe logging and diagnostics."""
    try:
        parsed = urlparse(url)
        netloc = parsed.hostname or ""
        if parsed.port:
            netloc += f":{parsed.port}"
        return f"{parsed.scheme}://{netloc}{parsed.path}"
    except Exception:  # noqa: BLE001
        return "invalid-url"


def sanitize_message(msg: str, max_len: int = 250) -> str:
    """Sanitize control characters, potential credentials, and cap length."""
    if not msg:
        return ""
    # Strip common token/key patterns
    cleaned = re.sub(r"(?i)(key|token|secret|password|bearer)[=:\s]+[A-Za-z0-9_\-\.]+", r"\1=[REDACTED]", msg)
    # Strip file paths
    cleaned = re.sub(r"(/[a-zA-Z0-9_\.\-]+)+|[A-Za-z]:\\[a-zA-Z0-9_\.\-\\]+", "[PATH]", cleaned)
    # Strip non-printable / control characters except standard space
    cleaned = "".join(ch if (ch.isprintable() or ch == " ") else " " for ch in cleaned)
    cleaned = " ".join(cleaned.split())
    return cleaned[:max_len]


def validate_request_url(url: str) -> None:
    """Validate URL scheme and host against SSRF and unauthorized destinations."""
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        raise ProviderInvalidUrlError(f"Malformed URL: {sanitize_url(url)}")

    is_prod = app_env() in ("production", "staging")
    if is_prod and parsed.scheme != "https":
        raise ProviderInvalidUrlError("HTTPS is required for provider requests in production")

    if parsed.scheme not in ("https", "http"):
        raise ProviderInvalidUrlError(f"Unsupported scheme: {parsed.scheme}")

    if parsed.username or parsed.password:
        raise ProviderInvalidUrlError("URL credentials are forbidden")

    hostname = (parsed.hostname or "").lower()
    if is_prod:
        if hostname not in ("api.open-meteo.com", "air-quality-api.open-meteo.com"):
            raise ProviderInvalidUrlError(f"Host '{hostname}' not permitted in production")
    else:
        if hostname not in DEFAULT_ALLOWED_PROVIDER_HOSTS:
            raise ProviderInvalidUrlError(f"Host '{hostname}' not in allowed provider list")


def parse_retry_after(header_val: str | None) -> float | None:
    """Parse Retry-After header as integer seconds if possible."""
    if not header_val:
        return None
    try:
        seconds = float(header_val.strip())
        return max(0.5, min(60.0, seconds))
    except (ValueError, TypeError):
        return None


def get_json(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float | None = None,
    retries: int | None = None,
    client: httpx.Client | None = None,
) -> tuple[dict[str, Any], int, float]:
    """Fetch one JSON response with host validation, bounded retries, and error sanitization.

    Returns:
        tuple of (parsed_json_dict, http_status_code, elapsed_seconds)
    """
    validate_request_url(url)

    req_timeout = timeout if timeout is not None else request_timeout_seconds()
    num_retries = retries if retries is not None else max_retries()
    max_wall_clock = max_request_wall_clock_seconds()

    request_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        request_headers.update(headers)

    own_client = False
    if client is None:
        client = httpx.Client(
            timeout=httpx.Timeout(req_timeout),
            follow_redirects=False,  # Disallow arbitrary redirects to prevent SSRF
        )
        own_client = True

    wall_start = time.perf_counter()
    last_error: Exception | None = None

    try:
        for attempt in range(num_retries + 1):
            if (time.perf_counter() - wall_start) > max_wall_clock:
                raise ProviderTimeoutError(
                    f"Overall request wall-clock limit of {max_wall_clock}s exceeded"
                )

            req_start = time.perf_counter()
            try:
                response = client.get(url, params=params, headers=request_headers)
                elapsed = time.perf_counter() - req_start

                status = response.status_code
                if 200 <= status < 300:
                    try:
                        return response.json(), status, elapsed
                    except Exception as json_err:
                        raise ProviderError(
                            "Provider returned non-JSON payload",
                            code="invalid_json",
                        ) from json_err

                # Non-2xx response handling
                if status in RETRYABLE_STATUS_CODES and attempt < num_retries:
                    retry_after = parse_retry_after(response.headers.get("retry-after"))
                    backoff = (
                        retry_after
                        if retry_after is not None
                        else min(8.0, (2**attempt) + random.uniform(0.05, 0.25))
                    )
                    time.sleep(backoff)
                    continue

                if status == 429:
                    raise ProviderRateLimitError(
                        "Provider rate limit exceeded",
                        retry_after=parse_retry_after(response.headers.get("retry-after")),
                    )
                raise ProviderHttpError(
                    status,
                    message=f"Provider HTTP error {status}",
                )

            except (httpx.ConnectError, httpx.NetworkError) as net_err:
                last_error = ProviderNetworkError(f"Network error: {type(net_err).__name__}")
            except (httpx.ConnectTimeout, httpx.ReadTimeout, httpx.TimeoutException):
                last_error = ProviderTimeoutError(f"Request timed out after {req_timeout}s")
            except ProviderError:
                raise
            except Exception as unk_err:  # noqa: BLE001
                last_error = ProviderError(
                    sanitize_message(f"Unexpected request error: {type(unk_err).__name__}"),
                    code="unexpected_error",
                )

            # If not last attempt and error is retryable, back off
            if attempt < num_retries:
                backoff = min(8.0, (2**attempt) + random.uniform(0.05, 0.25))
                time.sleep(backoff)

        if last_error:
            raise last_error
        raise ProviderError("Request failed after retries")
    finally:
        if own_client:
            client.close()
