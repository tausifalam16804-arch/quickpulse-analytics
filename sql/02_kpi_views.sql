-- QuickPulse Analytics: Reusable KPI Views (SQLite 3)

DROP VIEW IF EXISTS vw_monthly_kpis;
DROP VIEW IF EXISTS vw_store_unit_economics;
DROP VIEW IF EXISTS vw_order_enriched;
DROP VIEW IF EXISTS vw_customer_rfm_base;
DROP VIEW IF EXISTS vw_cohort_retention;

CREATE VIEW vw_order_enriched AS
SELECT
    o.*,
    SUBSTR(o.order_date, 1, 7) AS order_month,
    CAST(STRFTIME('%w', o.order_date) AS INTEGER) AS day_of_week, -- 0=Sun..6=Sat
    c.city_name,
    c.tier AS city_tier,
    s.store_code,
    s.store_name,
    s.zone_type,
    cu.acquisition_channel,
    cu.is_pass_member,
    cu.signup_date,
    d.pick_pack_min,
    d.rider_wait_min,
    d.transit_min,
    d.total_delivery_min,
    d.distance_km,
    d.sla_target_min,
    d.sla_breached,
    d.customer_rating
FROM fact_orders o
JOIN dim_cities c ON o.city_id = c.city_id
JOIN dim_dark_stores s ON o.store_id = s.store_id
JOIN dim_customers cu ON o.customer_id = cu.customer_id
LEFT JOIN fact_deliveries d ON o.order_id = d.order_id;

CREATE VIEW vw_monthly_kpis AS
WITH monthly AS (
    SELECT
        order_month,
        COUNT(*) AS total_orders,
        SUM(CASE WHEN order_status = 'Delivered' THEN 1 ELSE 0 END) AS delivered_orders,
        SUM(CASE WHEN order_status = 'Cancelled' THEN 1 ELSE 0 END) AS cancelled_orders,
        COUNT(DISTINCT CASE WHEN order_status = 'Delivered' THEN customer_id END) AS active_customers,
        ROUND(SUM(CASE WHEN order_status = 'Delivered' THEN gross_item_value_inr ELSE 0 END), 2) AS gmv_inr,
        ROUND(SUM(CASE WHEN order_status = 'Delivered' THEN discount_inr ELSE 0 END), 2) AS discount_inr,
        ROUND(SUM(CASE WHEN order_status = 'Delivered' THEN net_revenue_inr ELSE 0 END), 2) AS net_revenue_inr,
        ROUND(SUM(CASE WHEN order_status = 'Delivered' THEN cm1_inr ELSE 0 END), 2) AS cm1_inr,
        ROUND(SUM(CASE WHEN order_status = 'Delivered' THEN cm2_inr ELSE 0 END), 2) AS cm2_inr,
        ROUND(AVG(CASE WHEN order_status = 'Delivered' THEN gross_item_value_inr END), 2) AS aov_inr,
        ROUND(AVG(CASE WHEN order_status = 'Delivered' THEN total_delivery_min END), 2) AS avg_delivery_min,
        ROUND(100.0 * AVG(CASE WHEN order_status = 'Delivered' THEN sla_breached END), 2) AS sla_breach_pct,
        ROUND(AVG(CASE WHEN order_status = 'Delivered' THEN customer_rating END), 2) AS avg_rating
    FROM vw_order_enriched
    GROUP BY order_month
)
SELECT
    *,
    ROUND(100.0 * cm2_inr / NULLIF(net_revenue_inr, 0), 2) AS cm2_margin_pct,
    ROUND(100.0 * cancelled_orders / NULLIF(total_orders, 0), 2) AS cancellation_pct,
    ROUND(100.0 * (gmv_inr - LAG(gmv_inr) OVER (ORDER BY order_month))
          / NULLIF(LAG(gmv_inr) OVER (ORDER BY order_month), 0), 2) AS mom_gmv_growth_pct,
    ROUND(SUM(gmv_inr) OVER (ORDER BY order_month), 2) AS cumulative_gmv_inr
FROM monthly
ORDER BY order_month;

CREATE VIEW vw_store_unit_economics AS
SELECT
    s.store_id,
    s.store_code,
    s.store_name,
    c.city_name,
    s.zone_type,
    s.monthly_fixed_cost_inr,
    COUNT(CASE WHEN o.order_status = 'Delivered' THEN 1 END) AS delivered_orders,
    COUNT(CASE WHEN o.order_status = 'Cancelled' THEN 1 END) AS cancelled_orders,
    ROUND(SUM(CASE WHEN o.order_status = 'Delivered' THEN o.gross_item_value_inr ELSE 0 END), 2) AS gmv_inr,
    ROUND(SUM(CASE WHEN o.order_status = 'Delivered' THEN o.net_revenue_inr ELSE 0 END), 2) AS net_revenue_inr,
    ROUND(SUM(CASE WHEN o.order_status = 'Delivered' THEN o.cm1_inr ELSE 0 END), 2) AS cm1_inr,
    ROUND(SUM(CASE WHEN o.order_status = 'Delivered' THEN o.cm2_inr ELSE 0 END), 2) AS cm2_inr,
    ROUND(SUM(CASE WHEN o.order_status = 'Delivered' THEN o.cm2_inr ELSE 0 END) - (s.monthly_fixed_cost_inr * 12), 2) AS cm3_annual_inr,
    ROUND(AVG(CASE WHEN o.order_status = 'Delivered' THEN o.cm2_inr END), 2) AS cm2_per_order_inr,
    ROUND(100.0 * SUM(CASE WHEN o.order_status = 'Delivered' THEN o.cm2_inr ELSE 0 END)
          / NULLIF(SUM(CASE WHEN o.order_status = 'Delivered' THEN o.net_revenue_inr ELSE 0 END), 0), 2) AS cm2_margin_pct,
    ROUND(AVG(CASE WHEN o.order_status = 'Delivered' THEN d.total_delivery_min END), 2) AS avg_delivery_min,
    ROUND(100.0 * AVG(CASE WHEN o.order_status = 'Delivered' THEN d.sla_breached END), 2) AS sla_breach_pct,
    ROUND(AVG(CASE WHEN o.order_status = 'Delivered' THEN d.customer_rating END), 2) AS avg_rating,
    ROUND(100.0 * AVG(CASE WHEN o.order_status = 'Delivered' THEN o.is_stockout_substituted END), 2) AS substitution_pct
FROM dim_dark_stores s
JOIN dim_cities c ON s.city_id = c.city_id
LEFT JOIN fact_orders o ON s.store_id = o.store_id
LEFT JOIN fact_deliveries d ON o.order_id = d.order_id
GROUP BY s.store_id, s.store_code, s.store_name, c.city_name, s.zone_type, s.monthly_fixed_cost_inr
ORDER BY cm3_annual_inr DESC;

CREATE VIEW vw_customer_rfm_base AS
WITH ref AS (
    SELECT MAX(order_date) AS max_date FROM fact_orders
)
SELECT
    o.customer_id,
    c.city_name,
    cu.acquisition_channel,
    cu.is_pass_member,
    CAST(JULIANDAY(ref.max_date) - JULIANDAY(MAX(o.order_date)) AS INTEGER) AS recency_days,
    COUNT(*) AS frequency,
    ROUND(SUM(o.net_revenue_inr), 2) AS monetary_net_rev_inr,
    ROUND(SUM(o.cm2_inr), 2) AS lifetime_cm2_inr,
    ROUND(AVG(o.gross_item_value_inr), 2) AS avg_basket_inr,
    ROUND(AVG(d.customer_rating), 2) AS avg_rating,
    ROUND(100.0 * AVG(d.sla_breached), 2) AS sla_breach_rate_pct
FROM fact_orders o
CROSS JOIN ref
JOIN dim_customers cu ON o.customer_id = cu.customer_id
JOIN dim_cities c ON cu.city_id = c.city_id
LEFT JOIN fact_deliveries d ON o.order_id = d.order_id
WHERE o.order_status = 'Delivered'
GROUP BY o.customer_id, c.city_name, cu.acquisition_channel, cu.is_pass_member, ref.max_date;

CREATE VIEW vw_cohort_retention AS
WITH first_order AS (
    SELECT
        customer_id,
        MIN(SUBSTR(order_date, 1, 7)) AS cohort_month
    FROM fact_orders
    WHERE order_status = 'Delivered'
    GROUP BY customer_id
),
activity AS (
    SELECT DISTINCT
        o.customer_id,
        f.cohort_month,
        SUBSTR(o.order_date, 1, 7) AS active_month,
        (CAST(SUBSTR(o.order_date, 1, 4) AS INTEGER) - CAST(SUBSTR(f.cohort_month, 1, 4) AS INTEGER)) * 12
        + (CAST(SUBSTR(o.order_date, 6, 2) AS INTEGER) - CAST(SUBSTR(f.cohort_month, 6, 2) AS INTEGER)) AS month_index
    FROM fact_orders o
    JOIN first_order f ON o.customer_id = f.customer_id
    WHERE o.order_status = 'Delivered'
),
cohort_sizes AS (
    SELECT cohort_month, COUNT(*) AS cohort_size
    FROM first_order
    GROUP BY cohort_month
)
SELECT
    a.cohort_month,
    a.month_index,
    cs.cohort_size,
    COUNT(DISTINCT a.customer_id) AS active_customers,
    ROUND(100.0 * COUNT(DISTINCT a.customer_id) / cs.cohort_size, 2) AS retention_pct
FROM activity a
JOIN cohort_sizes cs ON a.cohort_month = cs.cohort_month
GROUP BY a.cohort_month, a.month_index, cs.cohort_size
ORDER BY a.cohort_month, a.month_index;
