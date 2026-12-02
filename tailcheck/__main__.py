"""CLI: python -m tailcheck check <mint> | watch <file> | serve | demo"""
from __future__ import annotations
import argparse
import sys
from pathlib import Path

from . import config, render, watch
from .agent import Agent
from .narrate import narrate
from .transport import Transport

DEMO_MINTS = {
    "BONK": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
    "JUP": "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
}


def run_one(settings, mint, record=False):
    R = Agent(settings, Transport(settings, record=record)).run(DEMO_MINTS.get(mint.upper(), mint))
    narrate(R, settings)
    return R


def write_outputs(R, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = out_dir / f"{(R.symbol or 'token').lower()}_{R.mint[:6]}"
    stem.with_suffix(".md").write_text(render.to_markdown(R))
    stem.with_suffix(".json").write_text(render.dumps(R))
    stem.with_suffix(".html").write_text(render.to_html(R))
    return stem


def main(argv=None):
    p = argparse.ArgumentParser(prog="tailcheck", description="Grounded due-diligence agent for Solana tokens (facts only, no advice).")
    p.add_argument("--mode", choices=["mock", "live", "public"], help="override mode (default: live if COINGECKO_API_KEY set, else mock)")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="write a memo for one mint (or BONK/JUP shortcuts)")
    c.add_argument("mint")
    c.add_argument("--out", default="reports")
    c.add_argument("--format", choices=["md", "json"], default="md")
    c.add_argument("--record", action="store_true", help="save live responses as fixtures")
    w = sub.add_parser("watch", help="re-check every mint in a file and print changes since last run")
    w.add_argument("file")
    w.add_argument("--state", default=".tailcheck_state")
    w.add_argument("--out", default="reports")
    s = sub.add_parser("serve", help="local web UI on http://127.0.0.1:8787")
    s.add_argument("--port", type=int, default=8787)
    a = p.parse_args(argv)
    settings = config.from_env(a.mode)
    print(f"[tailcheck] mode={settings.mode}" + (" (no COINGECKO_API_KEY found; replaying recorded responses)" if settings.mode == "mock" else ""), file=sys.stderr)

    if a.cmd == "check":
        R = run_one(settings, a.mint, record=a.record)
        stem = write_outputs(R, Path(a.out))
        print(render.dumps(R) if a.format == "json" else render.to_markdown(R))
        print(f"[tailcheck] wrote {stem}.md/.json/.html", file=sys.stderr)
    elif a.cmd == "watch":
        mints = [l.split("#")[0].strip() for l in Path(a.file).read_text().splitlines()]
        state = Path(a.state)
        for m in filter(None, mints):
            try:
                R = run_one(settings, m)
            except ValueError as e:
                print(f"- {m}: skipped ({e})")
                continue
            snap = watch.snapshot(R)
            changes = watch.diff(watch.load(state, R.mint), snap, settings.policy.watch_change_pct)
            watch.save(state, R.mint, snap)
            write_outputs(R, Path(a.out))
            print(f"## {R.symbol or R.mint} ({R.mint})")
            for ch in changes:
                print(f"- {ch}")
            for code, text, ev in R.flags:
                print(f"- flag {code}: {text} [{', '.join(ev)}]")
    elif a.cmd == "serve":
        from .server import serve
        serve(settings, a.port)


if __name__ == "__main__":
    main()
