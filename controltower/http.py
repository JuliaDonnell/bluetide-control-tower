"""Small, safe HTTP helper: timeouts, one retry on transient errors, 429 handling,
and secret redaction so API keys never appear in error messages shown on screen."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

import requests

SECRET_PARAM_NAMES = {"access_key", "api_key", "key", "token", "pass", "password", "user", "client_secret"}
DEFAULT_TIMEOUT = (5, 15)   # connect, read seconds


@dataclass
class HttpResult:
    ok: bool
    status: int | None = None
    text: str = ""
    error: str = ""
    headers: dict = field(default_factory=dict)

    def json(self):
        import json as _json
        return _json.loads(self.text)


def redact(message: str, secrets: list[str] | None = None) -> str:
    msg = str(message)
    for s in secrets or []:
        if s:
            msg = msg.replace(s, "***")
    # hide any query-string secret patterns
    msg = re.sub(r"(?i)(access_key|api_key|key|token|pass|password|user|client_secret)=([^&\s]+)", r"\1=***", msg)
    return msg


def http_get(url: str, params: dict | None = None, headers: dict | None = None,
             timeout=DEFAULT_TIMEOUT, retries: int = 1, session=None, method: str = "GET",
             data: dict | None = None) -> HttpResult:
    sess = session or requests
    def _pairs(obj):
        if not obj:
            return []
        return list(obj.items()) if isinstance(obj, dict) else list(obj)
    secrets = [str(v) for k, v in _pairs(params) + _pairs(data) if str(k).lower() in SECRET_PARAM_NAMES and v]
    attempt = 0
    while True:
        attempt += 1
        try:
            if method == "POST":
                resp = sess.post(url, data=data, headers=headers, timeout=timeout)
            else:
                resp = sess.get(url, params=params, headers=headers, timeout=timeout)
        except requests.exceptions.Timeout:
            err = "Request timed out"
            if attempt <= retries:
                time.sleep(0.5)
                continue
            return HttpResult(False, None, "", err)
        except requests.exceptions.RequestException as e:
            err = redact(f"Connection error: {type(e).__name__}", secrets)
            if attempt <= retries:
                time.sleep(0.5)
                continue
            return HttpResult(False, None, "", err)

        status = resp.status_code
        if status == 429:
            wait = resp.headers.get("Retry-After", "")
            return HttpResult(False, status, "", f"Rate limited by source (HTTP 429). Retry-After: {wait or 'not given'}")
        if status >= 500 and attempt <= retries:
            time.sleep(0.5)
            continue
        if status == 204:
            return HttpResult(False, status, "", "Source returned no content (HTTP 204)")
        if status >= 400:
            return HttpResult(False, status, "", redact(f"HTTP {status} from source", secrets))
        return HttpResult(True, status, resp.text, "", dict(resp.headers))
