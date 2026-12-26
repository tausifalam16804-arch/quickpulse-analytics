"""Rigorous A/B experimentation engine with SRM check, Welch t-test, bootstrap CIs & guardrails."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Dict

import numpy as np
import pandas as pd
from scipy import stats

from src.config import DB_PATH, EXP_END_DATE, EXP_NAME, EXP_START_DATE, RANDOM_SEED


def _bootstrap_diff_ci(
    rng: np.random.Generator,
    control: np.ndarray,
    treatment: np.ndarray,
    n_boot: int = 2000,
    alpha: float = 0.05,
) -> Dict[str, float]:
    n_c, n_t = len(control), len(treatment)
    diffs = np.empty(n_boot, dtype=float)
    for i in range(n_boot):
        c_s = control[rng.integers(0, n_c, size=n_c)].mean()
        t_s = treatment[rng.integers(0, n_t, size=n_t)].mean()
        diffs[i] = t_s - c_s
    lo, hi = np.quantile(diffs, [alpha / 2.0, 1.0 - alpha / 2.0])
    return {"ci_low": round(float(lo), 4), "ci_high": round(float(hi), 4)}


def _evaluate_continuous_metric(
    rng: np.random.Generator,
    name: str,
    unit: str,
    control: np.ndarray,
    treatment: np.ndarray,
    n_boot: int = 2000,
) -> Dict[str, Any]:
    mean_c = float(control.mean())
    mean_t = float(treatment.mean())
    abs_lift = mean_t - mean_c
    rel_lift_pct = (100.0 * abs_lift / mean_c) if abs(mean_c) > 1e-9 else 0.0
    t_stat, p_welch = stats.ttest_ind(treatment, control, equal_var=False)
    _, p_mwu = stats.mannwhitneyu(treatment, control, alternative="two-sided")
    boot = _bootstrap_diff_ci(rng, control, treatment, n_boot=n_boot)
    return {
        "metric": name,
        "unit": unit,
        "control_mean": round(mean_c, 3),
        "treatment_mean": round(mean_t, 3),
        "abs_lift": round(abs_lift, 3),
        "rel_lift_pct": round(rel_lift_pct, 2),
        "ci95_low": round(boot["ci_low"], 3),
        "ci95_high": round(boot["ci_high"], 3),
        "welch_t": round(float(t_stat), 3),
        "p_value": round(float(p_welch), 6),
        "mann_whitney_p": round(float(p_mwu), 6),
        "significant_95": bool(p_welch < 0.05),
    }


def _evaluate_proportion_metric(
    name: str, c_success: int, c_total: int, t_success: int, t_total: int
) -> Dict[str, Any]:
    p_c = c_success / c_total
    p_t = t_success / t_total
    diff = p_t - p_c
    p_pool = (c_success + t_success) / (c_total + t_total)
    se = float(np.sqrt(p_pool * (1.0 - p_pool) * (1.0 / c_total + 1.0 / t_total)))
    z_stat = diff / se if se > 0 else 0.0
    p_val = float(2.0 * (1.0 - stats.norm.cdf(abs(z_stat))))
    se_unpooled = float(np.sqrt(p_c * (1 - p_c) / c_total + p_t * (1 - p_t) / t_total))
    ci_lo = diff - 1.96 * se_unpooled
    ci_hi = diff + 1.96 * se_unpooled
    return {
        "metric": name,
        "unit": "%",
        "control_mean": round(100.0 * p_c, 2),
        "treatment_mean": round(100.0 * p_t, 2),
        "abs_lift": round(100.0 * diff, 2),
        "rel_lift_pct": round(100.0 * diff / p_c if p_c > 0 else 0.0, 2),
        "ci95_low": round(100.0 * ci_lo, 2),
        "ci95_high": round(100.0 * ci_hi, 2),
        "welch_t": round(float(z_stat), 3),
        "p_value": round(p_val, 6),
        "mann_whitney_p": round(p_val, 6),
        "significant_95": bool(p_val < 0.05),
    }


def analyze_ab_experiment(db_path: Path = DB_PATH) -> Dict[str, Any]:
    """Evaluate the Free Delivery Threshold experiment (₹199 vs ₹249)."""
    rng = np.random.default_rng(RANDOM_SEED + 77)
    conn = sqlite3.connect(db_path)
    try:
        assignments = pd.read_sql_query("SELECT * FROM fact_experiment_assignments;", conn)
        exp_orders = pd.read_sql_query(
            f"""SELECT o.customer_id, o.experiment_group AS variant, o.order_id,
                       o.gross_item_value_inr, o.delivery_fee_inr, o.net_revenue_inr,
                       o.cm2_inr, d.total_delivery_min, d.sla_breached, d.customer_rating
                FROM fact_orders o
                JOIN fact_deliveries d ON o.order_id = d.order_id
                WHERE o.order_status = 'Delivered'
                  AND o.order_date BETWEEN '{EXP_START_DATE}' AND '{EXP_END_DATE}'
                  AND o.experiment_group IN ('Control', 'Treatment');""",
            conn,
        )
    finally:
        conn.close()

    # 1. Sample Ratio Mismatch (SRM) check on enrolled users
    counts = assignments["variant"].value_counts()
    n_c = int(counts.get("Control", 0))
    n_t = int(counts.get("Treatment", 0))
    chi2_srm, p_srm = stats.chisquare([n_c, n_t], f_exp=[(n_c + n_t) / 2, (n_c + n_t) / 2])
    srm_passed = bool(p_srm >= 0.01)

    # 2. Pre-period covariate balance check (prior 90-day orders)
    pre_c = assignments.loc[assignments["variant"] == "Control", "prior_90d_orders"].to_numpy()
    pre_t = assignments.loc[assignments["variant"] == "Treatment", "prior_90d_orders"].to_numpy()
    _, p_pre_balance = stats.ttest_ind(pre_t, pre_c, equal_var=False)

    # 3. User-level aggregation (avoids survivorship & cluster correlation bias!)
    user_agg = (
        exp_orders.groupby("customer_id")
        .agg(
            orders=("order_id", "count"),
            gmv_inr=("gross_item_value_inr", "sum"),
            delivery_fee_inr=("delivery_fee_inr", "sum"),
            net_rev_inr=("net_revenue_inr", "sum"),
            cm2_inr=("cm2_inr", "sum"),
        )
        .reset_index()
    )
    user_panel = assignments.merge(user_agg, on="customer_id", how="left").fillna(0.0)
    user_panel["converted"] = (user_panel["orders"] > 0).astype(int)

    c_u = user_panel[user_panel["variant"] == "Control"]
    t_u = user_panel[user_panel["variant"] == "Treatment"]
    c_o = exp_orders[exp_orders["variant"] == "Control"]
    t_o = exp_orders[exp_orders["variant"] == "Treatment"]

    metrics = [
        _evaluate_proportion_metric(
            "User Conversion Rate",
            int(c_u["converted"].sum()),
            len(c_u),
            int(t_u["converted"].sum()),
            len(t_u),
        ),
        _evaluate_continuous_metric(
            rng, "Orders / Enrolled User", "orders", c_u["orders"].to_numpy(), t_u["orders"].to_numpy()
        ),
        _evaluate_continuous_metric(
            rng,
            "Average Order Value (AOV)",
            "₹",
            c_o["gross_item_value_inr"].to_numpy(),
            t_o["gross_item_value_inr"].to_numpy(),
        ),
        _evaluate_continuous_metric(
            rng,
            "Delivery Fee / Order",
            "₹",
            c_o["delivery_fee_inr"].to_numpy(),
            t_o["delivery_fee_inr"].to_numpy(),
        ),
        _evaluate_continuous_metric(
            rng, "CM2 / Order", "₹", c_o["cm2_inr"].to_numpy(), t_o["cm2_inr"].to_numpy()
        ),
        _evaluate_continuous_metric(
            rng, "CM2 / Enrolled User", "₹", c_u["cm2_inr"].to_numpy(), t_u["cm2_inr"].to_numpy()
        ),
        _evaluate_continuous_metric(
            rng,
            "Guardrail: Delivery Time",
            "min",
            c_o["total_delivery_min"].to_numpy(),
            t_o["total_delivery_min"].to_numpy(),
        ),
    ]

    # Heterogeneity by Pass membership (sanity check: Pass members shouldn't shift AOV much!)
    seg_rows = []
    for pass_flag, label in [(0, "Non-Pass Users"), (1, "Pass Members")]:
        c_sub = c_o[c_o["customer_id"].isin(c_u.loc[c_u["is_pass_member"] == pass_flag, "customer_id"])]
        t_sub = t_o[t_o["customer_id"].isin(t_u.loc[t_u["is_pass_member"] == pass_flag, "customer_id"])]
        c_us = c_u[c_u["is_pass_member"] == pass_flag]
        t_us = t_u[t_u["is_pass_member"] == pass_flag]
        aov_diff = float(t_sub["gross_item_value_inr"].mean() - c_sub["gross_item_value_inr"].mean())
        cm2_diff = float(t_us["cm2_inr"].mean() - c_us["cm2_inr"].mean())
        _, p_aov = stats.ttest_ind(
            t_sub["gross_item_value_inr"].to_numpy(),
            c_sub["gross_item_value_inr"].to_numpy(),
            equal_var=False,
        )
        seg_rows.append(
            {
                "segment": label,
                "control_aov": round(float(c_sub["gross_item_value_inr"].mean()), 2),
                "treatment_aov": round(float(t_sub["gross_item_value_inr"].mean()), 2),
                "aov_lift_inr": round(aov_diff, 2),
                "aov_p_value": round(float(p_aov), 6),
                "cm2_per_user_lift_inr": round(cm2_diff, 2),
            }
        )

    # Decision rule based on real computed results
    cm2_user_m = next(m for m in metrics if m["metric"] == "CM2 / Enrolled User")
    sla_m = next(m for m in metrics if m["metric"] == "Guardrail: Delivery Time")
    guardrail_ok = (sla_m["abs_lift"] <= 0.75) or (not sla_m["significant_95"])
    if srm_passed and cm2_user_m["abs_lift"] > 0 and cm2_user_m["significant_95"] and guardrail_ok:
        decision = "SHIP (Roll out ₹249 threshold)"
        rationale = (
            f"Statistically significant CM2/user lift (+₹{cm2_user_m['abs_lift']:.2f}, "
            f"p={cm2_user_m['p_value']:.4f}) with clean SRM check and stable delivery SLA guardrail."
        )
    elif srm_passed and cm2_user_m["abs_lift"] > 0 and guardrail_ok:
        decision = "ITERATE / EXTEND POWER"
        rationale = (
            f"Directional positive CM2/user lift (+₹{cm2_user_m['abs_lift']:.2f}) but p={cm2_user_m['p_value']:.4f} "
            "did not cross α=0.05; run 2 extra weeks or target Non-Pass users only."
        )
    else:
        decision = "DO NOT SHIP"
        rationale = "Experiment failed SRM, guardrail, or profitability criteria."

    # Approximate annualized CM2 uplift if rolled out to all enrolled-like users
    days_in_exp = (pd.Timestamp(EXP_END_DATE) - pd.Timestamp(EXP_START_DATE)).days + 1
    annual_cm2_est = (cm2_user_m["abs_lift"] * (n_c + n_t)) * (365.0 / days_in_exp)

    return {
        "experiment_name": EXP_NAME,
        "window": {"start": EXP_START_DATE, "end": EXP_END_DATE, "days": int(days_in_exp)},
        "sample_sizes": {
            "control_users": n_c,
            "treatment_users": n_t,
            "control_orders": len(c_o),
            "treatment_orders": len(t_o),
        },
        "srm_check": {
            "chi2": round(float(chi2_srm), 4),
            "p_value": round(float(p_srm), 4),
            "passed": srm_passed,
        },
        "pre_balance_check": {
            "control_prior_90d_orders": round(float(pre_c.mean()), 3),
            "treatment_prior_90d_orders": round(float(pre_t.mean()), 3),
            "p_value": round(float(p_pre_balance), 4),
            "balanced": bool(p_pre_balance >= 0.05),
        },
        "metrics": metrics,
        "segment_heterogeneity": seg_rows,
        "decision": decision,
        "rationale": rationale,
        "estimated_annual_cm2_impact_inr": round(float(annual_cm2_est), 2),
    }
