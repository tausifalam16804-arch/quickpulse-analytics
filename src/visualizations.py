"""Publication-grade static chart suite for QuickPulse Analytics (8 high-DPI PNGs)."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any, Dict

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd

from src.config import FIGURES_DIR

logger = logging.getLogger(__name__)

# Editorial light slate palette (renders cleanly on both GitHub light & dark themes)
BG = "#FFFFFF"
PANEL = "#F8FAFC"
GRID = "#E2E8F0"
INK = "#0F172A"
MUTED = "#475569"
BLUE = "#2563EB"
INDIGO = "#6366F1"
TEAL = "#0D9488"
AMBER = "#D97706"
RED = "#DC2626"
SLATE = "#64748B"


def _apply_style() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": BG,
            "axes.facecolor": PANEL,
            "axes.edgecolor": GRID,
            "axes.linewidth": 0.9,
            "axes.grid": True,
            "grid.color": GRID,
            "grid.linewidth": 0.7,
            "grid.linestyle": "-",
            "axes.axisbelow": True,
            "font.family": "DejaVu Sans",
            "text.color": INK,
            "axes.labelcolor": MUTED,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "axes.titlesize": 12.5,
            "axes.titleweight": "bold",
            "axes.labelsize": 9.8,
            "xtick.labelsize": 8.8,
            "ytick.labelsize": 8.8,
            "legend.frameon": True,
            "legend.facecolor": BG,
            "legend.edgecolor": GRID,
            "legend.fontsize": 8.6,
        }
    )


def _fmt_lakhs(val: float, _pos: int | None = None) -> str:
    if abs(val) >= 1e7:
        return f"₹{val / 1e7:.1f}Cr"
    if abs(val) >= 1e5:
        return f"₹{val / 1e5:.1f}L"
    if abs(val) >= 1e3:
        return f"₹{val / 1e3:.0f}K"
    return f"₹{val:,.0f}"


def _short_sku_name(name: str) -> str:
    cleaned = re.sub(r"\s+\d+(\.\d+)?(ml|kg|g|m|L|pc|Pack|pack|Pulls)\b.*$", "", name).strip()
    return cleaned if len(cleaned) <= 22 else cleaned[:21].rstrip() + "…"


def _clean_spines(ax: plt.Axes) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def _plot_executive_overview(ue: Dict[str, Any], out_dir: Path) -> Path:
    monthly: pd.DataFrame = ue["monthly_df"].copy()
    city: pd.DataFrame = ue["city_df"].copy()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.2), gridspec_kw={"width_ratios": [1.45, 1.0]})
    fig.patch.set_facecolor(BG)

    x = np.arange(len(monthly))
    labels = [m[2:] for m in monthly["order_month"]]
    ax1.bar(x, monthly["gmv_inr"], color=BLUE, alpha=0.88, width=0.62, label="GMV (₹)")
    ax1.plot(x, monthly["net_revenue_inr"], color=TEAL, marker="o", linewidth=2.2, markersize=5, label="Net Revenue (₹)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, rotation=30, ha="right")
    ax1.yaxis.set_major_formatter(mtick.FuncFormatter(_fmt_lakhs))
    ax1.set_title("Monthly GMV & Net Revenue Trajectory", pad=12, loc="left")
    ax1.set_ylabel("INR (Lakhs / Crores)")
    _clean_spines(ax1)

    ax1b = ax1.twinx()
    ax1b.grid(False)
    ax1b.plot(x, monthly["cm2_margin_pct"], color=AMBER, linestyle="--", marker="s", linewidth=1.8, markersize=4.5, label="CM2 Margin (%)")
    ax1b.set_ylabel("CM2 Margin (%)", color=AMBER)
    ax1b.tick_params(axis="y", colors=AMBER)
    ax1b.spines["top"].set_visible(False)
    ax1b.set_ylim(bottom=min(0, monthly["cm2_margin_pct"].min() - 2), top=monthly["cm2_margin_pct"].max() + 6)

    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax1b.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper left", ncol=3, frameon=True)

    # City GMV vs CM2 Margin
    city_sorted = city.sort_values("gmv_inr", ascending=True)
    y = np.arange(len(city_sorted))
    bars = ax2.barh(y, city_sorted["gmv_inr"], color=INDIGO, alpha=0.88, height=0.58)
    ax2.set_yticks(y)
    ax2.set_yticklabels(city_sorted["city_name"])
    ax2.xaxis.set_major_formatter(mtick.FuncFormatter(_fmt_lakhs))
    ax2.set_title("City GMV & SLA Breach Profile", pad=12, loc="left")
    ax2.set_xlabel("Delivered GMV (INR)")
    _clean_spines(ax2)
    max_gmv = city_sorted["gmv_inr"].max()
    ax2.set_xlim(0, max_gmv * 1.38)
    for bar, (_, row) in zip(bars, city_sorted.iterrows()):
        ax2.text(
            bar.get_width() + max_gmv * 0.025,
            bar.get_y() + bar.get_height() / 2,
            f"₹{row['gmv_inr']/1e5:.1f}L | SLA {row['sla_breach_pct']:.1f}%",
            va="center",
            fontsize=8.2,
            color=INK,
            fontweight="bold",
        )

    fig.suptitle(
        "QuickPulse Analytics — 12-Month Executive Commercial Overview",
        fontsize=14.5,
        fontweight="bold",
        y=0.98,
    )
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    path = out_dir / "01_executive_overview.png"
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return path


def _plot_unit_economics_waterfall(ue: Dict[str, Any], out_dir: Path) -> Path:
    wf = ue["waterfall_per_order"]
    promo = ue["promo_df"].copy()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.8, 5.4), gridspec_kw={"width_ratios": [1.55, 1.0]})

    # Build waterfall coordinates
    running = 0.0
    bottoms, heights, colors, annotations = [], [], [], []
    for item in wf:
        val = float(item["value"])
        kind = item["kind"]
        if kind in ("total", "subtotal"):
            bottoms.append(0.0 if val >= 0 else val)
            heights.append(abs(val))
            colors.append(BLUE if kind == "total" else TEAL)
            annotations.append(f"₹{val:.1f}")
            running = val
        else:
            start = running
            end = running + val
            bottoms.append(min(start, end))
            heights.append(abs(val))
            colors.append(TEAL if val >= 0 else RED)
            annotations.append(f"{'+' if val >= 0 else '-'}₹{abs(val):.1f}")
            running = end

    x = np.arange(len(wf))
    short_labels = [
        "AOV",
        "Discount",
        "Del. Fee",
        "Plat. Fee",
        "Net Rev",
        "COGS",
        "CM1",
        "Rider",
        "Pkg",
        "PG Fee",
        "CM2",
    ]
    bars = ax1.bar(x, heights, bottom=bottoms, color=colors, width=0.66, alpha=0.92, edgecolor=BG, linewidth=0.7)
    ax1.axhline(0, color=INK, linewidth=0.9)
    max_y = max(b + h for b, h in zip(bottoms, heights))
    for bar, b, h, ann in zip(bars, bottoms, heights, annotations):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            b + h + max_y * 0.02,
            ann,
            ha="center",
            va="bottom",
            fontsize=7.9,
            fontweight="bold",
            color=INK,
        )
    ax1.set_xticks(x)
    ax1.set_xticklabels(short_labels, rotation=28, ha="right")
    ax1.set_ylim(min(0, min(bottoms) - 15), max_y * 1.15)
    ax1.set_ylabel("INR per Delivered Order")
    ax1.set_title("Per-Order Unit Economics Waterfall (AOV → CM2)", pad=12, loc="left")
    _clean_spines(ax1)

    # Promo Margin Leakage Chart
    promo_s = promo.sort_values("avg_cm2_inr", ascending=True)
    y = np.arange(len(promo_s))
    p_colors = [RED if v < 0 else (AMBER if v < 25 else TEAL) for v in promo_s["avg_cm2_inr"]]
    pbars = ax2.barh(y, promo_s["avg_cm2_inr"], color=p_colors, alpha=0.9, height=0.58)
    ax2.axvline(0, color=INK, linewidth=0.9)
    ax2.set_yticks(y)
    ax2.set_yticklabels(promo_s["promo_code"])
    ax2.set_xlabel("Avg CM2 per Delivered Order (₹)")
    ax2.set_title("Promo Code Profitability & Leakage", pad=12, loc="left")
    _clean_spines(ax2)

    xmin = min(promo_s["avg_cm2_inr"].min() - 25, -18)
    xmax = promo_s["avg_cm2_inr"].max() + 34
    ax2.set_xlim(xmin, xmax)
    for bar, (_, row) in zip(pbars, promo_s.iterrows()):
        val = row["avg_cm2_inr"]
        offset = 2.0 if val >= 0 else -2.0
        ha = "left" if val >= 0 else "right"
        ax2.text(
            val + offset,
            bar.get_y() + bar.get_height() / 2,
            f"₹{val:.1f} ({row['negative_cm2_pct']:.0f}% neg)",
            va="center",
            ha=ha,
            fontsize=7.9,
            color=INK,
            fontweight="bold",
        )

    fig.suptitle(
        "Unit Economics & Promo Margin Leakage Diagnostic",
        fontsize=14.5,
        fontweight="bold",
        y=0.98,
    )
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    path = out_dir / "02_unit_economics_waterfall.png"
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return path


def _plot_cohort_heatmap(cohort: Dict[str, Any], out_dir: Path) -> Path:
    mat: pd.DataFrame = cohort["cohort_matrix_df"].copy()
    sizes: Dict[str, int] = cohort["cohort_sizes"]

    fig, ax = plt.subplots(figsize=(12.2, 6.2))
    data = mat.to_numpy(dtype=float)
    masked = np.ma.masked_invalid(data)
    cmap = plt.get_cmap("YlGnBu").copy()
    cmap.set_bad(color="#F1F5F9")

    im = ax.imshow(masked, aspect="auto", cmap=cmap, vmin=0, vmax=100)
    cbar = fig.colorbar(im, ax=ax, fraction=0.028, pad=0.02)
    cbar.set_label("Active Retention (%)")

    y_labels = [f"{m} (n={sizes.get(m, 0)})" for m in mat.index]
    x_labels = [f"M{int(c)}" for c in mat.columns]
    ax.set_yticks(np.arange(len(y_labels)))
    ax.set_yticklabels(y_labels, fontsize=8.4)
    ax.set_xticks(np.arange(len(x_labels)))
    ax.set_xticklabels(x_labels, fontsize=8.8)
    ax.grid(False)

    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            val = data[i, j]
            if not np.isnan(val):
                tcolor = "#FFFFFF" if val >= 58 else INK
                ax.text(j, i, f"{val:.0f}%", ha="center", va="center", fontsize=7.6, color=tcolor, fontweight="bold")

    avg = cohort["avg_retention"]
    ax.set_title(
        f"Customer Cohort Retention Matrix  |  Avg M1: {avg['m1']:.1f}% · M3: {avg['m3']:.1f}% · M6: {avg['m6']:.1f}%",
        pad=14,
        loc="left",
        fontsize=13,
    )
    ax.set_xlabel("Months Since First Delivered Order")
    ax.set_ylabel("Acquisition / First-Order Cohort")
    plt.tight_layout()
    path = out_dir / "03_cohort_retention_heatmap.png"
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return path


def _plot_rfm_segments(cohort: Dict[str, Any], out_dir: Path) -> Path:
    rfm: pd.DataFrame = cohort["rfm_df"]
    summary: pd.DataFrame = cohort["rfm_summary_df"]

    palette = [TEAL, BLUE, INDIGO, AMBER, SLATE]
    seg_order = summary["segment"].tolist()
    color_map = {seg: palette[i % len(palette)] for i, seg in enumerate(seg_order)}

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.2), gridspec_kw={"width_ratios": [1.15, 1.0]})

    # Grouped comparison: Customer Share vs Revenue Share
    x = np.arange(len(summary))
    w = 0.36
    ax1.bar(x - w / 2, summary["customer_share_pct"], width=w, color=SLATE, alpha=0.78, label="Customer Share (%)")
    ax1.bar(x + w / 2, summary["revenue_share_pct"], width=w, color=BLUE, alpha=0.92, label="Net Revenue Share (%)")
    for xi, cs, rs in zip(x, summary["customer_share_pct"], summary["revenue_share_pct"]):
        ax1.text(xi - w / 2, cs + 0.9, f"{cs:.1f}%", ha="center", fontsize=8.0, color=MUTED, fontweight="bold")
        ax1.text(xi + w / 2, rs + 0.9, f"{rs:.1f}%", ha="center", fontsize=8.0, color=BLUE, fontweight="bold")
    ax1.set_xticks(x)
    ax1.set_xticklabels(summary["segment"], rotation=15, ha="right")
    ax1.set_ylabel("Share of Total (%)")
    ax1.set_ylim(0, max(summary["revenue_share_pct"].max(), summary["customer_share_pct"].max()) + 12)
    ax1.set_title(
        f"K-Means RFM Segments (k={cohort['kmeans_k']}, Silhouette={cohort['silhouette_score']:.3f})",
        pad=12,
        loc="left",
    )
    ax1.legend(loc="upper right")
    _clean_spines(ax1)

    # Scatter: Recency vs Frequency colored by Segment (sampled if > 2500 for readability)
    plot_df = rfm.sample(min(len(rfm), 2200), random_state=42)
    for seg in seg_order:
        sub = plot_df[plot_df["segment"] == seg]
        ax2.scatter(
            sub["recency_days"],
            sub["frequency"],
            s=np.clip(sub["monetary_net_rev_inr"] / 180.0, 14, 150),
            color=color_map[seg],
            alpha=0.58,
            edgecolors="none",
            label=seg,
        )
    ax2.set_xlabel("Recency (Days Since Last Order)")
    ax2.set_ylabel("Frequency (Delivered Orders)")
    ax2.set_title("Customer Value Map (Size ∝ Net Revenue)", pad=12, loc="left")
    ax2.legend(loc="upper right", markerscale=0.9)
    _clean_spines(ax2)

    fig.suptitle("RFM Behavioral Segmentation & Revenue Concentration", fontsize=14.5, fontweight="bold", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    path = out_dir / "04_rfm_segments.png"
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return path


def _plot_ab_test(ab: Dict[str, Any], out_dir: Path) -> Path:
    metrics = ab["metrics"]
    seg = pd.DataFrame(ab["segment_heterogeneity"])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.6, 5.2), gridspec_kw={"width_ratios": [1.45, 1.0]})

    # Forest plot of relative lift (%) approximated via CI / control_mean
    names, ests, err_lo, err_hi, cols = [], [], [], [], []
    for m in metrics:
        cmean = abs(m["control_mean"]) if abs(m["control_mean"]) > 1e-6 else 1.0
        rel_est = 100.0 * m["abs_lift"] / cmean
        rel_lo = 100.0 * m["ci95_low"] / cmean
        rel_hi = 100.0 * m["ci95_high"] / cmean
        names.append(m["metric"])
        ests.append(rel_est)
        err_lo.append(max(0.0, rel_est - rel_lo))
        err_hi.append(max(0.0, rel_hi - rel_est))
        if m["metric"].startswith("Guardrail"):
            cols.append(SLATE)
        elif m["significant_95"] and m["abs_lift"] > 0:
            cols.append(TEAL)
        elif m["significant_95"] and m["abs_lift"] < 0:
            cols.append(RED)
        else:
            cols.append(AMBER)

    y = np.arange(len(names))[::-1]
    ax1.axvline(0, color=INK, linestyle="--", linewidth=1.0, alpha=0.8)
    for yi, est, lo, hi, col, m in zip(y, ests, err_lo, err_hi, cols, metrics):
        ax1.errorbar(est, yi, xerr=[[lo], [hi]], fmt="o", color=col, markersize=7.5, elinewidth=2.2, capsize=4.5)
        ax1.text(
            est + hi + 1.1,
            yi,
            f"{est:+.1f}% (p={m['p_value']:.3f})",
            va="center",
            fontsize=7.9,
            color=INK,
            fontweight="bold",
        )
    ax1.set_yticks(y)
    ax1.set_yticklabels(names, fontsize=8.8)
    ax1.set_xlabel("Relative Lift vs Control (%) with 95% Bootstrap CI")
    ax1.set_title(
        f"A/B Lift Forest Plot  |  SRM p={ab['srm_check']['p_value']:.3f}  |  {ab['decision']}",
        pad=12,
        loc="left",
        fontsize=11.2,
    )
    xlim_lo = min(-12, min(e - lo for e, lo in zip(ests, err_lo)) - 5)
    xlim_hi = max(25, max(e + hi for e, hi in zip(ests, err_hi)) + 24)
    ax1.set_xlim(xlim_lo, xlim_hi)
    _clean_spines(ax1)

    # Heterogeneity check: Non-Pass vs Pass Members AOV lift
    xs = np.arange(len(seg))
    w = 0.34
    ax2.bar(xs - w / 2, seg["control_aov"], width=w, color=SLATE, alpha=0.8, label="Control (₹199)")
    ax2.bar(xs + w / 2, seg["treatment_aov"], width=w, color=BLUE, alpha=0.92, label="Treatment (₹249)")
    for xi, ca, ta, lift in zip(xs, seg["control_aov"], seg["treatment_aov"], seg["aov_lift_inr"]):
        ax2.text(
            xi,
            max(ca, ta) + 12,
            f"Lift: {'+' if lift >= 0 else ''}₹{lift:.1f}",
            ha="center",
            fontsize=8.6,
            fontweight="bold",
            color=TEAL if lift > 10 else MUTED,
        )
    ax2.set_xticks(xs)
    ax2.set_xticklabels(seg["segment"])
    ax2.set_ylabel("Average Order Value (₹)")
    ax2.set_ylim(0, max(seg["control_aov"].max(), seg["treatment_aov"].max()) + 65)
    ax2.set_title("Sanity Check: AOV Lift by Pass Status", pad=12, loc="left")
    ax2.legend(loc="lower right")
    _clean_spines(ax2)

    fig.suptitle(
        f"Experiment Readout: {ab['experiment_name']} ({ab['window']['start']} → {ab['window']['end']})",
        fontsize=13.8,
        fontweight="bold",
        y=0.98,
    )
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    path = out_dir / "05_ab_test_results.png"
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return path


def _plot_sla_and_anomalies(ue: Dict[str, Any], anom: Dict[str, Any], out_dir: Path) -> Path:
    sla_hm: pd.DataFrame = ue["sla_heatmap_df"]
    daily_net: pd.DataFrame = anom["daily_network_df"].copy()
    top_anoms: pd.DataFrame = anom["top_anomalies_df"]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13.2, 8.2), gridspec_kw={"height_ratios": [1.0, 1.05]})

    # Heatmap: Day x Hour SLA breach % (mask ultra-low-volume overnight cells < 25 orders)
    sla_vals = sla_hm.to_numpy(dtype=float).copy()
    sla_cnts = ue.get("sla_counts_df")
    if sla_cnts is not None:
        sla_vals[sla_cnts.to_numpy() < 25] = np.nan
    cmap_sla = plt.get_cmap("YlOrRd").copy()
    cmap_sla.set_bad(color="#E2E8F0")
    im = ax1.imshow(sla_vals, aspect="auto", cmap=cmap_sla, vmin=0, vmax=35)
    cbar = fig.colorbar(im, ax=ax1, fraction=0.02, pad=0.015)
    cbar.set_label("SLA Breach Rate (%)")
    ax1.set_yticks(np.arange(7))
    ax1.set_yticklabels(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
    ax1.set_xticks(np.arange(24))
    ax1.set_xticklabels([f"{h:02d}" for h in range(24)], fontsize=8.0)
    ax1.set_xlabel("Hour of Day (IST)  —  Grey cells denote low overnight volume (<25 orders)")
    ax1.set_title("SLA Breach Rate (>15 min) Heatmap — Day of Week × Hour", pad=10, loc="left")
    ax1.grid(False)

    # Network daily SLA trend + flagged anomaly dates
    dts = pd.to_datetime(daily_net["order_date"])
    roll7 = daily_net["sla_breach_pct"].rolling(7, min_periods=1).mean()
    ax2.plot(dts, daily_net["sla_breach_pct"], color=SLATE, alpha=0.38, linewidth=1.0, label="Daily SLA Breach %")
    ax2.plot(dts, roll7, color=BLUE, linewidth=2.2, label="7-Day Rolling SLA Breach %")
    y_max = float(daily_net["sla_breach_pct"].max())
    ax2.set_ylim(0, y_max * 1.18)

    # Highlight injected incident windows with labels cleanly above peak points
    for inc in anom["incident_validation"]:
        s_str, e_str = inc["window"].split(" to ")
        ax2.axvspan(pd.to_datetime(s_str), pd.to_datetime(e_str), color=RED, alpha=0.14)
        mid = pd.to_datetime(s_str) + (pd.to_datetime(e_str) - pd.to_datetime(s_str)) / 2
        ax2.text(
            mid,
            y_max * 1.12,
            inc["store_code"],
            ha="center",
            va="top",
            fontsize=7.6,
            color=RED,
            fontweight="bold",
            bbox={"boxstyle": "round,pad=0.22", "facecolor": BG, "edgecolor": RED, "alpha": 0.92},
        )

    anom_dates = pd.to_datetime(top_anoms["order_date"].unique())
    anom_pts = daily_net[pd.to_datetime(daily_net["order_date"]).isin(anom_dates)]
    ax2.scatter(
        pd.to_datetime(anom_pts["order_date"]),
        anom_pts["sla_breach_pct"],
        color=RED,
        s=32,
        zorder=5,
        label=f"Flagged Store-Day Anomalies (recall {anom['injected_incident_recall']})",
    )
    ax2.set_ylabel("SLA Breach Rate (%)")
    ax2.set_xlabel("Date")
    ax2.set_title("Daily Network SLA Breach Trend & Isolation Forest Detected Incidents", pad=10, loc="left")
    ax2.legend(loc="upper left")
    _clean_spines(ax2)

    fig.suptitle("Operational Bottlenecks & Multivariate Anomaly Detection", fontsize=14.5, fontweight="bold", y=0.985)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    path = out_dir / "06_sla_heatmap_anomalies.png"
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return path


def _plot_demand_forecast(fc: Dict[str, Any], out_dir: Path) -> Path:
    bt: pd.DataFrame = fc["backtest_df"].copy()
    fut: pd.DataFrame = fc["forecast_df"].copy()
    bmarks = pd.DataFrame(fc["benchmarks"])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.6, 5.2), gridspec_kw={"width_ratios": [1.55, 0.95]})

    bt_dt = pd.to_datetime(bt["order_date"])
    fut_dt = pd.to_datetime(fut["order_date"])
    ax1.plot(bt_dt, bt["actual_orders"], color=INK, linewidth=2.0, marker="o", markersize=3.8, label="Actual Orders (Holdout)")
    ax1.plot(bt_dt, bt["ma7_pred"], color=AMBER, linewidth=1.6, linestyle=":", label="7-Day MA (Holdout)")
    ax1.plot(bt_dt, bt["ridge_pred"], color=BLUE, linewidth=2.0, linestyle="--", label="Ridge Forecast (Holdout)")
    ax1.fill_between(bt_dt, bt["pi90_low"], bt["pi90_high"], color=BLUE, alpha=0.14, label="90% Prediction Interval")

    ax1.plot(fut_dt, fut["forecast_orders"], color=TEAL, linewidth=2.2, marker="s", markersize=4.0, label="14-Day Forward Forecast")
    ax1.fill_between(fut_dt, fut["pi90_low"], fut["pi90_high"], color=TEAL, alpha=0.16)
    ax1.axvline(bt_dt.iloc[-1], color=MUTED, linestyle=":", linewidth=1.2)
    ax1.set_title("Daily Order Demand: 30-Day Backtest & 14-Day Forecast", pad=12, loc="left")
    ax1.set_ylabel("Delivered Orders / Day")
    ax1.tick_params(axis="x", rotation=28)
    ax1.legend(loc="upper left", fontsize=8.0)
    _clean_spines(ax1)

    # Error comparison (MAPE %)
    bm_sorted = bmarks.sort_values("mape_pct", ascending=True)
    x = np.arange(len(bm_sorted))
    colors = [TEAL if i == 0 else SLATE for i in range(len(bm_sorted))]
    bars = ax2.bar(x, bm_sorted["mape_pct"], color=colors, width=0.55, alpha=0.92)
    for bar, (_, row) in zip(bars, bm_sorted.iterrows()):
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.35,
            f"{row['mape_pct']:.2f}%\n(MAE {row['mae']:.1f})",
            ha="center",
            va="bottom",
            fontsize=8.3,
            fontweight="bold",
            color=INK,
        )
    ax2.set_xticks(x)
    ax2.set_xticklabels(bm_sorted["model"], rotation=15, ha="right", fontsize=8.6)
    ax2.set_ylim(0, bm_sorted["mape_pct"].max() * 1.28)
    ax2.set_ylabel("Holdout MAPE (%) — Lower is Better")
    ax2.set_title("Model Benchmark (30-Day Holdout)", pad=12, loc="left")
    _clean_spines(ax2)

    fig.suptitle("Demand Forecasting & Walk-Forward Error Validation", fontsize=14.5, fontweight="bold", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    path = out_dir / "07_demand_forecast.png"
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return path


def _plot_basket_and_stockouts(mb: Dict[str, Any], out_dir: Path) -> Path:
    rules: pd.DataFrame = mb["top_rules_df"].head(10).copy()
    stock_cat: pd.DataFrame = mb["stockouts_by_category_df"].copy()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.8, 5.4), gridspec_kw={"width_ratios": [1.3, 1.0]})

    rules["pair"] = rules["antecedent"].map(_short_sku_name) + " → " + rules["consequent"].map(_short_sku_name)
    rules_s = rules.sort_values("lift", ascending=True)
    y = np.arange(len(rules_s))
    bars = ax1.barh(y, rules_s["lift"], color=INDIGO, alpha=0.88, height=0.62)
    ax1.set_yticks(y)
    ax1.set_yticklabels(rules_s["pair"], fontsize=8.0)
    ax1.set_xlabel("Association Lift (>1 = Stronger Co-Purchase)")
    ax1.set_title("Top Cross-Sell Product Pairs (Market Basket Lift)", pad=12, loc="left")
    ax1.set_xlim(0, rules_s["lift"].max() * 1.32)
    for bar, (_, row) in zip(bars, rules_s.iterrows()):
        ax1.text(
            bar.get_width() + 0.12,
            bar.get_y() + bar.get_height() / 2,
            f"{row['lift']:.1f}× ({row['confidence_pct']:.0f}% conf)",
            va="center",
            fontsize=7.8,
            fontweight="bold",
            color=INK,
        )
    _clean_spines(ax1)

    sc_s = stock_cat.sort_values("lost_gmv_inr", ascending=True)
    y2 = np.arange(len(sc_s))
    sc_colors = [RED if i >= len(sc_s) - 2 else AMBER for i in range(len(sc_s))]
    bars2 = ax2.barh(y2, sc_s["lost_gmv_inr"], color=sc_colors, alpha=0.88, height=0.58)
    ax2.set_yticks(y2)
    ax2.set_yticklabels(sc_s["category"], fontsize=8.6)
    ax2.xaxis.set_major_formatter(mtick.FuncFormatter(_fmt_lakhs))
    ax2.set_xlabel("Estimated Lost GMV from Stockouts (INR)")
    ax2.set_title("Stockout Revenue Loss & Fill Rate by Category", pad=12, loc="left")
    ax2.set_xlim(0, sc_s["lost_gmv_inr"].max() * 1.40)
    for bar, (_, row) in zip(bars2, sc_s.iterrows()):
        ax2.text(
            bar.get_width() + sc_s["lost_gmv_inr"].max() * 0.025,
            bar.get_y() + bar.get_height() / 2,
            f"₹{row['lost_gmv_inr']/1e5:.1f}L ({row['avg_fill_rate_pct']:.1f}% fill)",
            va="center",
            fontsize=7.9,
            fontweight="bold",
            color=INK,
        )
    _clean_spines(ax2)

    fig.suptitle("Cross-Sell Merchandising Affinity & Stockout Leakage", fontsize=14.5, fontweight="bold", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    path = out_dir / "08_basket_affinity_stockouts.png"
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return path


def generate_all_charts(
    ue: Dict[str, Any],
    cohort: Dict[str, Any],
    ab: Dict[str, Any],
    anom: Dict[str, Any],
    fc: Dict[str, Any],
    mb: Dict[str, Any],
    out_dir: Path = FIGURES_DIR,
) -> list[Path]:
    """Generate all 8 analytical figures and return their file paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    _apply_style()
    paths = [
        _plot_executive_overview(ue, out_dir),
        _plot_unit_economics_waterfall(ue, out_dir),
        _plot_cohort_heatmap(cohort, out_dir),
        _plot_rfm_segments(cohort, out_dir),
        _plot_ab_test(ab, out_dir),
        _plot_sla_and_anomalies(ue, anom, out_dir),
        _plot_demand_forecast(fc, out_dir),
        _plot_basket_and_stockouts(mb, out_dir),
    ]
    logger.info("Generated %d charts in %s", len(paths), out_dir)
    return paths
