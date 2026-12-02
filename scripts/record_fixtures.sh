#!/usr/bin/env bash
# Re-record mock-mode fixtures from real responses.
# With COINGECKO_API_KEY set: records from Coingecko API (live). Without: keyless GeckoTerminal public API.
set -euo pipefail
cd "$(dirname "$0")/.."
MODE=public; [ -n "${COINGECKO_API_KEY:-}" ] && MODE=live
grep -v '^#' watchlist.example.txt | awk '{print $1}' | while read -r m; do
  [ -n "$m" ] && python3 -m tailcheck --mode "$MODE" check "$m" --record --out reports >/dev/null
done
echo "fixtures refreshed in ./fixtures (mode=$MODE)"
