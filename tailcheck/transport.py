"""HTTP + fixture transport. Mock mode replays recorded real responses; live/public modes call the network."""
from __future__ import annotations
import hashlib
import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .config import Settings, FIXTURES_DIR


def utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def fixture_name(kind: str, key: str) -> str:
    return f"{kind}_{hashlib.sha1(key.encode()).hexdigest()[:16]}.json"


def gt_path(cg_path: str) -> str:
    """Map a Coingecko /onchain path to the keyless GeckoTerminal v2 path (same JSON:API schema)."""
    return cg_path[len("/onchain"):] if cg_path.startswith("/onchain") else cg_path


class FixtureMissing(Exception):
    pass


class Transport:
    def __init__(self, settings: Settings, fixtures_dir: Path = FIXTURES_DIR, record: bool = False):
        self.s = settings
        self.dir = fixtures_dir
        self.record = record
        self._last_public = 0.0

    # ---------- Coingecko ----------
    def cg_get(self, path: str) -> tuple[int, object, str, str]:
        """Returns (status, body, fetched_at, source)."""
        if self.s.mode == "mock":
            return self._replay("cg", path)
        if self.s.mode == "public":
            # GeckoTerminal public API allows ~30 calls/min; stay under it.
            wait = 2.2 - (time.time() - self._last_public)
            if wait > 0:
                time.sleep(wait)
            self._last_public = time.time()
            url = self.s.cg_base + gt_path(path)
        else:
            url = self.s.cg_base + path
        status, body = self._http("GET", url, headers=self.s.cg_headers)
        fetched = utcnow()
        if self.record and status == 200:
            self._save("cg", path, body, fetched, self.s.mode)
        return status, body, fetched, self.s.mode

    # ---------- Solana RPC ----------
    def rpc(self, method: str, params: list) -> tuple[int, object, str, str]:
        key = json.dumps([method, params], sort_keys=True)
        if self.s.mode == "mock":
            return self._replay("rpc", key)
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        for attempt in range(3):
            status, body = self._http("POST", self.s.rpc_url, headers={"content-type": "application/json"},
                                      data=json.dumps(payload).encode())
            err = body.get("error") if isinstance(body, dict) else None
            if err and isinstance(err, dict) and err.get("code") == 429 and attempt < 2:
                time.sleep(2.5 * (attempt + 1))   # public RPC limits heavy calls per IP
                continue
            break
        fetched = utcnow()
        if isinstance(body, dict) and "error" in body:
            status = 502
            msg = body["error"].get("message", "") if isinstance(body["error"], dict) else str(body["error"])
            body = {"error": self.s.redact(msg[:120])}
        if self.record and status == 200:
            self._save("rpc", key, body, fetched, "live")
        return status, body, fetched, "live"

    # ---------- internals ----------
    def _http(self, method, url, headers, data=None):
        # Build the request, but never include the URL or headers in returned errors
        # (the RPC URL may contain an api-key query parameter).
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=20) as r:
                    return r.status, json.loads(r.read().decode())
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt < 2:
                    time.sleep(3 * (attempt + 1))
                    continue
                try:
                    raw = e.read().decode() or "{}"
                    parsed = json.loads(raw)
                except ValueError:
                    return e.code, {"error": str(e.code)}
                return e.code, self._redact_obj(parsed)
            except (urllib.error.URLError, TimeoutError, ValueError) as e:
                if attempt < 2:
                    time.sleep(1.5)
                    continue
                return 599, {"error": f"network: {type(e).__name__}"}
        return 599, {"error": "retries exhausted"}

    def _redact_obj(self, obj):
        if isinstance(obj, dict):
            return {k: self._redact_obj(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self._redact_obj(v) for v in obj]
        if isinstance(obj, str):
            return self.s.redact(obj)
        return obj

    def _save(self, kind, key, body, fetched, source):
        self.dir.mkdir(parents=True, exist_ok=True)
        rec = {"kind": kind, "request": key, "recorded_at": fetched,
               "recorded_from": {"live": (f"Coingecko API ({self.s.tier} key, {self.s.cg_base})" if kind == "cg" else "Solana mainnet RPC"),
                                 "public": "GeckoTerminal public API v2 (Coingecko onchain data, keyless)"}.get(source, source),
               "body": body}
        (self.dir / fixture_name(kind, key)).write_text(json.dumps(rec, indent=1))

    def _replay(self, kind, key):
        f = self.dir / fixture_name(kind, key)
        if not f.exists():
            return 404, {"error": "no recorded response for this request in mock mode"}, utcnow(), "fixture"
        rec = json.loads(f.read_text())
        return 200, rec["body"], rec["recorded_at"], "fixture"
