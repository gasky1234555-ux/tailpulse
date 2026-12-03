"""Data sources. Secrets only come from the environment (see .env.example); never commit keys.

CoinGecko aggregated API  : /simple/price                              (keyless OK)
CoinGecko on-chain DEX API: /onchain/networks/solana/{pools,trending_pools,pools/<addr>/ohlcv/hour,tokens/<mint>/info}
    - with COINGECKO_API_KEY  -> api.coingecko.com (demo) or pro-api.coingecko.com (pro/analyst)
    - keyless                 -> api.geckoterminal.com/api/v2 (CoinGecko's free public on-chain API,
                                 same response schema)
Jupiter quote API (Solana)  : lite-api.jup.ag/swap/v1/quote            (keyless, read-only)
Solana JSON-RPC             : getAccountInfo (jsonParsed SPL mint)    (read-only)
"""
from __future__ import annotations

import os

from .http import Paced

USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"


class CoinGecko:
    def __init__(self):
        self.key = os.environ.get("COINGECKO_API_KEY", "").strip()
        self.plan = os.environ.get("COINGECKO_API_PLAN", "demo").lower()
        if self.key and self.plan == "pro":
            self.base, self.hdr = "https://pro-api.coingecko.com/api/v3", {"x-cg-pro-api-key": self.key}
        elif self.key:
            self.base, self.hdr = "https://api.coingecko.com/api/v3", {"x-cg-demo-api-key": self.key}
        else:
            self.base, self.hdr = "https://api.coingecko.com/api/v3", {}
        self.onchain = self.base + "/onchain" if self.key else "https://api.geckoterminal.com/api/v2"
        self.http = Paced(0.15 if self.key else 2.2)
        self.log: list[str] = []

    def _get(self, url, params=None):
        self.log.append(url.replace(self.base, "<cg>").replace("https://api.geckoterminal.com/api/v2", "<cg-onchain>"))
        return self.http.request(url, params, self.hdr)

    def pools(self, page: int, sort: str = "h24_volume_usd_desc"):
        return self._get(f"{self.onchain}/networks/solana/pools",
                         {"page": page, "sort": sort, "include": "base_token,quote_token,dex"})

    def trending_pools(self, page: int = 1):
        return self._get(f"{self.onchain}/networks/solana/trending_pools",
                         {"page": page, "include": "base_token,quote_token,dex"})

    def ohlcv_hour(self, pool: str, limit: int = 168):
        return self._get(f"{self.onchain}/networks/solana/pools/{pool}/ohlcv/hour",
                         {"aggregate": 1, "limit": limit, "currency": "usd"})

    def token_info(self, mint: str):
        return self._get(f"{self.onchain}/networks/solana/tokens/{mint}/info")

    def simple_price(self, ids: list[str]):
        return self._get(f"{self.base}/simple/price",
                         {"ids": ",".join(ids), "vs_currencies": "usd", "include_24hr_vol": "true"})


class Jupiter:
    def __init__(self):
        self.base = os.environ.get("JUPITER_QUOTE_URL", "https://lite-api.jup.ag/swap/v1/quote")
        self.http = Paced(1.1)

    def buy_quote(self, mint: str, usdc_amount: float, slippage_bps: int = 300):
        return self.http.request(self.base, {"inputMint": USDC_MINT, "outputMint": mint,
                                             "amount": int(round(usdc_amount * 1e6)),
                                             "slippageBps": slippage_bps, "restrictIntermediateTokens": "true"})


class SolanaRPC:
    def __init__(self):
        self.url = os.environ.get("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com")
        self.http = Paced(0.35)

    def call(self, method, params):
        out = self.http.request(self.url, body={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        if "error" in out:
            raise RuntimeError(out["error"])
        return out["result"]

    def mint_info(self, mint: str) -> dict:
        """Read the SPL mint account directly: program, live mint/freeze authority, supply."""
        res = self.call("getAccountInfo", [mint, {"encoding": "jsonParsed"}])
        v = res.get("value") or {}
        info = (v.get("data") or {}).get("parsed", {}).get("info", {}) if isinstance(v.get("data"), dict) else {}
        prog = {"TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA": "spl-token",
                "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb": "token-2022"}.get(v.get("owner"), v.get("owner"))
        return {"slot": res["context"]["slot"], "program": prog,
                "mint_authority": info.get("mintAuthority"), "freeze_authority": info.get("freezeAuthority"),
                "supply_raw": info.get("supply"), "decimals": info.get("decimals")}
