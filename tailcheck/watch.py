"""Watch mode: re-run the agent over a watchlist and report what changed since the last run."""
from __future__ import annotations
import json
from pathlib import Path

WATCH_KEYS_BOOL = ("chain_mint_authority", "chain_freeze_authority", "xcheck_mint_auth", "cg_mint_authority")
WATCH_KEYS_NUM = ("top_pool_liq", "reserve_usd", "top10_pct", "cg_holders_top10_pct", "cg_top1_pct", "holders", "holders_30d_end", "vol24_usd", "chain_supply", "price_usd", "chain_top1_pct", "chain_top10_acct_pct")


def snapshot(R) -> dict:
    return {"generated_at": R.generated_at, "flags": sorted(c for c, _, _ in R.flags),
            "facts": {f.key: {"value": f.value, "display": f.display, "evidence": f.evidence} for f in R.facts}}


def diff(prev: dict | None, cur: dict, change_pct: float) -> list[str]:
    if not prev:
        return ["first run: baseline saved"]
    out = []
    for c in sorted(set(cur["flags"]) - set(prev["flags"])):
        out.append(f"NEW FLAG {c}")
    for c in sorted(set(prev["flags"]) - set(cur["flags"])):
        out.append(f"flag cleared {c}")
    pf, cf = prev["facts"], cur["facts"]
    for k in WATCH_KEYS_BOOL:
        if k in pf and k in cf and pf[k]["value"] != cf[k]["value"]:
            out.append(f"{k}: {pf[k]['display']} -> {cf[k]['display']} [{', '.join(cf[k]['evidence'])}]")
    for k in WATCH_KEYS_NUM:
        try:
            a, b = float(pf[k]["value"]), float(cf[k]["value"])
        except (KeyError, TypeError, ValueError):
            continue
        if a and abs(b - a) / abs(a) * 100 >= change_pct:
            out.append(f"{k}: {pf[k]['display']} -> {cf[k]['display']} ({(b - a) / abs(a) * 100:+.1f}%) [{', '.join(cf[k]['evidence'])}]")
    return out or ["no material change"]


def load(state_dir: Path, mint: str):
    f = state_dir / f"{mint}.json"
    return json.loads(f.read_text()) if f.exists() else None


def save(state_dir: Path, mint: str, snap: dict):
    state_dir.mkdir(parents=True, exist_ok=True)
    (state_dir / f"{mint}.json").write_text(json.dumps(snap, indent=1, default=str))
