# Superteam Earn submission draft — DO NOT SUBMIT (Kyle submits on Earn)

Track: Long Tail: AI Agents with Coingecko Data
1. Public GitHub repository: https://github.com/BerryCreativ/tailcheck
2. Demo video (≤3 min, link-viewable): <pending, planned ~Dec 11>
3. Project name and one-line pitch:
   TailCheck — paste a Solana mint; an agent pulls Coingecko onchain data, cross-checks it against Solana mainnet,
   and writes a fact memo where every number cites the API call behind it, then watches your list for changes.
4. Role of Coingecko API:
   Coingecko onchain endpoints are the agent's main tools: token overview (price, FDV, volume, liquidity, supply),
   token info (mint/freeze authority, holder distribution, GT score), token pools (deepest pool, pool ages, buys/sells),
   pool OHLCV (30-day range) and pool trades (recent flow). Every value in a memo is tied to a numbered,
   hashed Coingecko response in an evidence ledger, and a verifier removes any sentence whose numbers are not in it.
5. How it uses Solana:
   It reads the mint account directly from Solana mainnet RPC (getAccountInfo jsonParsed; getTokenLargestAccounts)
   and uses that as ground truth to verify Coingecko's mint/freeze-authority and supply data; disagreements become flags.
   Works for SPL Token and Token-2022 mints.
6. Team members' X handles: @Berry_Creativ
7. Feedback (optional): Demo key covered every onchain endpoint we needed; top_holders needs a paid/Analyst key.
