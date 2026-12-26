"""Market basket association rules (Support, Confidence, Lift) & stockout recovery analytics."""

from __future__ import annotations

import sqlite3
from collections import Counter
from itertools import combinations
from pathlib import Path
from typing import Any, Dict

import pandas as pd

from src.config import DB_PATH


def analyze_basket_and_stockouts(db_path: Path = DB_PATH, min_pair_count: int = 120) -> Dict[str, Any]:
    """Compute cross-sell association rules and category/city stockout revenue loss."""
    conn = sqlite3.connect(db_path)
    try:
        baskets_df = pd.read_sql_query(
            """SELECT oi.order_id, p.product_name, p.category
               FROM fact_order_items oi
               JOIN fact_orders o ON oi.order_id = o.order_id
               JOIN dim_products p ON oi.product_id = p.product_id
               WHERE o.order_status = 'Delivered'
               ORDER BY oi.order_id;""",
            conn,
        )
        stockouts_cat = pd.read_sql_query(
            """SELECT category,
                      SUM(stockout_events) AS stockout_events,
                      ROUND(SUM(stockout_minutes), 1) AS stockout_minutes,
                      ROUND(100.0 * AVG(fill_rate), 2) AS avg_fill_rate_pct,
                      ROUND(SUM(estimated_lost_gmv_inr), 2) AS lost_gmv_inr
               FROM fact_inventory_snapshots
               GROUP BY category
               ORDER BY lost_gmv_inr DESC;""",
            conn,
        )
        stockouts_store = pd.read_sql_query(
            """SELECT s.store_code, c.city_name,
                      SUM(inv.stockout_events) AS stockout_events,
                      ROUND(100.0 * AVG(inv.fill_rate), 2) AS avg_fill_rate_pct,
                      ROUND(SUM(inv.estimated_lost_gmv_inr), 2) AS lost_gmv_inr
               FROM fact_inventory_snapshots inv
               JOIN dim_dark_stores s ON inv.store_id = s.store_id
               JOIN dim_cities c ON s.city_id = c.city_id
               GROUP BY s.store_code, c.city_name
               ORDER BY lost_gmv_inr DESC
               LIMIT 10;""",
            conn,
        )
    finally:
        conn.close()

    # Build distinct item sets per order
    order_items_map = baskets_df.groupby("order_id")["product_name"].unique()
    n_orders = int(len(order_items_map))

    item_counts: Counter[str] = Counter()
    pair_counts: Counter[tuple[str, str]] = Counter()
    for items in order_items_map:
        uniq = sorted(set(str(x) for x in items))
        item_counts.update(uniq)
        if len(uniq) >= 2:
            for a, b in combinations(uniq, 2):
                pair_counts[(a, b)] += 1

    rules = []
    for (a, b), co_cnt in pair_counts.items():
        if co_cnt < min_pair_count:
            continue
        supp_ab = co_cnt / n_orders
        supp_a = item_counts[a] / n_orders
        supp_b = item_counts[b] / n_orders
        conf_a_b = co_cnt / item_counts[a]
        conf_b_a = co_cnt / item_counts[b]
        lift = supp_ab / (supp_a * supp_b)
        if lift >= 1.5:
            # Show dominant direction as rule antecedent -> consequent
            if conf_a_b >= conf_b_a:
                ant, cons, conf = a, b, conf_a_b
            else:
                ant, cons, conf = b, a, conf_b_a
            rules.append(
                {
                    "antecedent": ant,
                    "consequent": cons,
                    "co_orders": int(co_cnt),
                    "support_pct": round(100.0 * supp_ab, 2),
                    "confidence_pct": round(100.0 * conf, 2),
                    "lift": round(float(lift), 2),
                }
            )

    rules_df = (
        pd.DataFrame(rules)
        .sort_values(["lift", "co_orders"], ascending=[False, False])
        .reset_index(drop=True)
    )

    total_lost_gmv = float(stockouts_cat["lost_gmv_inr"].sum())
    return {
        "total_baskets_analyzed": n_orders,
        "rules_found": int(len(rules_df)),
        "top_rules_df": rules_df.head(15),
        "stockouts_by_category_df": stockouts_cat,
        "stockouts_by_store_df": stockouts_store,
        "total_estimated_lost_gmv_inr": round(total_lost_gmv, 2),
    }
