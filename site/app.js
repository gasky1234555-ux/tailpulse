(() => {
  const M = window.TPModel;
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const usd = (x) => x == null ? "n/a" : x >= 1e9 ? `$${(x / 1e9).toFixed(2)}B` : x >= 1e6 ? `$${(x / 1e6).toFixed(2)}M` : x >= 1e3 ? `$${(x / 1e3).toFixed(1)}k` : `$${x.toFixed(0)}`;
  const px = (x) => x == null ? "n/a" : x >= 1 ? `$${x.toFixed(4)}` : `$${x.toPrecision(4)}`;
  const pct = (x) => x == null ? "n/a" : `<span class="${x >= 0 ? "pos" : "neg"}">${x >= 0 ? "+" : ""}${x.toFixed(1)}%</span>`;
  const bps = (x) => x == null ? "n/a" : `${Math.round(x)}`;
  const costCls = (b) => b == null ? "" : b > 300 ? "bad" : b > 100 ? "warn" : "";
  const S = { data: null, sort: "risk", dir: 1, grades: new Set("ABCD"), regime: "All", sel: null };

  const cost = (r, s) => { const c = r.cost[String(s)]; return c.measured_bps ?? c.model_bps; };
  const costCell = (r, s) => {
    const c = r.cost[String(s)];
    if (c.unroutable) return `<span class="bad" title="Jupiter could not fill this size at a sane price">unroutable</span>`;
    return c.measured_bps != null
      ? `<span class="${costCls(c.measured_bps)}" title="measured impact ${bps(c.measured_impact_bps)} bps + ${S.data.params.fee_bps} bps fee · model ${bps(c.model_bps)} bps · route ${esc((c.route || []).join(" → "))}">${bps(c.measured_bps)}</span>`
      : `<span class="mod ${costCls(c.model_bps)}" title="no live quote; constant-product model">${bps(c.model_bps)}</span>`;
  };
  const COLS = [
    ["Token", "symbol", (r) => `<div class="tok">${r.image ? `<img src="${esc(r.image)}" alt="" loading="lazy">` : ""}<div><b>${esc(r.symbol)}</b>${r.ticker_clones ? ` <span class="warn" title="${r.ticker_clones} other token(s) in this scan use the same ticker — check the mint before you buy">⚠ ${r.ticker_clones + 1}×</span>` : ""}<div class="n">${esc(r.name)}</div></div></div>`],
    ["Grade", "risk", (r) => `<span class="g g${r.grade}" title="${esc(Object.entries(r.risk_components).map(([k, v]) => `${k}: ${v}`).join("\n"))}\nrisk ${r.risk}/100">${r.grade}</span>`],
    ["Regime", "regime", (r) => `<span class="rg rg-${r.regime}">${r.regime}</span>`],
    ["Price", "price", (r) => px(r.price)],
    ["24h", "h24", (r) => pct(r.h24)],
    ["LAM", "lam", (r) => pct(r.lam)],
    ["Depth", "depth", (r) => usd(r.depth)],
    ["Vol 24h", "vol24", (r) => usd(r.vol24)],
    ["Turnover", "turnover", (r) => `${r.turnover.toFixed(1)}×`],
    ["Wash", "wash", (r) => `<span class="${r.wash >= 50 ? "bad" : r.wash >= 25 ? "warn" : ""}">${r.wash}</span>`],
    ["Cost $1k", "c1", (r) => costCell(r, 1000)],
    ["Cost $10k", "c10", (r) => costCell(r, 10000)],
    ["Cost @ you", "cy", (r) => { const b = M.modelCostBps(+$("#size").value || 0, r.depth); return `<span class="mod ${costCls(b)}">${bps(b)}</span>`; }],
    ["Max size", "mx", (r) => usd(M.maxSizeForBudget(+$("#budget").value || 0, r.depth))],
    ["Top-10", "top10_share", (r) => r.top10_share == null ? "n/a" : `<span class="${r.top10_share > 0.8 ? "bad" : r.top10_share > 0.5 ? "warn" : ""}">${(r.top10_share * 100).toFixed(0)}%</span>`],
    ["Authority", "authority_n", (r) => r.authority_source == null ? "n/a" : (r.mint_authority || r.freeze_authority)
      ? `<span class="bad" title="${r.mint_authority ? "mint authority live (supply can be inflated)" : ""} ${r.freeze_authority ? "freeze authority live (your tokens can be frozen)" : ""}">${[r.mint_authority && "mint", r.freeze_authority && "freeze"].filter(Boolean).join("+")}</span>` : `<span class="pos" title="both renounced (${esc(r.authority_source)})">none</span>`],
    ["DEX vs CG", "dex_vs_agg_bps", (r) => r.dex_vs_agg_bps == null ? "n/a" : `${r.dex_vs_agg_bps > 0 ? "+" : ""}${Math.round(r.dex_vs_agg_bps)}`],
  ];
  const key = (r, k) => k === "authority_n" ? (r.authority_source == null ? null : (r.mint_authority ? 1 : 0) + (r.freeze_authority ? 1 : 0)) : k === "c1" ? cost(r, 1000) : k === "c10" ? cost(r, 10000) : k === "cy" || k === "mx" ? -r.depth : r[k];

  function rows() {
    const q = $("#q").value.trim().toLowerCase();
    return S.data.tokens.filter((r) => S.grades.has(r.grade) && (S.regime === "All" || r.regime === S.regime) &&
      (!q || `${r.symbol} ${r.name} ${r.mint}`.toLowerCase().includes(q)))
      .sort((a, b) => { const x = key(a, S.sort), y = key(b, S.sort); return (x == null) - (y == null) || (x > y ? 1 : x < y ? -1 : 0) * S.dir; });
  }
  function renderTable() {
    $("#tbl thead").innerHTML = `<tr>${COLS.map(([h, k]) => `<th data-k="${k}">${h}${S.sort === k ? (S.dir > 0 ? " ▲" : " ▼") : ""}</th>`).join("")}</tr>`;
    const rs = rows();
    $("#tbl tbody").innerHTML = rs.map((r) => `<tr data-m="${esc(r.mint)}">${COLS.map(([, , f]) => `<td>${f(r)}</td>`).join("")}</tr>`).join("") ||
      `<tr><td colspan="${COLS.length}">No tokens match these filters.</td></tr>`;
  }
  function renderDetail(r) {
    const d = $("#detail"); if (!r) { d.hidden = true; return; }
    const bt = r.backtest; const comps = r.risk_components;
    d.hidden = false;
    d.innerHTML = `<h2>${esc(r.symbol)} — ${esc(r.name)} <span class="g g${r.grade}">${r.grade}</span> <span class="small">risk ${r.risk}/100</span></h2>
    <div class="dgrid">
      <div><b>Why this grade</b><div class="bars">${Object.entries(comps).map(([k, v]) => {
        const mx = { slippage: 30, liquidity: 20, wash: 15, age: 10, concentration: 15, authority: 10 }[k];
        return `<div><span>${k}</span><i style="width:${(v / mx) * 120}px"></i><span>${v} / ${mx}</span></div>`; }).join("")}</div></div>
      <div><b>Execution</b><div class="small">
        $1k buy: ${costCell(r, 1000)} bps · $10k buy: ${costCell(r, 10000)} bps<br>
        Route ($10k): ${esc((r.cost["10000"].route || ["n/a"]).join(" → "))}<br>
        Depth ${usd(r.depth)} across ${r.pool_count} pool(s) on ${esc(r.dexes.join(", ") || "n/a")}<br>
        Deepest pool: ${esc(r.top_pool_name)} · age ${r.age_days ?? "n/a"} days<br>
        CoinGecko aggregate price ${px(r.agg_price)} (DEX gap ${r.dex_vs_agg_bps ?? "n/a"} bps)</div></div>
      <div><b>Token safety</b><div class="small">
        Mint authority: ${r.mint_authority == null ? "n/a" : r.mint_authority ? '<span class="bad">LIVE</span>' : "renounced"} · Freeze authority: ${r.freeze_authority == null ? "n/a" : r.freeze_authority ? '<span class="bad">LIVE</span>' : "renounced"}<br>
        Source: ${r.authority_source === "solana-rpc" ? "Solana mint account (getAccountInfo)" : esc(r.authority_source || "n/a")} · program ${esc(r.token_program || "n/a")}<br>
        Holders ${r.holders == null ? "n/a" : Number(r.holders).toLocaleString()} · top-10 hold ${r.top10_share == null ? "n/a" : (r.top10_share * 100).toFixed(1) + "%"} · honeypot check: ${esc(r.honeypot ?? "n/a")}</div></div>
      <div><b>Flow & momentum</b><div class="small">
        1h ${pct(r.h1)} · 6h ${pct(r.h6)} · 24h ${pct(r.h24)} → <span class="rg rg-${r.regime}">${r.regime}</span><br>
        ${r.txs24.toLocaleString()} trades by ~${r.traders24.toLocaleString()} traders (${r.txs_per_trader}/trader), turnover ${r.turnover.toFixed(1)}× → wash ${r.wash}<br>
        ${bt && bt.trades ? `Momentum test: ${bt.trades} trades, hit ${(bt.hit_rate * 100).toFixed(0)}%, gross ${bt.gross_bps} bps, net ${bt.net_bps} bps after ${bt.roundtrip_cost_bps} bps round trip` : "Momentum test: n/a"}</div></div>
    </div>
    ${r.ticker_clones ? `<p class="warn">⚠ ${r.ticker_clones} other token(s) in this scan share the ticker ${esc(r.symbol)}. Verify the mint address below before trading.</p>` : ""}
    <p class="small">Mint <code>${esc(r.mint)}</code> ·
      <a target="_blank" rel="noopener" href="https://www.geckoterminal.com/solana/pools/${esc(r.top_pool)}">Pool on GeckoTerminal</a> ·
      ${r.coingecko_id ? `<a target="_blank" rel="noopener" href="https://www.coingecko.com/en/coins/${esc(r.coingecko_id)}">CoinGecko</a> · ` : ""}
      <a target="_blank" rel="noopener" href="https://solscan.io/token/${esc(r.mint)}">Solscan</a> ·
      <a target="_blank" rel="noopener" href="https://jup.ag/swap/USDC-${esc(r.mint)}">Open in Jupiter</a> (you sign in your own wallet)</p>`;
    d.scrollIntoView({ block: "start" });
  }
  function renderKpis() {
    const D = S.data, s = D.summary, c = D.calibration, g = s.grades;
    const k = (l, v, sub) => `<div class="kpi"><div class="l">${l}</div><div class="v">${v}</div><div class="s">${sub}</div></div>`;
    $("#kpis").innerHTML = [
      k("Tokens scanned", D.universe.tokens, `${D.universe.pools_scanned} Solana pools, FDV &lt; $1B`),
      k("Grades A / B / C / D", `${g.A} / ${g.B} / ${g.C} / ${g.D}`, "execution risk"),
      k("Median real cost, $10k buy", s.median_cost10k_measured_bps == null ? "n/a" : `${s.median_cost10k_measured_bps} bps`, "live Jupiter quotes"),
      k("Wash-flagged", s.wash_flagged, "wash score ≥ 50"),
      k("Copycat tickers", s.ticker_clone_tokens ?? 0, "tokens sharing a symbol with another mint"),
      k("Live mint/freeze authority", s.authority_live ?? "n/a", `of ${s.authority_checked ?? 0} mints read on-chain`),
      k("Unroutable at $10k", s.unroutable_10k ?? 0, "Jupiter can't fill sanely"),
      k("Model vs reality", c.median_abs_err_bps == null ? "n/a" : `±${c.median_abs_err_bps} bps`, `${Math.round((c.conservative_share || 0) * 100)}% of ${c.n} quotes cheaper than model`),
      k("Momentum beats costs", `${s.momentum_net_positive} / ${s.momentum_tested}`, "tokens, net of round trip"),
    ].join("");
    const t = new Date(D.generated_at);
    $("#meta").innerHTML = `Snapshot ${t.toUTCString()} · ${D.keyed ? "CoinGecko API key" : "keyless CoinGecko public API"} · Solana slot data via RPC & Jupiter`;
  }
  function renderCalib() {
    const P = S.data.calibration.pairs.filter((p) => p.measured_bps > 0 && p.model_bps > 0);
    const c = S.data.calibration;
    $("#calibtxt").innerHTML = `Each dot is one live Jupiter quote (${c.n} total): modelled price impact (x) vs measured price impact (y, vs a $${S.data.params.probe_usd} probe quote on the same route seconds earlier), log scale. Dots <b>below</b> the diagonal mean the real trade was cheaper than the model (model is conservative). Median error ±${c.median_abs_err_bps} bps. Impacts ≤ 1 bps sit on the axis.`;
    if (!P.length) { $("#calib").innerHTML = "<p class='small'>No quotes.</p>"; return; }
    const W = 520, H = 300, pad = 36, lo = 1, hi = Math.max(...P.flatMap((p) => [p.model_bps, p.measured_bps])) * 1.2;
    const sc = (v, a, b) => a + (Math.log10(Math.max(v, lo)) - Math.log10(lo)) / (Math.log10(hi) - Math.log10(lo)) * (b - a);
    const ticks = [1, 10, 100, 1000, 10000].filter((t) => t <= hi);
    $("#calib").innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="100%">
      ${ticks.map((t) => `<line x1="${sc(t, pad, W - 10)}" x2="${sc(t, pad, W - 10)}" y1="10" y2="${H - pad}" stroke="#232c3d"/><text x="${sc(t, pad, W - 10)}" y="${H - pad + 14}" text-anchor="middle">${t}</text>
      <line x1="${pad}" x2="${W - 10}" y1="${sc(t, H - pad, 10)}" y2="${sc(t, H - pad, 10)}" stroke="#232c3d"/><text x="${pad - 4}" y="${sc(t, H - pad, 10) + 3}" text-anchor="end">${t}</text>`).join("")}
      <line x1="${pad}" y1="${H - pad}" x2="${W - 10}" y2="10" stroke="#8b96ab" stroke-dasharray="4 4"/>
      ${P.map((p) => `<circle cx="${sc(p.model_bps, pad, W - 10)}" cy="${sc(p.measured_bps, H - pad, 10)}" r="4" fill="${p.size === 1000 ? "#8b5cf6" : "#22d3ee"}" opacity=".8"><title>${esc(p.symbol)} $${p.size}: model ${p.model_bps} / measured ${p.measured_bps} bps</title></circle>`).join("")}
      <text x="${W / 2}" y="${H - 4}" text-anchor="middle">model bps</text><text x="10" y="${H / 2}" transform="rotate(-90 10 ${H / 2})" text-anchor="middle">measured bps</text>
      <circle cx="${W - 120}" cy="18" r="4" fill="#8b5cf6"/><text x="${W - 112}" y="21">$1k</text><circle cx="${W - 70}" cy="18" r="4" fill="#22d3ee"/><text x="${W - 62}" y="21">$10k</text></svg>`;
  }
  function renderBt() {
    const R = S.data.tokens.filter((r) => r.backtest && r.backtest.trades).sort((a, b) => b.backtest.net_bps - a.backtest.net_bps);
    $("#bt").innerHTML = `<div class="tablewrap" style="max-height:300px"><table><thead><tr><th>Token</th><th>Trades</th><th>Hit</th><th>Gross bps</th><th>Round trip</th><th>Net bps</th></tr></thead><tbody>${R.map((r) => {
      const b = r.backtest; return `<tr><td>${esc(r.symbol)}</td><td>${b.trades}</td><td>${(b.hit_rate * 100).toFixed(0)}%</td><td>${b.gross_bps}</td><td>${b.roundtrip_cost_bps}</td><td class="${b.net_bps > 0 ? "pos" : "neg"}">${b.net_bps}</td></tr>`; }).join("")}</tbody></table></div>`;
  }
  function chips() {
    $("#grades").innerHTML = "ABCD".split("").map((g) => `<button class="chip ${S.grades.has(g) ? "on" : ""}" data-g="${g}">Grade ${g}</button>`).join("");
    $("#regimes").innerHTML = ["All", "Uptrend", "Downtrend", "Range", "Spike"].map((g) => `<button class="chip ${S.regime === g ? "on" : ""}" data-r="${g}">${g}</button>`).join("");
  }
  function wire() {
    ["#q", "#size", "#budget"].forEach((s) => $(s).addEventListener("input", renderTable));
    $("#tbl thead").addEventListener("click", (e) => { const k = e.target.closest("th")?.dataset.k; if (!k) return; S.dir = S.sort === k ? -S.dir : (k === "symbol" || k === "risk" || k.startsWith("c") ? 1 : -1); S.sort = k; renderTable(); });
    $("#tbl tbody").addEventListener("click", (e) => { const m = e.target.closest("tr")?.dataset.m; if (m) { history.replaceState(null, "", "#m=" + m); renderDetail(S.data.tokens.find((r) => r.mint === m)); } });
    document.addEventListener("click", (e) => {
      const g = e.target.dataset?.g, r = e.target.dataset?.r;
      if (g) { S.grades.has(g) ? S.grades.delete(g) : S.grades.add(g); chips(); renderTable(); }
      if (r) { S.regime = r; chips(); renderTable(); }
    });
  }
  fetch("data/tailpulse.json").then((r) => r.json()).then((d) => { S.data = d; renderKpis(); chips(); wire(); renderTable(); renderCalib(); renderBt();
    const h = location.hash.match(/^#m=([1-9A-HJ-NP-Za-km-z]{32,44})$/); if (h) renderDetail(d.tokens.find((r) => r.mint === h[1])); })
    .catch((e) => { $("#meta").textContent = "Could not load data: " + e; });
})();
