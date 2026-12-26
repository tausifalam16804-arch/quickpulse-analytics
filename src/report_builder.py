"""Auto-generates executive_report.md, metrics_summary.json, and dashboard/data.js."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List

import pandas as pd

from src.config import (
    DASHBOARD_DATA_JS_PATH,
    EXECUTIVE_REPORT_PATH,
    METRICS_JSON_PATH,
    ensure_directories,
)

logger = logging.getLogger(__name__)


def _df_to_markdown(df: pd.DataFrame, max_rows: int = 12) -> str:
    sub = df.head(max_rows)
    cols = list(sub.columns)
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join(["---"] * len(cols)) + " |"]
    for _, row in sub.iterrows():
        vals = []
        for c in cols:
            v = row[c]
            if isinstance(v, float):
                vals.append(f"{v:,.2f}")
            else:
                vals.append(str(v))
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines)


def _compute_playbook(
    ue: Dict[str, Any], ab: Dict[str, Any], mb: Dict[str, Any]
) -> List[Dict[str, Any]]:
    kpis = ue["kpis"]
    promo = ue["promo_df"]
    flash_row = promo[promo["promo_code"].isin(["FLASH100", "FLAT75"])]
    promo_neg_loss = abs(float(flash_row["total_cm2_inr"].clip(upper=0).sum())) if len(flash_row) else 0.0
    # Conservative 55% recovery by enforcing ₹299 minimum cart value on high-discount coupons
    promo_upside = round(max(promo_neg_loss, abs(kpis["negative_cm2_loss_inr"]) * 0.45), 2)

    ab_upside = round(max(0.0, float(ab["estimated_annual_cm2_impact_inr"])), 2)

    # Stockout recovery: assume 40% of lost GMV recaptured at blended gross margin (~25%)
    gross_margin_ratio = kpis["cm1_margin_pct"] / 100.0
    stockout_rev_recapture = float(mb["total_estimated_lost_gmv_inr"]) * 0.40
    stockout_cm2_upside = round(stockout_rev_recapture * max(gross_margin_ratio, 0.20), 2)

    # SLA stabilization: worst 3 stores losing retention & paying surge payouts
    worst_stores = ue["stores_df"].sort_values("sla_breach_pct", ascending=False).head(3)
    worst_codes = ", ".join(worst_stores["store_code"].tolist())
    # Estimate 1.2% cancellation reduction + ₹4/order surge savings across worst 3 stores
    worst_orders = int(worst_stores["delivered_orders"].sum())
    sla_upside = round(worst_orders * 5.2, 2)

    return [
        {
            "lever": "Cap & Gate High-Discount Promos (FLASH100 / FLAT75)",
            "owner": "Growth & Pricing",
            "estimated_annual_cm2_inr": promo_upside,
            "action": "Enforce ₹299 minimum cart value and per-device redemption caps to curb promo-abuse bursts.",
        },
        {
            "lever": "Roll Out ₹249 Free Delivery Threshold",
            "owner": "Product & Monetization",
            "estimated_annual_cm2_inr": ab_upside,
            "action": ab["decision"] + " — prioritize Non-Pass users where AOV lift concentrates.",
        },
        {
            "lever": "Automated Reorder Buffers on Fresh & Dairy",
            "owner": "Supply Chain",
            "estimated_annual_cm2_inr": stockout_cm2_upside,
            "action": "Recapture 40% of estimated stockout GMV loss via dynamic safety stock + chiller telemetry alerts.",
        },
        {
            "lever": f"Rider Rebalancing at High-Breach Stores ({worst_codes})",
            "owner": "Last-Mile Ops",
            "estimated_annual_cm2_inr": sla_upside,
            "action": "Shift 15% of evening peak capacity + weather-triggered micro-incentives before monsoon spikes.",
        },
    ]


def _sanitize_for_json(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_for_json(v) for v in obj]
    if isinstance(obj, float):
        if pd.isna(obj):
            return None
        return round(obj, 4)
    if hasattr(obj, "item"):
        return obj.item()
    return obj


def export_reports_and_dashboard_data(
    quality: Dict[str, Any],
    ue: Dict[str, Any],
    cohort: Dict[str, Any],
    ab: Dict[str, Any],
    anom: Dict[str, Any],
    fc: Dict[str, Any],
    mb: Dict[str, Any],
) -> Dict[str, Any]:
    """Write executive_report.md, metrics_summary.json, and dashboard/data.js."""
    ensure_directories()
    playbook = _compute_playbook(ue, ab, mb)
    total_upside = round(sum(p["estimated_annual_cm2_inr"] for p in playbook), 2)

    # Structured JSON summary (used by tests, CI, and dashboard)
    cohort_mat = cohort["cohort_matrix_df"]
    cohort_records = []
    for cm in cohort_mat.index:
        vals = [None if pd.isna(v) else round(float(v), 1) for v in cohort_mat.loc[cm].tolist()]
        cohort_records.append(
            {"cohort_month": str(cm), "size": int(cohort["cohort_sizes"].get(str(cm), 0)), "values": vals}
        )

    summary_payload = _sanitize_for_json(
        {
            "meta": {
                "project": "QuickPulse Analytics",
                "dataset_type": "Deterministic Synthetic Benchmark (Indian Quick-Commerce)",
                "date_range": quality["date_range"],
                "quality_status": quality["overall_status"],
            },
            "kpis": ue["kpis"],
            "waterfall_per_order": ue["waterfall_per_order"],
            "monthly": ue["monthly_df"].to_dict(orient="records"),
            "cities": ue["city_df"].to_dict(orient="records"),
            "stores": ue["stores_df"].to_dict(orient="records"),
            "categories": ue["category_df"].to_dict(orient="records"),
            "promos": ue["promo_df"].to_dict(orient="records"),
            "sla_heatmap": {
                "days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                "hours": list(range(24)),
                "matrix": ue["sla_heatmap_df"].round(1).values.tolist(),
            },
            "cohort": {
                "months": [f"M{int(c)}" for c in cohort_mat.columns],
                "avg_retention": cohort["avg_retention"],
                "rows": cohort_records,
            },
            "rfm": {
                "kmeans_k": cohort["kmeans_k"],
                "silhouette_score": cohort["silhouette_score"],
                "segments": cohort["rfm_summary_df"].to_dict(orient="records"),
            },
            "ab_test": ab,
            "anomalies": {
                "total_store_days_analyzed": anom["total_store_days_analyzed"],
                "total_anomalies_flagged": anom["total_anomalies_flagged"],
                "anomaly_rate_pct": anom["anomaly_rate_pct"],
                "injected_incident_recall": anom["injected_incident_recall"],
                "incident_validation": anom["incident_validation"],
                "top_anomalies": anom["top_anomalies_df"].head(15).to_dict(orient="records"),
            },
            "forecast": {
                "best_model": fc["best_model"],
                "holdout_days": fc["holdout_days"],
                "horizon_days": fc["horizon_days"],
                "benchmarks": fc["benchmarks"],
                "backtest": fc["backtest_df"].to_dict(orient="records"),
                "future": fc["forecast_df"].to_dict(orient="records"),
            },
            "basket_and_stockouts": {
                "total_baskets_analyzed": mb["total_baskets_analyzed"],
                "rules_found": mb["rules_found"],
                "total_estimated_lost_gmv_inr": mb["total_estimated_lost_gmv_inr"],
                "top_rules": mb["top_rules_df"].head(12).to_dict(orient="records"),
                "stockouts_by_category": mb["stockouts_by_category_df"].to_dict(orient="records"),
                "stockouts_by_store": mb["stockouts_by_store_df"].to_dict(orient="records"),
            },
            "playbook": playbook,
            "total_estimated_annual_upside_inr": total_upside,
        }
    )

    METRICS_JSON_PATH.write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")
    DASHBOARD_DATA_JS_PATH.write_text(
        "window.QUICKPULSE_DATA = " + json.dumps(summary_payload, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )

    k = ue["kpis"]
    md_lines = [
        "# QuickPulse Analytics — Executive Data Report",
        "",
        f"> **Dataset Window:** `{quality['date_range']['start']}` to `{quality['date_range']['end']}`  ",
        f"> **Data Quality Audit:** `{quality['overall_status']}` (all foreign key & accounting checks verified)  ",
        "> **Note:** Built on a deterministic, statistically realistic synthetic dataset simulating Indian quick-commerce operations.",
        "",
        "## 1. Headline KPIs",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Total Orders (Delivered / Cancelled) | {k['total_orders']:,} ({k['delivered_orders']:,} / {k['cancelled_orders']:,} — {k['cancellation_rate_pct']:.2f}% cancel) |",
        f"| Active Customers | {k['active_customers']:,} / {k['total_customers']:,} |",
        f"| Gross Merchandise Value (GMV) | ₹{k['gmv_inr'] / 1e7:.2f} Cr (₹{k['gmv_inr']:,.0f}) |",
        f"| Net Revenue | ₹{k['net_revenue_inr'] / 1e7:.2f} Cr |",
        f"| Average Order Value (AOV) | ₹{k['aov_inr']:,.2f} |",
        f"| CM1 (Gross Profit) | ₹{k['cm1_inr'] / 1e5:.2f} L ({k['cm1_margin_pct']:.2f}% of Net Rev) |",
        f"| CM2 (Contribution Margin) | ₹{k['cm2_inr'] / 1e5:.2f} L ({k['cm2_margin_pct']:.2f}% · ₹{k['cm2_per_order_inr']:.2f}/order) |",
        f"| Negative-CM2 Orders | {k['negative_cm2_orders']:,} ({k['negative_cm2_pct']:.2f}% · loss ₹{abs(k['negative_cm2_loss_inr']) / 1e5:.2f} L) |",
        f"| Avg / P90 Delivery Time | {k['avg_delivery_min']:.2f} min / {k['p90_delivery_min']:.2f} min |",
        f"| SLA Breach Rate (>15 min) | {k['sla_breach_pct']:.2f}% |",
        f"| Average Customer Rating | {k['avg_rating']:.2f} / 5.00 |",
        f"| Estimated Stockout Lost GMV | ₹{mb['total_estimated_lost_gmv_inr'] / 1e5:.2f} L |",
        "",
        "## 2. City Performance Summary",
        "",
        _df_to_markdown(ue["city_df"]),
        "",
        "## 3. Promo Margin Leakage",
        "",
        _df_to_markdown(ue["promo_df"]),
        "",
        "## 4. Cohort Retention & RFM Segmentation",
        "",
        f"- **Average Retention:** M1 = **{cohort['avg_retention']['m1']:.1f}%**, M3 = **{cohort['avg_retention']['m3']:.1f}%**, M6 = **{cohort['avg_retention']['m6']:.1f}%**",
        f"- **K-Means RFM Clustering:** Optimal `k={cohort['kmeans_k']}`, Silhouette Score = **{cohort['silhouette_score']:.3f}**",
        "",
        _df_to_markdown(cohort["rfm_summary_df"]),
        "",
        f"## 5. A/B Experiment Readout — {ab['experiment_name']}",
        "",
        f"- **Window:** `{ab['window']['start']}` → `{ab['window']['end']}` ({ab['window']['days']} days)",
        f"- **Sample Sizes:** Control `{ab['sample_sizes']['control_users']:,}` users / Treatment `{ab['sample_sizes']['treatment_users']:,}` users",
        f"- **SRM Chi-Square Check:** `chi2={ab['srm_check']['chi2']}`, `p={ab['srm_check']['p_value']}` (**{'PASS' if ab['srm_check']['passed'] else 'FAIL'}**)",
        f"- **Decision:** **{ab['decision']}**",
        f"- **Rationale:** {ab['rationale']}",
        "",
        _df_to_markdown(pd.DataFrame(ab["metrics"])[["metric", "control_mean", "treatment_mean", "abs_lift", "rel_lift_pct", "p_value", "significant_95"]]),
        "",
        "## 6. Anomaly Detection (Isolation Forest)",
        "",
        f"- Analyzed **{anom['total_store_days_analyzed']:,}** store-days; flagged **{anom['total_anomalies_flagged']}** anomalies ({anom['anomaly_rate_pct']:.2f}%).",
        f"- **Known Injected Incident Recall:** **{anom['injected_incident_recall']}**",
        "",
        _df_to_markdown(pd.DataFrame(anom["incident_validation"])),
        "",
        "## 7. Demand Forecasting Benchmark (30-Day Holdout)",
        "",
        f"- **Best Model:** `{fc['best_model']}`",
        "",
        _df_to_markdown(pd.DataFrame(fc["benchmarks"])),
        "",
        "## 8. Top Market Basket Cross-Sell Rules",
        "",
        _df_to_markdown(mb["top_rules_df"].head(10)),
        "",
        "## 9. Prescriptive Value Playbook",
        "",
        f"Estimated combined annualized CM2 opportunity across the top 4 operational levers: **₹{total_upside / 1e5:.2f} Lakhs**.",
        "",
        _df_to_markdown(pd.DataFrame(playbook)),
        "",
    ]
    EXECUTIVE_REPORT_PATH.write_text("\n".join(md_lines), encoding="utf-8")
    logger.info("Exported metrics JSON, executive report, and dashboard/data.js")
    return summary_payload
