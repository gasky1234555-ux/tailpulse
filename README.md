# TailPulse — Solana long-tail liquidity, slippage & momentum regime scanner

**Can you actually trade this Solana token, and what will it cost you?**
TailPulse scans every liquid Solana token under $1B FDV and, for each one, measures the **real price impact of a $1k and a $10k buy** with live Jupiter route quotes. It also checks **pool depth** across DEXes, flags **wash-looking volume**, reads **mint/freeze authority straight from the SPL mint account**, catches **copycat tickers**, labels the **momentum regime**, and grades execution risk **A–D**. A built-in calculator tells you the **largest position you can take within your cost budget**.

- Live demo: https://tailpulse-sol.surge.sh
- Repository: https://github.com/gasky1234555-ux/tailpulse
- Author: [@benhe_ai](https://x.com/benhe_ai)
- Built for the CoinGecko × Superteam **"Long Tail"** hackathon, track *Trading & Financial Markets*. Everything here was built from 1 Dec 2026.
- Who it's for: a trader or small fund about to size a position in a thin Solana token who wants to know, before signing, whether the volume is real and what the fill will cost.

![overview](docs/screenshots/01_overview.png)

## What the snapshot found (2026-12-03 20:15 UTC = 2026-12-04 04:15 UTC+8)
These numbers come from `site/data/tailpulse.json`. Re-running the build changes them.
- 232 Solana pools scanned → **67 long-tail tokens**. Grades: A 15 · B 15 · C 13 · D 24.
- Median real all-in cost of a **$10k buy: 70 bps** (measured impact + 25 bps fee allowance). **4 tokens could not be filled sanely at $10k.**
- **18 of 40** mints checked on-chain still have a live mint or freeze authority.
- **8 tokens share a ticker with another mint.** Example: two different `QTC` tokens. One is grade B (Raydium CLMM, about 32 bps for $1k). The other is grade D: a 0.1-day-old Pump.fun pool where $10k costs about 12%, and the top 10 holders own 91%.
- **Model vs reality:** across 72 live quotes, the constant-product model was within **±15 bps (median)** of measured impact. It was conservative (cost higher than measured) on **89%** of them. On Pump.fun CPMM pools it matches almost exactly (QTC: 130.8 model vs 130.4 measured bps).
- **Momentum vs costs:** 6h-momentum on 7 days of hourly closes was net-positive after round-trip costs for **1 of 18** tokens. The tool is built to show that risk, not to sell a strategy.

![detail](docs/screenshots/02_detail_copycat.png)

## Run it (judge path, about 1 minute)
```bash
git clone https://github.com/gasky1234555-ux/tailpulse && cd tailpulse
python3 -m unittest discover -s tests -v       # 13 tests, stdlib only (+ node for JS parity)
python3 -m tailpulse.build --offline           # rebuild site data from docs/raw_cache.json (no network)
python3 -m http.server -d site 8000            # open http://localhost:8000
```
Live refresh: `python3 -m tailpulse.build` takes about 4–6 min keyless because of public rate limits, and about 1 min with a key. Use `--resume` to continue after a rate-limit interruption. No dependencies beyond Python 3.10+ stdlib. Node is only needed for the parity test.

Optional config: copy `.env.example` to `.env` and export the variables. The `.env` file is git-ignored, and no key is ever needed or committed.

## How CoinGecko API is used (core of the product)
| Endpoint | What it drives |
|---|---|
| `GET /onchain/networks/solana/pools?sort=h24_volume_usd_desc&include=base_token,quote_token,dex` (pages 1–10) | Universe, per-pool `reserve_in_usd` (depth), 24h volume, buys/sells/unique traders (wash score), price change m5–h24 (regime, LAM), FDV, pool age |
| `GET /onchain/networks/solana/trending_pools` (pages 1–2) | Adds what's hot right now. This is where the copycat tickers and spike tokens show up |
| `GET /onchain/networks/solana/pools/{pool}/ohlcv/hour?limit=168` | 7-day hourly closes for the momentum-vs-cost test |
| `GET /onchain/networks/solana/tokens/{mint}/info` | Holder count, top-10 holder share, honeypot flag, CoinGecko security flags (fallback) |
| `GET /simple/price?ids=…&include_24hr_vol=true` | CoinGecko aggregated (CEX+DEX) price → DEX-vs-aggregate gap per token |

The client (`tailpulse/sources.py`) uses `api.coingecko.com` / `pro-api.coingecko.com` (with `x-cg-demo-api-key` / `x-cg-pro-api-key`) when `COINGECKO_API_KEY` is set. Keyless, it uses CoinGecko's free public on-chain API at `api.geckoterminal.com/api/v2`, which has the same schema. The snapshot used 83 CoinGecko calls.

## How Solana is used
- **Jupiter quote API** (Solana's on-chain route aggregator, read-only): for each token we request USDC→token quotes at **$10 (probe), $1k and $10k**. Measured impact = 1 − (tokens per $ at size ÷ tokens per $ at the probe). The probe is taken seconds earlier on the same router, so fees cancel and there is no clock drift against an external price. Routes such as `Raydium CLMM`, `Meteora DLMM` and `Pump.fun Amm` are shown per token.
- **Solana mainnet RPC `getAccountInfo` (jsonParsed)** on each SPL mint gives the live `mintAuthority` / `freezeAuthority` and the token program (SPL vs Token-2022). This is on-chain truth and overrides the indexed flags.
- **"Open in Jupiter"** deep link per token, so the user signs the trade in their own wallet. TailPulse never holds keys or sends transactions.

## Method (all deterministic, in `tailpulse/model.py`, mirrored 1:1 in `site/model.js`)
- **Model impact** = s / (depth/2 + s), where depth = summed CoinGecko `reserve_in_usd`. **Cost** = impact + 25 bps fee allowance. **Max size for budget B** = depth/2 · i/(1−i), with i = (B−fee)/10⁴.
- **Wash score (0–100)** = 60% turnover (24h vol / depth: 3× → 0, 30× → 1) + 40% trades-per-trader (8 → 0, 40 → 1).
- **LAM** = 24h % × depth factor (log scale: $10k → 0, $10M → 1) × (1 − wash/100).
- **Regime**: Spike if |24h| > 50% or |1h| > 15%; Uptrend if 6h > 3% and 24h > 5%; Downtrend is the mirror case; otherwise Range.
- **Risk (0–100)**: slippage@$10k up to 30 (500 bps = max), thin depth up to 20, wash up to 15, pool age < 30 days up to 10, top-10 share > 30% up to 15, live mint/freeze authority 5 each. Unknown inputs score half. Grades: **A <25, B <45, C <65, D ≥65**. A token that can't be filled at $1k is forced to D.
- **Momentum test**: sign of the trailing 6h return, hold 6h, non-overlapping, on hourly closes. Net = gross − 2 × measured $1k cost.

## Limits (read before trusting a number)
- This is a snapshot, not advice. Only currently active pools are scanned (survivorship). Momentum samples are about 26 trades per token.
- The fee allowance is a flat 25 bps because pool fees aren't in the pool payload. Concentrated-liquidity pools are usually cheaper than the CPMM model, which is why the measured quote is preferred whenever it exists.
- Top-10 holder share can include pool vaults and exchange wallets.
- Wrapped majors (cbBTC, WETH) and tokenized stocks (NVDAx, CRCLx) fall under the FDV cap on their Solana side. They are kept as liquid benchmarks.

## Project layout
```
tailpulse/  model.py (math) · build.py (pipeline) · sources.py (CoinGecko, Jupiter, Solana RPC) · http.py
site/       index.html · app.js · model.js · style.css · data/tailpulse.json   (static, no build step)
tests/      test_model.py (math + pipeline fixtures) · test_parity.py (Python ↔ JS)
docs/       raw_cache.json (snapshot inputs) · screenshots/
```

## Attribution
Market and on-chain DEX data: [CoinGecko API](https://www.coingecko.com/en/api). Route quotes: [Jupiter](https://dev.jup.ag). On-chain mint data: Solana mainnet RPC. License: MIT.
