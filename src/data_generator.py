"""Deterministic synthetic quick-commerce dataset generator for QuickPulse Analytics.

Generates a statistically realistic 12-month relational dataset across 6 Indian metro
cities, 18 dark stores, 120 SKUs, 4,500 customers, and ~35k+ orders including:
  - Diurnal (morning/evening), weekday/weekend, payday, and Diwali festival demand spikes
  - Monsoon weather dynamics driving delivery SLA delays in Mumbai & Bengaluru
  - Embedded market-basket co-purchase affinities (e.g. Bread + Butter + Eggs)
  - Randomized 50/50 Free Delivery Threshold A/B experiment (₹199 vs ₹249)
  - 3 realistic injected operational incidents for anomaly detection benchmarking
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

from src.config import (
    BASE_DELIVERY_FEE,
    CONTROL_FREE_DEL_THRESHOLD,
    EXP_END_DATE,
    EXP_START_DATE,
    PACKAGING_COST_BASE,
    PAYMENT_GATEWAY_RATE,
    PLATFORM_FEE,
    RANDOM_SEED,
    RAW_DIR,
    SIM_DAYS,
    SIM_START_DATE,
    SLA_TARGET_MIN,
    TARGET_CUSTOMERS,
    TREATMENT_FREE_DEL_THRESHOLD,
    ensure_directories,
)

logger = logging.getLogger(__name__)


def _build_cities() -> pd.DataFrame:
    rows = [
        (1, "Mumbai", "Tier-1", 1.28, 125.0, 1.35, 19.0760, 72.8777),
        (2, "Bengaluru", "Tier-1", 1.24, 122.0, 0.95, 12.9716, 77.5946),
        (3, "Delhi NCR", "Tier-1", 1.18, 112.0, 0.55, 28.6139, 77.2090),
        (4, "Hyderabad", "Tier-1", 0.92, 102.0, 0.72, 17.3850, 78.4867),
        (5, "Pune", "Tier-2", 0.80, 96.0, 0.88, 18.5204, 73.8567),
        (6, "Chennai", "Tier-1", 0.86, 100.0, 0.82, 13.0827, 80.2707),
    ]
    return pd.DataFrame(
        rows,
        columns=[
            "city_id",
            "city_name",
            "tier",
            "base_demand_index",
            "avg_rider_wage_inr_hr",
            "monsoon_intensity",
            "lat",
            "lon",
        ],
    )


def _build_dark_stores() -> pd.DataFrame:
    specs = [
        # (store_id, code, name, city_id, zone, cap_hr, fixed_cost, opened, pick_pack, riders)
        (1, "MUM-DS01", "Andheri West Hub", 1, "CBD", 95, 420000, "2024-02-10", 3.1, 22),
        (2, "MUM-DS02", "Bandra Kurla Hub", 1, "CBD", 88, 445000, "2024-04-18", 3.4, 20),
        (3, "MUM-DS03", "Powai Lake Hub", 1, "Residential", 82, 365000, "2024-06-01", 3.0, 20),
        (4, "BLR-DS01", "Indiranagar Hub", 2, "Tech Park", 96, 410000, "2024-01-15", 2.9, 22),
        (5, "BLR-DS02", "Koramangala Hub", 2, "Tech Park", 94, 415000, "2024-03-20", 3.0, 21),
        (6, "BLR-DS03", "Whitefield Hub", 2, "Residential", 80, 355000, "2024-07-12", 3.2, 19),
        (7, "DEL-DS01", "Gurugram CyberHub", 3, "Tech Park", 90, 390000, "2024-02-28", 3.1, 21),
        (8, "DEL-DS02", "South Delhi Saket", 3, "Residential", 84, 375000, "2024-05-05", 3.1, 20),
        (9, "DEL-DS03", "Noida Sector 62", 3, "Tech Park", 78, 330000, "2024-08-22", 3.3, 18),
        (10, "HYD-DS01", "Hitech City Hub", 4, "Tech Park", 85, 325000, "2024-04-02", 2.9, 20),
        (11, "HYD-DS02", "Banjara Hills Hub", 4, "CBD", 76, 340000, "2024-06-18", 3.0, 18),
        (12, "HYD-DS03", "Gachibowli Hub", 4, "Residential", 74, 305000, "2024-09-01", 3.1, 18),
        (13, "PUN-DS01", "Baner Express Hub", 5, "Tech Park", 72, 285000, "2024-05-11", 3.0, 19),
        (14, "PUN-DS02", "Viman Nagar Hub", 5, "Residential", 70, 275000, "2024-07-25", 3.1, 18),
        (15, "PUN-DS03", "Kothrud Hub", 5, "Residential", 68, 265000, "2024-10-03", 3.2, 18),
        (16, "CHE-DS01", "Adyar Coast Hub", 6, "CBD", 74, 300000, "2024-03-14", 3.1, 19),
        (17, "CHE-DS02", "OMR Sholinganallur", 6, "Tech Park", 78, 310000, "2024-06-09", 3.0, 19),
        (18, "CHE-DS03", "Anna Nagar Hub", 6, "Residential", 70, 280000, "2024-08-30", 3.1, 18),
    ]
    return pd.DataFrame(
        specs,
        columns=[
            "store_id",
            "store_code",
            "store_name",
            "city_id",
            "zone_type",
            "capacity_orders_hr",
            "monthly_fixed_cost_inr",
            "opened_date",
            "base_pick_pack_min",
            "rider_pool_size",
        ],
    )


def _build_products() -> pd.DataFrame:
    # 120 realistic Indian quick-commerce SKUs (20 per category)
    catalog: Dict[str, List[Tuple[str, float, float, int]]] = {
        "Fresh Produce": [
            ("Robusta Bananas 6pc", 48, 42, 1),
            ("Farm Tomatoes 1kg", 45, 38, 1),
            ("Red Onions 1kg", 50, 44, 1),
            ("Fresh Coriander 100g", 20, 16, 1),
            ("Green Chillies 100g", 22, 18, 1),
            ("Baby Spinach 250g", 35, 30, 1),
            ("Shimla Apples 4pc", 145, 128, 1),
            ("Fresh Avocados 2pc", 220, 189, 1),
            ("Seedless Grapes 500g", 95, 82, 1),
            ("Potatoes 1kg", 42, 36, 1),
            ("English Cucumber 500g", 38, 32, 1),
            ("Capsicum Mix 500g", 68, 59, 1),
            ("Fresh Lemon 6pc", 32, 26, 1),
            ("Pomegranate 4pc", 175, 152, 1),
            ("Carrots Ooty 500g", 40, 34, 1),
            ("Button Mushrooms 200g", 65, 56, 1),
            ("Broccoli Florets 250g", 75, 64, 1),
            ("Ginger Fresh 200g", 38, 32, 1),
            ("Garlic Peeled 200g", 58, 49, 1),
            ("Tender Coconut 1pc", 72, 65, 1),
        ],
        "Dairy & Breakfast": [
            ("Full Cream Milk 1L", 70, 68, 1),
            ("Toned Milk 500ml", 30, 29, 1),
            ("Fresh Malai Curd 400g", 42, 38, 1),
            ("Whole Wheat Bread 400g", 52, 48, 1),
            ("Salted Butter 100g", 62, 58, 1),
            ("Farm Fresh Eggs 6pc", 68, 60, 1),
            ("Malai Paneer 200g", 98, 90, 1),
            ("Greek Yogurt Plain 100g", 55, 49, 1),
            ("Rolled Oats 500g", 135, 118, 0),
            ("Cheese Slices 200g", 148, 132, 1),
            ("Crunchy Peanut Butter 350g", 185, 159, 0),
            ("Corn Flakes 475g", 210, 182, 0),
            ("Idli Dosa Batter 1kg", 88, 79, 1),
            ("Almond Milk Unsweet 1L", 295, 259, 1),
            ("Brown Bread 400g", 55, 50, 1),
            ("Probiotic Buttermilk 200ml", 25, 22, 1),
            ("Classic Mayonnaise 250g", 99, 86, 0),
            ("Strawberry Jam 200g", 92, 79, 0),
            ("Farm Eggs Pack 12pc", 125, 112, 1),
            ("Fresh Cream 250ml", 78, 72, 1),
        ],
        "Snacks & Beverages": [
            ("Classic Salted Chips 90g", 35, 32, 0),
            ("Sparkling Cola 750ml", 45, 42, 0),
            ("Masala Potato Chips 90g", 35, 32, 0),
            ("Cold Brew Coffee Can 250ml", 110, 95, 0),
            ("Roasted Salted Almonds 200g", 265, 229, 0),
            ("Dark Chocolate 70% 100g", 160, 139, 0),
            ("Nacho Cheese Tortillas 150g", 99, 88, 0),
            ("Fresh Orange Juice 1L", 135, 118, 1),
            ("Energy Drink 250ml", 125, 115, 0),
            ("Aloo Bhujia 200g", 65, 58, 0),
            ("Instant Noodles 4-Pack", 60, 56, 0),
            ("Sparkling Lime Soda 600ml", 40, 36, 0),
            ("Digestive Biscuits 400g", 90, 79, 0),
            ("Butter Popcorn Tub 120g", 75, 65, 0),
            ("Iced Lemon Tea 300ml", 45, 39, 0),
            ("Trail Mix Berry 150g", 180, 149, 0),
            ("Green Tea Bags 25pc", 165, 142, 0),
            ("Hazelnut Wafer Pack 110g", 95, 82, 0),
            ("Protein Bar Choco 60g", 120, 99, 0),
            ("Coconut Water Tetra 1L", 145, 129, 0),
        ],
        "Staples & Pantry": [
            ("Chakki Fresh Atta 5kg", 255, 235, 0),
            ("Sunflower Cooking Oil 1L", 165, 148, 0),
            ("Unpolished Toor Dal 1kg", 185, 165, 0),
            ("Basmati Rice Aged 1kg", 145, 128, 0),
            ("Iodised Salt 1kg", 30, 28, 0),
            ("Refined Sugar 1kg", 52, 48, 0),
            ("Moong Dal Yellow 1kg", 155, 139, 0),
            ("Desi Cow Ghee 500ml", 385, 349, 0),
            ("Assam Leaf Tea 500g", 265, 235, 0),
            ("Instant Coffee Jar 100g", 240, 212, 0),
            ("Chana Masala Spice 100g", 88, 76, 0),
            ("Turmeric Powder 200g", 78, 68, 0),
            ("Mustard Oil Kachi 1L", 195, 175, 0),
            ("Kabuli Chana 500g", 110, 98, 0),
            ("Rajma Chitra 500g", 105, 92, 0),
            ("Poha Thick 500g", 48, 42, 0),
            ("Tomato Ketchup 500g", 130, 112, 0),
            ("Penne Durum Pasta 500g", 155, 134, 0),
            ("Soy Sauce Dark 200ml", 72, 62, 0),
            ("Extra Virgin Olive Oil 500ml", 620, 529, 0),
        ],
        "Personal Care": [
            ("Anti-Dandruff Shampoo 340ml", 320, 269, 0),
            ("Smoothing Conditioner 180ml", 240, 199, 0),
            ("Herbal Toothpaste 200g", 135, 118, 0),
            ("Aloe Vera Body Wash 250ml", 225, 185, 0),
            ("SPF 50 Sunscreen Gel 50g", 449, 369, 0),
            ("Hydrating Face Wash 100ml", 215, 179, 0),
            ("Moisturizing Lotion 200ml", 230, 189, 0),
            ("Deodorant Roll-On 50ml", 199, 165, 0),
            ("Liquid Handwash Refill 750ml", 145, 119, 0),
            ("Soft Toothbrush Pack 4pc", 120, 99, 0),
            ("Coconut Hair Oil 200ml", 110, 95, 0),
            ("Wet Facial Wipes 25pc", 95, 79, 0),
            ("Lip Balm Cherry 4.5g", 160, 135, 0),
            ("Razor Cartridges 4pc", 380, 329, 0),
            ("Cotton Swabs Jar 100pc", 65, 52, 0),
            ("Hand Sanitizer 100ml", 55, 45, 0),
            ("Micellar Cleansing Water 125ml", 249, 205, 0),
            ("Bath Soap Pack 4pc", 180, 154, 0),
            ("Shaving Foam 200g", 215, 179, 0),
            ("Vitamin C Serum 30ml", 599, 479, 0),
        ],
        "Electronics & Essentials": [
            ("USB-C Fast Cable 1.5m", 399, 249, 0),
            ("AA Alkaline Batteries 4pc", 165, 139, 0),
            ("20W Fast Charger Adapter", 999, 699, 0),
            ("LED Bulb 9W Warm Pack 2", 240, 179, 0),
            ("Power Bank 10000mAh", 1499, 1099, 0),
            ("Wired Earphones Mic", 499, 329, 0),
            ("Extension Board 4-Socket", 549, 399, 0),
            ("Phone Screen Cleaner Kit", 199, 139, 0),
            ("Kitchen Foil Roll 9m", 125, 99, 0),
            ("Garbage Bags Medium 30pc", 145, 115, 0),
            ("Dishwash Liquid Gel 500ml", 140, 119, 0),
            ("Microfiber Cloth Pack 3", 199, 149, 0),
            ("Laundry Detergent Pods 18pc", 399, 325, 0),
            ("AAA Batteries 4pc", 150, 125, 0),
            ("Tempered Glass Guard", 299, 189, 0),
            ("Mosquito Repellent Refill", 95, 82, 0),
            ("Paper Towel Roll 2-Pack", 165, 139, 0),
            ("USB Pendrive 64GB", 649, 479, 0),
            ("Electric Kettle 1.5L", 1199, 899, 0),
            ("Tissue Box Soft 100 Pulls", 99, 79, 0),
        ],
    }

    # Realistic gross margin bands by category
    margin_bands = {
        "Fresh Produce": (0.21, 0.30),
        "Dairy & Breakfast": (0.14, 0.23),
        "Snacks & Beverages": (0.25, 0.36),
        "Staples & Pantry": (0.15, 0.24),
        "Personal Care": (0.31, 0.44),
        "Electronics & Essentials": (0.32, 0.46),
    }

    rng = np.random.default_rng(RANDOM_SEED + 1)
    rows = []
    pid = 1
    for cat, items in catalog.items():
        lo, hi = margin_bands[cat]
        for name, mrp, sp, perishable in items:
            m = float(rng.uniform(lo, hi))
            cost = round(sp * (1.0 - m), 2)
            actual_margin_pct = round(100.0 * (sp - cost) / sp, 2)
            sku = f"{cat[:3].upper()}-{pid:03d}"
            rows.append(
                (pid, sku, name, cat, float(mrp), float(sp), cost, perishable, actual_margin_pct)
            )
            pid += 1

    return pd.DataFrame(
        rows,
        columns=[
            "product_id",
            "sku_code",
            "product_name",
            "category",
            "mrp_inr",
            "selling_price_inr",
            "unit_cost_inr",
            "is_perishable",
            "margin_pct",
        ],
    )


def _build_customers(
    rng: np.random.Generator,
    cities: pd.DataFrame,
    stores: pd.DataFrame,
    start_dt: date,
) -> Tuple[pd.DataFrame, np.ndarray]:
    city_weights = cities["base_demand_index"].to_numpy()
    city_probs = city_weights / city_weights.sum()
    city_ids = rng.choice(cities["city_id"].to_numpy(), size=TARGET_CUSTOMERS, p=city_probs)

    store_map = stores.groupby("city_id")["store_id"].apply(list).to_dict()
    primary_stores = [int(rng.choice(store_map[int(cid)])) for cid in city_ids]

    # Signup dates: 55% existing before window start (sampled over prior 180 days),
    # 45% acquired progressively during the first 330 days of the window
    signup_dates = []
    for i in range(TARGET_CUSTOMERS):
        if rng.random() < 0.55:
            offset = int(rng.integers(-180, 1))
        else:
            offset = int(rng.integers(1, 330))
        signup_dates.append((start_dt + timedelta(days=offset)).isoformat())

    channels = ["Organic", "Referral", "Paid Social", "Search Ads", "App Install"]
    channel_probs = [0.28, 0.22, 0.22, 0.16, 0.12]
    acq_channels = rng.choice(channels, size=TARGET_CUSTOMERS, p=channel_probs)

    # Latent ordering frequency archetype (NOT persisted to CSV/SQL — prevents data leakage!)
    # 0=Power, 1=Regular, 2=Casual, 3=Deal-Hunter, 4=Dormant/One-Time
    archetypes = rng.choice([0, 1, 2, 3, 4], size=TARGET_CUSTOMERS, p=[0.14, 0.30, 0.28, 0.14, 0.14])

    # Referral and Organic produce slightly stickier users
    is_pass = np.zeros(TARGET_CUSTOMERS, dtype=int)
    for i in range(TARGET_CUSTOMERS):
        base_p = {0: 0.72, 1: 0.38, 2: 0.10, 3: 0.22, 4: 0.04}[int(archetypes[i])]
        if acq_channels[i] == "Referral":
            base_p += 0.07
        is_pass[i] = int(rng.random() < min(base_p, 0.90))

    customers = pd.DataFrame(
        {
            "customer_id": np.arange(1, TARGET_CUSTOMERS + 1),
            "city_id": city_ids,
            "primary_store_id": primary_stores,
            "signup_date": signup_dates,
            "acquisition_channel": acq_channels,
            "is_pass_member": is_pass,
        }
    )
    return customers, archetypes


def _build_riders(rng: np.random.Generator, stores: pd.DataFrame) -> pd.DataFrame:
    shifts = ["Morning", "Afternoon", "Evening", "Night"]
    shift_probs = [0.24, 0.22, 0.38, 0.16]
    rows = []
    rid = 1
    city_base_payout = {1: 31.0, 2: 30.0, 3: 28.0, 4: 26.0, 5: 25.0, 6: 26.0}
    for _, s in stores.iterrows():
        n_riders = int(s["rider_pool_size"])
        for _ in range(n_riders):
            shift = str(rng.choice(shifts, p=shift_probs))
            vehicle = "EV" if rng.random() < 0.58 else "Petrol Bike"
            exp = int(rng.integers(1, 30))
            join_days_ago = exp * 30 + int(rng.integers(0, 25))
            join_dt = (date(2026, 11, 30) - timedelta(days=join_days_ago)).isoformat()
            base_cost = city_base_payout[int(s["city_id"])] + (2.5 if vehicle == "Petrol Bike" else -1.5)
            base_cost = round(float(base_cost + rng.normal(0, 1.8)), 2)
            rows.append((rid, int(s["store_id"]), shift, vehicle, join_dt, exp, base_cost))
            rid += 1
    return pd.DataFrame(
        rows,
        columns=[
            "rider_id",
            "store_id",
            "shift",
            "vehicle_type",
            "joining_date",
            "experience_months",
            "base_cost_per_order_inr",
        ],
    )


def _weather_for_city_day(
    rng: np.random.Generator, city_id: int, monsoon_intensity: float, dt: date
) -> str:
    m = dt.month
    r = rng.random()
    # Monsoon peak Jun–Sep (especially Mumbai & Bengaluru)
    if m in (6, 7, 8, 9):
        p_heavy = 0.08 * monsoon_intensity if city_id in (1, 2, 5) else 0.04 * monsoon_intensity
        p_rain = 0.30 * monsoon_intensity
        if r < p_heavy:
            return "Heavy Rain"
        if r < p_heavy + p_rain:
            return "Rain"
    # Northeast monsoon Chennai Oct-Nov
    if city_id == 6 and m in (10, 11):
        if r < 0.10:
            return "Heavy Rain"
        if r < 0.32:
            return "Rain"
    # Summer heatwave Apr-May (Delhi, Hyderabad, Pune)
    if m in (4, 5) and city_id in (3, 4, 5):
        if r < 0.22:
            return "Heatwave"
    if r < 0.04:
        return "Rain"
    return "Clear"


def _build_co_purchase_map(products: pd.DataFrame) -> Dict[int, List[Tuple[int, float]]]:
    """Return anchor_product_id -> list of (companion_product_id, probability)."""
    name_to_id = dict(zip(products["product_name"], products["product_id"]))
    pairs = [
        ("Whole Wheat Bread 400g", [("Salted Butter 100g", 0.56), ("Farm Fresh Eggs 6pc", 0.44)]),
        ("Full Cream Milk 1L", [("Robusta Bananas 6pc", 0.38), ("Fresh Malai Curd 400g", 0.34)]),
        ("Classic Salted Chips 90g", [("Sparkling Cola 750ml", 0.58), ("Nacho Cheese Tortillas 150g", 0.28)]),
        ("Masala Potato Chips 90g", [("Sparkling Lime Soda 600ml", 0.48), ("Cold Brew Coffee Can 250ml", 0.24)]),
        ("Chakki Fresh Atta 5kg", [("Sunflower Cooking Oil 1L", 0.46), ("Unpolished Toor Dal 1kg", 0.42)]),
        ("Farm Tomatoes 1kg", [("Red Onions 1kg", 0.62), ("Fresh Coriander 100g", 0.48), ("Green Chillies 100g", 0.35)]),
        ("Anti-Dandruff Shampoo 340ml", [("Smoothing Conditioner 180ml", 0.52)]),
        ("Idli Dosa Batter 1kg", [("Fresh Malai Curd 400g", 0.34), ("Tender Coconut 1pc", 0.22)]),
        ("USB-C Fast Cable 1.5m", [("20W Fast Charger Adapter", 0.45)]),
        ("Instant Coffee Jar 100g", [("Full Cream Milk 1L", 0.44), ("Digestive Biscuits 400g", 0.32)]),
        ("Malai Paneer 200g", [("Capsicum Mix 500g", 0.42), ("Farm Tomatoes 1kg", 0.38)]),
    ]
    result: Dict[int, List[Tuple[int, float]]] = {}
    for anchor, comps in pairs:
        aid = name_to_id[anchor]
        result[aid] = [(name_to_id[cname], prob) for cname, prob in comps]
    return result


def generate_dataset(output_to_disk: bool = True) -> Dict[str, pd.DataFrame]:
    """Generate complete QuickPulse dataset and optionally save CSVs to data/raw."""
    ensure_directories()
    rng = np.random.default_rng(RANDOM_SEED)
    start_dt = date.fromisoformat(SIM_START_DATE)
    exp_start = date.fromisoformat(EXP_START_DATE)
    exp_end = date.fromisoformat(EXP_END_DATE)

    cities = _build_cities()
    stores = _build_dark_stores()
    products = _build_products()
    customers, archetypes = _build_customers(rng, cities, stores, start_dt)
    riders = _build_riders(rng, stores)

    # Lookup helpers for fast inner loops
    store_info = stores.set_index("store_id").to_dict("index")
    city_info = cities.set_index("city_id").to_dict("index")
    rider_by_store: Dict[int, np.ndarray] = {
        int(sid): grp["rider_id"].to_numpy() for sid, grp in riders.groupby("store_id")
    }
    rider_base_cost = dict(zip(riders["rider_id"], riders["base_cost_per_order_inr"]))
    rider_vehicle = dict(zip(riders["rider_id"], riders["vehicle_type"]))
    prod_ids = products["product_id"].to_numpy()
    prod_price = dict(zip(products["product_id"], products["selling_price_inr"]))
    prod_cost = dict(zip(products["product_id"], products["unit_cost_inr"]))
    prod_cat = dict(zip(products["product_id"], products["category"]))
    co_purchase = _build_co_purchase_map(products)

    # Product sampling weights: essentials/dairy/produce ordered more frequently
    cat_weights = {
        "Fresh Produce": 1.65,
        "Dairy & Breakfast": 1.95,
        "Snacks & Beverages": 1.55,
        "Staples & Pantry": 1.05,
        "Personal Care": 0.65,
        "Electronics & Essentials": 0.35,
    }
    p_weights = np.array([cat_weights[prod_cat[int(pid)]] for pid in prod_ids], dtype=float)
    p_probs = p_weights / p_weights.sum()

    # Hour-of-day ordering distribution (morning milk peak + evening rush)
    hour_weights = np.array(
        [
            0.008, 0.004, 0.002, 0.002, 0.003, 0.010,  # 00-05
            0.032, 0.068, 0.075, 0.062, 0.050, 0.048,  # 06-11
            0.046, 0.040, 0.036, 0.038, 0.046, 0.068,  # 12-17
            0.088, 0.095, 0.082, 0.054, 0.028, 0.015,  # 18-23
        ],
        dtype=float,
    )
    hour_probs = hour_weights / hour_weights.sum()

    # Customer-level randomized A/B experiment assignment (eligible: signed up before Oct 1)
    signup_dates_arr = pd.to_datetime(customers["signup_date"]).dt.date.to_numpy()
    eligible_mask = signup_dates_arr <= exp_start
    eligible_cids = customers.loc[eligible_mask, "customer_id"].to_numpy()
    # Deterministic balanced 50/50 split
    perm = rng.permutation(len(eligible_cids))
    half = len(eligible_cids) // 2
    variant_map: Dict[int, str] = {}
    for idx, pos in enumerate(perm):
        cid = int(eligible_cids[pos])
        variant_map[cid] = "Control" if idx < half else "Treatment"

    # Pre-generate weather per (day, city)
    all_dates = [start_dt + timedelta(days=i) for i in range(SIM_DAYS)]
    weather_map: Dict[Tuple[date, int], str] = {}
    for dt in all_dates:
        for _, c in cities.iterrows():
            cid = int(c["city_id"])
            weather_map[(dt, cid)] = _weather_for_city_day(rng, cid, float(c["monsoon_intensity"]), dt)

    # Archetype base daily order rate (Poisson lambda per day when active)
    arch_lambda = {0: 0.082, 1: 0.034, 2: 0.013, 3: 0.024, 4: 0.0045}

    orders_rows = []
    items_rows = []
    deliveries_rows = []
    order_id = 1
    item_id = 1

    # Track daily units sold & stockouts per (date, store_id, category) for inventory snapshots
    units_sold_tracker: Dict[Tuple[str, int, str], int] = {}
    subst_tracker: Dict[Tuple[str, int, str], int] = {}
    prior_90d_counts: Dict[int, int] = {int(cid): 0 for cid in eligible_cids}
    prior_90d_start = exp_start - timedelta(days=90)

    # Pre-compute customer arrays for fast iteration
    cust_ids = customers["customer_id"].to_numpy()
    cust_city = customers["city_id"].to_numpy()
    cust_store = customers["primary_store_id"].to_numpy()
    cust_pass = customers["is_pass_member"].to_numpy()
    cust_channel = customers["acquisition_channel"].to_numpy()

    # Daily seasonality factor across the 365 days
    day_factors = np.ones(SIM_DAYS, dtype=float)
    for d_idx, dt in enumerate(all_dates):
        # Gentle organic growth (~18% YoY slope across the year)
        growth = 0.90 + 0.22 * (d_idx / SIM_DAYS)
        # Weekend boost
        dow = dt.weekday()  # 0=Mon..6=Sun
        wknd = 1.24 if dow in (5, 6) else (1.10 if dow == 4 else 1.0)
        # Payday spike (1st-5th of month)
        payday = 1.13 if dt.day <= 5 else 1.0
        # Festive Diwali / Q4 spike (mid Oct to mid Nov 2026)
        festive = 1.26 if (date(2026, 10, 18) <= dt <= date(2026, 11, 10)) else (
            1.12 if dt.month == 12 else 1.0
        )
        # Slight summer dip in May
        seasonal = 0.94 if dt.month == 5 else 1.0
        day_factors[d_idx] = growth * wknd * payday * festive * seasonal

    # Map dates to customer-eligible windows using vectorization for speed
    signup_ord = np.array([d.toordinal() for d in signup_dates_arr])
    base_lambdas = np.array([arch_lambda[int(a)] for a in archetypes], dtype=float)
    # Referral slightly higher retention, Paid Social slightly lower
    ch_mult = {"Organic": 1.05, "Referral": 1.12, "Paid Social": 0.90, "Search Ads": 1.02, "App Install": 0.94}
    base_lambdas *= np.array([ch_mult[str(ch)] for ch in cust_channel])

    for d_idx, dt in enumerate(all_dates):
        dt_str = dt.isoformat()
        dt_ord = dt.toordinal()
        active_mask = signup_ord <= dt_ord
        days_since_signup = np.maximum(0, dt_ord - signup_ord)
        # Mild natural churn decay for casual/dormant archetypes
        decay = np.where(
            archetypes == 4,
            np.exp(-days_since_signup / 65.0),
            np.where(archetypes == 2, np.exp(-days_since_signup / 240.0), 1.0),
        )
        lam_vec = base_lambdas * day_factors[d_idx] * decay
        lam_vec = np.where(active_mask, lam_vec, 0.0)

        # In-experiment gentle order-frequency dampening for Treatment (higher threshold ₹249)
        in_exp = exp_start <= dt <= exp_end
        if in_exp:
            for c_pos in np.where(active_mask)[0]:
                cid_tmp = int(cust_ids[c_pos])
                if variant_map.get(cid_tmp) == "Treatment" and cust_pass[c_pos] == 0:
                    lam_vec[c_pos] *= 0.968  # Slight conversion sensitivity (-3.2%)

        # Sample number of orders today per customer
        n_orders_vec = rng.poisson(lam_vec)
        active_cust_indices = np.where(n_orders_vec > 0)[0]

        for c_pos in active_cust_indices:
            cid = int(cust_ids[c_pos])
            city_id = int(cust_city[c_pos])
            store_id = int(cust_store[c_pos])
            is_pass = int(cust_pass[c_pos])
            arch = int(archetypes[c_pos])
            st_meta = store_info[store_id]
            store_code = str(st_meta["store_code"])
            weather = weather_map[(dt, city_id)]
            exp_group = variant_map.get(cid, "None") if in_exp else "None"

            # Check injected incident windows
            inc_rider_outage = (store_code == "MUM-DS02") and (date(2026, 7, 14) <= dt <= date(2026, 7, 20))
            inc_cold_chain = (store_code == "BLR-DS01") and (date(2026, 9, 8) <= dt <= date(2026, 9, 13))
            inc_promo_abuse = (store_code == "DEL-DS03") and (date(2026, 8, 18) <= dt <= date(2026, 8, 24))

            for _ in range(int(n_orders_vec[c_pos])):
                hour = int(rng.choice(24, p=hour_probs))
                minute = int(rng.integers(0, 60))
                second = int(rng.integers(0, 60))
                order_ts = f"{dt_str}T{hour:02d}:{minute:02d}:{second:02d}"

                # Choose basket size & items (with co-purchase affinity!)
                base_n_items = {0: 4.1, 1: 3.3, 2: 2.5, 3: 2.9, 4: 2.1}[arch]
                # Treatment non-pass members nudge baskets upward to clear ₹249 free delivery
                if exp_group == "Treatment" and is_pass == 0 and rng.random() < 0.42:
                    base_n_items += 0.95
                n_distinct_target = int(np.clip(rng.poisson(base_n_items) + 1, 1, 9))

                chosen_pids: List[int] = []
                chosen_set = set()
                seeds = rng.choice(prod_ids, size=min(n_distinct_target, 5), replace=False, p=p_probs)
                for sp in seeds:
                    sp_i = int(sp)
                    if sp_i not in chosen_set:
                        chosen_pids.append(sp_i)
                        chosen_set.add(sp_i)
                    # Inject authentic cross-sell companions
                    if sp_i in co_purchase:
                        for comp_id, comp_prob in co_purchase[sp_i]:
                            if comp_id not in chosen_set and rng.random() < comp_prob:
                                chosen_pids.append(comp_id)
                                chosen_set.add(comp_id)
                # Ensure max 10 distinct SKUs
                chosen_pids = chosen_pids[:10]

                order_items_local = []
                gross_val = 0.0
                total_cogs = 0.0
                total_qty = 0
                has_dairy_fresh = False
                for pid in chosen_pids:
                    qty = 1 if rng.random() < 0.72 else (2 if rng.random() < 0.85 else 3)
                    price = float(prod_price[pid])
                    cost = float(prod_cost[pid])
                    lgmv = round(price * qty, 2)
                    lcogs = round(cost * qty, 2)
                    order_items_local.append((pid, qty, price, cost, lgmv, lcogs))
                    gross_val += lgmv
                    total_cogs += lcogs
                    total_qty += qty
                    if prod_cat[pid] in ("Dairy & Breakfast", "Fresh Produce"):
                        has_dairy_fresh = True

                gross_val = round(gross_val, 2)
                total_cogs = round(total_cogs, 2)

                # If Treatment non-pass user is between ₹170-₹248, realistic "cart filler" behavior
                if exp_group == "Treatment" and is_pass == 0 and 155.0 <= gross_val < 249.0 and rng.random() < 0.50:
                    filler_pid = int(rng.choice(prod_ids, p=p_probs))
                    if filler_pid not in chosen_set:
                        price = float(prod_price[filler_pid])
                        cost = float(prod_cost[filler_pid])
                        qty = 1
                        lgmv = round(price, 2)
                        lcogs = round(cost, 2)
                        order_items_local.append((filler_pid, qty, price, cost, lgmv, lcogs))
                        gross_val = round(gross_val + lgmv, 2)
                        total_cogs = round(total_cogs + lcogs, 2)
                        total_qty += 1

                # Cancellation rate: higher in heavy rain, peak evening rush, or rider outage
                cancel_p = 0.032
                if weather == "Heavy Rain":
                    cancel_p += 0.055
                elif weather == "Rain":
                    cancel_p += 0.018
                if hour in (18, 19, 20):
                    cancel_p += 0.010
                if inc_rider_outage:
                    cancel_p += 0.14
                if inc_cold_chain and has_dairy_fresh:
                    cancel_p += 0.08
                is_cancelled = rng.random() < cancel_p

                payment_method = str(rng.choice(["UPI", "Card", "Wallet", "COD"], p=[0.66, 0.16, 0.10, 0.08]))

                # Promo selection
                promo = "NONE"
                discount = 0.0
                if inc_promo_abuse and rng.random() < 0.62:
                    promo = "FLASH100"
                    discount = min(100.0, round(gross_val * 0.55, 2))
                elif (dt_ord - signup_ord[c_pos]) <= 14 and rng.random() < 0.32:
                    promo = "WELCOME50"
                    discount = min(50.0, round(gross_val * 0.30, 2))
                elif arch == 3 and rng.random() < 0.44:
                    if rng.random() < 0.45:
                        promo = "FLAT75"
                        discount = min(75.0, round(gross_val * 0.35, 2))
                    else:
                        promo = "FLASH100"
                        discount = min(100.0, round(gross_val * 0.42, 2))
                elif date(2026, 10, 18) <= dt <= date(2026, 11, 10) and rng.random() < 0.24:
                    promo = "FESTIVE20"
                    discount = min(90.0, round(gross_val * 0.18, 2))
                elif is_pass == 1 and rng.random() < 0.28:
                    promo = "PASSFREE"
                    discount = 0.0
                elif rng.random() < 0.08:
                    promo = "FLAT75"
                    discount = min(75.0, round(gross_val * 0.28, 2))

                discount = round(discount, 2)

                if is_cancelled:
                    orders_rows.append(
                        (
                            order_id,
                            order_ts,
                            dt_str,
                            hour,
                            cid,
                            store_id,
                            city_id,
                            None,
                            "Cancelled",
                            payment_method,
                            promo,
                            total_qty,
                            gross_val,
                            0.0,
                            0.0,
                            0.0,
                            0.0,
                            0.0,
                            0.0,
                            0.0,
                            0.0,
                            0.0,
                            0.0,
                            0,
                            weather,
                            exp_group,
                        )
                    )
                    for pid, qty, price, cost, lgmv, lcogs in order_items_local:
                        items_rows.append((item_id, order_id, pid, qty, price, cost, lgmv, lcogs))
                        item_id += 1
                    order_id += 1
                    continue

                # Delivered order accounting
                if prior_90d_start <= dt < exp_start and cid in prior_90d_counts:
                    prior_90d_counts[cid] += 1

                # Delivery fee logic (respecting A/B experiment!)
                threshold = (
                    TREATMENT_FREE_DEL_THRESHOLD if exp_group == "Treatment" else CONTROL_FREE_DEL_THRESHOLD
                )
                if is_pass == 1 or promo == "PASSFREE" or gross_val >= threshold:
                    delivery_fee = 0.0
                else:
                    delivery_fee = BASE_DELIVERY_FEE + (10.0 if weather == "Heavy Rain" else 0.0)
                platform_fee = PLATFORM_FEE

                rider_id = int(rng.choice(rider_by_store[store_id]))
                base_payout = float(rider_base_cost[rider_id])
                rain_surge = 16.0 if weather == "Heavy Rain" else (7.0 if weather == "Rain" else 0.0)
                peak_surge = 4.5 if hour in (18, 19, 20, 21) else (2.5 if hour in (7, 8, 9) else 0.0)
                outage_surge = 18.0 if inc_rider_outage else 0.0
                rider_payout = round(max(18.0, base_payout + rain_surge + peak_surge + outage_surge + float(rng.normal(0, 1.5))), 2)

                # Stockout substitution flag
                subst_p = 0.042
                if inc_cold_chain and has_dairy_fresh:
                    subst_p = 0.44
                elif hour >= 21:
                    subst_p += 0.025
                is_subst = int(rng.random() < subst_p)

                # Exact unit economics identities
                net_rev = round(gross_val - discount + delivery_fee + platform_fee, 2)
                pkg_cost = round(PACKAGING_COST_BASE + 0.85 * max(0, total_qty - 2), 2)
                pg_fee = round(max(0.0, net_rev) * (PAYMENT_GATEWAY_RATE if payment_method != "COD" else 0.011), 2)
                cm1 = round(net_rev - total_cogs, 2)
                cm2 = round(cm1 - rider_payout - pkg_cost - pg_fee, 2)

                # Delivery timing & SLA breach
                base_pp = float(st_meta["base_pick_pack_min"])
                peak_factor = 1.32 if hour in (18, 19, 20) else (1.16 if hour in (7, 8, 9, 21) else 0.96)
                pick_pack = max(1.4, float(rng.normal(base_pp * peak_factor, 0.65)))
                rider_wait = max(0.5, float(rng.gamma(2.1, 1.05)) * (1.28 if hour in (18, 19, 20) else 0.90))
                distance_km = round(float(np.clip(rng.gamma(2.6, 0.62), 0.35, 4.2)), 2)
                transit = max(2.2, distance_km * (2.65 if rider_vehicle[rider_id] == "EV" else 2.50) + float(rng.normal(1.2, 0.75)))

                if weather == "Heavy Rain":
                    rider_wait += float(rng.uniform(3.2, 6.8))
                    transit *= float(rng.uniform(1.38, 1.72))
                elif weather == "Rain":
                    rider_wait += float(rng.uniform(1.1, 2.8))
                    transit *= float(rng.uniform(1.14, 1.30))
                elif weather == "Heatwave":
                    rider_wait += float(rng.uniform(0.5, 1.4))

                if inc_rider_outage:
                    rider_wait += float(rng.uniform(5.5, 10.5))
                    pick_pack += float(rng.uniform(1.2, 2.5))
                if inc_cold_chain and has_dairy_fresh:
                    pick_pack += float(rng.uniform(2.0, 4.2))
                # Mumbai/Bengaluru CBD traffic slightly heavier
                if city_id in (1, 2) and st_meta["zone_type"] == "CBD" and hour in (17, 18, 19, 20):
                    transit += float(rng.uniform(1.2, 3.0))

                pick_pack = round(pick_pack, 2)
                rider_wait = round(rider_wait, 2)
                transit = round(transit, 2)
                total_min = round(pick_pack + rider_wait + transit, 2)
                sla_breached = int(total_min > SLA_TARGET_MIN)

                # Customer rating (degrades with SLA breach & stockout substitutions)
                if total_min <= 11.0 and is_subst == 0:
                    rating = int(rng.choice([5, 4, 3], p=[0.74, 0.22, 0.04]))
                elif sla_breached == 0 and is_subst == 0:
                    rating = int(rng.choice([5, 4, 3, 2], p=[0.52, 0.34, 0.11, 0.03]))
                elif total_min <= 20.0:
                    rating = int(rng.choice([5, 4, 3, 2, 1], p=[0.18, 0.34, 0.28, 0.14, 0.06]))
                else:
                    rating = int(rng.choice([4, 3, 2, 1], p=[0.12, 0.28, 0.34, 0.26]))
                if is_subst == 1 and rating > 2 and rng.random() < 0.55:
                    rating -= 1

                orders_rows.append(
                    (
                        order_id,
                        order_ts,
                        dt_str,
                        hour,
                        cid,
                        store_id,
                        city_id,
                        rider_id,
                        "Delivered",
                        payment_method,
                        promo,
                        total_qty,
                        gross_val,
                        discount,
                        delivery_fee,
                        platform_fee,
                        net_rev,
                        total_cogs,
                        pkg_cost,
                        pg_fee,
                        rider_payout,
                        cm1,
                        cm2,
                        is_subst,
                        weather,
                        exp_group,
                    )
                )
                for pid, qty, price, cost, lgmv, lcogs in order_items_local:
                    items_rows.append((item_id, order_id, pid, qty, price, cost, lgmv, lcogs))
                    item_id += 1
                    cat_name = prod_cat[pid]
                    k = (dt_str, store_id, cat_name)
                    units_sold_tracker[k] = units_sold_tracker.get(k, 0) + qty
                    if is_subst:
                        subst_tracker[k] = subst_tracker.get(k, 0) + 1

                deliveries_rows.append(
                    (order_id, pick_pack, rider_wait, transit, total_min, distance_km, SLA_TARGET_MIN, sla_breached, rating)
                )
                order_id += 1

    orders = pd.DataFrame(
        orders_rows,
        columns=[
            "order_id",
            "order_ts",
            "order_date",
            "order_hour",
            "customer_id",
            "store_id",
            "city_id",
            "rider_id",
            "order_status",
            "payment_method",
            "promo_code",
            "item_count",
            "gross_item_value_inr",
            "discount_inr",
            "delivery_fee_inr",
            "platform_fee_inr",
            "net_revenue_inr",
            "cogs_inr",
            "packaging_cost_inr",
            "payment_gateway_fee_inr",
            "rider_payout_inr",
            "cm1_inr",
            "cm2_inr",
            "is_stockout_substituted",
            "weather_condition",
            "experiment_group",
        ],
    )

    order_items = pd.DataFrame(
        items_rows,
        columns=[
            "order_item_id",
            "order_id",
            "product_id",
            "qty",
            "unit_price_inr",
            "unit_cost_inr",
            "line_gmv_inr",
            "line_cogs_inr",
        ],
    )

    deliveries = pd.DataFrame(
        deliveries_rows,
        columns=[
            "order_id",
            "pick_pack_min",
            "rider_wait_min",
            "transit_min",
            "total_delivery_min",
            "distance_km",
            "sla_target_min",
            "sla_breached",
            "customer_rating",
        ],
    )

    # Build daily store x category inventory snapshots
    categories = products["category"].unique().tolist()
    avg_unit_val = products.groupby("category")["selling_price_inr"].mean().to_dict()
    base_stock = {
        "Fresh Produce": 180,
        "Dairy & Breakfast": 210,
        "Snacks & Beverages": 240,
        "Staples & Pantry": 190,
        "Personal Care": 140,
        "Electronics & Essentials": 95,
    }
    inv_rows = []
    stock_state = {(int(s), cat): base_stock[cat] for s in stores["store_id"] for cat in categories}
    for dt in all_dates:
        dt_str = dt.isoformat()
        for _, s_row in stores.iterrows():
            sid = int(s_row["store_id"])
            scode = str(s_row["store_code"])
            cold_chain_hit = (scode == "BLR-DS01") and (date(2026, 9, 8) <= dt <= date(2026, 9, 13))
            for cat in categories:
                opening = stock_state[(sid, cat)]
                sold = units_sold_tracker.get((dt_str, sid, cat), 0)
                subst = subst_tracker.get((dt_str, sid, cat), 0)
                stockout_events = 0
                stockout_min = 0.0
                if cold_chain_hit and cat in ("Dairy & Breakfast", "Fresh Produce"):
                    stockout_events = int(rng.integers(4, 10))
                    stockout_min = round(float(rng.uniform(210, 480)), 1)
                    sold = int(max(0, sold))
                elif cat in ("Fresh Produce", "Dairy & Breakfast") and rng.random() < 0.085:
                    stockout_events = int(rng.integers(1, 3))
                    stockout_min = round(float(rng.uniform(25, 110)), 1)
                elif subst > 0 and rng.random() < 0.35:
                    stockout_events = 1
                    stockout_min = round(float(rng.uniform(15, 75)), 1)

                target_par = base_stock[cat]
                restock = max(0, target_par - max(0, opening - sold) + int(rng.integers(-12, 16)))
                closing = max(0, opening - sold + restock)
                if cold_chain_hit and cat in ("Dairy & Breakfast", "Fresh Produce"):
                    closing = max(0, int(closing * 0.25))
                stock_state[(sid, cat)] = closing if closing > 15 else target_par

                lost_units = round(stockout_min / 38.0 * max(0.8, sold / 12.0), 1)
                lost_gmv = round(lost_units * avg_unit_val[cat], 2)
                demand_est = sold + lost_units
                fill_rate = round(float(np.clip(sold / demand_est if demand_est > 0 else 1.0, 0.35, 1.0)), 4)

                inv_rows.append(
                    (dt_str, sid, cat, int(opening), int(sold), int(restock), int(closing), stockout_events, stockout_min, fill_rate, lost_gmv)
                )

    inventory = pd.DataFrame(
        inv_rows,
        columns=[
            "snapshot_date",
            "store_id",
            "category",
            "opening_stock_units",
            "units_sold",
            "restocked_units",
            "closing_stock_units",
            "stockout_events",
            "stockout_minutes",
            "fill_rate",
            "estimated_lost_gmv_inr",
        ],
    )

    # Experiment assignment table
    cust_lookup = customers.set_index("customer_id").to_dict("index")
    exp_rows = []
    for cid in sorted(variant_map.keys()):
        meta = cust_lookup[cid]
        exp_rows.append(
            (
                cid,
                variant_map[cid],
                int(meta["city_id"]),
                int(meta["primary_store_id"]),
                int(meta["is_pass_member"]),
                int(prior_90d_counts[cid]),
                EXP_START_DATE,
            )
        )
    experiment_assignments = pd.DataFrame(
        exp_rows,
        columns=[
            "customer_id",
            "variant",
            "city_id",
            "store_id",
            "is_pass_member",
            "prior_90d_orders",
            "enrolled_date",
        ],
    )

    tables = {
        "dim_cities": cities,
        "dim_dark_stores": stores,
        "dim_products": products,
        "dim_customers": customers,
        "dim_riders": riders,
        "fact_orders": orders,
        "fact_order_items": order_items,
        "fact_deliveries": deliveries,
        "fact_inventory_snapshots": inventory,
        "fact_experiment_assignments": experiment_assignments,
    }

    if output_to_disk:
        for name, df in tables.items():
            out_path = RAW_DIR / f"{name}.csv"
            df.to_csv(out_path, index=False)
        logger.info("Saved %d CSV tables to %s", len(tables), RAW_DIR)

    return tables
