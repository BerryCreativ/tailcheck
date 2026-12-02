# TailCheck

**A grounded due-diligence agent for long-tail Solana tokens.** Paste a token mint. TailCheck's agent pulls
Coingecko onchain data, cross-checks it against Solana mainnet itself, and writes a fact memo in which every
number cites the exact API call behind it. Point it at a watchlist and it re-checks on its own and reports what changed.

Built for **Long Tail: a Coingecko API Hackathon on Solana** (AI Agents track), Dec 1–15, 2026. All code is new work from Dec 2, 2026.

> TailCheck states data and facts only. It does not give financial advice, make price predictions or recommend
> any trade. It never signs transactions or touches a wallet. Flags mark where a value crosses a stated policy threshold.

## Quick start (no keys needed)

Requires Python 3.10+ and nothing else (standard library only).

```bash
git clone <repo-url> tailcheck && cd tailcheck
python3 -m tailcheck check BONK              # memo printed + reports/bonk_DezXAZ.{md,json,html}
python3 -m tailcheck watch watchlist.example.txt   # run twice to see the change report
python3 -m tailcheck serve                   # web UI at http://127.0.0.1:8787
python3 -m unittest discover -s tests -v     # tests
```

With no `COINGECKO_API_KEY`, TailCheck runs in **mock mode**: it replays real Coingecko and Solana RPC
responses recorded from the Coingecko API (Demo key) and Solana mainnet on 2026-12-02 (in `fixtures/`, each with its `recorded_at` time and source). The memo says
"mode mock" and every evidence row says "recorded response", so nothing recorded is passed off as live.
Mock mode covers the mints in `watchlist.example.txt` (BONK, JUP and TOY, a pool that was minutes old when recorded).

## Live mode

```bash
cp .env.example .env        # then put your key in .env (never commit it)
# COINGECKO_API_KEY=...      COINGECKO_API_TIER=pro (Analyst/paid) or demo (free Demo key)
python3 -m tailcheck check <any-solana-mint>
```

The key is read only from the environment / `.env` and sent only as the `x-cg-pro-api-key` (or
`x-cg-demo-api-key`) header to Coingecko. It is never logged or written to reports or fixtures.
`--mode public` uses Coingecko's keyless GeckoTerminal endpoints (same onchain data, low rate limit).

## What the agent does

```
mint ──► token_overview ──► token_security_info ──► solana_mint_account ──► cross-check ──► solana_largest_accounts
          (Coingecko)         (Coingecko)            (Solana RPC)          CG vs chain       (Solana RPC)
     ──► token_pools ──► pick deepest pool ──► pool_ohlcv_daily ──► pool_recent_trades ──► [top_holders, Analyst key]
     ──► facts + policy flags ──► memo (template or optional LLM) ──► grounding verifier ──► md / json / html
```

* **Evidence ledger.** Every call becomes `E1, E2, …` with provider, request path, fetch time, source
  (live / recorded) and a SHA-256 of the response. Every fact lists the evidence IDs it came from.
* **Cross-verification.** Coingecko's security data (mint/freeze authority, supply) is checked against the mint
  account on Solana mainnet. Disagreement becomes a `DATA_MISMATCH` / `SUPPLY_MISMATCH` flag.
* **Grounding verifier.** Each summary sentence must cite evidence, and every number in it must appear in a fact
  backed by that evidence. Sentences with advice or prediction language ("you should", "will rise", "price target"…)
  are removed. Removed sentences are listed in the report.
* **Optional LLM narration.** Set `TAILCHECK_LLM_BASE_URL`/`TAILCHECK_LLM_MODEL` to any OpenAI-compatible endpoint
  (a free local model via Ollama works). The model's text goes through the same verifier; if nothing survives,
  the deterministic template is used. No model is needed to run TailCheck.
* **Watch mode.** `watch` re-runs every mint in a file, stores a snapshot in `.tailcheck_state/`, and prints new or
  cleared flags, authority changes, and moves above 10% in liquidity, holders, top-10 share, volume, supply or price.
  Run it from cron for unattended monitoring.

### Policy flags (facts about thresholds, edit in `tailcheck/config.py`)

| Flag | Fires when |
|---|---|
| `MINT_AUTHORITY` / `FREEZE_AUTHORITY` | authority still set on the mint account onchain |
| `DATA_MISMATCH` / `SUPPLY_MISMATCH` | Coingecko and Solana mainnet disagree (supply tolerance 0.5%) |
| `CONCENTRATION` | top-10 holders > 50% |
| `THIN_LIQUIDITY` | deepest pool < $50,000 |
| `YOUNG_MARKET` | oldest listed pool < 7 days |

## How Coingecko API is used

Coingecko onchain data (network `solana`) drives every memo:

| Endpoint | Used for |
|---|---|
| `/onchain/networks/solana/tokens/{mint}?include=top_pools` | price, FDV, market cap, 24h volume, total liquidity, supply |
| `/onchain/networks/solana/tokens/{mint}/info` | mint/freeze authority, holder count & distribution, GT score, honeypot, categories |
| `/onchain/networks/solana/tokens/{mint}/pools` | pool count, deepest pool, pool ages, 24h buys/sells, price change |
| `/onchain/networks/solana/pools/{pool}/ohlcv/day` | 30-day high/low, latest close vs high |
| `/onchain/networks/solana/pools/{pool}/trades` | last trades: buy/sell count, largest trade |
| `/onchain/networks/solana/tokens/{mint}/top_holders` | (Analyst key) holder list |

Data is attributed in every output: "Data provided by CoinGecko", "On-chain data provided by GeckoTerminal".

## How Solana is used

TailCheck reads Solana mainnet directly over JSON-RPC (read-only):
`getAccountInfo` (jsonParsed mint: mint authority, freeze authority, supply, decimals, token program incl.
Token-2022) and `getTokenLargestAccounts` (largest token accounts). These are the ground truth the agent uses to
verify Coingecko's security data. Set `SOLANA_RPC_URL` to use your own RPC.

## Screenshots

_To add before publishing: 2–4 screenshots of the HTML report and watch output in docs/._

Tip: the public Solana RPC rate-limits `getTokenLargestAccounts`; TailCheck records the failure in the ledger and continues. Set `SOLANA_RPC_URL` to any free RPC endpoint for that fact.

## Project layout

```
tailcheck/agent.py      conditional tool plan, facts and flags
tailcheck/tools.py      Coingecko + Solana RPC tools (each call -> ledger)
tailcheck/transport.py  live / public / mock (fixture replay) HTTP
tailcheck/verify.py     grounding verifier
tailcheck/narrate.py    template memo + optional LLM narration
tailcheck/render.py     markdown / json / html with attribution
tailcheck/watch.py      snapshots and change detection
tailcheck/server.py     local web UI
fixtures/               recorded real responses for mock mode
```

## License

MIT © 2026 Berry Creative LLC
