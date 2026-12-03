// Mirror of tailpulse/model.py (parity-tested in tests/test_parity.py). UMD: browser + node.
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.TPModel = factory();
})(typeof self !== "undefined" ? self : this, function () {
  const DEFAULT_FEE_BPS = 25.0;
  const clamp = (x, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, x));
  const r2 = (x) => Math.round(x * 100) / 100;
  function cpmmImpact(size, depth) {
    if (size <= 0) return 0;
    if (depth <= 0) return 1;
    return size / (depth / 2 + size);
  }
  const modelCostBps = (size, depth, fee = DEFAULT_FEE_BPS) => cpmmImpact(size, depth) * 1e4 + fee;
  function maxSizeForBudget(budget, depth, fee = DEFAULT_FEE_BPS) {
    const i = (budget - fee) / 1e4;
    if (i <= 0 || depth <= 0) return 0;
    if (i >= 1) return Infinity;
    return (depth / 2) * i / (1 - i);
  }
  const liquidityFactor = (d) => (d <= 0 ? 0 : clamp((Math.log10(d) - 4) / 3));
  function washScore(turnover, tpt) {
    const t = clamp((turnover - 3) / 27), r = clamp((tpt - 8) / 32);
    return Math.round(100 * (0.6 * t + 0.4 * r));
  }
  const lam = (ch, d, w) => ch * liquidityFactor(d) * (1 - w / 100);
  function regime(h1, h6, h24) {
    if (Math.abs(h24) > 50 || Math.abs(h1) > 15) return "Spike";
    if (h6 > 3 && h24 > 5) return "Uptrend";
    if (h6 < -3 && h24 < -5) return "Downtrend";
    return "Range";
  }
  const flag = (x) => (x == null ? 0.5 : x ? 1 : 0);
  function riskComponents(cost10k, depth, wash, ageDays, top10, mintAuth = null, freezeAuth = null) {
    return {
      slippage: r2(clamp(cost10k / 500) * 30),
      liquidity: r2((depth > 0 ? clamp((7 - Math.log10(depth)) / 3) : 1) * 20),
      wash: r2((wash / 100) * 15),
      age: r2((ageDays == null ? 0.5 : clamp((30 - ageDays) / 30)) * 10),
      concentration: r2((top10 == null ? 0.5 : clamp((top10 - 0.3) / 0.6)) * 15),
      authority: r2((flag(mintAuth) + flag(freezeAuth)) * 5),
    };
  }
  const riskScore = (c) => r2(Object.values(c).reduce((a, b) => a + b, 0));
  const grade = (s) => (s < 25 ? "A" : s < 45 ? "B" : s < 65 ? "C" : "D");
  return { DEFAULT_FEE_BPS, clamp, cpmmImpact, modelCostBps, maxSizeForBudget, liquidityFactor,
           washScore, lam, regime, riskComponents, riskScore, grade };
});
