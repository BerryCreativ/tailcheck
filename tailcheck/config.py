"""Settings read from the environment (and an optional .env file). Keys are never printed."""
from __future__ import annotations
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES_DIR = ROOT / "fixtures"
HELIUS_RPC = "https://mainnet.helius-rpc.com/?api-key="
PUBLIC_RPC = "https://api.mainnet-beta.solana.com"
VALID_TIERS = ("demo", "pro", "analyst")

_API_KEY_Q = re.compile(r"(?i)([?&]api-key=)[^&\s\"']+")
_HEADER_KEY = re.compile(r"(?i)(x-cg-(?:pro|demo)-api-key\s*[:=]\s*)\S+")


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


def _read_secret_file(path: str, env_name: str) -> str:
    try:
        return Path(path).expanduser().read_text().strip()
    except OSError:
        raise SystemExit(f"{env_name} is set but the file could not be read.")


@dataclass
class Policy:
    """Thresholds behind the data flags. Flags are facts about a threshold, not advice."""
    min_top_pool_liquidity_usd: float = 50_000.0
    max_top10_holder_pct: float = 50.0
    max_top1_holder_pct: float = 20.0
    min_pool_age_days: float = 7.0
    supply_mismatch_tolerance_pct: float = 0.5
    watch_change_pct: float = 10.0


@dataclass
class Settings:
    mode: str = "mock"            # mock | live | public
    api_key: str = field(default="", repr=False)
    tier: str = "pro"             # demo | pro | analyst  (pro and analyst share the Pro API host)
    rpc_url: str = field(default=PUBLIC_RPC, repr=False)
    rpc_key: str = field(default="", repr=False)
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

    @property
    def uses_analyst_endpoints(self) -> bool:
        """Official Analyst+ onchain holder endpoints (not on the Demo API)."""
        return self.tier in ("pro", "analyst") and self.mode != "public"

    def secret_values(self) -> list[str]:
        vals = [self.api_key, self.rpc_key, self.llm_api_key]
        url = self.rpc_url or ""
        if "api-key=" in url:
            vals.append(url.split("api-key=", 1)[-1].split("&")[0])
        return [v for v in vals if v]

    def redact(self, text) -> str:
        s = "" if text is None else str(text)
        for secret in sorted(self.secret_values(), key=len, reverse=True):
            s = s.replace(secret, "[redacted]")
        s = _API_KEY_Q.sub(r"\1[redacted]", s)
        s = _HEADER_KEY.sub(r"\1[redacted]", s)
        return s


def from_env(mode: str | None = None) -> Settings:
    load_dotenv()
    key = os.environ.get("COINGECKO_API_KEY", "").strip()
    key_file = os.environ.get("COINGECKO_API_KEY_FILE", "").strip()
    if not key and key_file:
        key = _read_secret_file(key_file, "COINGECKO_API_KEY_FILE")
    forced = (mode or os.environ.get("TAILCHECK_MODE", "")).strip().lower()
    if forced not in ("", "mock", "live", "public"):
        raise SystemExit(f"Unknown TAILCHECK_MODE {forced!r}")
    resolved = forced or ("live" if key else "mock")
    if resolved == "live" and not key:
        raise SystemExit("Live mode needs COINGECKO_API_KEY or COINGECKO_API_KEY_FILE (see .env.example).")
    tier = (os.environ.get("COINGECKO_API_TIER", "pro").strip().lower() or "pro")
    if tier not in VALID_TIERS:
        raise SystemExit("COINGECKO_API_TIER must be demo, pro, or analyst.")
    rpc_key = ""
    rpc_key_file = os.environ.get("SOLANA_RPC_KEY_FILE", "").strip()
    if rpc_key_file:
        rpc_key = _read_secret_file(rpc_key_file, "SOLANA_RPC_KEY_FILE")
    explicit_url = os.environ.get("SOLANA_RPC_URL", "").strip()
    if explicit_url:
        rpc_url = explicit_url
    elif rpc_key:
        rpc_url = HELIUS_RPC + rpc_key
    else:
        rpc_url = PUBLIC_RPC
    return Settings(
        mode=resolved,
        api_key=key,
        tier=tier,
        rpc_url=rpc_url,
        rpc_key=rpc_key,
        llm_base_url=os.environ.get("TAILCHECK_LLM_BASE_URL", "").strip(),
        llm_model=os.environ.get("TAILCHECK_LLM_MODEL", "").strip(),
        llm_api_key=os.environ.get("TAILCHECK_LLM_API_KEY", "").strip(),
    )
