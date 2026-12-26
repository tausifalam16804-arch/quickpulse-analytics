"""Single-command end-to-end pipeline for QuickPulse Analytics.

Usage:
    python -m src.pipeline
"""

from __future__ import annotations

import logging
import time

from src.analytics.ab_testing import analyze_ab_experiment
from src.analytics.anomalies import detect_operational_anomalies
from src.analytics.cohort_rfm import analyze_cohorts_and_rfm
from src.analytics.forecasting import forecast_daily_demand
from src.analytics.market_basket import analyze_basket_and_stockouts
from src.analytics.unit_economics import analyze_unit_economics
from src.config import DB_PATH, ensure_directories
from src.data_generator import generate_dataset
from src.data_quality import run_data_quality_audit
from src.report_builder import export_reports_and_dashboard_data
from src.sql_runner import run_all_business_queries
from src.visualizations import generate_all_charts
from src.warehouse import build_warehouse


def run_pipeline() -> dict:
    """Execute full ETL -> Warehouse -> Audit -> SQL -> Analytics -> Charts -> Report."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s", datefmt="%H:%M:%S")
    t0 = time.perf_counter()
    ensure_directories()

    logging.info("1/7 Generating deterministic quick-commerce dataset...")
    tables = generate_dataset(output_to_disk=True)

    logging.info("2/7 Building normalized SQLite warehouse & KPI views...")
    build_warehouse(tables, DB_PATH)

    logging.info("3/7 Running automated data quality & accounting reconciliation...")
    quality = run_data_quality_audit(DB_PATH, save_report=True)
    if quality["overall_status"] != "PASS":
        raise RuntimeError(f"Data quality audit failed: {quality['checks']}")

    logging.info("4/7 Executing SQL business query suite...")
    sql_results = run_all_business_queries(DB_PATH)
    logging.info("Executed %d named SQL business queries successfully", len(sql_results))

    logging.info("5/7 Running statistical, ML, experimentation & forecasting engines...")
    ue = analyze_unit_economics(DB_PATH)
    cohort = analyze_cohorts_and_rfm(DB_PATH)
    ab = analyze_ab_experiment(DB_PATH)
    anom = detect_operational_anomalies(DB_PATH)
    fc = forecast_daily_demand(DB_PATH)
    mb = analyze_basket_and_stockouts(DB_PATH)

    logging.info("6/7 Rendering 8 high-DPI analytical visualizations...")
    generate_all_charts(ue, cohort, ab, anom, fc, mb)

    logging.info("7/7 Exporting executive report, JSON metrics & interactive dashboard data...")
    payload = export_reports_and_dashboard_data(quality, ue, cohort, ab, anom, fc, mb)

    elapsed = time.perf_counter() - t0
    k = ue["kpis"]
    logging.info(
        "DONE in %.1fs | Orders=%s | GMV=₹%.2fCr | CM2=%.2f%% | SLA Breach=%.2f%% | A/B=%s | Recall=%s",
        elapsed,
        f"{k['delivered_orders']:,}",
        k["gmv_inr"] / 1e7,
        k["cm2_margin_pct"],
        k["sla_breach_pct"],
        ab["decision"],
        anom["injected_incident_recall"],
    )
    return payload


if __name__ == "__main__":
    run_pipeline()
