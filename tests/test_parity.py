"""Python <-> JS parity: the browser calculator must give the same numbers as the pipeline."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

from tailpulse import model as M

JS = Path(__file__).resolve().parent.parent / "site" / "model.js"
CASES = [(s, d) for s in (0, 100, 1_000, 25_000, 250_000) for d in (0, 8_000, 2.5e5, 4e6, 6e7)]
WASH = [(0.5, 3), (3, 8), (12, 20), (30, 40), (80, 2), (7.7, 13.3)]
REG = [(1, 4, 10), (-1, -4, -10), (16, 0, 0), (0, 0, 51), (2, 2, 2), (0, 3.1, 5.1)]
RISK = [(0, 1e7, 0, 365, 0.2, False, False), (120, 2e5, 35, 4.5, 0.71, True, False),
        (900, 9e3, 88, None, None, None, None), (40, 3e6, 10, 12, 0.45, False, True)]


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TestParity(unittest.TestCase):
    def test_parity(self):
        script = f"""
const M = require({json.dumps(str(JS))});
const C = {json.dumps(CASES)}, W = {json.dumps(WASH)}, R = {json.dumps(REG)}, K = {json.dumps(RISK)};
const fin = (x) => (x === Infinity ? "inf" : x);
console.log(JSON.stringify({{
  cost: C.map(([s, d]) => M.modelCostBps(s, d)),
  maxs: C.map(([s, d]) => fin(M.maxSizeForBudget(s / 1000 + 30, d))),
  lf: C.map(([s, d]) => M.liquidityFactor(d)),
  wash: W.map(([t, r]) => M.washScore(t, r)),
  lam: W.map(([t, r]) => M.lam(t * 3 - 20, r * 1e5, M.washScore(t, r))),
  reg: R.map(([a, b, c]) => M.regime(a, b, c)),
  risk: K.map((k) => {{ const c = M.riskComponents(...k); return [c, M.riskScore(c), M.grade(M.riskScore(c))]; }}),
}}));"""
        js = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
        for i, (s, d) in enumerate(CASES):
            self.assertAlmostEqual(js["cost"][i], M.model_cost_bps(s, d), places=9)
            py = M.max_size_for_budget(s / 1000 + 30, d)
            self.assertEqual(js["maxs"][i], "inf") if py == float("inf") else self.assertAlmostEqual(js["maxs"][i], py, places=6)
            self.assertAlmostEqual(js["lf"][i], M.liquidity_factor(d), places=12)
        for i, (t, r) in enumerate(WASH):
            self.assertEqual(js["wash"][i], M.wash_score(t, r))
            self.assertAlmostEqual(js["lam"][i], M.lam(t * 3 - 20, r * 1e5, M.wash_score(t, r)), places=9)
        for i, a in enumerate(REG):
            self.assertEqual(js["reg"][i], M.regime(*a))
        for i, k in enumerate(RISK):
            c = M.risk_components(*k)
            for key, v in c.items():
                self.assertAlmostEqual(js["risk"][i][0][key], v, places=6)
            self.assertAlmostEqual(js["risk"][i][1], M.risk_score(c), places=6)
            self.assertEqual(js["risk"][i][2], M.grade(M.risk_score(c)))


if __name__ == "__main__":
    unittest.main()
