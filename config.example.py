"""Copy this file to config.py and fill in your values. config.py is in .gitignore."""
import os
from pathlib import Path

BASE_DIR      = Path(__file__).parent
RAW_DIR       = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
MODELS_DIR    = BASE_DIR / "data" / "models"

# PostgreSQL
DB_HOST     = "localhost"
DB_PORT     = 5432
DB_NAME     = "emitent_scoring"
DB_USER     = "postgres"
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_URL      = f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

# DaData API, the token is free: https://dadata.ru/api/
DADATA_TOKEN  = os.getenv("DADATA_TOKEN", "")
REQUEST_DELAY = 0.2   # seconds between requests
BATCH_SIZE    = 100   # companies per save

# Internal Excel files
EMITENTS_FILE = RAW_DIR / "emitents.xlsx"
ALL_INNS_FILE = RAW_DIR / "all_inns.xlsx"
DZ_FILE       = RAW_DIR / "dz_2025.xlsx"
DZ_TERMS_FILE = RAW_DIR / "dz_terms_2025.xlsx"

# Report date: (turnover file, overdue debt file, issuer list)
HISTORICAL_DZ = {
    f"{year}-12-31": (RAW_DIR / f"dz_{year}.xlsx", RAW_DIR / f"dz_terms_{year}.xlsx", EMITENTS_FILE)
    for year in (2022, 2023, 2024, 2025)
}
DEFAULT_PERIOD = "2025-12-31"

# Target: debt older than 90 days is more than 5% of paid invoices
BAD_DEBT_THRESHOLD = 0.05

# Files created by the pipeline
DADATA_RAW_FILE         = PROCESSED_DIR / "dadata_raw.xlsx"
DADATA_FEATURES_FILE    = PROCESSED_DIR / "dadata_features.csv"
FEDRESURS_FEATURES_FILE = PROCESSED_DIR / "fedresurs_features.csv"
EGRUL_FEATURES_FILE     = PROCESSED_DIR / "egrul_features.csv"
FEATURE_STORE_FILE      = PROCESSED_DIR / "feature_store.csv"

# Models
MODEL_FILE     = MODELS_DIR / "model.pkl"
THRESHOLD_FILE = MODELS_DIR / "threshold.txt"
