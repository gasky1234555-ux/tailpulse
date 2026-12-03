# Superteam Earn submission — Long Tail: Trading & Financial Markets with CoinGecko Data
Listing: https://superteam.fun/earn/listing/long-tail-trading-and-financial-markets-with-coingecko-data
Deadline: 2026-12-15 23:59:59 UTC (= 2026-12-16 07:59 UTC+8)

**1. Public GitHub repository:** https://github.com/gasky1234555-ux/tailpulse

**2. Demo video (≤3 min, public):** <YouTube/Loom/X link — record per DEMO_SCRIPT.md>
Live demo: https://tailpulse-sol.surge.sh

**3. Project name and one-line pitch:**
TailPulse: before you buy a Solana long-tail token, see what the fill will really cost (live Jupiter quotes), whether the volume is real, whether the mint can still be inflated or frozen, and the biggest size you can take within your slippage budget, all graded A–D.

**4. What role does CoinGecko API play?**
CoinGecko is the data backbone. The on-chain DEX API (`/onchain/networks/solana/pools`, `/trending_pools`) defines the universe and supplies every pool's reserve (depth), 24h volume, buys/sells/unique traders, price changes and pool age. These drive the slippage model, wash score, momentum regime and liquidity-adjusted momentum. `/pools/{pool}/ohlcv/hour` feeds the momentum-vs-trading-cost test. `/tokens/{mint}/info` supplies holder counts, top-10 concentration and security flags. `/simple/price` gives the aggregated CEX+DEX price, which we compare with the DEX price. The client works with a demo/pro key from the environment or keyless, and no key is ever committed.

**5. How does your project use Solana?**
For every token we call Jupiter's on-chain router at $10, $1k and $10k to measure real price impact and show the actual route (Raydium CLMM, Meteora DLMM, Pump.fun AMM…). We read each SPL mint account with Solana RPC `getAccountInfo` to verify live mint/freeze authority and the token program. Each token has an "Open in Jupiter" link so users can execute from their own wallet. Read-only: no keys held, no transactions sent.

**6. Team members' X handles:** [@benhe_ai](https://x.com/benhe_ai)

**Attribution:** Market and on-chain DEX data from the CoinGecko API. Route quotes from Jupiter. On-chain mint authority from Solana mainnet RPC.

**7. Feedback on building with CoinGecko API (optional):**
The on-chain pools payload is excellent for execution analytics: reserve, per-window transactions and unique traders all come in one call. Two things would make execution tools more accurate. First, a pool fee tier field (we had to assume 25 bps). Second, keyless access to OHLCV on api.coingecko.com, because today only the GeckoTerminal host serves it without a key.
