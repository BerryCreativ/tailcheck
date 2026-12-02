import os
import tempfile
import unittest
from pathlib import Path

from tailcheck import config, render, watch
from tailcheck.agent import Agent, usd
from tailcheck.evidence import Fact
from tailcheck.narrate import narrate
from tailcheck.transport import Transport
from tailcheck.verify import check_sentence

BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"


def mock_settings():
    os.environ.pop("COINGECKO_API_KEY", None)
    os.environ.pop("COINGECKO_API_KEY_FILE", None)
    os.environ.pop("SOLANA_RPC_KEY_FILE", None)
    os.environ.pop("SOLANA_RPC_URL", None)
    os.environ.pop("COINGECKO_API_TIER", None)
    return config.from_env("mock")


class MockRun(unittest.TestCase):
    def test_mock_mode_without_key(self):
        s = mock_settings()
        self.assertEqual(s.mode, "mock")
        R = Agent(s).run(BONK)
        narrate(R, s)
        self.assertTrue(R.facts, "mock mode should produce facts from fixtures")
        self.assertTrue(all(e.source == "fixture" for e in R.ledger.items))
        ids = {e.id for e in R.ledger.items}
        for f in R.facts:
            self.assertTrue(f.evidence and set(f.evidence) <= ids, f.key)
        self.assertTrue(R.narrative)
        self.assertFalse(R.dropped, R.dropped)

    def test_outputs_have_attribution_and_disclaimer(self):
        s = mock_settings()
        R = Agent(s).run(BONK)
        narrate(R, s)
        md, page, web = render.to_markdown(R), render.to_html(R), render.to_html(R, form=True)
        for txt in (md, page, web):
            self.assertIn("CoinGecko", txt)
            self.assertIn("does not give financial advice", txt)
        self.assertIn("../docs/brand/CG-Lockup-2.svg", page)
        self.assertIn("../docs/brand/GT-Lockup.svg", page)
        self.assertIn("/docs/brand/CG-Lockup-2.svg", web)
        self.assertIn("/docs/brand/GT-Lockup.svg", web)
        self.assertIn("Data provided by", page)
        self.assertIn("On-chain data provided by", page)
        self.assertIn("width=\"120\"", page)
        brand = Path(__file__).resolve().parents[1] / "docs" / "brand"
        for name in ("CG-Lockup-2.svg", "GT-Lockup.svg"):
            data = (brand / name).read_text(encoding="utf-8")
            self.assertIn("<svg", data)

    def test_rejects_bad_mint(self):
        with self.assertRaises(ValueError):
            Agent(mock_settings()).run("not-a-mint")

    def test_toy_shortcut(self):
        R = Agent(mock_settings()).run("TOY")
        self.assertEqual(R.mint, "GGXcYPgJsv6MdQNx56PUSY1pkBz3u3Y8ca8Qv8gHpump")
        codes = {c for c, _, _ in R.flags}
        self.assertIn("THIN_LIQUIDITY", codes)
        self.assertIn("YOUNG_MARKET", codes)

    def test_missing_fixture_degrades(self):
        R = Agent(mock_settings()).run("11111111111111111111111111111111")
        self.assertTrue(all(not e.ok for e in R.ledger.items))
        self.assertEqual(R.facts, [])


class Verifier(unittest.TestCase):
    facts = [Fact("liq", "Liquidity", 215141.0, "$215,141", ["E5"])]

    def test_grounded_sentence_passes(self):
        self.assertTrue(check_sentence("The deepest pool holds $215,141 [E5].", self.facts, {"E5"})[0])

    def test_invented_number_dropped(self):
        ok, why = check_sentence("The deepest pool holds $900,000 [E5].", self.facts, {"E5"})
        self.assertFalse(ok)

    def test_uncited_number_dropped(self):
        self.assertFalse(check_sentence("The pool holds $215,141.", self.facts, {"E5"})[0])

    def test_advice_dropped(self):
        self.assertFalse(check_sentence("You should buy this token [E5].", self.facts, {"E5"})[0])
        self.assertFalse(check_sentence("The price will rise soon.", self.facts, {"E5"})[0])

    def test_unknown_citation_dropped(self):
        self.assertFalse(check_sentence("Holds $215,141 [E9].", self.facts, {"E5"})[0])


class Watch(unittest.TestCase):
    def test_diff(self):
        prev = {"flags": [], "facts": {"top_pool_liq": {"value": 100000.0, "display": "$100,000", "evidence": ["E5"]},
                                        "chain_mint_authority": {"value": None, "display": "none", "evidence": ["E3"]}}}
        cur = {"flags": ["MINT_AUTHORITY"], "facts": {"top_pool_liq": {"value": 50000.0, "display": "$50,000", "evidence": ["E5"]},
                                                       "chain_mint_authority": {"value": "Abc", "display": "Abc", "evidence": ["E3"]}}}
        out = watch.diff(prev, cur, 10)
        self.assertIn("NEW FLAG MINT_AUTHORITY", out)
        self.assertTrue(any(o.startswith("top_pool_liq") for o in out))
        self.assertTrue(any(o.startswith("chain_mint_authority") for o in out))
        self.assertEqual(watch.diff(None, cur, 10), ["first run: baseline saved"])


class Format(unittest.TestCase):
    def test_usd(self):
        self.assertEqual(usd(215141), "$215,141")
        self.assertEqual(usd(1.5e6), "$1.50M")
        self.assertEqual(usd(314.0253), "$314.03")
        self.assertTrue(usd(0.000002161).startswith("$0.00000216"))


class NoSecrets(unittest.TestCase):
    def test_fixtures_have_no_keys(self):
        root = Path(__file__).resolve().parent.parent
        for f in (root / "fixtures").glob("*.json"):
            t = f.read_text()
            self.assertNotIn("x-cg-pro-api-key", t)
            self.assertNotIn("x_cg_pro_api_key", t)


if __name__ == "__main__":
    unittest.main()


class LLMNarration(unittest.TestCase):
    def test_llm_text_is_verified(self):
        import json, threading
        from http.server import BaseHTTPRequestHandler, HTTPServer
        reply = ("Bonk liquidity totals $1.42M [E1]. The deepest pool holds $999,999 [E5]. "
                 "You should buy it now [E1].")

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["content-length"]))
                b = json.dumps({"choices": [{"message": {"content": reply}}]}).encode()
                self.send_response(200); self.send_header("content-length", str(len(b))); self.end_headers(); self.wfile.write(b)

            def log_message(self, *a):
                pass

        srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        s = mock_settings()
        s.llm_base_url, s.llm_model = f"http://127.0.0.1:{srv.server_port}/v1", "stub"
        R = Agent(s).run(BONK)
        narrate(R, s)
        srv.shutdown()
        self.assertEqual(R.narrative, ["Bonk liquidity totals $1.42M [E1]."])
        self.assertEqual(len(R.dropped), 2)
