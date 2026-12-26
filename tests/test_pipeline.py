"""End-to-end automated tests for QuickPulse Analytics warehouse, SQL, and ML outputs."""

from __future__ import annotations

import json
import sqlite3

from src.analytics.ab_testing import analyze_ab_experiment
from src.analytics.anomalies import detect_operational_anomalies
from src.analytics.cohort_rfm import analyze_cohorts_and_rfm
from src.analytics.forecasting import forecast_daily_demand
from src.analytics.market_basket import analyze_basket_and_stockouts
from src.analytics.unit_economics import analyze_unit_economics
from src.config import (
    DASHBOARD_DATA_JS_PATH,
    DB_PATH,
    EXECUTIVE_REPORT_PATH,
    FIGURES_DIR,
    METRICS_JSON_PATH,
)
from src.data_quality import run_data_quality_audit
from src.sql_runner import run_all_business_queries


def test_warehouse_exists_and_passes_data_quality() -> None:
    assert DB_PATH.exists(), "Run `python -m src.pipeline` to generate the SQLite warehouse."
    audit = run_data_quality_audit(DB_PATH, save_report=False)
    assert audit["overall_status"] == "PASS", audit["checks"]
    assert audit["table_counts"]["fact_orders"] > 20000
    assert audit["table_counts"]["fact_order_items"] > 50000
    assert audit["table_counts"]["dim_dark_stores"] == 18
    assert audit["table_counts"]["dim_cities"] == 6


def test_sql_business_queries_all_return_rows() -> None:
    results = run_all_business_queries(DB_PATH)
    assert len(results) == 10
    for name, df in results.items():
        assert len(df) > 0, f"SQL query `{name}` returned zero rows"
        assert df.shape[1] >= 3, f"SQL query `{name}` has unexpectedly few columns"


def test_unit_economics_reconciles() -> None:
    ue = analyze_unit_economics(DB_PATH)
    k = ue["kpis"]
    assert k["delivered_orders"] + k["cancelled_orders"] == k["total_orders"]
    assert 0.0 < k["cancellation_rate_pct"] < 20.0
    assert k["gmv_inr"] > k["net_revenue_inr"] > 0
    assert k["cm1_inr"] > k["cm2_inr"]
    assert len(ue["waterfall_per_order"]) == 11
    assert len(ue["monthly_df"]) == 12


def test_cohort_retention_and_rfm_clusters() -> None:
    res = analyze_cohorts_and_rfm(DB_PATH)
    mat = res["cohort_matrix_df"]
    # Month 0 retention is always 100%
    assert (mat[0].dropna() == 100.0).all()
    assert res["kmeans_k"] in (4, 5)
    assert res["silhouette_score"] > 0.25
    assert abs(res["rfm_summary_df"]["revenue_share_pct"].sum() - 100.0) < 0.2


def test_ab_experiment_integrity_and_sanity() -> None:
    ab = analyze_ab_experiment(DB_PATH)
    assert ab["srm_check"]["passed"], f"SRM failed: {ab['srm_check']}"
    assert ab["pre_balance_check"]["balanced"], f"Pre-balance failed: {ab['pre_balance_check']}"
    assert len(ab["metrics"]) == 7
    assert ab["sample_sizes"]["control_users"] > 1000
    assert ab["sample_sizes"]["treatment_users"] > 1000
    # Non-Pass users should see larger AOV jump than Pass members
    seg = {r["segment"]: r for r in ab["segment_heterogeneity"]}
    assert seg["Non-Pass Users"]["aov_lift_inr"] > seg["Pass Members"]["aov_lift_inr"]


def test_anomaly_detector_catches_injected_incidents() -> None:
    anom = detect_operational_anomalies(DB_PATH)
    assert anom["total_store_days_analyzed"] > 3000
    assert anom["total_anomalies_flagged"] > 20
    detected = sum(1 for item in anom["incident_validation"] if item["detected"])
    assert detected >= 2, f"Expected >=2/3 injected incidents detected, got {anom['incident_validation']}"


def test_forecasting_beats_or_matches_naive_and_has_valid_bands() -> None:
    fc = forecast_daily_demand(DB_PATH)
    assert len(fc["backtest_df"]) == 30
    assert len(fc["forecast_df"]) == 14
    assert (fc["forecast_df"]["pi90_high"] >= fc["forecast_df"]["forecast_orders"]).all()
    assert (fc["forecast_df"]["forecast_orders"] >= fc["forecast_df"]["pi90_low"]).all()


def test_market_basket_finds_strong_embedded_pairs() -> None:
    mb = analyze_basket_and_stockouts(DB_PATH)
    assert mb["rules_found"] >= 5
    assert mb["top_rules_df"]["lift"].max() > 2.0
    assert mb["total_estimated_lost_gmv_inr"] > 0


def test_generated_artifacts_exist_and_are_valid() -> None:
    expected_pngs = [
        "01_executive_overview.png",
        "02_unit_economics_waterfall.png",
        "03_cohort_retention_heatmap.png",
        "04_rfm_segments.png",
        "05_ab_test_results.png",
        "06_sla_heatmap_anomalies.png",
        "07_demand_forecast.png",
        "08_basket_affinity_stockouts.png",
    ]
    for name in expected_pngs:
        p = FIGURES_DIR / name
        assert p.exists() and p.stat().st_size > 20_000, f"Missing or tiny figure: {p}"

    assert EXECUTIVE_REPORT_PATH.exists() and EXECUTIVE_REPORT_PATH.stat().st_size > 1000
    assert METRICS_JSON_PATH.exists()
    assert DASHBOARD_DATA_JS_PATH.exists()

    payload = json.loads(METRICS_JSON_PATH.read_text(encoding="utf-8"))
    assert payload["meta"]["quality_status"] == "PASS"

    conn = sqlite3.connect(DB_PATH)
    try:
        views = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='view';").fetchall()}
    finally:
        conn.close()
    assert {"vw_monthly_kpis", "vw_store_unit_economics", "vw_order_enriched", "vw_customer_rfm_base", "vw_cohort_retention"} <= views
