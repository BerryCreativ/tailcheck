"""Settings read from the environment (and an optional .env file). Keys are never printed."""
from __future__ import annotations
import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES_DIR = ROOT / "fixtures"


def load_dotenv(path: Path | None = None) -> None:
    """Minimal .env loader: KEY=VALUE lines; does not override real env vars."""
    path = path or (ROOT / ".env")
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


@dataclass
class Policy:
    """Thresholds behind the data flags. Flags are facts about a threshold, not advice."""
    min_top_pool_liquidity_usd: float = 50_000.0
    max_top10_holder_pct: float = 50.0
    min_pool_age_days: float = 7.0
    supply_mismatch_tolerance_pct: float = 0.5
    watch_change_pct: float = 10.0


@dataclass
class Settings:
    mode: str = "mock"            # mock | live | public
    api_key: str = field(default="", repr=False)
    tier: str = "pro"
    rpc_url: str = "https://api.mainnet-beta.solana.com"
    llm_base_url: str = ""
    llm_model: str = ""
    llm_api_key: str = field(default="", repr=False)
    policy: Policy = field(default_factory=Policy)

    @property
    def cg_base(self) -> str:
        if self.mode == "public":
            return "https://api.geckoterminal.com/api/v2"
        if self.tier == "demo":
            return "https://api.coingecko.com/api/v3"
        return "https://pro-api.coingecko.com/api/v3"

    @property
    def cg_headers(self) -> dict:
        h = {"accept": "application/json", "user-agent": "tailcheck/0.1"}
        if self.mode == "live" and self.api_key:
            h["x-cg-demo-api-key" if self.tier == "demo" else "x-cg-pro-api-key"] = self.api_key
        return h


def from_env(mode: str | None = None) -> Settings:
    load_dotenv()
    key = os.environ.get("COINGECKO_API_KEY", "").strip()
    key_file = os.environ.get("COINGECKO_API_KEY_FILE", "").strip()
    if not key and key_file:
        try:
            key = Path(key_file).expanduser().read_text().strip()
        except OSError:
            raise SystemExit("COINGECKO_API_KEY_FILE is set but the file could not be read.")
    forced = (mode or os.environ.get("TAILCHECK_MODE", "")).strip().lower()
    if forced not in ("", "mock", "live", "public"):
        raise SystemExit(f"Unknown TAILCHECK_MODE {forced!r}")
    resolved = forced or ("live" if key else "mock")
    if resolved == "live" and not key:
        raise SystemExit("Live mode needs COINGECKO_API_KEY in the environment (see .env.example).")
    return Settings(
        mode=resolved,
        api_key=key,
        tier=(os.environ.get("COINGECKO_API_TIER", "pro").strip().lower() or "pro"),
        rpc_url=os.environ.get("SOLANA_RPC_URL", "").strip() or "https://api.mainnet-beta.solana.com",
        llm_base_url=os.environ.get("TAILCHECK_LLM_BASE_URL", "").strip(),
        llm_model=os.environ.get("TAILCHECK_LLM_MODEL", "").strip(),
        llm_api_key=os.environ.get("TAILCHECK_LLM_API_KEY", "").strip(),
    )
