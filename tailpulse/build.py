"""Build site/data/tailpulse.json from live data.

  python -m tailpulse.build            # live fetch (keyless works; ~4 min because of public rate limits)
  python -m tailpulse.build --offline  # rebuild from docs/raw_cache.json (no network)
"""
from __future__ import annotations

import argparse
import json
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

from . import model as M
from .sources import CoinGecko, Jupiter, SolanaRPC

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "docs" / "raw_cache.json"
OUT = ROOT / "site" / "data" / "tailpulse.json"

CORE_MINTS = {
    "So11111111111111111111111111111111111111112": "SOL",
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": "USDC",
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": "USDT",
    "USD1ttGY1N17NEEHLmELoaybftRBUSErhqYiQzvEmuB": "USD1",
    "2b1kV6DkPAnxd5ixfnxCpjxmKwqjjaYmCZfHsFu24GXo": "PYUSD",
}
FDV_CAP = 1_000_000_000   # "long tail" = FDV below $1B (or unknown)
MIN_DEPTH = 5_000
N_QUOTE, N_RPC, N_OHLCV = 40, 40, 30   # enrichment depth (public rate limits)
SIZES = (1_000, 10_000)
PROBE = 10  # USD probe quote used as the same-moment reference price


def fnum(x, default=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def _stage(raw, name, fn, log):
    """Run a fetch stage once; checkpoint raw to disk so a rate-limited rerun can resume."""
    if name in raw.get("_done", []):
        return
    fn()
    raw.setdefault("_done", []).append(name)
    RAW.write_text(json.dumps(raw))
    log(f"[{name}] done")


def fetch_raw(log=lambda m: print(m, flush=True), resume=False) -> dict:
    cg, jup, rpc = CoinGecko(), Jupiter(), SolanaRPC()
    raw = json.loads(RAW.read_text()) if resume and RAW.exists() else {
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "keyed": bool(cg.key),
        "pools": [], "included": [], "ohlcv": {}, "quotes": {}, "rpc": {}, "info": {}, "simple": {}}

    def pools():
        for p in range(1, 11):
            d = cg.pools(p)
            raw["pools"] += d.get("data", []); raw["included"] += d.get("included", [])
        for p in (1, 2):
            d = cg.trending_pools(p)
            raw["pools"] += d.get("data", []); raw["included"] += d.get("included", [])
    _stage(raw, "pools", pools, log)
    tokens = aggregate(raw)

    def simple():
        ids = sorted({t["coingecko_id"] for t in tokens if t["coingecko_id"]})
        for i in range(0, len(ids), 100):
            raw["simple"].update(cg.simple_price(ids[i:i + 100]))

    def ohlcv():
        for t in tokens[:N_OHLCV]:
            try:
                raw["ohlcv"][t["pool"]] = cg.ohlcv_hour(t["pool"])["data"]["attributes"]["ohlcv_list"]
            except Exception as e:  # missing history is shown as n/a
                log(f"ohlcv fail {t['symbol']}: {e}")

    def info():
        for t in tokens[:N_RPC]:
            try:
                a = cg.token_info(t["mint"])["data"]["attributes"]
                h = (a.get("holders") or {})
                raw["info"][t["mint"]] = {"top10_pct": (h.get("distribution_percentage") or {}).get("top_10"),
                                          "holders": h.get("count"), "mint_authority": a.get("mint_authority"),
                                          "freeze_authority": a.get("freeze_authority"),
                                          "is_honeypot": a.get("is_honeypot"), "gt_score": a.get("gt_score")}
            except Exception as e:
                log(f"info fail {t['symbol']}: {e}")

    def quotes():
        raw["quotes_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for t in tokens[:N_QUOTE]:
            for s in (PROBE,) + SIZES:
                try:
                    q = jup.buy_quote(t["mint"], s)
                    raw["quotes"][f"{t['mint']}:{s}"] = {k: q.get(k) for k in
                        ("inAmount", "outAmount", "priceImpactPct", "contextSlot")} | {
                        "route": [r["swapInfo"].get("label") for r in q.get("routePlan", [])]}
                except Exception as e:
                    log(f"quote fail {t['symbol']} {s}: {e}")

    def chain():
        for t in tokens[:N_RPC]:
            try:
                raw["rpc"][t["mint"]] = rpc.mint_info(t["mint"])
            except Exception as e:
                log(f"rpc fail {t['symbol']}: {e}")
    for name, fn in (("simple", simple), ("ohlcv", ohlcv), ("info", info), ("quotes", quotes), ("chain", chain)):
        _stage(raw, name, fn, log)
    raw["endpoints"] = sorted(set(raw.get("endpoints", [])) | {_generic(u) for u in cg.log})
    old = raw.get("calls", {})
    new = {"coingecko": cg.http.calls, "jupiter": jup.http.calls, "solana_rpc": rpc.http.calls}
    raw["calls"] = {k: old.get(k, 0) + v for k, v in new.items()} if resume else new
    return raw


def _generic(u: str) -> str:
    import re
    return re.sub(r"/(pools|tokens)/[1-9A-HJ-NP-Za-km-z]{32,44}", r"/\1/{address}", u)


def aggregate(raw: dict) -> list[dict]:
    """Group pools by their long-tail token; returns tokens sorted by 24h volume (desc)."""
    inc = {x["id"]: x["attributes"] for x in raw["included"] if x.get("type") == "token"}
    dex_names = {x["id"]: x["attributes"].get("name") for x in raw["included"] if x.get("type") == "dex"}
    seen, toks = set(), {}
    for p in raw["pools"]:
        a = p["attributes"]
        if a["address"] in seen:
            continue
        seen.add(a["address"])
        rel = p["relationships"]
        b_id, q_id = rel["base_token"]["data"]["id"], rel["quote_token"]["data"]["id"]
        b_mint, q_mint = b_id.split("_", 1)[1], q_id.split("_", 1)[1]
        if b_mint in CORE_MINTS and q_mint in CORE_MINTS:
            continue
        if b_mint not in CORE_MINTS:
            mint, tid, price = b_mint, b_id, fnum(a["base_token_price_usd"])
        else:
            mint, tid, price = q_mint, q_id, fnum(a["quote_token_price_usd"])
        meta = inc.get(tid, {})
        tx = a.get("transactions", {}).get("h24", {})
        reserve = fnum(a.get("reserve_in_usd"))
        t = toks.setdefault(mint, {"mint": mint, "symbol": meta.get("symbol", "?"), "name": meta.get("name", "?"),
                                   "decimals": meta.get("decimals"), "coingecko_id": meta.get("coingecko_coin_id"),
                                   "image": meta.get("image_url"), "pools": [], "depth": 0.0, "vol24": 0.0,
                                   "txs24": 0, "traders24": 0, "_best": -1})
        dex_id = (rel.get("dex", {}).get("data") or {}).get("id")
        t["pools"].append({"address": a["address"], "name": a["name"], "dex": dex_names.get(dex_id, dex_id),
                           "reserve": reserve, "vol24": fnum(a["volume_usd"].get("h24"))})
        t["depth"] += reserve
        t["vol24"] += fnum(a["volume_usd"].get("h24"))
        t["txs24"] += int(tx.get("buys", 0)) + int(tx.get("sells", 0))
        t["traders24"] += int(tx.get("unique_traders") or (tx.get("buyers", 0) + tx.get("sellers", 0)))
        if reserve > t["_best"]:
            pc = a.get("price_change_percentage", {})
            t.update(_best=reserve, pool=a["address"], pool_name=a["name"], price=price,
                     fdv=fnum(a.get("fdv_usd"), None), mcap=fnum(a.get("market_cap_usd"), None),
                     created=a.get("pool_created_at"), h1=fnum(pc.get("h1")), h6=fnum(pc.get("h6")),
                     h24=fnum(pc.get("h24")))
    out = [t for t in toks.values()
           if t["depth"] >= MIN_DEPTH and (t["fdv"] is None or t["fdv"] < FDV_CAP)]
    for t in out:
        t.pop("_best")
    return sorted(out, key=lambda t: -t["vol24"])


def _median(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 1) if xs else None


def score(raw: dict) -> dict:
    tokens = aggregate(raw)
    now = datetime.fromisoformat(raw["fetched_at"])
    rows, calib = [], []
    for t in tokens:
        age = None
        if t.get("created"):
            age = (now - datetime.fromisoformat(t["created"].replace("Z", "+00:00"))).total_seconds() / 86400
        turnover = t["vol24"] / t["depth"] if t["depth"] else 0.0
        tpt = t["txs24"] / t["traders24"] if t["traders24"] else 0.0
        wash = M.wash_score(turnover, tpt)
        cost = {}
        probe = raw["quotes"].get(f"{t['mint']}:{PROBE}")
        for s in SIZES:
            mdl_imp = M.cpmm_impact(s, t["depth"]) * 1e4
            q = raw["quotes"].get(f"{t['mint']}:{s}")
            meas = None
            if q and probe:
                meas = M.measured_impact_bps(s, fnum(q["outAmount"], None), PROBE, fnum(probe["outAmount"], None))
            if meas is not None:
                calib.append({"symbol": t["symbol"], "size": s, "model_bps": round(mdl_imp, 1), "measured_bps": round(meas, 1)})
            # all-in = impact + assumed fee; measured impact is used whenever a live quote exists
            imp = mdl_imp if meas is None else max(meas, 0.0)
            cost[str(s)] = {"model_impact_bps": round(mdl_imp, 2),
                            "measured_impact_bps": None if meas is None else round(meas, 2),
                            "model_bps": round(mdl_imp + M.DEFAULT_FEE_BPS, 2),
                            "measured_bps": None if meas is None else round(imp + M.DEFAULT_FEE_BPS, 2),
                            "unroutable": bool(meas is not None and meas >= 9900),
                            "route": q.get("route") if q else None,
                            "jup_impact_pct": fnum(q.get("priceImpactPct"), None) if q else None}
        c10 = cost["10000"]["measured_bps"]
        c10 = c10 if c10 is not None else cost["10000"]["model_bps"]
        info, chain = raw.get("info", {}).get(t["mint"]) or {}, raw.get("rpc", {}).get(t["mint"]) or {}
        top10 = fnum(info.get("top10_pct"), None)
        top10 = None if top10 is None else top10 / 100.0
        # on-chain mint account is the source of truth; CoinGecko's security flags are the fallback
        if chain:
            mint_auth, freeze_auth = bool(chain.get("mint_authority")), bool(chain.get("freeze_authority"))
        else:
            yn = lambda v: True if v == "yes" else False if v == "no" else None
            mint_auth, freeze_auth = yn(info.get("mint_authority")), yn(info.get("freeze_authority"))
        comps = M.risk_components(max(c10, 0.0), t["depth"], wash, age, top10, mint_auth, freeze_auth)
        rs = M.risk_score(comps)
        bt = None
        ol = raw["ohlcv"].get(t["pool"])
        if ol:
            closes = [c[4] for c in sorted(ol, key=lambda c: c[0])]
            c1 = cost["1000"]["measured_bps"]
            rt = 2 * (c1 if c1 is not None else cost["1000"]["model_bps"])
            bt = M.momentum_backtest(closes, 6, 6, rt) | {"bars": len(closes), "roundtrip_cost_bps": round(rt, 2)}
        agg = (raw["simple"].get(t["coingecko_id"] or "") or {}).get("usd")
        rows.append({
            "symbol": t["symbol"], "name": t["name"], "mint": t["mint"], "coingecko_id": t["coingecko_id"],
            "image": t["image"], "price": t["price"], "fdv": t["fdv"], "mcap": t["mcap"],
            "depth": round(t["depth"], 2), "vol24": round(t["vol24"], 2), "turnover": round(turnover, 3),
            "txs24": t["txs24"], "traders24": t["traders24"], "txs_per_trader": round(tpt, 2),
            "pool_count": len(t["pools"]), "top_pool": t["pool"], "top_pool_name": t["pool_name"],
            "dexes": sorted({p["dex"] for p in t["pools"] if p["dex"]}),
            "age_days": None if age is None else round(age, 1), "h1": t["h1"], "h6": t["h6"], "h24": t["h24"],
            "regime": M.regime(t["h1"], t["h6"], t["h24"]), "wash": wash,
            "lam": round(M.lam(t["h24"], t["depth"], wash), 2), "cost": cost,
            "top10_share": None if top10 is None else round(top10, 4), "holders": info.get("holders"),
            "mint_authority": mint_auth, "freeze_authority": freeze_auth, "token_program": chain.get("program"),
            "authority_source": "solana-rpc" if chain else ("coingecko" if info else None),
            "honeypot": info.get("is_honeypot"), "gt_score": info.get("gt_score"),
            "agg_price": agg, "dex_vs_agg_bps": round((t["price"] / agg - 1) * 1e4, 1) if agg and t["price"] else None,
            "risk_components": comps, "risk": rs,
            # a token Jupiter can't fill at $1k is untradeable regardless of its other scores
            "grade": "D" if cost["1000"]["unroutable"] else M.grade(rs), "backtest": bt,
        })
    sym = {}
    for r in rows:
        sym.setdefault(r["symbol"].upper(), []).append(r["mint"])
    for r in rows:  # copycat tickers: other mints in the universe sharing this symbol
        r["ticker_clones"] = len(sym[r["symbol"].upper()]) - 1
    calib = [c for c in calib if c["measured_bps"] < 9900]  # unroutable quotes are flagged, not calibrated
    errs = [abs(c["model_bps"] - c["measured_bps"]) for c in calib]
    cons = [c for c in calib if c["model_bps"] >= c["measured_bps"]]
    grades = {g: sum(1 for r in rows if r["grade"] == g) for g in "ABCD"}
    bts = [r["backtest"] for r in rows if r["backtest"] and r["backtest"]["trades"]]
    return {
        "generated_at": raw["fetched_at"], "keyed": raw.get("keyed", False),
        "universe": {"pools_scanned": len({p["attributes"]["address"] for p in raw["pools"]}),
                     "tokens": len(rows), "fdv_cap": FDV_CAP, "min_depth": MIN_DEPTH},
        "quotes_at": raw.get("quotes_at"),
        "params": {"fee_bps": M.DEFAULT_FEE_BPS, "sizes": list(SIZES), "probe_usd": PROBE, "backtest": "6h lookback / 6h hold, hourly closes"},
        "summary": {"grades": grades,
                    "median_cost10k_measured_bps": _median([r["cost"]["10000"]["measured_bps"] for r in rows]),
                    "unroutable_10k": sum(1 for r in rows if r["cost"]["10000"]["unroutable"]),
                    "ticker_clone_tokens": sum(1 for r in rows if r["ticker_clones"]),
                    "wash_flagged": sum(1 for r in rows if r["wash"] >= 50),
                    "authority_checked": sum(1 for r in rows if r["authority_source"] == "solana-rpc"),
                    "authority_live": sum(1 for r in rows if r["authority_source"] == "solana-rpc"
                                          and (r["mint_authority"] or r["freeze_authority"])),
                    "momentum_tested": len(bts),
                    "momentum_net_positive": sum(1 for b in bts if b["net_bps"] > 0)},
        "calibration": {"pairs": calib, "n": len(calib),
                        "median_abs_err_bps": _median(errs),
                        "conservative_share": round(len(cons) / len(calib), 3) if calib else None},
        "endpoints": raw.get("endpoints", []), "calls": raw.get("calls", {}),
        "tokens": rows,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--resume", action="store_true", help="continue a partially fetched docs/raw_cache.json")
    a = ap.parse_args()
    t0 = time.time()
    if a.offline:
        raw = json.loads(RAW.read_text())
    else:
        RAW.parent.mkdir(parents=True, exist_ok=True)
        raw = fetch_raw(resume=a.resume)
        RAW.write_text(json.dumps(raw))
    out = score(raw)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, separators=(",", ":")))
    s = out["summary"]
    print(f"tokens={out['universe']['tokens']} grades={s['grades']} calib_n={out['calibration']['n']} "
          f"mae={out['calibration']['median_abs_err_bps']} wrote {OUT} in {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
