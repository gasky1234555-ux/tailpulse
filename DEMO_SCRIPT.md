# TailPulse — demo script (target 2:30, hard limit 3:00)
Open https://tailpulse-sol.surge.sh (or `python3 -m http.server -d site 8000`).

**0:00–0:20 Hook.** "On Solana's long tail, the price on the chart isn't the price you get. Thin pools, wash volume and copycat tickers eat your entry before the trade even starts. TailPulse measures that cost before you sign."

**0:20–0:45 KPIs.** "This snapshot covers 232 Solana pools from CoinGecko's on-chain API, which comes down to 67 tokens under $1B FDV. The median real cost of a $10k buy is 70 bps. Four tokens can't be filled sanely at all. Eighteen of 40 still have a live mint or freeze authority, read straight from the Solana mint account."

**0:45–1:15 Table + calculator.** Sort by Grade. "Cost at $1k and $10k is measured from live Jupiter quotes." Hover a cost to show the route. Set *trade size* = 5000 and *max cost* = 100. "Every row recomputes. Max size shows the biggest position within my budget."

**1:15–1:50 Copycat story.** Type `QTC` in search. "Two different tokens share this ticker. One is grade B, a Raydium CLMM pool where $1k costs about 32 bps. The other is grade D: a pool that's a few hours old, where $10k costs 12%, the top 10 holders own 91%, and the wash score is 65." Click it to show the grade breakdown and the token-safety panel.

**1:50–2:15 Honesty.** Scroll to the calibration chart. "We don't just model slippage, we check the model. Across 72 live quotes it was within 15 bps of reality and conservative 89% of the time. On Pump.fun AMM pools it's almost exact: 130.8 modelled versus 130.4 measured." Then the momentum table: "6-hour momentum beat its own trading cost on 1 of 18 tokens. This track asks whether the numbers are right and the risk is visible, and here they are."

**2:15–2:30 Close.** "Open source and stdlib Python, with 13 tests including Python↔JS parity. Rebuild with `python -m tailpulse.build`. Data from CoinGecko API, execution from Jupiter on Solana. Thanks, CoinGecko and Superteam."
