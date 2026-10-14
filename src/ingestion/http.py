import random
import time

import httpx


def get_json(url, params=None, headers=None, timeout=20, retries=3):
    """Fetch one JSON response with bounded exponential backoff."""
    last_error = None
    for attempt in range(retries):
        started = time.perf_counter()
        try:
            with httpx.Client(timeout=httpx.Timeout(timeout), follow_redirects=True) as client:
                response = client.get(url, params=params, headers=headers)
                response.raise_for_status()
                return response.json(), response.status_code, time.perf_counter() - started
        except (httpx.HTTPError, ValueError) as exc:
            last_error = exc
            if attempt + 1 < retries:
                time.sleep(min(8, (2**attempt) + random.random() * 0.25))
    raise RuntimeError(f"JSON request failed after {retries} attempts: {type(last_error).__name__}: {last_error}") from last_error
