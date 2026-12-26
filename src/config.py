"""Central configuration and paths for QuickPulse Analytics."""

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
SAMPLE_DIR = DATA_DIR / "sample"
SQL_DIR = ROOT_DIR / "sql"
REPORTS_DIR = ROOT_DIR / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"
DASHBOARD_DIR = ROOT_DIR / "dashboard"

DB_PATH = PROCESSED_DIR / "quickpulse.db"
METRICS_JSON_PATH = REPORTS_DIR / "metrics_summary.json"
EXECUTIVE_REPORT_PATH = REPORTS_DIR / "executive_report.md"
QUALITY_REPORT_PATH = REPORTS_DIR / "data_quality_report.json"
DASHBOARD_DATA_JS_PATH = DASHBOARD_DIR / "data.js"

# Simulation parameters (deterministic & reproducible)
RANDOM_SEED = 20261226
SIM_START_DATE = "2025-12-01"
SIM_DAYS = 365  # 2025-12-01 through 2026-11-30
TARGET_CUSTOMERS = 4500
SLA_TARGET_MIN = 15.0

# A/B Experiment: Free Delivery Threshold ₹199 (Control) vs ₹249 (Treatment)
EXP_NAME = "Free Delivery Threshold Test (₹199 vs ₹249)"
EXP_START_DATE = "2026-10-01"
EXP_END_DATE = "2026-11-15"
CONTROL_FREE_DEL_THRESHOLD = 199.0
TREATMENT_FREE_DEL_THRESHOLD = 249.0
BASE_DELIVERY_FEE = 29.0
PLATFORM_FEE = 7.0
PACKAGING_COST_BASE = 8.5
PAYMENT_GATEWAY_RATE = 0.0165  # Blended UPI/Card/Wallet fee

# Injected real-world operational incidents (for anomaly detection validation)
INJECTED_INCIDENTS = [
    {
        "incident_id": "INC-001",
        "store_code": "MUM-DS02",
        "start_date": "2026-07-14",
        "end_date": "2026-07-20",
        "type": "Rider Shortage & Monsoon Surge",
        "description": "Severe waterlogging + 35% rider absenteeism drove SLA breach spike",
    },
    {
        "incident_id": "INC-002",
        "store_code": "BLR-DS01",
        "start_date": "2026-09-08",
        "end_date": "2026-09-13",
        "type": "Cold-Chain Outage & Stockouts",
        "description": "Chiller failure wiped out Dairy & Fresh stock causing substitution spike",
    },
    {
        "incident_id": "INC-003",
        "store_code": "DEL-DS03",
        "start_date": "2026-08-18",
        "end_date": "2026-08-24",
        "type": "Promo Abuse / Margin Leakage",
        "description": "Uncapped FLASH100 coupon sharing created negative CM2 order burst",
    },
]


def ensure_directories() -> None:
    """Create required output directories if missing."""
    for directory in (
        RAW_DIR,
        PROCESSED_DIR,
        SAMPLE_DIR,
        REPORTS_DIR,
        FIGURES_DIR,
        DASHBOARD_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)
