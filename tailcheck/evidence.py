"""Evidence ledger: every external call becomes a numbered, hash-stamped record that facts cite."""
from __future__ import annotations
import hashlib
import json
from dataclasses import dataclass, asdict, field


@dataclass
class Evidence:
    id: str
    tool: str
    provider: str          # "Coingecko API" | "Solana RPC"
    request: str           # path or RPC method+params (never contains keys)
    fetched_at: str        # ISO-8601 UTC
    source: str            # live | public | fixture
    ok: bool
    sha256: str
    note: str = ""


@dataclass
class Fact:
    key: str
    label: str
    value: object
    display: str
    evidence: list = field(default_factory=list)


class Ledger:
    def __init__(self) -> None:
        self.items: list[Evidence] = []
        self.bodies: dict[str, object] = {}

    def add(self, tool: str, provider: str, request: str, fetched_at: str, source: str,
            ok: bool, body: object, note: str = "") -> Evidence:
        raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
        ev = Evidence(id=f"E{len(self.items) + 1}", tool=tool, provider=provider, request=request,
                      fetched_at=fetched_at, source=source, ok=ok,
                      sha256=hashlib.sha256(raw).hexdigest()[:16], note=note)
        self.items.append(ev)
        self.bodies[ev.id] = body
        return ev

    def to_list(self) -> list[dict]:
        return [asdict(e) for e in self.items]
