"""Agent tools. Each tool makes one call, records it in the ledger, and returns (evidence, body or None)."""
from __future__ import annotations
from .evidence import Ledger
from .transport import Transport

NET = "solana"


class Tools:
    def __init__(self, transport: Transport, ledger: Ledger):
        self.t = transport
        self.L = ledger

    def _cg(self, tool, path, note=""):
        status, body, at, src = self.t.cg_get(path)
        ok = status == 200 and isinstance(body, dict) and "data" in body
        ev = self.L.add(tool, "Coingecko API", path, at, src, ok, body if ok else {"status": status},
                        note or ("" if ok else f"HTTP {status}"))
        return ev, (body if ok else None)

    def _rpc(self, tool, method, params):
        status, body, at, src = self.t.rpc(method, params)
        ok = status == 200 and isinstance(body, dict) and "result" in body
        ev = self.L.add(tool, "Solana RPC", f"{method} {params[0]}", at, src, ok,
                        body.get("result") if ok else {"status": status},
                        "" if ok else f"status {status} {(body or {}).get('error', '') if isinstance(body, dict) else ''}".strip())
        return ev, (body["result"] if ok else None)

    # --- Coingecko onchain ---
    def token(self, mint):
        return self._cg("token_overview", f"/onchain/networks/{NET}/tokens/{mint}?include=top_pools")

    def token_info(self, mint):
        return self._cg("token_security_info", f"/onchain/networks/{NET}/tokens/{mint}/info")

    def token_pools(self, mint):
        return self._cg("token_pools", f"/onchain/networks/{NET}/tokens/{mint}/pools?page=1")

    def pool_ohlcv_day(self, pool, limit=30):
        return self._cg("pool_ohlcv_daily", f"/onchain/networks/{NET}/pools/{pool}/ohlcv/day?limit={limit}")

    def pool_trades(self, pool):
        return self._cg("pool_recent_trades", f"/onchain/networks/{NET}/pools/{pool}/trades")

    def top_holders(self, mint):
        return self._cg("token_top_holders", f"/onchain/networks/{NET}/tokens/{mint}/top_holders")

    # --- Solana mainnet ---
    def mint_account(self, mint):
        return self._rpc("solana_mint_account", "getAccountInfo", [mint, {"encoding": "jsonParsed"}])

    def largest_accounts(self, mint):
        return self._rpc("solana_largest_accounts", "getTokenLargestAccounts", [mint])
