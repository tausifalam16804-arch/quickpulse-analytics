"""Cohort retention analysis & unsupervised K-Means RFM customer segmentation."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Dict

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

from src.config import DB_PATH, RANDOM_SEED


def analyze_cohorts_and_rfm(db_path: Path = DB_PATH) -> Dict[str, Any]:
    """Build 12-month cohort retention matrix and K-Means RFM clusters."""
    conn = sqlite3.connect(db_path)
    try:
        cohort_long = pd.read_sql_query("SELECT * FROM vw_cohort_retention;", conn)
        rfm = pd.read_sql_query("SELECT * FROM vw_customer_rfm_base;", conn)
    finally:
        conn.close()

    # Pivot retention matrix
    cohort_matrix = cohort_long.pivot(
        index="cohort_month", columns="month_index", values="retention_pct"
    ).sort_index()
    cohort_sizes = (
        cohort_long[cohort_long["month_index"] == 0][["cohort_month", "cohort_size"]]
        .set_index("cohort_month")["cohort_size"]
        .to_dict()
    )

    # K-Means clustering on log-transformed RFM + basket + rating signal
    features = pd.DataFrame(
        {
            "log_recency": np.log1p(rfm["recency_days"].clip(lower=0)),
            "log_frequency": np.log1p(rfm["frequency"].clip(lower=0)),
            "log_monetary": np.log1p(rfm["monetary_net_rev_inr"].clip(lower=0)),
        }
    )
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(features)

    # Pick k in [4, 5] with best silhouette (balanced business interpretability)
    best_k = 4
    best_sil = -1.0
    for k in (4, 5):
        km = KMeans(n_clusters=k, n_init=20, random_state=RANDOM_SEED)
        labels = km.fit_predict(X_scaled)
        sil = float(silhouette_score(X_scaled, labels))
        if sil > best_sil:
            best_sil = sil
            best_k = k

    km_final = KMeans(n_clusters=best_k, n_init=25, random_state=RANDOM_SEED)
    rfm["cluster"] = km_final.fit_predict(X_scaled)

    # Assign human-readable persona names deterministically based on cluster centroids
    summary_raw = (
        rfm.groupby("cluster")
        .agg(
            customers=("customer_id", "count"),
            avg_recency_days=("recency_days", "mean"),
            avg_frequency=("frequency", "mean"),
            avg_monetary_inr=("monetary_net_rev_inr", "mean"),
            avg_cm2_inr=("lifetime_cm2_inr", "mean"),
            total_net_rev_inr=("monetary_net_rev_inr", "sum"),
            total_cm2_inr=("lifetime_cm2_inr", "sum"),
            pass_member_pct=("is_pass_member", lambda s: 100.0 * s.mean()),
            avg_rating=("avg_rating", "mean"),
        )
        .reset_index()
    )

    # Composite value score for deterministic labeling
    summary_raw["val_score"] = (
        summary_raw["avg_monetary_inr"].rank(pct=True)
        + summary_raw["avg_frequency"].rank(pct=True)
        - summary_raw["avg_recency_days"].rank(pct=True)
    )
    summary_raw = summary_raw.sort_values("val_score", ascending=False).reset_index(drop=True)

    persona_names = {
        4: ["Champions", "Loyal Core", "Occasional / At-Risk", "Hibernating"],
        5: ["Champions", "Loyal Core", "Growing Regulars", "At-Risk", "Hibernating"],
    }[best_k]
    cluster_to_name = {
        int(row["cluster"]): persona_names[idx] for idx, row in summary_raw.iterrows()
    }
    rfm["segment"] = rfm["cluster"].map(cluster_to_name)
    summary_raw["segment"] = summary_raw["cluster"].map(cluster_to_name)

    total_rev = float(summary_raw["total_net_rev_inr"].sum())
    total_cust = float(summary_raw["customers"].sum())
    summary_raw["customer_share_pct"] = (100.0 * summary_raw["customers"] / total_cust).round(2)
    summary_raw["revenue_share_pct"] = (100.0 * summary_raw["total_net_rev_inr"] / total_rev).round(2)
    for col in ("avg_recency_days", "avg_frequency", "avg_monetary_inr", "avg_cm2_inr", "pass_member_pct", "avg_rating"):
        summary_raw[col] = summary_raw[col].round(2)
    summary_raw["total_net_rev_inr"] = summary_raw["total_net_rev_inr"].round(2)
    summary_raw["total_cm2_inr"] = summary_raw["total_cm2_inr"].round(2)

    # Compute average M1, M3, M6 retention across mature cohorts
    avg_m1 = float(cohort_matrix[1].dropna().mean()) if 1 in cohort_matrix.columns else 0.0
    avg_m3 = float(cohort_matrix[3].dropna().mean()) if 3 in cohort_matrix.columns else 0.0
    avg_m6 = float(cohort_matrix[6].dropna().mean()) if 6 in cohort_matrix.columns else 0.0

    return {
        "cohort_matrix_df": cohort_matrix,
        "cohort_sizes": {k: int(v) for k, v in cohort_sizes.items()},
        "avg_retention": {"m1": round(avg_m1, 2), "m3": round(avg_m3, 2), "m6": round(avg_m6, 2)},
        "rfm_df": rfm,
        "rfm_summary_df": summary_raw.drop(columns=["val_score"]),
        "kmeans_k": best_k,
        "silhouette_score": round(best_sil, 4),
    }
