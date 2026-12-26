-- QuickPulse Analytics: Normalized Star/Snowflake Warehouse Schema (SQLite 3)
PRAGMA foreign_keys = ON;

DROP VIEW IF EXISTS vw_monthly_kpis;
DROP VIEW IF EXISTS vw_store_unit_economics;
DROP VIEW IF EXISTS vw_order_enriched;
DROP VIEW IF EXISTS vw_customer_rfm_base;
DROP VIEW IF EXISTS vw_cohort_retention;

DROP TABLE IF EXISTS fact_experiment_assignments;
DROP TABLE IF EXISTS fact_inventory_snapshots;
DROP TABLE IF EXISTS fact_deliveries;
DROP TABLE IF EXISTS fact_order_items;
DROP TABLE IF EXISTS fact_orders;
DROP TABLE IF EXISTS dim_riders;
DROP TABLE IF EXISTS dim_customers;
DROP TABLE IF EXISTS dim_products;
DROP TABLE IF EXISTS dim_dark_stores;
DROP TABLE IF EXISTS dim_cities;

CREATE TABLE dim_cities (
    city_id                INTEGER PRIMARY KEY,
    city_name              TEXT NOT NULL UNIQUE,
    tier                   TEXT NOT NULL,
    base_demand_index      REAL NOT NULL,
    avg_rider_wage_inr_hr  REAL NOT NULL,
    monsoon_intensity      REAL NOT NULL,
    lat                    REAL NOT NULL,
    lon                    REAL NOT NULL
);

CREATE TABLE dim_dark_stores (
    store_id               INTEGER PRIMARY KEY,
    store_code             TEXT NOT NULL UNIQUE,
    store_name             TEXT NOT NULL,
    city_id                INTEGER NOT NULL REFERENCES dim_cities(city_id),
    zone_type              TEXT NOT NULL,
    capacity_orders_hr     INTEGER NOT NULL,
    monthly_fixed_cost_inr REAL NOT NULL,
    opened_date            TEXT NOT NULL,
    base_pick_pack_min     REAL NOT NULL,
    rider_pool_size        INTEGER NOT NULL
);

CREATE TABLE dim_products (
    product_id        INTEGER PRIMARY KEY,
    sku_code          TEXT NOT NULL UNIQUE,
    product_name      TEXT NOT NULL,
    category          TEXT NOT NULL,
    mrp_inr           REAL NOT NULL,
    selling_price_inr REAL NOT NULL,
    unit_cost_inr     REAL NOT NULL,
    is_perishable     INTEGER NOT NULL CHECK (is_perishable IN (0, 1)),
    margin_pct        REAL NOT NULL
);

CREATE TABLE dim_customers (
    customer_id         INTEGER PRIMARY KEY,
    city_id             INTEGER NOT NULL REFERENCES dim_cities(city_id),
    primary_store_id    INTEGER NOT NULL REFERENCES dim_dark_stores(store_id),
    signup_date         TEXT NOT NULL,
    acquisition_channel TEXT NOT NULL,
    is_pass_member      INTEGER NOT NULL CHECK (is_pass_member IN (0, 1))
);

CREATE TABLE dim_riders (
    rider_id                INTEGER PRIMARY KEY,
    store_id                INTEGER NOT NULL REFERENCES dim_dark_stores(store_id),
    shift                   TEXT NOT NULL,
    vehicle_type            TEXT NOT NULL,
    joining_date            TEXT NOT NULL,
    experience_months       INTEGER NOT NULL,
    base_cost_per_order_inr REAL NOT NULL
);

CREATE TABLE fact_orders (
    order_id                INTEGER PRIMARY KEY,
    order_ts                TEXT NOT NULL,
    order_date              TEXT NOT NULL,
    order_hour              INTEGER NOT NULL CHECK (order_hour BETWEEN 0 AND 23),
    customer_id             INTEGER NOT NULL REFERENCES dim_customers(customer_id),
    store_id                INTEGER NOT NULL REFERENCES dim_dark_stores(store_id),
    city_id                 INTEGER NOT NULL REFERENCES dim_cities(city_id),
    rider_id                INTEGER REFERENCES dim_riders(rider_id),
    order_status            TEXT NOT NULL CHECK (order_status IN ('Delivered', 'Cancelled')),
    payment_method          TEXT NOT NULL,
    promo_code              TEXT NOT NULL,
    item_count              INTEGER NOT NULL,
    gross_item_value_inr    REAL NOT NULL,
    discount_inr            REAL NOT NULL,
    delivery_fee_inr        REAL NOT NULL,
    platform_fee_inr        REAL NOT NULL,
    net_revenue_inr         REAL NOT NULL,
    cogs_inr                REAL NOT NULL,
    packaging_cost_inr      REAL NOT NULL,
    payment_gateway_fee_inr REAL NOT NULL,
    rider_payout_inr        REAL NOT NULL,
    cm1_inr                 REAL NOT NULL,
    cm2_inr                 REAL NOT NULL,
    is_stockout_substituted INTEGER NOT NULL CHECK (is_stockout_substituted IN (0, 1)),
    weather_condition       TEXT NOT NULL,
    experiment_group        TEXT NOT NULL CHECK (experiment_group IN ('None', 'Control', 'Treatment'))
);

CREATE TABLE fact_order_items (
    order_item_id  INTEGER PRIMARY KEY,
    order_id       INTEGER NOT NULL REFERENCES fact_orders(order_id),
    product_id     INTEGER NOT NULL REFERENCES dim_products(product_id),
    qty            INTEGER NOT NULL CHECK (qty > 0),
    unit_price_inr REAL NOT NULL,
    unit_cost_inr  REAL NOT NULL,
    line_gmv_inr   REAL NOT NULL,
    line_cogs_inr  REAL NOT NULL
);

CREATE TABLE fact_deliveries (
    order_id           INTEGER PRIMARY KEY REFERENCES fact_orders(order_id),
    pick_pack_min      REAL NOT NULL,
    rider_wait_min     REAL NOT NULL,
    transit_min        REAL NOT NULL,
    total_delivery_min REAL NOT NULL,
    distance_km        REAL NOT NULL,
    sla_target_min     REAL NOT NULL,
    sla_breached       INTEGER NOT NULL CHECK (sla_breached IN (0, 1)),
    customer_rating    INTEGER NOT NULL CHECK (customer_rating BETWEEN 1 AND 5)
);

CREATE TABLE fact_inventory_snapshots (
    snapshot_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_date          TEXT NOT NULL,
    store_id               INTEGER NOT NULL REFERENCES dim_dark_stores(store_id),
    category               TEXT NOT NULL,
    opening_stock_units    INTEGER NOT NULL,
    units_sold             INTEGER NOT NULL,
    restocked_units        INTEGER NOT NULL,
    closing_stock_units    INTEGER NOT NULL,
    stockout_events        INTEGER NOT NULL,
    stockout_minutes       REAL NOT NULL,
    fill_rate              REAL NOT NULL,
    estimated_lost_gmv_inr REAL NOT NULL
);

CREATE TABLE fact_experiment_assignments (
    customer_id     INTEGER PRIMARY KEY REFERENCES dim_customers(customer_id),
    variant         TEXT NOT NULL CHECK (variant IN ('Control', 'Treatment')),
    city_id         INTEGER NOT NULL REFERENCES dim_cities(city_id),
    store_id        INTEGER NOT NULL REFERENCES dim_dark_stores(store_id),
    is_pass_member  INTEGER NOT NULL CHECK (is_pass_member IN (0, 1)),
    prior_90d_orders INTEGER NOT NULL,
    enrolled_date   TEXT NOT NULL
);

-- Indexes for analytical query speed
CREATE INDEX idx_orders_date ON fact_orders(order_date);
CREATE INDEX idx_orders_customer ON fact_orders(customer_id);
CREATE INDEX idx_orders_store_date ON fact_orders(store_id, order_date);
CREATE INDEX idx_orders_city ON fact_orders(city_id);
CREATE INDEX idx_orders_status ON fact_orders(order_status);
CREATE INDEX idx_order_items_order ON fact_order_items(order_id);
CREATE INDEX idx_order_items_product ON fact_order_items(product_id);
CREATE INDEX idx_inventory_store_date ON fact_inventory_snapshots(store_id, snapshot_date);
