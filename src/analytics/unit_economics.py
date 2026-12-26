"""Executive KPIs, unit economics waterfall, and store/category profitability."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Dict

import pandas as pd

from src.config import DB_PATH


def analyze_unit_economics(db_path: Path = DB_PATH) -> Dict[str, Any]:
    """Compute top-line KPIs, per-order CM1/CM2 waterfall, monthly trends & store CM3."""
    conn = sqlite3.connect(db_path)
    try:
        monthly = pd.read_sql_query("SELECT * FROM vw_monthly_kpis;", conn)
        stores = pd.read_sql_query("SELECT * FROM vw_store_unit_economics;", conn)
        orders_del = pd.read_sql_query(
            """SELECT o.*, d.total_delivery_min, d.pick_pack_min, d.rider_wait_min,
                      d.transit_min, d.sla_breached, d.customer_rating, c.city_name
               FROM fact_orders o
               JOIN fact_deliveries d ON o.order_id = d.order_id
               JOIN dim_cities c ON o.city_id = c.city_id
               WHERE o.order_status = 'Delivered';""",
            conn,
        )
        total_orders = int(conn.execute("SELECT COUNT(*) FROM fact_orders;").fetchone()[0])
        cancelled_orders = int(
            conn.execute("SELECT COUNT(*) FROM fact_orders WHERE order_status='Cancelled';").fetchone()[0]
        )
        total_customers = int(conn.execute("SELECT COUNT(*) FROM dim_customers;").fetchone()[0])
        active_customers = int(orders_del["customer_id"].nunique())
        total_fixed_cost = float(
            conn.execute("SELECT SUM(monthly_fixed_cost_inr) * 12 FROM dim_dark_stores;").fetchone()[0]
        )
        cat_df = pd.read_sql_query(
            """SELECT p.category,
                      SUM(oi.qty) AS units_sold,
                      ROUND(SUM(oi.line_gmv_inr), 2) AS gmv_inr,
                      ROUND(SUM(oi.line_gmv_inr - oi.line_cogs_inr), 2) AS gross_profit_inr,
                      ROUND(100.0 * SUM(oi.line_gmv_inr - oi.line_cogs_inr) / NULLIF(SUM(oi.line_gmv_inr), 0), 2) AS gross_margin_pct
               FROM fact_order_items oi
               JOIN fact_orders o ON oi.order_id = o.order_id
               JOIN dim_products p ON oi.product_id = p.product_id
               WHERE o.order_status = 'Delivered'
               GROUP BY p.category
               ORDER BY gmv_inr DESC;""",
            conn,
        )
        promo_df = pd.read_sql_query(
            """SELECT promo_code,
                      COUNT(*) AS orders,
                      ROUND(AVG(gross_item_value_inr), 2) AS avg_aov_inr,
                      ROUND(SUM(discount_inr), 2) AS total_discount_inr,
                      ROUND(AVG(cm2_inr), 2) AS avg_cm2_inr,
                      ROUND(SUM(cm2_inr), 2) AS total_cm2_inr,
                      SUM(CASE WHEN cm2_inr < 0 THEN 1 ELSE 0 END) AS negative_cm2_orders,
                      ROUND(100.0 * SUM(CASE WHEN cm2_inr < 0 THEN 1 ELSE 0 END) / COUNT(*), 2) AS negative_cm2_pct
               FROM fact_orders
               WHERE order_status = 'Delivered'
               GROUP BY promo_code
               ORDER BY negative_cm2_orders DESC;""",
            conn,
        )
        city_df = pd.read_sql_query(
            """SELECT c.city_name,
                      COUNT(*) AS delivered_orders,
                      ROUND(SUM(o.gross_item_value_inr), 2) AS gmv_inr,
                      ROUND(SUM(o.net_revenue_inr), 2) AS net_revenue_inr,
                      ROUND(SUM(o.cm2_inr), 2) AS cm2_inr,
                      ROUND(AVG(o.gross_item_value_inr), 2) AS aov_inr,
                      ROUND(AVG(d.total_delivery_min), 2) AS avg_delivery_min,
                      ROUND(100.0 * AVG(d.sla_breached), 2) AS sla_breach_pct,
                      ROUND(AVG(d.customer_rating), 2) AS avg_rating
               FROM fact_orders o
               JOIN dim_cities c ON o.city_id = c.city_id
               JOIN fact_deliveries d ON o.order_id = d.order_id
               WHERE o.order_status = 'Delivered'
               GROUP BY c.city_name
               ORDER BY gmv_inr DESC;""",
            conn,
        )
    finally:
        conn.close()

    n_del = len(orders_del)
    gmv = float(orders_del["gross_item_value_inr"].sum())
    discount = float(orders_del["discount_inr"].sum())
    del_fee = float(orders_del["delivery_fee_inr"].sum())
    plat_fee = float(orders_del["platform_fee_inr"].sum())
    net_rev = float(orders_del["net_revenue_inr"].sum())
    cogs = float(orders_del["cogs_inr"].sum())
    cm1 = float(orders_del["cm1_inr"].sum())
    rider_payout = float(orders_del["rider_payout_inr"].sum())
    pkg_cost = float(orders_del["packaging_cost_inr"].sum())
    pg_fee = float(orders_del["payment_gateway_fee_inr"].sum())
    cm2 = float(orders_del["cm2_inr"].sum())
    cm3 = cm2 - total_fixed_cost

    # Waterfall per delivered order
    waterfall_per_order = [
        {"step": "Gross Item Value (AOV)", "value": round(gmv / n_del, 2), "kind": "total"},
        {"step": "Promo Discounts", "value": round(-discount / n_del, 2), "kind": "delta"},
        {"step": "Delivery Fees", "value": round(del_fee / n_del, 2), "kind": "delta"},
        {"step": "Platform Fee", "value": round(plat_fee / n_del, 2), "kind": "delta"},
        {"step": "Net Revenue", "value": round(net_rev / n_del, 2), "kind": "subtotal"},
        {"step": "COGS", "value": round(-cogs / n_del, 2), "kind": "delta"},
        {"step": "CM1 (Gross Profit)", "value": round(cm1 / n_del, 2), "kind": "subtotal"},
        {"step": "Rider Payout", "value": round(-rider_payout / n_del, 2), "kind": "delta"},
        {"step": "Packaging Cost", "value": round(-pkg_cost / n_del, 2), "kind": "delta"},
        {"step": "Payment Fee", "value": round(-pg_fee / n_del, 2), "kind": "delta"},
        {"step": "CM2 / Order", "value": round(cm2 / n_del, 2), "kind": "total"},
    ]

    kpis = {
        "total_orders": total_orders,
        "delivered_orders": n_del,
        "cancelled_orders": cancelled_orders,
        "cancellation_rate_pct": round(100.0 * cancelled_orders / total_orders, 2),
        "total_customers": total_customers,
        "active_customers": active_customers,
        "gmv_inr": round(gmv, 2),
        "discount_inr": round(discount, 2),
        "discount_pct_of_gmv": round(100.0 * discount / gmv, 2),
        "net_revenue_inr": round(net_rev, 2),
        "cm1_inr": round(cm1, 2),
        "cm1_margin_pct": round(100.0 * cm1 / net_rev, 2),
        "cm2_inr": round(cm2, 2),
        "cm2_margin_pct": round(100.0 * cm2 / net_rev, 2),
        "cm2_per_order_inr": round(cm2 / n_del, 2),
        "annual_fixed_cost_inr": round(total_fixed_cost, 2),
        "cm3_inr": round(cm3, 2),
        "aov_inr": round(gmv / n_del, 2),
        "avg_delivery_min": round(float(orders_del["total_delivery_min"].mean()), 2),
        "p90_delivery_min": round(float(orders_del["total_delivery_min"].quantile(0.90)), 2),
        "sla_breach_pct": round(100.0 * float(orders_del["sla_breached"].mean()), 2),
        "avg_rating": round(float(orders_del["customer_rating"].mean()), 2),
        "negative_cm2_orders": int((orders_del["cm2_inr"] < 0).sum()),
        "negative_cm2_loss_inr": round(float(orders_del.loc[orders_del["cm2_inr"] < 0, "cm2_inr"].sum()), 2),
        "negative_cm2_pct": round(100.0 * float((orders_del["cm2_inr"] < 0).mean()), 2),
        "substitution_rate_pct": round(100.0 * float(orders_del["is_stockout_substituted"].mean()), 2),
    }

    # Hourly x Day-of-week delivery heatmap matrix (7 days Mon..Sun x 24 hours)
    orders_del["dow"] = pd.to_datetime(orders_del["order_date"]).dt.day_of_week
    sla_pivot = (
        orders_del.pivot_table(index="dow", columns="order_hour", values="sla_breached", aggfunc="mean")
        .reindex(index=range(7), columns=range(24))
        .fillna(0.0)
        * 100.0
    )
    sla_counts = (
        orders_del.pivot_table(index="dow", columns="order_hour", values="order_id", aggfunc="count")
        .reindex(index=range(7), columns=range(24))
        .fillna(0)
    )

    return {
        "kpis": kpis,
        "waterfall_per_order": waterfall_per_order,
        "monthly_df": monthly,
        "stores_df": stores,
        "city_df": city_df,
        "category_df": cat_df,
        "promo_df": promo_df,
        "sla_heatmap_df": sla_pivot,
        "sla_counts_df": sla_counts,
    }
