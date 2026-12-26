(function () {
  "use strict";

  const DATA = window.QUICKPULSE_DATA;
  if (!DATA) {
    document.body.innerHTML = "<p style='padding:2rem;font-family:sans-serif;'>Missing dashboard/data.js. Run <code>python -m src.pipeline</code> first.</p>";
    return;
  }

  const fmtINR = (v) => {
    const abs = Math.abs(v);
    const sign = v < 0 ? "-" : "";
    if (abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)}Cr`;
    if (abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)}L`;
    return `${sign}₹${abs.toLocaleString("en-IN", { maximumFractionDigits: 1 })}`;
  };
  const fmtInt = (v) => Number(v).toLocaleString("en-IN");
  const svgEl = (tag, attrs = {}, text = null) => {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.entries(attrs).forEach(([k, val]) => el.setAttribute(k, val));
    if (text !== null) el.textContent = text;
    return el;
  };

  const tooltip = document.getElementById("tooltip");
  function showTip(evt, html) {
    tooltip.innerHTML = html;
    tooltip.style.opacity = "1";
    const x = Math.min(evt.clientX + 14, window.innerWidth - 290);
    const y = Math.max(12, evt.clientY - 12);
    tooltip.style.left = `${x}px`;
    tooltip.style.top = `${y}px`;
  }
  function hideTip() { tooltip.style.opacity = "0"; }

  // Header metadata
  document.getElementById("date-range-badge").textContent = `${DATA.meta.date_range.start} → ${DATA.meta.date_range.end}`;
  const dqBadge = document.getElementById("dq-badge");
  dqBadge.textContent = `Data Quality: ${DATA.meta.quality_status}`;
  dqBadge.className = `badge ${DATA.meta.quality_status === "PASS" ? "badge-pass" : "badge-fail"}`;

  // Tab navigation
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((b) => { b.classList.remove("active"); b.setAttribute("aria-selected", "false"); });
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      btn.setAttribute("aria-selected", "true");
      document.getElementById(`panel-${btn.dataset.tab}`).classList.add("active");
    });
  });

  // KPI cards
  const k = DATA.kpis;
  const kpiCards = [
    { label: "Delivered GMV", value: fmtINR(k.gmv_inr), sub: `${fmtInt(k.delivered_orders)} delivered · ${k.cancellation_rate_pct.toFixed(1)}% cancel`, cls: "" },
    { label: "Net Revenue", value: fmtINR(k.net_revenue_inr), sub: `Discount ${k.discount_pct_of_gmv.toFixed(1)}% of GMV`, cls: "" },
    { label: "CM2 Margin", value: `${k.cm2_margin_pct.toFixed(1)}%`, sub: `${fmtINR(k.cm2_inr)} · ₹${k.cm2_per_order_inr.toFixed(1)}/order`, cls: k.cm2_inr > 0 ? "good" : "bad" },
    { label: "Avg Order Value", value: `₹${k.aov_inr.toFixed(0)}`, sub: `${fmtInt(k.active_customers)} active customers`, cls: "" },
    { label: "Avg Delivery / P90", value: `${k.avg_delivery_min.toFixed(1)}m`, sub: `P90: ${k.p90_delivery_min.toFixed(1)}m · SLA breach ${k.sla_breach_pct.toFixed(1)}%`, cls: k.sla_breach_pct < 25 ? "good" : "bad" },
    { label: "Negative-CM2 Orders", value: `${k.negative_cm2_pct.toFixed(1)}%`, sub: `${fmtInt(k.negative_cm2_orders)} orders (${fmtINR(k.negative_cm2_loss_inr)})`, cls: "bad" },
  ];
  document.getElementById("kpi-grid").innerHTML = kpiCards.map((c) => `
    <div class="kpi-card">
      <div class="kpi-label">${c.label}</div>
      <div class="kpi-value">${c.value}</div>
      <div class="kpi-sub ${c.cls}">${c.sub}</div>
    </div>
  `).join("");

  // Monthly GMV + Net Revenue + CM2% SVG chart
  function renderMonthlyChart() {
    const rows = DATA.monthly;
    const W = 620, H = 265, p = { t: 20, r: 44, b: 42, l: 58 };
    const iw = W - p.l - p.r, ih = H - p.t - p.b;
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}` });
    const maxV = Math.max(...rows.map((r) => r.gmv_inr)) * 1.12;
    const maxM = Math.max(...rows.map((r) => r.cm2_margin_pct)) + 6;
    const minM = Math.min(0, ...rows.map((r) => r.cm2_margin_pct)) - 2;
    const step = iw / rows.length;

    for (let g = 0; g <= 4; g++) {
      const y = p.t + ih - (g / 4) * ih;
      svg.appendChild(svgEl("line", { x1: p.l, y1: y, x2: W - p.r, y2: y, stroke: "#e2e8f0" }));
      svg.appendChild(svgEl("text", { x: p.l - 7, y: y + 4, "text-anchor": "end", "font-size": 10, fill: "#64748b" }, fmtINR((maxV * g) / 4)));
    }
    const netPts = [], cm2Pts = [];
    rows.forEach((r, i) => {
      const cx = p.l + i * step + step / 2;
      const bh = (r.gmv_inr / maxV) * ih;
      const bar = svgEl("rect", { x: cx - step * 0.3, y: p.t + ih - bh, width: step * 0.6, height: bh, rx: 3, fill: "#2563eb", opacity: 0.86 });
      bar.addEventListener("mousemove", (e) => showTip(e, `<strong>${r.order_month}</strong><br>GMV: ${fmtINR(r.gmv_inr)}<br>Net Rev: ${fmtINR(r.net_revenue_inr)}<br>CM2: ${r.cm2_margin_pct.toFixed(1)}%`));
      bar.addEventListener("mouseleave", hideTip);
      svg.appendChild(bar);
      svg.appendChild(svgEl("text", { x: cx, y: H - 16, "text-anchor": "middle", "font-size": 9.5, fill: "#64748b" }, r.order_month.slice(2)));
      netPts.push(`${cx},${p.t + ih - (r.net_revenue_inr / maxV) * ih}`);
      cm2Pts.push(`${cx},${p.t + ih - ((r.cm2_margin_pct - minM) / (maxM - minM)) * ih}`);
    });
    svg.appendChild(svgEl("polyline", { fill: "none", stroke: "#0d9488", "stroke-width": 2.4, points: netPts.join(" ") }));
    svg.appendChild(svgEl("polyline", { fill: "none", stroke: "#d97706", "stroke-width": 2, "stroke-dasharray": "4,3", points: cm2Pts.join(" ") }));
    svg.appendChild(svgEl("text", { x: W - p.r + 5, y: p.t + 6, "font-size": 9.5, fill: "#d97706", "font-weight": 700 }, `${maxM.toFixed(0)}%`));
    svg.appendChild(svgEl("text", { x: W - p.r + 5, y: p.t + ih, "font-size": 9.5, fill: "#d97706" }, `${minM.toFixed(0)}%`));
    const legend = svgEl("g", { transform: `translate(${p.l}, 11)` });
    [["#2563eb", "GMV"], ["#0d9488", "Net Rev"], ["#d97706", "CM2 % (RHS)"]].forEach(([col, txt], i) => {
      legend.appendChild(svgEl("rect", { x: i * 95, y: -7, width: 10, height: 8, rx: 2, fill: col }));
      legend.appendChild(svgEl("text", { x: i * 95 + 14, y: 0, "font-size": 9.5, fill: "#475569" }, txt));
    });
    svg.appendChild(legend);
    document.getElementById("chart-monthly").appendChild(svg);
  }

  // City horizontal bar chart
  function renderCityChart() {
    const rows = [...DATA.cities].sort((a, b) => b.gmv_inr - a.gmv_inr);
    const W = 500, H = 265, p = { t: 18, r: 122, b: 24, l: 84 };
    const iw = W - p.l - p.r, ih = H - p.t - p.b;
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}` });
    const maxV = Math.max(...rows.map((r) => r.gmv_inr));
    const step = ih / rows.length;
    rows.forEach((r, i) => {
      const y = p.t + i * step + step * 0.2;
      const bw = (r.gmv_inr / maxV) * iw;
      const rect = svgEl("rect", { x: p.l, y, width: bw, height: step * 0.6, rx: 4, fill: "#6366f1", opacity: 0.88 });
      rect.addEventListener("mousemove", (e) => showTip(e, `<strong>${r.city_name}</strong><br>GMV: ${fmtINR(r.gmv_inr)}<br>CM2: ${fmtINR(r.cm2_inr)}<br>SLA Breach: ${r.sla_breach_pct.toFixed(1)}%<br>Rating: ${r.avg_rating.toFixed(2)}`));
      rect.addEventListener("mouseleave", hideTip);
      svg.appendChild(rect);
      svg.appendChild(svgEl("text", { x: p.l - 8, y: y + step * 0.36, "text-anchor": "end", "font-size": 10.5, fill: "#0f172a", "font-weight": 600 }, r.city_name));
      svg.appendChild(svgEl("text", { x: p.l + bw + 6, y: y + step * 0.36, "font-size": 9.8, fill: "#334155", "font-weight": 600 }, `${fmtINR(r.gmv_inr)} · SLA ${r.sla_breach_pct.toFixed(1)}%`));
    });
    document.getElementById("chart-cities").appendChild(svg);
  }

  // Playbook
  document.getElementById("playbook-total").textContent = `Est. Annual Upside: ${fmtINR(DATA.total_estimated_annual_upside_inr)}`;
  document.getElementById("playbook-grid").innerHTML = DATA.playbook.map((item) => `
    <div class="play-item">
      <div class="play-owner">${item.owner}</div>
      <div class="play-title">${item.lever}</div>
      <div class="play-impact">+${fmtINR(item.estimated_annual_cm2_inr)} / yr</div>
      <p class="play-action">${item.action}</p>
    </div>
  `).join("");

  // Waterfall chart
  function renderWaterfall() {
    const wf = DATA.waterfall_per_order;
    const W = 560, H = 275, p = { t: 22, r: 16, b: 56, l: 48 };
    const iw = W - p.l - p.r, ih = H - p.t - p.b;
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}` });
    let run = 0;
    const items = wf.map((d) => {
      let lo, hi, col;
      if (d.kind === "total" || d.kind === "subtotal") {
        lo = Math.min(0, d.value); hi = Math.max(0, d.value);
        col = d.kind === "total" ? "#2563eb" : "#0d9488";
        run = d.value;
      } else {
        const s = run, e = run + d.value;
        lo = Math.min(s, e); hi = Math.max(s, e);
        col = d.value >= 0 ? "#0d9488" : "#dc2626";
        run = e;
      }
      return { ...d, lo, hi, col };
    });
    const maxV = Math.max(...items.map((d) => d.hi)) * 1.12;
    const step = iw / items.length;
    const labels = ["AOV", "Disc", "DelFee", "Plat", "NetRev", "COGS", "CM1", "Rider", "Pkg", "PGFee", "CM2"];
    for (let g = 0; g <= 4; g++) {
      const y = p.t + ih - (g / 4) * ih;
      svg.appendChild(svgEl("line", { x1: p.l, y1: y, x2: W - p.r, y2: y, stroke: "#e2e8f0" }));
      svg.appendChild(svgEl("text", { x: p.l - 6, y: y + 3, "text-anchor": "end", "font-size": 9.5, fill: "#64748b" }, `₹${((maxV * g) / 4).toFixed(0)}`));
    }
    items.forEach((d, i) => {
      const x = p.l + i * step + step * 0.16;
      const yTop = p.t + ih - (d.hi / maxV) * ih;
      const h = Math.max(2, ((d.hi - d.lo) / maxV) * ih);
      const r = svgEl("rect", { x, y: yTop, width: step * 0.68, height: h, rx: 3, fill: d.col, opacity: 0.92 });
      r.addEventListener("mousemove", (e) => showTip(e, `<strong>${d.step}</strong><br>${d.value >= 0 ? "" : "-"}₹${Math.abs(d.value).toFixed(2)} / order`));
      r.addEventListener("mouseleave", hideTip);
      svg.appendChild(r);
      svg.appendChild(svgEl("text", { x: x + step * 0.34, y: yTop - 4, "text-anchor": "middle", "font-size": 8.4, fill: "#0f172a", "font-weight": 700 }, `${d.value >= 0 ? "" : "-"}₹${Math.abs(d.value).toFixed(0)}`));
      svg.appendChild(svgEl("text", { x: x + step * 0.34, y: H - 30, "text-anchor": "middle", "font-size": 8.8, fill: "#475569", transform: `rotate(-25 ${x + step * 0.34} ${H - 30})` }, labels[i]));
    });
    document.getElementById("chart-waterfall").appendChild(svg);
  }

  // Promo bar chart
  function renderPromos() {
    const rows = [...DATA.promos].sort((a, b) => a.avg_cm2_inr - b.avg_cm2_inr);
    const W = 500, H = 275, p = { t: 18, r: 90, b: 26, l: 96 };
    const iw = W - p.l - p.r, ih = H - p.t - p.b;
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}` });
    const minV = Math.min(0, ...rows.map((r) => r.avg_cm2_inr)) - 12;
    const maxV = Math.max(20, ...rows.map((r) => r.avg_cm2_inr)) + 16;
    const xOf = (v) => p.l + ((v - minV) / (maxV - minV)) * iw;
    const zeroX = xOf(0);
    svg.appendChild(svgEl("line", { x1: zeroX, y1: p.t, x2: zeroX, y2: p.t + ih, stroke: "#0f172a", "stroke-width": 1.1 }));
    const step = ih / rows.length;
    rows.forEach((r, i) => {
      const y = p.t + i * step + step * 0.2;
      const x1 = Math.min(zeroX, xOf(r.avg_cm2_inr));
      const bw = Math.max(2, Math.abs(xOf(r.avg_cm2_inr) - zeroX));
      const col = r.avg_cm2_inr < 0 ? "#dc2626" : (r.avg_cm2_inr < 25 ? "#d97706" : "#0d9488");
      const rect = svgEl("rect", { x: x1, y, width: bw, height: step * 0.6, rx: 3, fill: col, opacity: 0.9 });
      rect.addEventListener("mousemove", (e) => showTip(e, `<strong>${r.promo_code}</strong><br>Orders: ${fmtInt(r.orders)}<br>Avg CM2: ₹${r.avg_cm2_inr.toFixed(1)}<br>Negative CM2: ${r.negative_cm2_pct.toFixed(1)}%`));
      rect.addEventListener("mouseleave", hideTip);
      svg.appendChild(rect);
      svg.appendChild(svgEl("text", { x: p.l - 8, y: y + step * 0.36, "text-anchor": "end", "font-size": 10, fill: "#0f172a", "font-weight": 600 }, r.promo_code));
      svg.appendChild(svgEl("text", { x: Math.max(zeroX, xOf(r.avg_cm2_inr)) + 6, y: y + step * 0.36, "font-size": 9.3, fill: "#334155" }, `₹${r.avg_cm2_inr.toFixed(1)} (${r.negative_cm2_pct.toFixed(0)}% neg)`));
    });
    document.getElementById("chart-promos").appendChild(svg);
  }

  // Stores table with filter, search, sort & CSV export
  const citySel = document.getElementById("city-filter");
  [...new Set(DATA.stores.map((s) => s.city_name))].sort().forEach((c) => {
    const opt = document.createElement("option"); opt.value = c; opt.textContent = c; citySel.appendChild(opt);
  });
  let sortCol = "cm3_annual_inr", sortDir = -1;
  function renderStoresTable() {
    const cFilter = citySel.value;
    const q = document.getElementById("store-search").value.trim().toLowerCase();
    const rows = DATA.stores.filter((s) =>
      (cFilter === "ALL" || s.city_name === cFilter) &&
      (!q || s.store_code.toLowerCase().includes(q) || s.store_name.toLowerCase().includes(q))
    ).sort((a, b) => {
      const av = a[sortCol], bv = b[sortCol];
      return (typeof av === "string" ? av.localeCompare(bv) : av - bv) * sortDir;
    });
    document.querySelector("#stores-table tbody").innerHTML = rows.map((s) => `
      <tr>
        <td><strong>${s.store_code}</strong><br><span style="color:#64748b;font-size:0.75rem">${s.store_name}</span></td>
        <td>${s.city_name}</td>
        <td>${s.zone_type}</td>
        <td class="num">${fmtInt(s.delivered_orders)}</td>
        <td class="num">${fmtINR(s.gmv_inr)}</td>
        <td class="num" style="color:${s.cm2_per_order_inr >= 0 ? '#0d9488' : '#dc2626'};font-weight:600">₹${s.cm2_per_order_inr.toFixed(1)}</td>
        <td class="num">${s.cm2_margin_pct.toFixed(1)}%</td>
        <td class="num" style="color:${s.cm3_annual_inr >= 0 ? '#0d9488' : '#dc2626'};font-weight:700">${fmtINR(s.cm3_annual_inr)}</td>
        <td class="num" style="color:${s.sla_breach_pct > 30 ? '#dc2626' : '#0f172a'}">${s.sla_breach_pct.toFixed(1)}%</td>
        <td class="num">${s.avg_rating.toFixed(2)}</td>
      </tr>
    `).join("");
  }
  citySel.addEventListener("change", renderStoresTable);
  document.getElementById("store-search").addEventListener("input", renderStoresTable);
  document.querySelectorAll("#stores-table th[data-sort]").forEach((th) => {
    th.addEventListener("click", () => {
      const col = th.dataset.sort;
      if (sortCol === col) sortDir *= -1; else { sortCol = col; sortDir = -1; }
      renderStoresTable();
    });
  });
  document.getElementById("export-stores-btn").addEventListener("click", () => {
    const cols = ["store_code", "store_name", "city_name", "zone_type", "delivered_orders", "gmv_inr", "cm2_inr", "cm2_margin_pct", "cm3_annual_inr", "sla_breach_pct", "avg_rating"];
    const csv = [cols.join(","), ...DATA.stores.map((s) => cols.map((c) => `"${String(s[c]).replace(/"/g, '""')}"`).join(","))].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "quickpulse_store_unit_economics.csv"; a.click();
  });

  // Cohort Heatmap
  function renderCohortHeatmap() {
    const avg = DATA.cohort.avg_retention;
    document.getElementById("cohort-summary-note").textContent = `Avg M1: ${avg.m1.toFixed(1)}% · M3: ${avg.m3.toFixed(1)}% · M6: ${avg.m6.toFixed(1)}%`;
    const color = (v) => {
      if (v === null || v === undefined) return "#f1f5f9";
      const t = Math.min(1, v / 100);
      const r = Math.round(235 - t * 205), g = Math.round(245 - t * 145), b = Math.round(252 - t * 90);
      return `rgb(${r},${g},${b})`;
    };
    const hdr = `<tr><th>Cohort (n)</th>${DATA.cohort.months.map((m) => `<th>${m}</th>`).join("")}</tr>`;
    const body = DATA.cohort.rows.map((r) => `<tr><td>${r.cohort_month} (${r.size})</td>${r.values.map((v) =>
      `<td style="background:${color(v)};color:${v !== null && v >= 58 ? '#fff' : '#0f172a'};font-weight:${v !== null ? 600 : 400}">${v === null ? "—" : v.toFixed(0) + "%"}</td>`
    ).join("")}</tr>`).join("");
    document.getElementById("cohort-heatmap").innerHTML = `<table class="hm-table"><thead>${hdr}</thead><tbody>${body}</tbody></table>`;
  }

  // RFM chart & table
  function renderRFM() {
    const segs = DATA.rfm.segments;
    document.getElementById("rfm-meta-note").textContent = `k = ${DATA.rfm.kmeans_k} · Silhouette = ${DATA.rfm.silhouette_score.toFixed(3)}`;
    const W = 500, H = 250, p = { t: 22, r: 16, b: 48, l: 44 };
    const iw = W - p.l - p.r, ih = H - p.t - p.b;
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}` });
    const maxV = Math.max(...segs.map((s) => Math.max(s.customer_share_pct, s.revenue_share_pct))) * 1.18;
    const step = iw / segs.length;
    segs.forEach((s, i) => {
      const cx = p.l + i * step + step / 2;
      const h1 = (s.customer_share_pct / maxV) * ih;
      const h2 = (s.revenue_share_pct / maxV) * ih;
      svg.appendChild(svgEl("rect", { x: cx - step * 0.28, y: p.t + ih - h1, width: step * 0.26, height: h1, rx: 3, fill: "#94a3b8" }));
      svg.appendChild(svgEl("rect", { x: cx + step * 0.02, y: p.t + ih - h2, width: step * 0.26, height: h2, rx: 3, fill: "#2563eb" }));
      svg.appendChild(svgEl("text", { x: cx - step * 0.15, y: p.t + ih - h1 - 4, "text-anchor": "middle", "font-size": 8.5, fill: "#475569" }, `${s.customer_share_pct.toFixed(0)}%`));
      svg.appendChild(svgEl("text", { x: cx + step * 0.15, y: p.t + ih - h2 - 4, "text-anchor": "middle", "font-size": 8.5, fill: "#2563eb", "font-weight": 700 }, `${s.revenue_share_pct.toFixed(0)}%`));
      svg.appendChild(svgEl("text", { x: cx, y: H - 22, "text-anchor": "middle", "font-size": 9, fill: "#0f172a" }, s.segment.split(" ")[0]));
    });
    svg.appendChild(svgEl("text", { x: p.l, y: 12, "font-size": 9.5, fill: "#475569" }, "■ Customer Share %    ■ Net Revenue Share %"));
    document.getElementById("chart-rfm").appendChild(svg);
    document.querySelector("#rfm-table tbody").innerHTML = segs.map((s) => `
      <tr>
        <td><strong>${s.segment}</strong></td>
        <td class="num">${fmtInt(s.customers)}</td>
        <td class="num">${s.customer_share_pct.toFixed(1)}%</td>
        <td class="num"><strong>${s.revenue_share_pct.toFixed(1)}%</strong></td>
        <td class="num">${s.avg_recency_days.toFixed(0)}d</td>
        <td class="num">${s.avg_frequency.toFixed(1)}</td>
        <td class="num">${fmtINR(s.avg_cm2_inr)}</td>
      </tr>
    `).join("");
  }

  // A/B Experiment
  function renderExperiment() {
    const ab = DATA.ab_test;
    document.getElementById("exp-banner").innerHTML = `
      <div>
        <h2>${ab.experiment_name} — <span style="color:#0d9488">${ab.decision}</span></h2>
        <p>${ab.rationale}</p>
      </div>
      <div style="text-align:right">
        <span class="badge ${ab.srm_check.passed ? 'badge-pass' : 'badge-fail'}">SRM p=${ab.srm_check.p_value.toFixed(3)} (${ab.srm_check.passed ? 'PASS' : 'FAIL'})</span>
        <div style="font-size:0.78rem;color:#475569;margin-top:0.35rem">${fmtInt(ab.sample_sizes.control_users)} ctrl · ${fmtInt(ab.sample_sizes.treatment_users)} trt</div>
      </div>
    `;
    const W = 540, H = 260, p = { t: 16, r: 64, b: 28, l: 158 };
    const iw = W - p.l - p.r, ih = H - p.t - p.b;
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}` });
    const items = ab.metrics.map((m) => {
      const c = Math.abs(m.control_mean) || 1;
      return { name: m.metric, est: (100 * m.abs_lift) / c, lo: (100 * m.ci95_low) / c, hi: (100 * m.ci95_high) / c, sig: m.significant_95, guard: m.metric.startsWith("Guardrail"), p: m.p_value };
    });
    const minX = Math.min(-12, ...items.map((d) => d.lo)) - 4;
    const maxX = Math.max(24, ...items.map((d) => d.hi)) + 10;
    const xOf = (v) => p.l + ((v - minX) / (maxX - minX)) * iw;
    svg.appendChild(svgEl("line", { x1: xOf(0), y1: p.t, x2: xOf(0), y2: p.t + ih, stroke: "#0f172a", "stroke-dasharray": "4,3" }));
    const step = ih / items.length;
    items.forEach((d, i) => {
      const y = p.t + i * step + step / 2;
      const col = d.guard ? "#64748b" : (d.sig ? (d.est >= 0 ? "#0d9488" : "#dc2626") : "#d97706");
      svg.appendChild(svgEl("line", { x1: xOf(d.lo), y1: y, x2: xOf(d.hi), y2: y, stroke: col, "stroke-width": 2.4 }));
      const dot = svgEl("circle", { cx: xOf(d.est), cy: y, r: 5, fill: col });
      dot.addEventListener("mousemove", (e) => showTip(e, `<strong>${d.name}</strong><br>Rel Lift: ${d.est >= 0 ? "+" : ""}${d.est.toFixed(1)}%<br>95% CI: [${d.lo.toFixed(1)}%, ${d.hi.toFixed(1)}%]<br>p = ${d.p.toFixed(4)}`));
      dot.addEventListener("mouseleave", hideTip);
      svg.appendChild(dot);
      svg.appendChild(svgEl("text", { x: p.l - 8, y: y + 3.5, "text-anchor": "end", "font-size": 9.5, fill: "#0f172a" }, d.name.replace("Guardrail: ", "G: ")));
      svg.appendChild(svgEl("text", { x: xOf(d.hi) + 6, y: y + 3.5, "font-size": 9, fill: "#334155", "font-weight": 600 }, `${d.est >= 0 ? "+" : ""}${d.est.toFixed(1)}%`));
    });
    document.getElementById("chart-ab").appendChild(svg);

    document.querySelector("#ab-seg-table tbody").innerHTML = ab.segment_heterogeneity.map((s) => `
      <tr>
        <td><strong>${s.segment}</strong></td>
        <td class="num">₹${s.control_aov.toFixed(1)}</td>
        <td class="num">₹${s.treatment_aov.toFixed(1)}</td>
        <td class="num" style="color:${s.aov_lift_inr > 5 ? '#0d9488' : '#64748b'};font-weight:700">${s.aov_lift_inr >= 0 ? "+" : ""}₹${s.aov_lift_inr.toFixed(1)}</td>
        <td class="num">${s.aov_p_value.toFixed(4)}</td>
        <td class="num">${s.cm2_per_user_lift_inr >= 0 ? "+" : ""}₹${s.cm2_per_user_lift_inr.toFixed(2)}</td>
      </tr>
    `).join("");
    document.getElementById("exp-sanity-note").textContent = `Pre-period 90d order balance check: Control ${ab.pre_balance_check.control_prior_90d_orders} vs Treatment ${ab.pre_balance_check.treatment_prior_90d_orders} (p=${ab.pre_balance_check.p_value.toFixed(3)}, ${ab.pre_balance_check.balanced ? "Balanced" : "Check"}).`;

    document.querySelector("#ab-table tbody").innerHTML = ab.metrics.map((m) => `
      <tr>
        <td><strong>${m.metric}</strong></td>
        <td class="num">${m.control_mean.toFixed(2)} ${m.unit}</td>
        <td class="num">${m.treatment_mean.toFixed(2)} ${m.unit}</td>
        <td class="num">${m.abs_lift >= 0 ? "+" : ""}${m.abs_lift.toFixed(2)}</td>
        <td class="num">${m.rel_lift_pct >= 0 ? "+" : ""}${m.rel_lift_pct.toFixed(2)}%</td>
        <td class="num">[${m.ci95_low.toFixed(2)}, ${m.ci95_high.toFixed(2)}]</td>
        <td class="num">${m.p_value.toFixed(4)}</td>
        <td><span class="badge ${m.significant_95 ? (m.abs_lift >= 0 ? 'badge-pass' : 'badge-warn') : ''}">${m.significant_95 ? "Significant" : "Neutral"}</span></td>
      </tr>
    `).join("");
  }

  // SLA heatmap & Anomalies
  function renderOps() {
    const hm = DATA.sla_heatmap;
    const flatMax = Math.max(...hm.matrix.flat(), 1);
    const col = (v) => {
      const t = Math.min(1, v / flatMax);
      return `rgb(${Math.round(255)},${Math.round(244 - t * 185)},${Math.round(220 - t * 185)})`;
    };
    const hdr = `<tr><th>Day</th>${hm.hours.map((h) => `<th>${String(h).padStart(2, "0")}</th>`).join("")}</tr>`;
    const body = hm.days.map((d, i) => `<tr><td>${d}</td>${hm.matrix[i].map((v) =>
      `<td style="background:${col(v)};color:${v > flatMax * 0.55 ? '#fff' : '#0f172a'}" title="${d} ${v.toFixed(1)}%">${v.toFixed(0)}</td>`
    ).join("")}</tr>`).join("");
    document.getElementById("sla-heatmap").innerHTML = `<table class="hm-table"><thead>${hdr}</thead><tbody>${body}</tbody></table>`;

    const an = DATA.anomalies;
    document.getElementById("anom-recall-badge").textContent = `Incident Recall: ${an.injected_incident_recall}`;
    document.getElementById("anom-meta-note").textContent = `${fmtInt(an.total_anomalies_flagged)} flagged / ${fmtInt(an.total_store_days_analyzed)} store-days`;
    document.querySelector("#incident-table tbody").innerHTML = an.incident_validation.map((x) => `
      <tr>
        <td><strong>${x.incident_id}</strong></td>
        <td>${x.store_code}</td>
        <td>${x.type}</td>
        <td>${x.window}</td>
        <td class="num"><span class="badge ${x.detected ? 'badge-pass' : 'badge-fail'}">${x.detected_days}d</span></td>
        <td class="num">${x.peak_score.toFixed(3)}</td>
      </tr>
    `).join("");
    document.querySelector("#anom-table tbody").innerHTML = an.top_anomalies.slice(0, 10).map((a) => `
      <tr>
        <td>${a.order_date}</td>
        <td><strong>${a.store_code}</strong></td>
        <td>${a.root_cause}</td>
        <td class="num">${a.sla_breach_pct.toFixed(1)}%</td>
        <td class="num">${a.neg_cm2_pct.toFixed(1)}%</td>
        <td class="num">${a.substitution_pct.toFixed(1)}%</td>
      </tr>
    `).join("");
  }

  // Forecast & Market Basket
  function renderForecastAndBasket() {
    const fc = DATA.forecast;
    document.getElementById("fc-best-note").textContent = `Best model: ${fc.best_model}`;
    const bt = fc.backtest, fut = fc.future;
    const all = [
      ...bt.map((d) => ({ x: d.order_date, actual: d.actual_orders, pred: d.ridge_pred, lo: d.pi90_low, hi: d.pi90_high, isFut: false })),
      ...fut.map((d) => ({ x: d.order_date, actual: null, pred: d.forecast_orders, lo: d.pi90_low, hi: d.pi90_high, isFut: true })),
    ];
    const W = 580, H = 255, p = { t: 18, r: 16, b: 36, l: 46 };
    const iw = W - p.l - p.r, ih = H - p.t - p.b;
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}` });
    const maxY = Math.max(...all.map((d) => Math.max(d.actual || 0, d.hi))) * 1.08;
    const minY = Math.min(...all.map((d) => Math.min(d.actual || d.lo, d.lo))) * 0.9;
    const xOf = (i) => p.l + (i / (all.length - 1)) * iw;
    const yOf = (v) => p.t + ih - ((v - minY) / (maxY - minY)) * ih;
    const bandTop = all.map((d, i) => `${xOf(i)},${yOf(d.hi)}`);
    const bandBot = [...all].reverse().map((d, i) => `${xOf(all.length - 1 - i)},${yOf(d.lo)}`);
    svg.appendChild(svgEl("polygon", { points: bandTop.concat(bandBot).join(" "), fill: "#2563eb", opacity: 0.12 }));
    const actualPts = bt.map((d, i) => `${xOf(i)},${yOf(d.actual_orders)}`);
    const btPredPts = bt.map((d, i) => `${xOf(i)},${yOf(d.ridge_pred)}`);
    const futPts = fut.map((d, i) => `${xOf(bt.length + i)},${yOf(d.forecast_orders)}`);
    svg.appendChild(svgEl("polyline", { fill: "none", stroke: "#0f172a", "stroke-width": 2, points: actualPts.join(" ") }));
    svg.appendChild(svgEl("polyline", { fill: "none", stroke: "#2563eb", "stroke-width": 2, "stroke-dasharray": "4,3", points: btPredPts.join(" ") }));
    svg.appendChild(svgEl("polyline", { fill: "none", stroke: "#0d9488", "stroke-width": 2.4, points: futPts.join(" ") }));
    svg.appendChild(svgEl("line", { x1: xOf(bt.length - 1), y1: p.t, x2: xOf(bt.length - 1), y2: p.t + ih, stroke: "#64748b", "stroke-dasharray": "3,3" }));
    svg.appendChild(svgEl("text", { x: p.l, y: H - 12, "font-size": 9, fill: "#64748b" }, all[0].x));
    svg.appendChild(svgEl("text", { x: xOf(bt.length - 1), y: H - 12, "text-anchor": "middle", "font-size": 9, fill: "#475569" }, "Forecast →"));
    svg.appendChild(svgEl("text", { x: W - p.r, y: H - 12, "text-anchor": "end", "font-size": 9, fill: "#64748b" }, all[all.length - 1].x));
    document.getElementById("chart-forecast").appendChild(svg);

    document.querySelector("#fc-table tbody").innerHTML = fc.benchmarks.map((b) => `
      <tr>
        <td><strong>${b.model}</strong></td>
        <td class="num">${b.mae.toFixed(2)}</td>
        <td class="num">${b.rmse.toFixed(2)}</td>
        <td class="num"><strong>${b.mape_pct.toFixed(2)}%</strong></td>
      </tr>
    `).join("");

    const mb = DATA.basket_and_stockouts;
    document.getElementById("stockout-total-note").textContent = `Total lost GMV: ${fmtINR(mb.total_estimated_lost_gmv_inr)}`;
    const sc = [...mb.stockouts_by_category].sort((a, b) => b.lost_gmv_inr - a.lost_gmv_inr);
    const sW = 460, sH = 195, sp = { t: 10, r: 95, b: 14, l: 138 };
    const siw = sW - sp.l - sp.r, sih = sH - sp.t - sp.b;
    const sSvg = svgEl("svg", { viewBox: `0 0 ${sW} ${sH}` });
    const sMax = Math.max(...sc.map((r) => r.lost_gmv_inr));
    const sStep = sih / sc.length;
    sc.forEach((r, i) => {
      const y = sp.t + i * sStep + sStep * 0.2;
      const bw = (r.lost_gmv_inr / sMax) * siw;
      sSvg.appendChild(svgEl("rect", { x: sp.l, y, width: bw, height: sStep * 0.6, rx: 3, fill: i < 2 ? "#dc2626" : "#d97706", opacity: 0.88 }));
      sSvg.appendChild(svgEl("text", { x: sp.l - 6, y: y + sStep * 0.38, "text-anchor": "end", "font-size": 9.3, fill: "#0f172a" }, r.category));
      sSvg.appendChild(svgEl("text", { x: sp.l + bw + 6, y: y + sStep * 0.38, "font-size": 9, fill: "#334155" }, `${fmtINR(r.lost_gmv_inr)} (${r.avg_fill_rate_pct.toFixed(1)}%)`));
    });
    document.getElementById("chart-stockouts").appendChild(sSvg);

    document.getElementById("basket-meta-note").textContent = `${mb.rules_found} rules across ${fmtInt(mb.total_baskets_analyzed)} baskets`;
    document.querySelector("#basket-table tbody").innerHTML = mb.top_rules.map((r) => `
      <tr>
        <td><strong>${r.antecedent}</strong></td>
        <td>${r.consequent}</td>
        <td class="num">${fmtInt(r.co_orders)}</td>
        <td class="num">${r.support_pct.toFixed(2)}%</td>
        <td class="num">${r.confidence_pct.toFixed(1)}%</td>
        <td class="num"><span class="badge badge-pass">${r.lift.toFixed(2)}×</span></td>
      </tr>
    `).join("");
  }

  renderMonthlyChart();
  renderCityChart();
  renderWaterfall();
  renderPromos();
  renderStoresTable();
  renderCohortHeatmap();
  renderRFM();
  renderExperiment();
  renderOps();
  renderForecastAndBasket();
})();
