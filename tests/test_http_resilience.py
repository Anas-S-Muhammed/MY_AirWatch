from __future__ import annotations

import httpx
import pytest

from src.ingestion.http import (
    ProviderHttpError,
    ProviderInvalidUrlError,
    get_json,
    parse_retry_after,
    sanitize_message,
    sanitize_url,
    validate_request_url,
)


def test_sanitize_url_removes_credentials_and_query():
    raw = "https://user:secret123@api.open-meteo.com/v1/forecast?api_key=SECRET&lat=3.14"
    cleaned = sanitize_url(raw)
    assert "secret123" not in cleaned
    assert "SECRET" not in cleaned
    assert cleaned == "https://api.open-meteo.com/v1/forecast"


def test_sanitize_message_redacts_tokens_and_paths():
    msg = "Error: token=xyz123456 failed at C:\\Users\\secret\\code\\app.py"
    cleaned = sanitize_message(msg)
    assert "xyz123456" not in cleaned
    assert "token=[REDACTED]" in cleaned
    assert "C:\\Users" not in cleaned


def test_validate_request_url_rejects_disallowed_hosts(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(ProviderInvalidUrlError, match="Host 'evil.com' not permitted"):
        validate_request_url("https://evil.com/v1/forecast")


def test_validate_request_url_rejects_plain_http_in_production(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(ProviderInvalidUrlError, match="HTTPS is required"):
        validate_request_url("http://api.open-meteo.com/v1/forecast")


def test_validate_request_url_rejects_credentials():
    with pytest.raises(ProviderInvalidUrlError, match="URL credentials are forbidden"):
        validate_request_url("https://admin:pass@api.open-meteo.com/v1/forecast")


def test_parse_retry_after():
    assert parse_retry_after("15") == 15.0
    assert parse_retry_after("invalid") is None
    assert parse_retry_after(None) is None
    assert parse_retry_after("120") == 60.0  # capped


def test_get_json_does_not_retry_permanent_4xx():
    attempt_count = 0

    def mock_handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempt_count
        attempt_count += 1
        return httpx.Response(404, json={"reason": "Not Found"})

    client = httpx.Client(transport=httpx.MockTransport(mock_handler))
    with pytest.raises(ProviderHttpError) as exc_info:
        get_json(
            "https://api.open-meteo.com/v1/forecast",
            client=client,
            retries=3,
        )
    assert exc_info.value.status_code == 404
    assert attempt_count == 1  # 404 must NOT be retried


def test_get_json_retries_transient_503_and_succeeds():
    attempt_count = 0

    def mock_handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempt_count
        attempt_count += 1
        if attempt_count < 2:
            return httpx.Response(503, json={"reason": "Service Unavailable"})
        return httpx.Response(200, json={"status": "ok"})

    client = httpx.Client(transport=httpx.MockTransport(mock_handler))
    payload, status, _ = get_json(
        "https://api.open-meteo.com/v1/forecast",
        client=client,
        retries=2,
    )
    assert status == 200
    assert payload == {"status": "ok"}
    assert attempt_count == 2
