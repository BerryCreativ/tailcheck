"""Memo text. Default: deterministic template built from facts (always grounded).
Optional: any OpenAI-compatible model (e.g. local Ollama) writes a summary, which then must pass the verifier."""
from __future__ import annotations
import json
import urllib.request

from .verify import filter_text


def template_summary(R) -> list[str]:
    g = R.fact
    out = []
    name = f"{R.name} ({R.symbol})" if R.symbol else R.name or R.mint
    if g("price_usd"):
        f = g("price_usd")
        out.append(f"{name} trades at {f.display} onchain [{f.evidence[0]}].")
    if g("reserve_usd") and g("vol24_usd") and g("reserve_usd").value is not None and g("vol24_usd").value is not None:
        a, b = g("reserve_usd"), g("vol24_usd")
        out.append(f"Liquidity across its pools totals {a.display} and 24h DEX volume is {b.display} [{a.evidence[0]}].")
    if g("top_pool") and g("top_pool_liq"):
        a, b = g("top_pool"), g("top_pool_liq")
        out.append(f"The deepest pool is {a.display}, holding {b.display} [{b.evidence[0]}].")
    if g("chain_mint_authority"):
        a, b = g("chain_mint_authority"), g("chain_freeze_authority")
        ma = "is set" if a.value else "is revoked"
        fa = "is set" if b and b.value else "is revoked"
        out.append(f"On Solana mainnet the mint authority {ma} and the freeze authority {fa} [{a.evidence[0]}].")
    if g("xcheck_mint_auth"):
        f = g("xcheck_mint_auth")
        out.append(("Coingecko's security data agrees with the chain on mint authority" if f.value
                    else "Coingecko's security data DISAGREES with the chain on mint authority")
                   + f" [{f.evidence[0]}] [{f.evidence[1]}].")
    if g("top10_pct"):
        f = g("top10_pct")
        out.append(f"The top 10 holders hold {f.display} of supply [{f.evidence[0]}].")
    elif g("cg_holders_top10_pct"):
        f = g("cg_holders_top10_pct")
        out.append(f"The top 10 wallets hold {f.display} of supply [{f.evidence[0]}].")
    if g("cg_top1_pct"):
        f = g("cg_top1_pct")
        out.append(f"The largest holder holds {f.display} of supply [{f.evidence[0]}].")
    if g("holders_30d_chg_pct") and g("holders_30d_start") and g("holders_30d_end"):
        a, b, c = g("holders_30d_start"), g("holders_30d_end"), g("holders_30d_chg_pct")
        out.append(f"Holder count moved from {a.display} to {b.display} over the 30-day chart, a {c.display} change [{c.evidence[0]}].")
    if g("chain_top1_pct"):
        f = g("chain_top1_pct")
        out.append(f"The largest single token account onchain holds {f.display} of supply [{f.evidence[0]}].")
    if g("d30_from_high"):
        f = g("d30_from_high")
        out.append(f"The latest daily close is {f.display} the period high [{f.evidence[0]}].")
    if g("recent_trades"):
        f = g("recent_trades")
        out.append(f"The last trades in the deepest pool were {f.display} [{f.evidence[0]}].")
    return out


def llm_summary(R, settings) -> str | None:
    if not (settings.llm_base_url and settings.llm_model):
        return None
    facts = [{"label": f.label, "value": f.display, "evidence": f.evidence} for f in R.facts]
    prompt = ("Write 4-6 short sentences summarising these token facts for a reader doing due diligence. "
              "Use ONLY the values given, copied exactly, and end every sentence that has a number with its "
              "evidence tags like [E3]. State facts only: no advice, no predictions, no opinions on price.\n\n"
              + json.dumps(facts, indent=1))
    body = json.dumps({"model": settings.llm_model, "temperature": 0,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    headers = {"content-type": "application/json"}
    if settings.llm_api_key:
        headers["authorization"] = f"Bearer {settings.llm_api_key}"
    try:
        req = urllib.request.Request(settings.llm_base_url.rstrip("/") + "/chat/completions", data=body, headers=headers)
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())["choices"][0]["message"]["content"]
    except Exception as e:  # noqa: BLE001 - narration is optional
        return f"__error__ {type(e).__name__}"


def narrate(R, settings):
    ids = {e.id for e in R.ledger.items}
    text = llm_summary(R, settings)
    if text and not text.startswith("__error__"):
        kept, dropped = filter_text(text, R.facts, ids)
        R.narrative, R.dropped = kept, dropped
        R.steps.append(f"llm_narration -> kept {len(kept)}, dropped {len(dropped)} by verifier")
        if kept:
            return
    elif text:
        R.steps.append(f"llm_narration -> unavailable ({text[10:]}); using template")
    kept, dropped = filter_text(" ".join(template_summary(R)), R.facts, ids)
    R.narrative, R.dropped = kept, R.dropped + dropped
