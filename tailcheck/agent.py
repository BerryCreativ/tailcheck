"""The TailCheck agent: a conditional tool plan that gathers, cross-checks and grounds facts.

The plan is data-driven: later steps depend on what earlier steps returned (e.g. thin liquidity
triggers a recent-trades look-up; a Coingecko/onchain disagreement is raised as its own fact).
Output is facts and threshold flags only. No predictions, no advice, no trading.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .config import Settings
from .evidence import Fact, Ledger
from .tools import Tools
from .transport import Transport

SHORTCUTS = {
    "BONK": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
    "JUP": "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
    "TOY": "GGXcYPgJsv6MdQNx56PUSY1pkBz3u3Y8ca8Qv8gHpump",
}
MINT_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def usd(x):
    if x is None:
        return "n/a"
    if abs(x) >= 1e9:
        return f"${x / 1e9:,.2f}B"
    if abs(x) >= 1e6:
        return f"${x / 1e6:,.2f}M"
    if abs(x) >= 1e3:
        return f"${x:,.0f}"
    if abs(x) >= 1:
        return f"${x:,.2f}"
    if x == 0:
        return "$0"
    import math
    digits = max(2, -int(math.floor(math.log10(abs(x)))) + 2)
    return f"${x:.{digits}f}"


def pct(x):
    return "n/a" if x is None else f"{x:.2f}%"


def _age_days(iso, now):
    try:
        t = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return (now - t).total_seconds() / 86400
    except (AttributeError, ValueError):
        return None


@dataclass
class Report:
    mint: str
    mode: str
    generated_at: str
    name: str = ""
    symbol: str = ""
    facts: list = field(default_factory=list)
    flags: list = field(default_factory=list)     # (code, text, [evidence])
    steps: list = field(default_factory=list)     # agent trace
    ledger: Ledger = field(default_factory=Ledger)
    narrative: list = field(default_factory=list)
    dropped: list = field(default_factory=list)

    def fact(self, key):
        return next((f for f in self.facts if f.key == key), None)


class Agent:
    def __init__(self, settings: Settings, transport: Transport | None = None):
        self.s = settings
        self.transport = transport or Transport(settings)

    def run(self, mint: str) -> Report:
        mint = SHORTCUTS.get(mint.strip().upper(), mint.strip())
        if not MINT_RE.match(mint):
            raise ValueError("Not a Solana mint address (base58, 32-44 chars).")
        now = datetime.now(timezone.utc)
        R = Report(mint=mint, mode=self.s.mode, generated_at=now.replace(microsecond=0).isoformat().replace("+00:00", "Z"))
        T = Tools(self.transport, R.ledger)
        P = self.s.policy

        def add(key, label, value, display, evs):
            R.facts.append(Fact(key, label, value, display, [e.id for e in evs]))

        def step(msg):
            R.steps.append(msg)

        # 1. Overview
        e_tok, tok = T.token(mint)
        step(f"token_overview -> {'ok' if tok else 'failed'} [{e_tok.id}]")
        top_pool_ids = []
        if tok:
            a = tok["data"]["attributes"]
            R.name, R.symbol = a.get("name") or "", a.get("symbol") or ""
            add("price_usd", "Price (USD, onchain)", _f(a.get("price_usd")), usd(_f(a.get("price_usd"))), [e_tok])
            add("fdv_usd", "Fully diluted valuation", _f(a.get("fdv_usd")), usd(_f(a.get("fdv_usd"))), [e_tok])
            if _f(a.get("market_cap_usd")):
                add("mcap_usd", "Market cap", _f(a.get("market_cap_usd")), usd(_f(a.get("market_cap_usd"))), [e_tok])
            vol = _f((a.get("volume_usd") or {}).get("h24"))
            if vol is not None:
                add("vol24_usd", "24h DEX volume", vol, usd(vol), [e_tok])
            res = _f(a.get("total_reserve_in_usd"))
            if res is not None:
                add("reserve_usd", "Total liquidity across pools", res, usd(res), [e_tok])
            cg_supply = _f(a.get("normalized_total_supply"))
            top_pool_ids = [p["id"].split("_", 1)[-1] for p in tok["data"].get("relationships", {}).get("top_pools", {}).get("data", [])]
        else:
            cg_supply = None

        # 2. Security / holders (Coingecko)
        e_info, info = T.token_info(mint)
        step(f"token_security_info -> {'ok' if info else 'failed'} [{e_info.id}]")
        cg_mint_auth = cg_freeze = None
        if info:
            a = info["data"]["attributes"]
            R.name = R.name or a.get("name") or ""
            R.symbol = R.symbol or a.get("symbol") or ""
            cg_mint_auth, cg_freeze = a.get("mint_authority"), a.get("freeze_authority")
            add("cg_mint_authority", "Mint authority (Coingecko)", cg_mint_auth, str(cg_mint_auth), [e_info])
            add("cg_freeze_authority", "Freeze authority (Coingecko)", cg_freeze, str(cg_freeze), [e_info])
            h = a.get("holders") or {}
            if h.get("count") is not None:
                add("holders", "Holder count", h["count"], f"{h['count']:,}", [e_info])
            top10 = _f((h.get("distribution_percentage") or {}).get("top_10"))
            if top10 is not None:
                add("top10_pct", "Share held by top 10 holders", top10, pct(top10), [e_info])
                if top10 > P.max_top10_holder_pct:
                    R.flags.append(("CONCENTRATION", f"Top 10 holders hold {pct(top10)}, above the {P.max_top10_holder_pct:.0f}% policy line.", [e_info.id]))
            if a.get("gt_score") is not None:
                add("gt_score", "GeckoTerminal trust score (0-100)", _f(a["gt_score"]), f"{_f(a['gt_score']):.1f}", [e_info])
            if a.get("is_honeypot") not in (None, "unknown"):
                add("honeypot", "Honeypot check", a["is_honeypot"], str(a["is_honeypot"]), [e_info])
            if a.get("categories"):
                add("categories", "Categories", a["categories"], ", ".join(a["categories"]), [e_info])

        # 3. Ground truth from Solana mainnet
        e_mint, macc = T.mint_account(mint)
        step(f"solana_mint_account -> {'ok' if macc else 'failed'} [{e_mint.id}]")
        chain_supply = None
        parsed = None
        try:
            parsed = macc["value"]["data"]["parsed"]["info"] if macc and macc.get("value") else None
        except (KeyError, TypeError):
            parsed = None
        if parsed:
            ma, fa = parsed.get("mintAuthority"), parsed.get("freezeAuthority")
            add("chain_mint_authority", "Mint authority (onchain)", ma, ma or "none", [e_mint])
            add("chain_freeze_authority", "Freeze authority (onchain)", fa, fa or "none", [e_mint])
            dec = int(parsed.get("decimals", 0))
            chain_supply = int(parsed.get("supply", "0")) / (10 ** dec)
            add("chain_supply", "Total supply (onchain)", chain_supply, f"{chain_supply:,.0f}", [e_mint])
            add("program", "Token program", macc["value"].get("owner"), str(macc["value"].get("owner")), [e_mint])
            if ma:
                R.flags.append(("MINT_AUTHORITY", "Mint authority is still set onchain, so new supply can be minted.", [e_mint.id]))
            if fa:
                R.flags.append(("FREEZE_AUTHORITY", "Freeze authority is set onchain, so token accounts can be frozen.", [e_mint.id]))
            # 4. Cross-check Coingecko vs chain
            if cg_mint_auth in ("yes", "no"):
                agree = (cg_mint_auth == "yes") == bool(ma)
                add("xcheck_mint_auth", "Mint authority: Coingecko vs onchain", agree, "agree" if agree else "DISAGREE", [e_info, e_mint])
                if not agree:
                    R.flags.append(("DATA_MISMATCH", "Coingecko and Solana mainnet disagree on mint authority; onchain value shown above.", [e_info.id, e_mint.id]))
            if cg_supply and chain_supply:
                diff = abs(cg_supply - chain_supply) / chain_supply * 100
                add("xcheck_supply_pct", "Supply difference, Coingecko vs onchain", diff, pct(diff), [e_tok, e_mint])
                if diff > P.supply_mismatch_tolerance_pct:
                    R.flags.append(("SUPPLY_MISMATCH", f"Coingecko supply differs from onchain supply by {pct(diff)}.", [e_tok.id, e_mint.id]))

        e_big, big = T.largest_accounts(mint)
        step(f"solana_largest_accounts -> {'ok' if big else 'failed'} [{e_big.id}]")
        if big and chain_supply:
            amts = sorted((_f(x.get("uiAmount")) or 0 for x in big.get("value", [])), reverse=True)
            if amts:
                add("chain_top1_pct", "Largest single token account (onchain)", amts[0] / chain_supply * 100, pct(amts[0] / chain_supply * 100), [e_big, e_mint])
                t10 = sum(amts[:10]) / chain_supply * 100
                add("chain_top10_acct_pct", "Top 10 token accounts (onchain, incl. pools/exchanges)", t10, pct(t10), [e_big, e_mint])

        # 5. Pools / liquidity
        e_pools, pools = T.token_pools(mint)
        step(f"token_pools -> {'ok' if pools else 'failed'} [{e_pools.id}]")
        top_pool = None
        if pools and pools.get("data"):
            plist = pools["data"]
            add("pool_count", "Pools listed (first page)", len(plist), str(len(plist)), [e_pools])
            plist = sorted(plist, key=lambda p: _f(p["attributes"].get("reserve_in_usd")) or 0, reverse=True)
            top_pool = plist[0]
            ta = top_pool["attributes"]
            liq = _f(ta.get("reserve_in_usd"))
            dex = top_pool.get("relationships", {}).get("dex", {}).get("data", {}).get("id", "?")
            add("top_pool", "Deepest pool", f"{ta.get('name')} on {dex}", f"{ta.get('name')} on {dex}", [e_pools])
            add("top_pool_liq", "Deepest pool liquidity", liq, usd(liq), [e_pools])
            # Ages are measured at fetch time, so recorded (mock) data stays accurate as days pass.
            as_of = datetime.fromisoformat(e_pools.fetched_at.replace("Z", "+00:00"))
            ages = [d for d in (_age_days(p["attributes"].get("pool_created_at"), as_of) for p in plist) if d is not None]
            age_top = _age_days(ta.get("pool_created_at"), as_of)
            if age_top is not None:
                add("top_pool_age_d", "Deepest pool age at fetch (days)", age_top, f"{age_top:.1f}" if age_top < 10 else f"{age_top:.0f}", [e_pools])
            if ages:
                add("oldest_pool_age_d", "Oldest listed pool age at fetch (days)", max(ages), f"{max(ages):.1f}" if max(ages) < 10 else f"{max(ages):.0f}", [e_pools])
            ch = _f((ta.get("price_change_percentage") or {}).get("h24"))
            add("top_pool_chg24", "24h price change in deepest pool", ch, pct(ch), [e_pools])
            tx = (ta.get("transactions") or {}).get("h24") or {}
            if tx:
                add("top_pool_tx24", "24h buys / sells in deepest pool", (tx.get("buys"), tx.get("sells")),
                    f"{tx.get('buys', 0):,} buys / {tx.get('sells', 0):,} sells", [e_pools])
            if liq is not None and liq < P.min_top_pool_liquidity_usd:
                R.flags.append(("THIN_LIQUIDITY", f"Deepest pool holds {usd(liq)}, under the {usd(P.min_top_pool_liquidity_usd)} policy line.", [e_pools.id]))
            if ages and max(ages) < P.min_pool_age_days:
                R.flags.append(("YOUNG_MARKET", f"Oldest listed pool was {max(ages):.1f} days old, under the {P.min_pool_age_days:.0f}-day policy line.", [e_pools.id]))
        elif top_pool_ids:
            step("no pool list; falling back to overview top_pools ids")

        # 6. History + flow for the deepest pool (conditional on having one)
        if top_pool is not None:
            pid = top_pool["attributes"]["address"]
            e_ohlc, ohlc = T.pool_ohlcv_day(pid)
            step(f"pool_ohlcv_daily({pid[:6]}...) -> {'ok' if ohlc else 'failed'} [{e_ohlc.id}]")
            if ohlc:
                rows = ohlc["data"]["attributes"].get("ohlcv_list") or []
                if len(rows) >= 2:
                    hi = max(r[2] for r in rows)
                    lo = min(r[3] for r in rows)
                    last = rows[0][4]
                    add("d30_high", f"{len(rows)}-day high (deepest pool)", hi, usd(hi), [e_ohlc])
                    add("d30_low", f"{len(rows)}-day low (deepest pool)", lo, usd(lo), [e_ohlc])
                    dd = (hi - last) / hi * 100 if hi else None
                    add("d30_from_high", f"Latest close vs {len(rows)}-day high", dd, f"{pct(dd)} below", [e_ohlc])
            # Thin or young market -> look at actual recent trades too
            thin = any(c in ("THIN_LIQUIDITY", "YOUNG_MARKET") for c, _, _ in R.flags)
            e_tr, tr = T.pool_trades(pid)
            step(f"pool_recent_trades -> {'ok' if tr else 'failed'} [{e_tr.id}]" + (" (thin/young market: trade flow included in memo)" if thin else ""))
            if tr and tr.get("data"):
                kinds = [t["attributes"].get("kind") for t in tr["data"]]
                b, s_ = kinds.count("buy"), kinds.count("sell")
                vols = [(_f(t["attributes"].get("volume_in_usd")) or 0) for t in tr["data"]]
                add("recent_trades", f"Last {len(kinds)} trades in deepest pool", (b, s_), f"{b} buys / {s_} sells", [e_tr])
                if vols:
                    add("largest_recent_trade", "Largest of those trades", max(vols), usd(max(vols)), [e_tr])

        # 7. Analyst+ holder endpoints (official paths; not on the Demo API)
        if self.s.uses_analyst_endpoints:
            e_h, hold = T.top_holders(mint)
            step(f"token_top_holders -> {'ok' if hold else 'unavailable'} [{e_h.id}]")
            if hold:
                holders = ((hold.get("data") or {}).get("attributes") or {}).get("holders") or []
                ranked = []
                for h in holders:
                    share = _f(h.get("percentage"))
                    if share is not None:
                        ranked.append((share, h))
                ranked.sort(key=lambda x: -x[0])
                if ranked:
                    p1, h1 = ranked[0]
                    label = h1.get("label") or "unlabeled"
                    add("cg_top1_pct", "Largest holder share (Coingecko top holders)", p1, pct(p1), [e_h])
                    add("cg_top1_label", "Largest holder label (Coingecko)", label, str(label), [e_h])
                    top10 = sum(share for share, _ in ranked[:10])
                    add("cg_holders_top10_pct", "Share held by top 10 wallets (Coingecko top holders)", top10, pct(top10), [e_h])
                    if p1 > P.max_top1_holder_pct:
                        R.flags.append(("TOP_HOLDER", f"The largest holder holds {pct(p1)}, above the {P.max_top1_holder_pct:.0f}% policy line.", [e_h.id]))
                    if top10 > P.max_top10_holder_pct and not any(c == "CONCENTRATION" for c, _, _ in R.flags):
                        R.flags.append(("CONCENTRATION", f"Top 10 holders hold {pct(top10)}, above the {P.max_top10_holder_pct:.0f}% policy line.", [e_h.id]))

            e_hc, chart = T.holders_chart(mint)
            step(f"token_holders_chart -> {'ok' if chart else 'unavailable'} [{e_hc.id}]")
            if chart:
                rows = ((chart.get("data") or {}).get("attributes") or {}).get("token_holders_list") or []
                counts = []
                for row in rows:
                    if isinstance(row, (list, tuple)) and len(row) >= 2:
                        n = _f(row[1])
                        if n is not None:
                            counts.append(n)
                if counts:
                    first, last = counts[0], counts[-1]
                    add("holders_30d_start", "Holder count, start of 30-day chart", first, f"{int(first):,}", [e_hc])
                    add("holders_30d_end", "Holder count, end of 30-day chart", last, f"{int(last):,}", [e_hc])
                    if first:
                        chg = (last - first) / first * 100
                        add("holders_30d_chg_pct", "Holder-count change over the 30-day chart", chg, pct(chg), [e_hc])
        return R
