"""Markdown, JSON and HTML renderings of a report, with Coingecko attribution."""
from __future__ import annotations
import html
import json
from dataclasses import asdict

DISCLAIMER = ("TailCheck states data and facts only. It does not give financial advice, make price "
              "predictions or recommend any trade. Flags mark where a value crosses a stated policy threshold.")
ATTR_MD = ("Data provided by [CoinGecko](https://www.coingecko.com/en/api). "
           "On-chain data provided by [GeckoTerminal](https://www.geckoterminal.com). "
           "Onchain state read from Solana mainnet RPC.")
SRC_LABEL = {"fixture": "recorded response (mock mode)", "live": "live", "public": "live (keyless public API)"}

# Official Brand Kit combination marks (light-background color). Min screen width 120px.
LOGO_CG = "docs/brand/CG-Lockup-2.svg"
LOGO_GT = "docs/brand/GT-Lockup.svg"
HREF_CG = "https://www.coingecko.com/en/api?utm_source=tailcheck&utm_medium=referral"
HREF_GT = "https://www.geckoterminal.com?utm_source=tailcheck&utm_medium=referral"


def attr_html(web: bool = False) -> str:
    """HTML footer attribution: official logos, required text, hyperlinks, 120px min width."""
    prefix = "/" if web else "../"
    def row(label: str, href: str, src: str, alt: str, height: int) -> str:
        return (
            f'<div class="attr-row"><span>{html.escape(label)}</span>'
            f'<a href="{html.escape(href, quote=True)}" rel="noopener">'
            f'<img class="attr-logo" src="{prefix}{src}" alt="{html.escape(alt, quote=True)}" '
            f'width="120" height="{height}"></a></div>'
        )
    return (
        '<div class="attr">'
        + row("Data provided by", HREF_CG, LOGO_CG, "CoinGecko", 26)
        + row("On-chain data provided by", HREF_GT, LOGO_GT, "GeckoTerminal", 23)
        + "<p>Onchain state read from Solana mainnet RPC.</p></div>"
    )



def to_json(R) -> dict:
    return {"mint": R.mint, "name": R.name, "symbol": R.symbol, "mode": R.mode, "generated_at": R.generated_at,
            "summary": R.narrative, "flags": [{"code": c, "text": t, "evidence": e} for c, t, e in R.flags],
            "facts": [asdict(f) for f in R.facts], "evidence": R.ledger.to_list(), "agent_trace": R.steps,
            "verifier_dropped": [{"sentence": s, "reason": w} for s, w in R.dropped], "disclaimer": DISCLAIMER}


def to_markdown(R) -> str:
    L = [f"# TailCheck memo: {R.name or R.mint} {('(' + R.symbol + ')') if R.symbol else ''}".rstrip(),
         "", f"Mint `{R.mint}` · generated {R.generated_at} · mode **{R.mode}**", ""]
    if R.mode == "mock":
        L += ["> Mock mode: every number comes from real API responses recorded earlier (dates in the evidence table).", ""]
    L += ["## Summary", ""] + [f"- {s}" for s in R.narrative] + [""]
    L += ["## Flags", ""]
    L += [f"- **{c}** {t} {' '.join('[' + e + ']' for e in ev)}" for c, t, ev in R.flags] or ["- None of the policy thresholds were crossed."]
    L += ["", "## Facts", "", "| Fact | Value | Evidence |", "|---|---|---|"]
    L += [f"| {f.label} | {f.display} | {', '.join(f.evidence)} |" for f in R.facts]
    L += ["", "## Evidence ledger", "", "| ID | Provider | Request | Fetched (UTC) | Source | sha256 |", "|---|---|---|---|---|---|"]
    L += [f"| {e.id} | {e.provider} | `{e.request}` | {e.fetched_at} | {SRC_LABEL.get(e.source, e.source)}{'' if e.ok else ' — ' + e.note} | {e.sha256} |"
          for e in R.ledger.items]
    L += ["", "## Agent trace", ""] + [f"{i + 1}. {s}" for i, s in enumerate(R.steps)]
    if R.dropped:
        L += ["", "## Removed by grounding verifier", ""] + [f"- ~~{s}~~ ({w})" for s, w in R.dropped]
    L += ["", "---", "", DISCLAIMER, "", ATTR_MD, ""]
    return "\n".join(L)


CSS = """body{font:15px/1.5 system-ui,sans-serif;max-width:960px;margin:2rem auto;padding:0 1rem;color:#0d1217}
h1{margin-bottom:.2rem}.sub{color:#64748b}table{border-collapse:collapse;width:100%;margin:.5rem 0 1.5rem}
td,th{border-bottom:1px solid #e2e8f0;padding:.35rem .5rem;text-align:left;vertical-align:top;font-size:14px}
code{font-size:12px;word-break:break-all}.flag{background:#fff7ed;border-left:4px solid #f97316;padding:.4rem .7rem;margin:.3rem 0}
.ok{background:#f0fdf4;border-left:4px solid #4bcc00;padding:.4rem .7rem}.cite{color:#2563eb;text-decoration:none;font-size:12px}
.mock{background:#eff6ff;padding:.5rem .8rem;border-radius:6px}footer{color:#64748b;font-size:13px;margin-top:2rem;background:#fff}
.attr{margin:1.25rem 0 0;font-family:Inter,system-ui,sans-serif}
.attr-row{display:flex;align-items:center;flex-wrap:wrap;gap:16px;margin:16px 0}
.attr-row a{display:inline-block;padding:16px;line-height:0}
.attr-logo{width:120px;min-width:120px;height:auto;display:block;border:0}
form input{width:70%;padding:.5rem}form button{padding:.5rem 1rem}"""


def _cites(text):
    import re
    return re.sub(r"\[(E\d+)\]", r'<a class="cite" href="#\1">[\1]</a>', html.escape(text))


def to_html(R, form: bool = False) -> str:
    e = html.escape
    h = [f"<!doctype html><meta charset=utf-8><title>TailCheck · {e(R.symbol or R.mint)}</title><style>{CSS}</style>"]
    if form:
        h.append('<form action="/check"><input name="mint" placeholder="Solana token mint address" '
                 f'value="{e(R.mint)}"> <button>Check</button></form>')
    h.append(f"<h1>{e(R.name or 'Token')} <span class=sub>{e(R.symbol)}</span></h1>")
    h.append(f"<div class=sub><code>{e(R.mint)}</code> · {e(R.generated_at)} · mode <b>{e(R.mode)}</b></div>")
    if R.mode == "mock":
        h.append("<p class=mock>Mock mode: numbers come from real API responses recorded earlier; see the evidence dates.</p>")
    h.append("<h2>Summary</h2><ul>" + "".join(f"<li>{_cites(s)}</li>" for s in R.narrative) + "</ul>")
    h.append("<h2>Flags</h2>")
    h += [f"<div class=flag><b>{e(c)}</b> {_cites(t + ' ' + ' '.join('[' + x + ']' for x in ev))}</div>" for c, t, ev in R.flags] \
        or ["<div class=ok>None of the policy thresholds were crossed.</div>"]
    h.append("<h2>Facts</h2><table><tr><th>Fact</th><th>Value</th><th>Evidence</th></tr>")
    h += [f"<tr><td>{e(f.label)}</td><td>{e(f.display)}</td><td>{_cites(' '.join('[' + x + ']' for x in f.evidence))}</td></tr>" for f in R.facts]
    h.append("</table><h2>Evidence ledger</h2><table><tr><th>ID</th><th>Provider</th><th>Request</th><th>Fetched (UTC)</th><th>Source</th><th>sha256</th></tr>")
    h += [f"<tr id={x.id}><td>{x.id}</td><td>{e(x.provider)}</td><td><code>{e(x.request)}</code></td><td>{e(x.fetched_at)}</td>"
          f"<td>{e(SRC_LABEL.get(x.source, x.source))}{'' if x.ok else ' — ' + e(x.note)}</td><td><code>{x.sha256}</code></td></tr>" for x in R.ledger.items]
    h.append("</table><h2>Agent trace</h2><ol>" + "".join(f"<li><code>{e(s)}</code></li>" for s in R.steps) + "</ol>")
    if R.dropped:
        h.append("<h2>Removed by grounding verifier</h2><ul>" + "".join(f"<li><s>{e(s)}</s> ({e(w)})</li>" for s, w in R.dropped) + "</ul>")
    h.append(f"<footer><p>{e(DISCLAIMER)}</p>{attr_html(web=form)}</footer>")
    return "\n".join(h)


def dumps(R) -> str:
    return json.dumps(to_json(R), indent=1, default=str)
