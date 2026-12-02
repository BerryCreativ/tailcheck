"""Offline tests for Analyst-tier holder endpoints, Helius RPC key-file wiring, and redaction."""
from __future__ import annotations
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tailcheck import config
from tailcheck.agent import Agent
from tailcheck.narrate import narrate
from tailcheck.transport import Transport, utcnow

BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
FAKE_CG = "cg_test_key_ABCDEF0123456789"
FAKE_RPC = "helius_test_key_XYZ9876543210"


def _clear_env():
    for k in (
        "COINGECKO_API_KEY", "COINGECKO_API_KEY_FILE", "COINGECKO_API_TIER",
        "SOLANA_RPC_URL", "SOLANA_RPC_KEY_FILE", "TAILCHECK_MODE",
        "TAILCHECK_LLM_BASE_URL", "TAILCHECK_LLM_MODEL", "TAILCHECK_LLM_API_KEY",
    ):
        os.environ.pop(k, None)


class FakeTransport(Transport):
    """Replay canned official-shaped responses; never touches the network."""

    def __init__(self, settings, canned):
        super().__init__(settings)
        self.canned = canned  # (kind, request_key) -> body

    def cg_get(self, path):
        body = self.canned.get(("cg", path))
        if body is None:
            return 404, {"error": "no canned response"}, utcnow(), "fixture"
        return 200, body, "2026-12-02T16:00:00Z", "fixture"

    def rpc(self, method, params):
        key = __import__("json").dumps([method, params], sort_keys=True)
        body = self.canned.get(("rpc", key))
        if body is None:
            # Also accept lookup by method only for tests
            body = self.canned.get(("rpc", method))
        if body is None:
            return 404, {"error": "no canned response"}, utcnow(), "fixture"
        return 200, body, "2026-12-02T16:00:00Z", "fixture"


def _holder_payload(top_shares):
    holders = []
    for i, share in enumerate(top_shares, 1):
        holders.append({
            "rank": i,
            "address": "1" * 32 + f"{i:02d}xxxx",
            "label": f"Wallet {i}" if i == 1 else None,
            "amount": "1",
            "percentage": f"{share}",
            "value": "0",
        })
    return {"data": {"id": "solana_x", "type": "top_holder", "attributes": {
        "last_updated_at": "2026-12-02T16:00:00Z", "holders": holders}}}


def _chart_payload(start, end):
    return {"data": {"id": "1", "type": "token_holders_snapshot", "attributes": {
        "token_holders_list": [["2026-11-02T00:00:00.000Z", start], ["2026-12-02T00:00:00.000Z", end]]}},
            "meta": {"token": {"name": "T", "symbol": "T"}}}


def _info_payload():
    return {"data": {"id": "solana_x", "type": "token", "attributes": {
        "name": "Test", "symbol": "TST", "mint_authority": "no", "freeze_authority": "no",
        "holders": {"count": 1000, "distribution_percentage": {"top_10": "12.00"}}}}}


def _token_payload():
    return {"data": {"id": "solana_x", "type": "token", "attributes": {
        "name": "Test", "symbol": "TST", "price_usd": "1.0", "fdv_usd": "1000000",
        "normalized_total_supply": "1000", "volume_usd": {"h24": "10"},
        "total_reserve_in_usd": "100000"}, "relationships": {"top_pools": {"data": []}}}}


def _mint_account(supply="1000000000", decimals=6, mint_auth=None, freeze_auth=None):
    return {"jsonrpc": "2.0", "result": {"value": {
        "owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
        "data": {"parsed": {"info": {
            "mintAuthority": mint_auth, "freezeAuthority": freeze_auth,
            "supply": supply, "decimals": decimals}}}}}}


def _largest(amounts):
    return {"jsonrpc": "2.0", "result": {"value": [{"uiAmount": a} for a in amounts]}}


class AnalystEndpoints(unittest.TestCase):
    def _run(self, canned, tier="pro"):
        s = config.Settings(mode="mock", tier=tier)
        R = Agent(s, FakeTransport(s, canned)).run(BONK)
        narrate(R, s)
        return R

    def test_top_holders_and_chart_become_facts(self):
        canned = {
            ("cg", f"/onchain/networks/solana/tokens/{BONK}?include=top_pools"): _token_payload(),
            ("cg", f"/onchain/networks/solana/tokens/{BONK}/info"): _info_payload(),
            ("cg", f"/onchain/networks/solana/tokens/{BONK}/top_holders?holders=40"): _holder_payload([25.5, 10.0, 5.0]),
            ("cg", f"/onchain/networks/solana/tokens/{BONK}/holders_chart?days=30"): _chart_payload(800, 1000),
            ("rpc", "getAccountInfo"): _mint_account(),
            ("rpc", "getTokenLargestAccounts"): _largest([200, 100, 50]),
        }
        R = self._run(canned)
        self.assertEqual(R.fact("cg_top1_pct").display, "25.50%")
        self.assertEqual(R.fact("cg_top1_label").display, "Wallet 1")
        self.assertEqual(R.fact("cg_holders_top10_pct").display, "40.50%")
        self.assertEqual(R.fact("holders_30d_start").display, "800")
        self.assertEqual(R.fact("holders_30d_end").display, "1,000")
        self.assertEqual(R.fact("holders_30d_chg_pct").display, "25.00%")
        self.assertTrue(any(c == "TOP_HOLDER" for c, _, _ in R.flags))
        self.assertFalse(any(c == "CONCENTRATION" for c, _, _ in R.flags))  # 40.5% < 50; info top10 is 12%
        self.assertTrue(R.fact("chain_top1_pct"))  # 200 / 1000 = 20%
        self.assertTrue(any("largest holder holds 25.50%" in s.lower() for s in R.narrative))
        self.assertTrue(any("800" in s and "1,000" in s for s in R.narrative))
        self.assertFalse(R.dropped, R.dropped)

    def test_concentration_from_top_holders_when_info_lacks_distribution(self):
        info = _info_payload()
        info["data"]["attributes"]["holders"] = {"count": 10}
        canned = {
            ("cg", f"/onchain/networks/solana/tokens/{BONK}?include=top_pools"): _token_payload(),
            ("cg", f"/onchain/networks/solana/tokens/{BONK}/info"): info,
            ("cg", f"/onchain/networks/solana/tokens/{BONK}/top_holders?holders=40"): _holder_payload([30] + [5] * 8),
            ("cg", f"/onchain/networks/solana/tokens/{BONK}/holders_chart?days=30"): _chart_payload(10, 10),
        }
        R = self._run(canned)
        # 30 + 5*8 = 70%
        self.assertTrue(any(c == "CONCENTRATION" for c, _, _ in R.flags))
        self.assertTrue(any(c == "TOP_HOLDER" for c, _, _ in R.flags))

    def test_demo_tier_skips_analyst_endpoints(self):
        canned = {
            ("cg", f"/onchain/networks/solana/tokens/{BONK}?include=top_pools"): _token_payload(),
            ("cg", f"/onchain/networks/solana/tokens/{BONK}/info"): _info_payload(),
        }
        R = self._run(canned, tier="demo")
        self.assertIsNone(R.fact("cg_top1_pct"))
        self.assertFalse(any("token_top_holders" in s for s in R.steps))

    def test_analyst_alias_uses_pro_host_and_header(self):
        _clear_env()
        with tempfile.TemporaryDirectory() as d:
            kf = Path(d) / "cg"
            kf.write_text(FAKE_CG)
            os.environ["COINGECKO_API_KEY_FILE"] = str(kf)
            os.environ["COINGECKO_API_TIER"] = "analyst"
            s = config.from_env("live")
            self.assertEqual(s.tier, "analyst")
            self.assertTrue(s.uses_analyst_endpoints)
            self.assertEqual(s.cg_base, "https://pro-api.coingecko.com/api/v3")
            self.assertEqual(s.cg_headers.get("x-cg-pro-api-key"), FAKE_CG)
            self.assertNotIn("x-cg-demo-api-key", s.cg_headers)
        _clear_env()


class RpcKeyFile(unittest.TestCase):
    def tearDown(self):
        _clear_env()

    def test_builds_helius_url_and_redacts_errors(self):
        _clear_env()
        with tempfile.TemporaryDirectory() as d:
            rf = Path(d) / "rpc"
            rf.write_text(FAKE_RPC + "\n")
            os.environ["SOLANA_RPC_KEY_FILE"] = str(rf)
            s = config.from_env("mock")
            self.assertTrue(s.rpc_url.endswith(FAKE_RPC) or FAKE_RPC in s.rpc_url)
            self.assertTrue(s.rpc_url.startswith("https://mainnet.helius-rpc.com/?api-key="))
            leaked = f"POST {s.rpc_url} failed: api-key={FAKE_RPC}"
            red = s.redact(leaked)
            self.assertNotIn(FAKE_RPC, red)
            self.assertIn("[redacted]", red)
            self.assertNotIn(FAKE_RPC, repr(s))

    def test_explicit_rpc_url_wins(self):
        _clear_env()
        with tempfile.TemporaryDirectory() as d:
            rf = Path(d) / "rpc"
            rf.write_text(FAKE_RPC)
            os.environ["SOLANA_RPC_KEY_FILE"] = str(rf)
            os.environ["SOLANA_RPC_URL"] = "https://example.invalid"
            s = config.from_env("mock")
            self.assertEqual(s.rpc_url, "https://example.invalid")
            self.assertEqual(s.rpc_key, FAKE_RPC)

    def test_transport_redacts_rpc_error_body(self):
        s = config.Settings(mode="live", rpc_url="https://mainnet.helius-rpc.com/?api-key=" + FAKE_RPC, rpc_key=FAKE_RPC)
        t = Transport(s)

        def boom(method, url, headers, data=None):
            return 200, {"jsonrpc": "2.0", "error": {"code": -32000, "message": f"bad {url}"}}

        t._http = boom
        status, body, _, _ = t.rpc("getAccountInfo", [BONK, {"encoding": "jsonParsed"}])
        blob = str(body)
        self.assertNotIn(FAKE_RPC, blob)
        self.assertEqual(status, 502)
        self.assertIn("[redacted]", body.get("error", ""))


class NoLeakInExistingMock(unittest.TestCase):
    def test_mock_still_runs(self):
        _clear_env()
        s = config.from_env("mock")
        R = Agent(s).run(BONK)
        narrate(R, s)
        self.assertTrue(R.facts)
        blob = " ".join(R.steps) + " ".join(e.note for e in R.ledger.items)
        self.assertNotIn("api-key=", blob)


if __name__ == "__main__":
    unittest.main()
