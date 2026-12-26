"""Automated data quality & accounting reconciliation suite."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

from src.config import DB_PATH, QUALITY_REPORT_PATH


def run_data_quality_audit(db_path: Path = DB_PATH, save_report: bool = True) -> Dict[str, Any]:
    """Run schema, integrity, null, range, and financial accounting reconciliation checks."""
    checks: List[Dict[str, Any]] = []

    def add_check(name: str, passed: bool, value: Any, threshold: str, detail: str = "") -> None:
        checks.append(
            {
                "check": name,
                "status": "PASS" if passed else "FAIL",
                "observed": value,
                "expectation": threshold,
                "detail": detail,
            }
        )

    conn = sqlite3.connect(db_path)
    try:
        # 1. Foreign key violations across entire warehouse
        fk_violations = conn.execute("PRAGMA foreign_key_check;").fetchall()
        add_check("Foreign key integrity", len(fk_violations) == 0, len(fk_violations), "== 0")

        # 2. Row counts per table
        table_counts = {}
        for tbl in (
            "dim_cities",
            "dim_dark_stores",
            "dim_products",
            "dim_customers",
            "dim_riders",
            "fact_orders",
            "fact_order_items",
            "fact_deliveries",
            "fact_inventory_snapshots",
            "fact_experiment_assignments",
        ):
            cnt = int(conn.execute(f"SELECT COUNT(*) FROM {tbl};").fetchone()[0])
            table_counts[tbl] = cnt
        add_check("All warehouse tables populated", all(v > 0 for v in table_counts.values()), table_counts, "All > 0")

        # 3. Duplicate order IDs & missing critical columns
        null_critical = int(
            conn.execute(
                """SELECT COUNT(*) FROM fact_orders
                   WHERE order_ts IS NULL OR order_date IS NULL OR customer_id IS NULL
                      OR store_id IS NULL OR city_id IS NULL OR order_status IS NULL;"""
            ).fetchone()[0]
        )
        add_check("No nulls in critical order fields", null_critical == 0, null_critical, "== 0")

        # 4. Exact financial accounting reconciliation
        acc_diff = conn.execute(
            """SELECT
                   MAX(ABS(net_revenue_inr - (gross_item_value_inr - discount_inr + delivery_fee_inr + platform_fee_inr))),
                   MAX(ABS(cm1_inr - (net_revenue_inr - cogs_inr))),
                   MAX(ABS(cm2_inr - (cm1_inr - rider_payout_inr - packaging_cost_inr - payment_gateway_fee_inr)))
               FROM fact_orders
               WHERE order_status = 'Delivered';"""
        ).fetchone()
        max_rev_diff, max_cm1_diff, max_cm2_diff = [round(float(x or 0.0), 4) for x in acc_diff]
        add_check(
            "Net revenue identity reconciliation",
            max_rev_diff <= 0.02,
            max_rev_diff,
            "<= ₹0.02",
            "net_revenue == gross - discount + delivery_fee + platform_fee",
        )
        add_check(
            "CM1 identity reconciliation",
            max_cm1_diff <= 0.02,
            max_cm1_diff,
            "<= ₹0.02",
            "cm1 == net_revenue - cogs",
        )
        add_check(
            "CM2 identity reconciliation",
            max_cm2_diff <= 0.02,
            max_cm2_diff,
            "<= ₹0.02",
            "cm2 == cm1 - rider_payout - packaging - pg_fee",
        )

        # 5. Order-items GMV sum matches fact_orders.gross_item_value_inr
        max_item_diff = float(
            conn.execute(
                """SELECT MAX(ABS(o.gross_item_value_inr - sub.items_gmv))
                   FROM fact_orders o
                   JOIN (SELECT order_id, ROUND(SUM(line_gmv_inr), 2) AS items_gmv
                         FROM fact_order_items GROUP BY order_id) sub
                     ON o.order_id = sub.order_id;"""
            ).fetchone()[0]
            or 0.0
        )
        add_check("Order items sum matches order GMV", max_item_diff <= 0.02, round(max_item_diff, 4), "<= ₹0.02")

        # 6. Delivered orders 1:1 with fact_deliveries
        delivered_cnt = int(
            conn.execute("SELECT COUNT(*) FROM fact_orders WHERE order_status = 'Delivered';").fetchone()[0]
        )
        deliveries_cnt = int(conn.execute("SELECT COUNT(*) FROM fact_deliveries;").fetchone()[0])
        add_check(
            "Delivered orders match delivery telemetry 1:1",
            delivered_cnt == deliveries_cnt,
            {"delivered_orders": delivered_cnt, "telemetry_rows": deliveries_cnt},
            "equal",
        )

        # 7. Delivery time decomposition & SLA flag consistency
        del_mismatch = int(
            conn.execute(
                """SELECT COUNT(*) FROM fact_deliveries
                   WHERE ABS(total_delivery_min - (pick_pack_min + rider_wait_min + transit_min)) > 0.03
                      OR (total_delivery_min > sla_target_min AND sla_breached != 1)
                      OR (total_delivery_min <= sla_target_min AND sla_breached != 0);"""
            ).fetchone()[0]
        )
        add_check("Delivery telemetry & SLA flag consistency", del_mismatch == 0, del_mismatch, "== 0")

        # 8. Negative CM2 monitoring (informational business quality metric — allowed!)
        neg_cm2 = conn.execute(
            """SELECT COUNT(*), ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM fact_orders WHERE order_status='Delivered'), 2)
               FROM fact_orders WHERE order_status = 'Delivered' AND cm2_inr < 0;"""
        ).fetchone()
        date_span = conn.execute("SELECT MIN(order_date), MAX(order_date) FROM fact_orders;").fetchone()
    finally:
        conn.close()

    passed_all = all(c["status"] == "PASS" for c in checks)
    report: Dict[str, Any] = {
        "overall_status": "PASS" if passed_all else "FAIL",
        "date_range": {"start": date_span[0], "end": date_span[1]},
        "table_counts": table_counts,
        "negative_cm2_orders": {"count": int(neg_cm2[0]), "pct_of_delivered": float(neg_cm2[1])},
        "checks": checks,
    }

    if save_report:
        QUALITY_REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")

    return report
