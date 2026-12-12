"""Non-blocking HTTP client used by the PyGame event loop."""

from __future__ import annotations

import itertools
import os
import queue
import threading

import requests
from dotenv import load_dotenv

from backend.app.core.config import ROOT

load_dotenv(ROOT / ".env", override=False)
API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")


class ApiClient:
    def __init__(self, base_url: str = API_BASE) -> None:
        self.base_url = base_url.rstrip("/")
        self._counter = itertools.count(1)
        self._results: queue.Queue = queue.Queue()
        self.pending: set[int] = set()

    def request(self, method: str, path: str, payload: dict | None = None) -> int:
        request_id = next(self._counter)
        self.pending.add(request_id)

        def work():
            try:
                response = requests.request(method, self.base_url + path, json=payload, timeout=(3.0, 30.0))
                try:
                    body = response.json()
                except ValueError:
                    body = {"detail": response.text[:1000]}
                if response.status_code >= 400:
                    raise RuntimeError(body.get("detail", f"HTTP {response.status_code}"))
                self._results.put((request_id, body, None))
            except Exception as exc:
                self._results.put((request_id, None, str(exc)))

        threading.Thread(target=work, daemon=True).start()
        return request_id

    def poll(self) -> list[tuple[int, dict | None, str | None]]:
        responses = []
        while True:
            try:
                result = self._results.get_nowait()
            except queue.Empty:
                break
            self.pending.discard(result[0])
            responses.append(result)
        return responses
