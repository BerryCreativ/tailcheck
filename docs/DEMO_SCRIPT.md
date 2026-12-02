# 3-minute demo script (draft)

0:00 Problem: long-tail Solana tokens appear by the thousand each day; checking one means 6 tabs and numbers you can't trace.
0:20 `python3 -m tailcheck check JUP` — show the memo: summary sentences each ending in [E#].
0:50 Click an [E#] in the HTML report → evidence row: endpoint, fetch time, sha256. "Every number has a receipt."
1:15 Cross-check: Coingecko says mint authority "no"; Solana mainnet getAccountInfo agrees → "agree". Explain mismatch flag.
1:30 Analyst holder data (pro/analyst key): top-holders list (official `/top_holders?holders=40`) and 30-day holder-count chart (`/holders_chart?days=30`). Point at `TOP_HOLDER` if the largest wallet is above 20%, and `CONCENTRATION` if the top 10 are above 50%.
1:45 Onchain top accounts via Helius (or any key-backed RPC): `getTokenLargestAccounts` now lands in the memo as the largest token-account share. Public RPC often rate-limits this call; the ledger records a failure and the rest of the memo still runs.
1:55 Young token (TOY): `THIN_LIQUIDITY` + `YOUNG_MARKET` flags, recent trade flow pulled in.
2:15 Grounding verifier: run with an LLM that invents a number / gives advice → sentence removed, shown in report.
2:35 `watch watchlist.example.txt` run twice → change report (new flags, authority changes, >10% moves in liquidity, holders, top-holder share). Cron it.
2:50 Facts only, no advice, no signing. Data by CoinGecko. Runs with no key from the README.
