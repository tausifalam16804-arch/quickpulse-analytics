"""Multivariate operational anomaly detection using Isolation Forest + robust Z-scores."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from src.config import DB_PATH, INJECTED_INCIDENTS, RANDOM_SEED


def detect_operational_anomalies(db_path: Path = DB_PATH) -> Dict[str, Any]:
    """Detect abnormal dark-store days across SLA, promo leakage, margin & substitution."""
    conn = sqlite3.connect(db_path)
    try:
        daily_store = pd.read_sql_query(
            """SELECT
                   o.order_date,
                   s.store_code,
                   c.city_name,
                   COUNT(*) AS orders,
                   ROUND(AVG(d.total_delivery_min), 2) AS avg_delivery_min,
                   ROUND(100.0 * AVG(d.sla_breached), 2) AS sla_breach_pct,
                   ROUND(100.0 * SUM(o.discount_inr) / NULLIF(SUM(o.gross_item_value_inr), 0), 2) AS discount_rate_pct,
                   ROUND(100.0 * AVG(CASE WHEN o.cm2_inr < 0 THEN 1.0 ELSE 0.0 END), 2) AS neg_cm2_pct,
                   ROUND(AVG(o.cm2_inr), 2) AS avg_cm2_inr,
                   ROUND(100.0 * AVG(o.is_stockout_substituted), 2) AS substitution_pct
               FROM fact_orders o
               JOIN dim_dark_stores s ON o.store_id = s.store_id
               JOIN dim_cities c ON o.city_id = c.city_id
               JOIN fact_deliveries d ON o.order_id = d.order_id
               WHERE o.order_status = 'Delivered'
               GROUP BY o.order_date, s.store_code, c.city_name
               HAVING COUNT(*) >= 3
               ORDER BY o.order_date, s.store_code;""",
            conn,
        )
        daily_network = pd.read_sql_query(
            """SELECT
                   o.order_date,
                   COUNT(*) AS orders,
                   ROUND(AVG(d.total_delivery_min), 2) AS avg_delivery_min,
                   ROUND(100.0 * AVG(d.sla_breached), 2) AS sla_breach_pct,
                   ROUND(AVG(o.cm2_inr), 2) AS avg_cm2_inr
               FROM fact_orders o
               JOIN fact_deliveries d ON o.order_id = d.order_id
               WHERE o.order_status = 'Delivered'
               GROUP BY o.order_date
               ORDER BY o.order_date;""",
            conn,
        )
    finally:
        conn.close()

    feat_cols = [
        "avg_delivery_min",
        "sla_breach_pct",
        "discount_rate_pct",
        "neg_cm2_pct",
        "substitution_pct",
    ]
    scaler = StandardScaler()
    X = scaler.fit_transform(daily_store[feat_cols].to_numpy())

    # Fit Isolation Forest on store-day operational vectors
    iso = IsolationForest(contamination=0.015, random_state=RANDOM_SEED, n_estimators=200)
    preds = iso.fit_predict(X)
    scores = iso.decision_function(X)

    daily_store["iso_anomaly"] = (preds == -1).astype(int)
    daily_store["anomaly_score"] = (-scores).round(4)  # Higher = more anomalous

    # Compute per-feature z-score to attribute primary root cause cleanly
    z_df = pd.DataFrame(X, columns=feat_cols)
    root_causes: List[str] = []
    for idx in range(len(daily_store)):
        row_z = z_df.iloc[idx]
        if row_z["substitution_pct"] >= 3.0:
            root_causes.append("Stockout / Cold-Chain Spike")
        elif row_z["discount_rate_pct"] >= 2.8 or row_z["neg_cm2_pct"] >= 2.8:
            root_causes.append("Promo Margin Leakage")
        elif row_z["sla_breach_pct"] >= 2.2 or row_z["avg_delivery_min"] >= 2.2:
            root_causes.append("SLA / Delivery Congestion")
        else:
            root_causes.append("Multi-Factor Drift")
    daily_store["root_cause"] = root_causes

    anomalies = (
        daily_store[daily_store["iso_anomaly"] == 1]
        .sort_values("anomaly_score", ascending=False)
        .reset_index(drop=True)
    )

    # Benchmark recall against the 3 known injected operational incident windows
    incident_validation = []
    for inc in INJECTED_INCIDENTS:
        matched = anomalies[
            (anomalies["store_code"] == inc["store_code"])
            & (anomalies["order_date"] >= inc["start_date"])
            & (anomalies["order_date"] <= inc["end_date"])
        ]
        incident_validation.append(
            {
                "incident_id": inc["incident_id"],
                "store_code": inc["store_code"],
                "type": inc["type"],
                "window": f"{inc['start_date']} to {inc['end_date']}",
                "detected_days": int(len(matched)),
                "detected": bool(len(matched) > 0),
                "peak_score": round(float(matched["anomaly_score"].max()), 4) if len(matched) else 0.0,
            }
        )

    detected_count = sum(1 for item in incident_validation if item["detected"])

    return {
        "total_store_days_analyzed": int(len(daily_store)),
        "total_anomalies_flagged": int(len(anomalies)),
        "anomaly_rate_pct": round(100.0 * len(anomalies) / len(daily_store), 2),
        "injected_incident_recall": f"{detected_count}/{len(INJECTED_INCIDENTS)}",
        "incident_validation": incident_validation,
        "top_anomalies_df": anomalies.head(20),
        "daily_network_df": daily_network,
    }
