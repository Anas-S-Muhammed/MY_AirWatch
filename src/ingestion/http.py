import time, httpx

def get_json(url, params=None, headers=None, timeout=30, retries=3):
    last = None
    for attempt in range(retries):
        started = time.perf_counter()
        try:
            with httpx.Client(timeout=timeout, follow_redirects=True) as client:
                response = client.get(url, params=params, headers=headers)
                response.raise_for_status()
                return response.json(), response.status_code, time.perf_counter() - started
        except Exception as exc:
            last = exc
            time.sleep(2 ** attempt)
    raise RuntimeError(f"request failed after {retries} attempts: {last}")
