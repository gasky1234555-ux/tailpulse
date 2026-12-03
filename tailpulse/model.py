"""Pure, deterministic scoring math. Mirrored 1:1 in site/model.js (tested for parity).

Conventions: sizes and depth in USD; costs in basis points (1 bp = 0.01 %).
"""
from __future__ import annotations

import math

DEFAULT_FEE_BPS = 25.0  # assumed swap fee when the pool fee is not published


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def cpmm_impact(size_usd: float, depth_usd: float) -> float:
    """Average-price impact (fraction) of buying `size_usd` from a constant-product pool
    whose total reserve is `depth_usd` (half of it on the quote side): s / (R/2 + s)."""
    if size_usd <= 0:
        return 0.0
    if depth_usd <= 0:
        return 1.0
    return size_usd / (depth_usd / 2.0 + size_usd)


def model_cost_bps(size_usd: float, depth_usd: float, fee_bps: float = DEFAULT_FEE_BPS) -> float:
    return cpmm_impact(size_usd, depth_usd) * 1e4 + fee_bps


def max_size_for_budget(budget_bps: float, depth_usd: float, fee_bps: float = DEFAULT_FEE_BPS) -> float:
    """Largest buy (USD) whose modelled all-in cost stays within `budget_bps`."""
    i = (budget_bps - fee_bps) / 1e4
    if i <= 0 or depth_usd <= 0:
        return 0.0
    if i >= 1:
        return float("inf")
    return depth_usd / 2.0 * i / (1.0 - i)


def measured_cost_bps(in_usd: float, out_amount_raw: float, decimals: int, token_price_usd: float) -> float | None:
    """All-in cost of a real quote: 1 - value received / value paid (fees + impact + route)."""
    if not in_usd or not token_price_usd or out_amount_raw is None:
        return None
    received = out_amount_raw / (10 ** decimals) * token_price_usd
    return (1.0 - received / in_usd) * 1e4


def measured_impact_bps(size_usd: float, out_size: float, probe_usd: float, out_probe: float) -> float | None:
    """Price impact of a real route quote vs a tiny probe quote taken seconds earlier on the same route
    finder: 1 - (tokens per $ at size) / (tokens per $ at probe). Fees cancel; no external price needed,
    so there is no clock drift between the reference price and the quote."""
    if not size_usd or not probe_usd or not out_probe or out_size is None:
        return None
    return (1.0 - (out_size / size_usd) / (out_probe / probe_usd)) * 1e4


def liquidity_factor(depth_usd: float) -> float:
    """0 at <= $10k depth, 1 at >= $10M (log scale)."""
    if depth_usd <= 0:
        return 0.0
    return clamp((math.log10(depth_usd) - 4.0) / 3.0)


def wash_score(turnover: float, txs_per_trader: float) -> int:
    """0-100. Turnover = 24h volume / depth; txs_per_trader = 24h txs / unique traders."""
    t = clamp((turnover - 3.0) / 27.0)
    r = clamp((txs_per_trader - 8.0) / 32.0)
    return int(math.floor(100 * (0.6 * t + 0.4 * r) + 0.5))  # half-up, same as JS Math.round


def lam(change_24h_pct: float, depth_usd: float, wash: float) -> float:
    """Liquidity-Adjusted Momentum: 24h move discounted by thin depth and suspected wash volume."""
    return change_24h_pct * liquidity_factor(depth_usd) * (1.0 - wash / 100.0)


def regime(h1: float, h6: float, h24: float) -> str:
    if abs(h24) > 50 or abs(h1) > 15:
        return "Spike"
    if h6 > 3 and h24 > 5:
        return "Uptrend"
    if h6 < -3 and h24 < -5:
        return "Downtrend"
    return "Range"


def _flag(x) -> float:
    return 0.5 if x is None else (1.0 if x else 0.0)


def risk_components(cost10k_bps: float, depth_usd: float, wash: float,
                    age_days: float | None, top10_share: float | None,
                    mint_authority: bool | None = None, freeze_authority: bool | None = None) -> dict:
    """Risk points (higher = riskier, max 100). Unknown inputs score half their weight."""
    slip = clamp(cost10k_bps / 500.0) * 30
    liq = (clamp((7.0 - math.log10(depth_usd)) / 3.0) if depth_usd > 0 else 1.0) * 20
    wsh = wash / 100.0 * 15
    age = (clamp((30.0 - age_days) / 30.0) if age_days is not None else 0.5) * 10
    conc = (clamp((top10_share - 0.3) / 0.6) if top10_share is not None else 0.5) * 15
    auth = (_flag(mint_authority) + _flag(freeze_authority)) * 5
    return {"slippage": round(slip, 2), "liquidity": round(liq, 2), "wash": round(wsh, 2),
            "age": round(age, 2), "concentration": round(conc, 2), "authority": round(auth, 2)}


def risk_score(components: dict) -> float:
    return round(sum(components.values()), 2)


def grade(score: float) -> str:
    if score < 25:
        return "A"
    if score < 45:
        return "B"
    if score < 65:
        return "C"
    return "D"


def momentum_backtest(closes: list[float], lookback: int = 6, hold: int = 6,
                      roundtrip_cost_bps: float = 0.0) -> dict:
    """Non-overlapping time-series momentum test on hourly closes (oldest first).
    Signal = sign of the trailing `lookback`-bar return; hold `hold` bars; long or short.
    Returns trade count, hit rate, mean gross and net edge per trade in bps."""
    rets = []
    i = lookback
    while i + hold < len(closes):
        past = closes[i] / closes[i - lookback] - 1.0 if closes[i - lookback] else 0.0
        fut = closes[i + hold] / closes[i] - 1.0 if closes[i] else 0.0
        if past != 0:
            rets.append(math.copysign(1.0, past) * fut)
        i += hold
    n = len(rets)
    if n == 0:
        return {"trades": 0, "hit_rate": None, "gross_bps": None, "net_bps": None}
    gross = sum(rets) / n * 1e4
    return {"trades": n, "hit_rate": round(sum(1 for r in rets if r > 0) / n, 4),
            "gross_bps": round(gross, 2), "net_bps": round(gross - roundtrip_cost_bps, 2)}
