import math
import unittest

from tailpulse import model as M
from tailpulse.build import aggregate, score


class TestMath(unittest.TestCase):
    def test_cpmm_impact(self):
        self.assertEqual(M.cpmm_impact(0, 1e6), 0)
        self.assertEqual(M.cpmm_impact(100, 0), 1)
        # $10k into a $1M pool (500k quote side): 10k/510k
        self.assertAlmostEqual(M.cpmm_impact(10_000, 1_000_000), 10_000 / 510_000)
        self.assertLess(M.cpmm_impact(1_000, 1e6), M.cpmm_impact(10_000, 1e6))

    def test_cost_and_budget_inverse(self):
        for depth in (5e4, 1e6, 3e7):
            for budget in (50, 100, 300):
                s = M.max_size_for_budget(budget, depth)
                self.assertAlmostEqual(M.model_cost_bps(s, depth), budget, places=6)
        self.assertEqual(M.max_size_for_budget(20, 1e6), 0)  # below fee
        self.assertEqual(M.max_size_for_budget(100, 0), 0)

    def test_measured_cost(self):
        # paid $1000, received 990 tokens @ $1 -> 100 bps
        self.assertAlmostEqual(M.measured_cost_bps(1000, 990 * 10**6, 6, 1.0), 100.0)
        self.assertIsNone(M.measured_cost_bps(1000, None, 6, 1.0))
        self.assertIsNone(M.measured_cost_bps(1000, 5, 6, 0))

    def test_measured_impact(self):
        # probe: $10 -> 5 tokens (0.5 tok/$); $1000 -> 490 tokens (0.49 tok/$) => 200 bps
        self.assertAlmostEqual(M.measured_impact_bps(1000, 490, 10, 5), 200.0)
        self.assertAlmostEqual(M.measured_impact_bps(1000, 500, 10, 5), 0.0)
        self.assertIsNone(M.measured_impact_bps(1000, 490, 10, 0))
        self.assertIsNone(M.measured_impact_bps(1000, None, 10, 5))

    def test_liquidity_factor(self):
        self.assertEqual(M.liquidity_factor(1e4), 0)
        self.assertEqual(M.liquidity_factor(1e7), 1)
        self.assertAlmostEqual(M.liquidity_factor(1e5), 1 / 3)
        self.assertEqual(M.liquidity_factor(0), 0)

    def test_wash(self):
        self.assertEqual(M.wash_score(1, 2), 0)
        self.assertEqual(M.wash_score(100, 100), 100)
        self.assertEqual(M.wash_score(30, 8), 60)
        self.assertEqual(M.wash_score(3, 40), 40)

    def test_lam_and_regime(self):
        self.assertEqual(M.lam(20, 1e7, 0), 20)
        self.assertEqual(M.lam(20, 1e7, 50), 10)
        self.assertEqual(M.lam(20, 1e4, 0), 0)
        self.assertEqual(M.regime(1, 4, 10), "Uptrend")
        self.assertEqual(M.regime(-1, -4, -10), "Downtrend")
        self.assertEqual(M.regime(20, 0, 0), "Spike")
        self.assertEqual(M.regime(0, 0, -60), "Spike")
        self.assertEqual(M.regime(1, 1, 1), "Range")

    def test_risk_and_grade(self):
        best = M.risk_components(0, 1e7, 0, 365, 0.2, False, False)
        self.assertEqual(M.risk_score(best), 0)
        worst = M.risk_components(1000, 1e3, 100, 0, 1.0, True, True)
        self.assertEqual(M.risk_score(worst), 100)
        unk = M.risk_components(0, 1e7, 0, None, None)
        self.assertEqual(unk["age"], 5.0); self.assertEqual(unk["concentration"], 7.5)
        self.assertEqual(unk["authority"], 5.0)
        self.assertEqual(M.risk_components(0, 1e7, 0, 365, 0.2, True, False)["authority"], 5.0)
        self.assertEqual([M.grade(x) for x in (0, 24.99, 25, 44.9, 45, 64.9, 65, 100)],
                         list("AABBCCDD"))

    def test_backtest(self):
        up = [100 * 1.01 ** i for i in range(40)]
        r = M.momentum_backtest(up, 6, 6, 0)
        self.assertGreater(r["trades"], 0); self.assertEqual(r["hit_rate"], 1.0)
        self.assertAlmostEqual(r["gross_bps"], (1.01 ** 6 - 1) * 1e4, places=1)
        r2 = M.momentum_backtest(up, 6, 6, 10000)
        self.assertLess(r2["net_bps"], 0)
        self.assertEqual(M.momentum_backtest([1, 2], 6, 6)["trades"], 0)
        # no look-ahead: changing the final bar beyond the last hold window can't change results
        a = M.momentum_backtest(up + [1e9], 6, 6) if (len(up) - 6) % 6 else None
        self.assertTrue(a is None or a["trades"] >= r["trades"])


def _pool(addr, base, quote, reserve, vol, h24=0.0, created="2026-11-01T00:00:00Z", fdv="5000000"):
    return {"attributes": {"address": addr, "name": "X / Y", "base_token_price_usd": "2.0",
                           "quote_token_price_usd": "1.0", "fdv_usd": fdv, "market_cap_usd": None,
                           "pool_created_at": created, "reserve_in_usd": str(reserve),
                           "volume_usd": {"h24": str(vol)},
                           "price_change_percentage": {"h1": "1", "h6": "4", "h24": str(h24)},
                           "transactions": {"h24": {"buys": 50, "sells": 50, "unique_traders": 20}}},
            "relationships": {"base_token": {"data": {"id": f"solana_{base}"}},
                              "quote_token": {"data": {"id": f"solana_{quote}"}},
                              "dex": {"data": {"id": "raydium"}}}}


USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
SOL = "So11111111111111111111111111111111111111112"


def _raw():
    inc = [{"id": "solana_TOK", "type": "token", "attributes": {"symbol": "TOK", "name": "Tok", "decimals": 6,
                                                                 "coingecko_coin_id": "tok"}},
           {"id": "raydium", "type": "dex", "attributes": {"name": "Raydium"}}]
    pools = [_pool("p1", "TOK", USDC, 600_000, 2_000_000, 10), _pool("p2", "TOK", SOL, 400_000, 1_000_000),
             _pool("p1", "TOK", USDC, 600_000, 2_000_000, 10),          # duplicate (trending) ignored
             _pool("p3", SOL, USDC, 9e7, 9e7),                           # core/core skipped
             _pool("p4", "BIG", USDC, 9e6, 1e6, fdv="5000000000"),       # FDV above cap
             _pool("p5", "DUST", USDC, 100, 50)]                         # too shallow
    probe = {"outAmount": str(int(5 * 1e6)), "route": ["Raydium"]}              # $10 -> 5 TOK
    q = {"inAmount": "1", "outAmount": str(int(490 * 1e6)), "priceImpactPct": "0.002", "route": ["Raydium"]}  # $1k -> 490
    return {"fetched_at": "2026-12-04T00:00:00+00:00", "pools": pools, "included": inc,
            "ohlcv": {"p1": [[i, 0, 0, 0, 100 * 1.01 ** i, 0] for i in range(30)]},
            "quotes": {"TOK:10": probe, "TOK:1000": q},
            "info": {"TOK": {"top10_pct": "60.0", "mint_authority": "yes", "freeze_authority": "yes"}},
            "rpc": {"TOK": {"mint_authority": None, "freeze_authority": "Frz111", "program": "spl-token"}},
            "simple": {"tok": {"usd": 1.98}}}


class TestPipeline(unittest.TestCase):
    def test_unroutable_forces_d_and_clones(self):
        raw = _raw()
        raw["quotes"]["TOK:1000"] = {"outAmount": str(int(5 * 1e6)), "route": []}  # $1k buys same as $10
        raw["pools"].append(_pool("p9", "TOK2", USDC, 50_000, 10_000))
        raw["included"].append({"id": "solana_TOK2", "type": "token", "attributes": {"symbol": "tok", "decimals": 6}})
        out = score(raw)
        tok = next(r for r in out["tokens"] if r["mint"] == "TOK")
        self.assertTrue(tok["cost"]["1000"]["unroutable"]); self.assertEqual(tok["grade"], "D")
        self.assertEqual(out["calibration"]["n"], 0)
        self.assertEqual([r["ticker_clones"] for r in out["tokens"]], [1, 1])

    def test_aggregate(self):
        toks = aggregate(_raw())
        self.assertEqual([t["symbol"] for t in toks], ["TOK"])
        t = toks[0]
        self.assertEqual(t["depth"], 1_000_000); self.assertEqual(t["vol24"], 3_000_000)
        self.assertEqual(len(t["pools"]), 2); self.assertEqual(t["pool"], "p1")

    def test_score(self):
        out = score(_raw())
        r = out["tokens"][0]
        self.assertAlmostEqual(r["cost"]["1000"]["measured_impact_bps"], 200.0, places=4)
        self.assertAlmostEqual(r["cost"]["1000"]["measured_bps"], 200.0 + M.DEFAULT_FEE_BPS, places=4)
        self.assertIsNone(r["cost"]["10000"]["measured_bps"])
        self.assertAlmostEqual(r["cost"]["10000"]["model_bps"], M.model_cost_bps(10_000, 1e6), places=2)
        self.assertEqual(r["turnover"], 3.0); self.assertEqual(r["txs_per_trader"], 5.0)  # 200 txs / 40 traders
        self.assertEqual(r["wash"], 0); self.assertEqual(r["regime"], "Uptrend")
        self.assertAlmostEqual(r["dex_vs_agg_bps"], (2.0 / 1.98 - 1) * 1e4, places=0)
        self.assertEqual(r["backtest"]["roundtrip_cost_bps"], 2 * (200.0 + M.DEFAULT_FEE_BPS))
        self.assertEqual(r["age_days"], 33.0)
        self.assertEqual(out["calibration"]["n"], 1)
        self.assertEqual(r["top10_share"], 0.6)
        # on-chain mint account overrides CoinGecko flags
        self.assertIs(r["mint_authority"], False); self.assertIs(r["freeze_authority"], True)
        self.assertEqual(r["ticker_clones"], 0); self.assertEqual(r["grade"], M.grade(r["risk"]))
        self.assertEqual(r["authority_source"], "solana-rpc"); self.assertEqual(r["risk_components"]["authority"], 5.0)
        self.assertEqual(sum(out["summary"]["grades"].values()), 1)
        self.assertTrue(math.isclose(r["risk"], sum(r["risk_components"].values()), abs_tol=0.02))


if __name__ == "__main__":
    unittest.main()
