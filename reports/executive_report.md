# QuickPulse Analytics — Executive Data Report

> **Dataset Window:** `2025-12-01` to `2026-11-30`  
> **Data Quality Audit:** `PASS` (all foreign key & accounting checks verified)  
> **Note:** Built on a deterministic, statistically realistic synthetic dataset simulating Indian quick-commerce operations.

## 1. Headline KPIs

| Metric | Value |
| --- | --- |
| Total Orders (Delivered / Cancelled) | 41,261 (39,680 / 1,581 — 3.83% cancel) |
| Active Customers | 3,750 / 4,500 |
| Gross Merchandise Value (GMV) | ₹2.45 Cr (₹24,504,799) |
| Net Revenue | ₹2.44 Cr |
| Average Order Value (AOV) | ₹617.56 |
| CM1 (Gross Profit) | ₹63.90 L (26.19% of Net Rev) |
| CM2 (Contribution Margin) | ₹42.83 L (17.55% · ₹107.93/order) |
| Negative-CM2 Orders | 3,532 (8.90% · loss ₹0.95 L) |
| Avg / P90 Delivery Time | 11.74 min / 16.66 min |
| SLA Breach Rate (>15 min) | 17.27% |
| Average Customer Rating | 4.27 / 5.00 |
| Estimated Stockout Lost GMV | ₹3.64 L |

## 2. City Performance Summary

| city_name | delivered_orders | gmv_inr | net_revenue_inr | cm2_inr | aov_inr | avg_delivery_min | sla_breach_pct | avg_rating |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bengaluru | 7847 | 4,828,614.00 | 4,812,504.03 | 836,104.97 | 615.35 | 11.74 | 17.09 | 4.26 |
| Mumbai | 7807 | 4,821,718.00 | 4,796,085.02 | 807,877.80 | 617.61 | 12.41 | 22.60 | 4.18 |
| Delhi NCR | 7455 | 4,598,498.00 | 4,580,304.76 | 809,745.77 | 616.83 | 11.44 | 14.35 | 4.32 |
| Hyderabad | 6153 | 3,859,132.00 | 3,843,259.64 | 696,371.26 | 627.20 | 11.44 | 14.76 | 4.30 |
| Chennai | 5441 | 3,356,596.00 | 3,340,750.63 | 595,005.28 | 616.91 | 11.64 | 16.96 | 4.28 |
| Pune | 4977 | 3,040,241.00 | 3,024,306.57 | 537,507.67 | 610.86 | 11.67 | 17.02 | 4.29 |

## 3. Promo Margin Leakage

| promo_code | orders | avg_aov_inr | total_discount_inr | avg_cm2_inr | total_cm2_inr | negative_cm2_orders | negative_cm2_pct |
| --- | --- | --- | --- | --- | --- | --- | --- |
| FLAT75 | 3409 | 594.57 | 243,022.69 | 42.78 | 145,838.93 | 1463 | 42.92 |
| FLASH100 | 1244 | 548.78 | 116,504.32 | 10.73 | 13,353.23 | 772 | 62.06 |
| NONE | 28591 | 620.24 | 0.00 | 120.05 | 3,432,272.01 | 637 | 2.23 |
| FESTIVE20 | 899 | 628.06 | 68,944.14 | 44.80 | 40,279.66 | 361 | 40.16 |
| PASSFREE | 5223 | 632.87 | 0.00 | 120.51 | 629,440.18 | 214 | 4.10 |
| WELCOME50 | 314 | 611.19 | 15,419.20 | 68.24 | 21,428.74 | 85 | 27.07 |

## 4. Cohort Retention & RFM Segmentation

- **Average Retention:** M1 = **49.9%**, M3 = **49.4%**, M6 = **50.5%**
- **K-Means RFM Clustering:** Optimal `k=4`, Silhouette Score = **0.371**

| cluster | customers | avg_recency_days | avg_frequency | avg_monetary_inr | avg_cm2_inr | total_net_rev_inr | total_cm2_inr | pass_member_pct | avg_rating | segment | customer_share_pct | revenue_share_pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 923 | 6.38 | 23.49 | 15,298.23 | 2,796.64 | 14,120,266.80 | 2,581,303.03 | 56.77 | 4.26 | Champions | 24.61 | 57.88 |
| 2 | 1190 | 34.61 | 11.32 | 6,652.42 | 1,111.33 | 7,916,380.78 | 1,322,486.25 | 36.72 | 4.27 | Loyal Core | 31.73 | 32.45 |
| 3 | 606 | 15.51 | 4.28 | 2,256.89 | 344.74 | 1,367,674.84 | 208,913.27 | 28.38 | 4.30 | Occasional / At-Risk | 16.16 | 5.61 |
| 0 | 1031 | 154.94 | 1.88 | 963.03 | 164.80 | 992,888.23 | 169,910.20 | 11.45 | 4.28 | Hibernating | 27.49 | 4.07 |

## 5. A/B Experiment Readout — Free Delivery Threshold Test (₹199 vs ₹249)

- **Window:** `2026-10-01` → `2026-11-15` (46 days)
- **Sample Sizes:** Control `2,181` users / Treatment `2,181` users
- **SRM Chi-Square Check:** `chi2=0.0`, `p=1.0` (**PASS**)
- **Decision:** **ITERATE / EXTEND POWER**
- **Rationale:** Directional positive CM2/user lift (+₹2.18) but p=0.7920 did not cross α=0.05; run 2 extra weeks or target Non-Pass users only.

| metric | control_mean | treatment_mean | abs_lift | rel_lift_pct | p_value | significant_95 |
| --- | --- | --- | --- | --- | --- | --- |
| User Conversion Rate | 57.77 | 56.08 | -1.70 | -2.94 | 0.26 | False |
| Orders / Enrolled User | 1.65 | 1.57 | -0.08 | -5.02 | 0.19 | False |
| Average Order Value (AOV) | 612.00 | 629.51 | 17.51 | 2.86 | 0.06 | False |
| Delivery Fee / Order | 1.19 | 1.40 | 0.21 | 17.35 | 0.15 | False |
| CM2 / Order | 98.65 | 105.26 | 6.60 | 6.69 | 0.02 | True |
| CM2 / Enrolled User | 163.06 | 165.24 | 2.18 | 1.34 | 0.79 | False |
| Guardrail: Delivery Time | 11.38 | 11.38 | 0.01 | 0.05 | 0.95 | False |

## 6. Anomaly Detection (Isolation Forest)

- Analyzed **5,831** store-days; flagged **87** anomalies (1.49%).
- **Known Injected Incident Recall:** **3/3**

| incident_id | store_code | type | window | detected_days | detected | peak_score |
| --- | --- | --- | --- | --- | --- | --- |
| INC-001 | MUM-DS02 | Rider Shortage & Monsoon Surge | 2026-07-14 to 2026-07-20 | 7 | True | 0.08 |
| INC-002 | BLR-DS01 | Cold-Chain Outage & Stockouts | 2026-09-08 to 2026-09-13 | 1 | True | 0.05 |
| INC-003 | DEL-DS03 | Promo Abuse / Margin Leakage | 2026-08-18 to 2026-08-24 | 2 | True | 0.08 |

## 7. Demand Forecasting Benchmark (30-Day Holdout)

- **Best Model:** `Ridge Lag + Calendar`

| model | mae | rmse | mape_pct |
| --- | --- | --- | --- |
| Seasonal Naive (t-7) | 24.23 | 30.03 | 16.23 |
| 7-Day Moving Avg | 17.85 | 23.41 | 12.22 |
| Ridge Lag + Calendar | 13.58 | 17.68 | 9.52 |

## 8. Top Market Basket Cross-Sell Rules

| antecedent | consequent | co_orders | support_pct | confidence_pct | lift |
| --- | --- | --- | --- | --- | --- |
| USB-C Fast Cable 1.5m | 20W Fast Charger Adapter | 169 | 0.43 | 43.11 | 30.66 |
| Anti-Dandruff Shampoo 340ml | Smoothing Conditioner 180ml | 396 | 1.00 | 55.00 | 19.75 |
| Chakki Fresh Atta 5kg | Sunflower Cooking Oil 1L | 549 | 1.38 | 47.66 | 11.57 |
| Chakki Fresh Atta 5kg | Unpolished Toor Dal 1kg | 481 | 1.21 | 41.75 | 10.16 |
| Classic Salted Chips 90g | Sparkling Cola 750ml | 977 | 2.46 | 59.00 | 8.89 |
| Masala Potato Chips 90g | Sparkling Lime Soda 600ml | 832 | 2.10 | 48.46 | 7.75 |
| Whole Wheat Bread 400g | Salted Butter 100g | 1187 | 2.99 | 58.07 | 7.24 |
| Instant Coffee Jar 100g | Full Cream Milk 1L | 500 | 1.26 | 44.44 | 6.72 |
| Malai Paneer 200g | Capsicum Mix 500g | 963 | 2.43 | 44.65 | 6.63 |
| Malai Paneer 200g | Farm Tomatoes 1kg | 920 | 2.32 | 42.65 | 6.49 |

## 9. Prescriptive Value Playbook

Estimated combined annualized CM2 opportunity across the top 4 operational levers: **₹1.91 Lakhs**.

| lever | owner | estimated_annual_cm2_inr | action |
| --- | --- | --- | --- |
| Cap & Gate High-Discount Promos (FLASH100 / FLAT75) | Growth & Pricing | 42,690.24 | Enforce ₹299 minimum cart value and per-device redemption caps to curb promo-abuse bursts. |
| Roll Out ₹249 Free Delivery Threshold | Product & Monetization | 75,487.73 | ITERATE / EXTEND POWER — prioritize Non-Pass users where AOV lift concentrates. |
| Automated Reorder Buffers on Fresh & Dairy | Supply Chain | 38,090.87 | Recapture 40% of estimated stockout GMV loss via dynamic safety stock + chiller telemetry alerts. |
| Rider Rebalancing at High-Breach Stores (MUM-DS02, MUM-DS01, PUN-DS03) | Last-Mile Ops | 34,949.20 | Shift 15% of evening peak capacity + weather-triggered micro-incentives before monsoon spikes. |
