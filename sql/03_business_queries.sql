-- QuickPulse Analytics: Executive Business SQL Queries (CTEs & Window Functions)
-- Query names are parsed by src/sql_runner.py using `-- @query: <name>` markers.

-- @query: city_performance_ranking
WITH city_stats AS (
    SELECT
        city_name,
        city_tier,
        COUNT(*) AS delivered_orders,
        COUNT(DISTINCT customer_id) AS unique_customers,
        ROUND(SUM(gross_item_value_inr), 2) AS gmv_inr,
        ROUND(SUM(net_revenue_inr), 2) AS net_revenue_inr,
        ROUND(SUM(cm2_inr), 2) AS cm2_inr,
        ROUND(AVG(gross_item_value_inr), 2) AS aov_inr,
        ROUND(AVG(total_delivery_min), 2) AS avg_delivery_min,
        ROUND(100.0 * AVG(sla_breached), 2) AS sla_breach_pct,
        ROUND(100.0 * SUM(discount_inr) / NULLIF(SUM(gross_item_value_inr), 0), 2) AS discount_rate_pct
    FROM vw_order_enriched
    WHERE order_status = 'Delivered'
    GROUP BY city_name, city_tier
)
SELECT
    *,
    ROUND(100.0 * gmv_inr / SUM(gmv_inr) OVER (), 2) AS gmv_share_pct,
    ROUND(100.0 * cm2_inr / NULLIF(net_revenue_inr, 0), 2) AS cm2_margin_pct,
    RANK() OVER (ORDER BY cm2_inr DESC) AS cm2_rank
FROM city_stats
ORDER BY cm2_inr DESC;

-- @query: promo_margin_leakage
SELECT
    promo_code,
    COUNT(*) AS orders,
    ROUND(AVG(gross_item_value_inr), 2) AS avg_aov_inr,
    ROUND(AVG(discount_inr), 2) AS avg_discount_inr,
    ROUND(SUM(discount_inr), 2) AS total_discount_inr,
    ROUND(AVG(cm2_inr), 2) AS avg_cm2_inr,
    ROUND(SUM(cm2_inr), 2) AS total_cm2_inr,
    SUM(CASE WHEN cm2_inr < 0 THEN 1 ELSE 0 END) AS negative_cm2_orders,
    ROUND(100.0 * SUM(CASE WHEN cm2_inr < 0 THEN 1 ELSE 0 END) / COUNT(*), 2) AS negative_cm2_pct
FROM fact_orders
WHERE order_status = 'Delivered'
GROUP BY promo_code
ORDER BY negative_cm2_orders DESC;

-- @query: category_margin_and_velocity
SELECT
    p.category,
    COUNT(DISTINCT p.product_id) AS active_skus,
    SUM(oi.qty) AS total_units_sold,
    ROUND(SUM(oi.line_gmv_inr), 2) AS gross_sales_inr,
    ROUND(SUM(oi.line_gmv_inr - oi.line_cogs_inr), 2) AS gross_profit_inr,
    ROUND(100.0 * SUM(oi.line_gmv_inr - oi.line_cogs_inr) / NULLIF(SUM(oi.line_gmv_inr), 0), 2) AS gross_margin_pct,
    ROUND(100.0 * SUM(oi.line_gmv_inr) / SUM(SUM(oi.line_gmv_inr)) OVER (), 2) AS gmv_share_pct
FROM fact_order_items oi
JOIN fact_orders o ON oi.order_id = o.order_id
JOIN dim_products p ON oi.product_id = p.product_id
WHERE o.order_status = 'Delivered'
GROUP BY p.category
ORDER BY gross_profit_inr DESC;

-- @query: rolling_7day_sla_trend
WITH daily AS (
    SELECT
        order_date,
        COUNT(*) AS orders,
        ROUND(AVG(total_delivery_min), 2) AS avg_delivery_min,
        ROUND(100.0 * AVG(sla_breached), 2) AS sla_breach_pct
    FROM vw_order_enriched
    WHERE order_status = 'Delivered'
    GROUP BY order_date
)
SELECT
    order_date,
    orders,
    avg_delivery_min,
    sla_breach_pct,
    ROUND(AVG(sla_breach_pct) OVER (ORDER BY order_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 2) AS rolling_7d_breach_pct,
    ROUND(AVG(orders) OVER (ORDER BY order_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 2) AS rolling_7d_orders
FROM daily
ORDER BY order_date;

-- @query: top_basket_pairs_sql
WITH order_products AS (
    SELECT DISTINCT oi.order_id, p.product_id, p.product_name, p.category
    FROM fact_order_items oi
    JOIN fact_orders o ON oi.order_id = o.order_id
    JOIN dim_products p ON oi.product_id = p.product_id
    WHERE o.order_status = 'Delivered'
),
pair_counts AS (
    SELECT
        a.product_name AS product_a,
        b.product_name AS product_b,
        COUNT(*) AS co_orders
    FROM order_products a
    JOIN order_products b
        ON a.order_id = b.order_id AND a.product_id < b.product_id
    GROUP BY a.product_id, b.product_id
    HAVING COUNT(*) >= 120
)
SELECT
    product_a,
    product_b,
    co_orders
FROM pair_counts
ORDER BY co_orders DESC
LIMIT 15;

-- @query: sql_rfm_quartiles
WITH scored AS (
    SELECT
        customer_id,
        recency_days,
        frequency,
        monetary_net_rev_inr,
        lifetime_cm2_inr,
        NTILE(4) OVER (ORDER BY recency_days DESC) AS r_score,
        NTILE(4) OVER (ORDER BY frequency ASC) AS f_score,
        NTILE(4) OVER (ORDER BY monetary_net_rev_inr ASC) AS m_score
    FROM vw_customer_rfm_base
)
SELECT
    CASE
        WHEN r_score >= 3 AND f_score >= 3 AND m_score >= 3 THEN 'Champions'
        WHEN r_score >= 3 AND f_score >= 2 THEN 'Loyal & Promising'
        WHEN r_score <= 2 AND f_score >= 3 THEN 'At-Risk High Value'
        WHEN r_score = 4 AND f_score = 1 THEN 'New Customers'
        WHEN r_score <= 2 AND m_score <= 2 THEN 'Hibernating'
        ELSE 'Needs Attention'
    END AS sql_segment,
    COUNT(*) AS customers,
    ROUND(AVG(recency_days), 1) AS avg_recency_days,
    ROUND(AVG(frequency), 1) AS avg_frequency,
    ROUND(SUM(monetary_net_rev_inr), 2) AS total_net_revenue_inr,
    ROUND(SUM(lifetime_cm2_inr), 2) AS total_cm2_inr
FROM scored
GROUP BY sql_segment
ORDER BY total_net_revenue_inr DESC;

-- @query: weather_sla_impact
SELECT
    weather_condition,
    COUNT(*) AS delivered_orders,
    ROUND(AVG(pick_pack_min), 2) AS avg_pick_pack_min,
    ROUND(AVG(rider_wait_min), 2) AS avg_rider_wait_min,
    ROUND(AVG(transit_min), 2) AS avg_transit_min,
    ROUND(AVG(total_delivery_min), 2) AS avg_total_min,
    ROUND(100.0 * AVG(sla_breached), 2) AS sla_breach_pct,
    ROUND(AVG(rider_payout_inr), 2) AS avg_rider_payout_inr,
    ROUND(AVG(customer_rating), 2) AS avg_rating
FROM vw_order_enriched
WHERE order_status = 'Delivered'
GROUP BY weather_condition
ORDER BY avg_total_min DESC;

-- @query: stockout_revenue_loss_by_city_category
SELECT
    c.city_name,
    inv.category,
    SUM(inv.stockout_events) AS total_stockout_events,
    ROUND(SUM(inv.stockout_minutes), 1) AS total_stockout_minutes,
    ROUND(100.0 * AVG(inv.fill_rate), 2) AS avg_fill_rate_pct,
    ROUND(SUM(inv.estimated_lost_gmv_inr), 2) AS estimated_lost_gmv_inr
FROM fact_inventory_snapshots inv
JOIN dim_dark_stores s ON inv.store_id = s.store_id
JOIN dim_cities c ON s.city_id = c.city_id
GROUP BY c.city_name, inv.category
ORDER BY estimated_lost_gmv_inr DESC
LIMIT 15;

-- @query: acquisition_channel_ltv_quality
SELECT
    cu.acquisition_channel,
    COUNT(DISTINCT cu.customer_id) AS acquired_customers,
    COUNT(DISTINCT CASE WHEN o.order_status = 'Delivered' THEN cu.customer_id END) AS activated_customers,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN o.order_status = 'Delivered' THEN cu.customer_id END)
          / COUNT(DISTINCT cu.customer_id), 2) AS activation_rate_pct,
    ROUND(SUM(CASE WHEN o.order_status = 'Delivered' THEN o.cm2_inr ELSE 0 END)
          / NULLIF(COUNT(DISTINCT cu.customer_id), 0), 2) AS cm2_per_acquired_user_inr,
    ROUND(SUM(CASE WHEN o.order_status = 'Delivered' THEN o.net_revenue_inr ELSE 0 END)
          / NULLIF(COUNT(DISTINCT CASE WHEN o.order_status = 'Delivered' THEN cu.customer_id END), 0), 2) AS rev_per_active_user_inr
FROM dim_customers cu
LEFT JOIN fact_orders o ON cu.customer_id = o.customer_id
GROUP BY cu.acquisition_channel
ORDER BY cm2_per_acquired_user_inr DESC;

-- @query: hourly_demand_pressure
SELECT
    order_hour,
    COUNT(*) AS delivered_orders,
    ROUND(AVG(gross_item_value_inr), 2) AS avg_aov_inr,
    ROUND(AVG(total_delivery_min), 2) AS avg_delivery_min,
    ROUND(100.0 * AVG(sla_breached), 2) AS sla_breach_pct,
    ROUND(AVG(rider_wait_min), 2) AS avg_rider_wait_min
FROM vw_order_enriched
WHERE order_status = 'Delivered'
GROUP BY order_hour
ORDER BY order_hour;
