"""Tiny local web UI (stdlib only). Binds to 127.0.0.1."""
from __future__ import annotations
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from . import render
from .agent import Agent
from .narrate import narrate
from .transport import Transport

HOME = """<!doctype html><meta charset=utf-8><title>TailCheck</title><style>{css}</style>
<h1>TailCheck</h1><p class=sub>Grounded due-diligence memos for Solana tokens. Every number cites the API call behind it.
Mode: <b>{mode}</b></p><form action="/check"><input name="mint" placeholder="Solana token mint address">
<button>Check</button></form><p>Try: <a href="/check?mint=DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263">BONK</a> ·
<a href="/check?mint=JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN">JUP</a> ·
<a href="/check?mint=TOY">TOY</a>{extra}</p>
<footer>{disc}<br>Data provided by <a href='https://www.coingecko.com/en/api'>CoinGecko</a>. On-chain data provided by <a href='https://www.geckoterminal.com'>GeckoTerminal</a>.</footer>"""


def serve(settings, port=8787, extra_links=""):
    class H(BaseHTTPRequestHandler):
        def _send(self, code, body):
            b = body.encode()
            self.send_response(code)
            self.send_header("content-type", "text/html; charset=utf-8")
            self.send_header("content-length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/":
                return self._send(200, HOME.format(css=render.CSS, mode=settings.mode, extra=extra_links, disc=render.DISCLAIMER))
            if u.path == "/check":
                mint = (parse_qs(u.query).get("mint") or [""])[0]
                try:
                    R = Agent(settings, Transport(settings)).run(mint)
                    narrate(R, settings)
                    return self._send(200, render.to_html(R, form=True))
                except ValueError as e:
                    return self._send(400, f"<p>{html.escape(str(e))}</p><a href='/'>back</a>")
            self._send(404, "not found")

        def log_message(self, *a):
            pass

    print(f"TailCheck UI on http://127.0.0.1:{port}  (mode={settings.mode})")
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
