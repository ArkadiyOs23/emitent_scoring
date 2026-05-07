"""
Модуль сбора данных из DaData (ЕГРЮЛ).

Использование:
    python -m etl.dadata_client
"""

import time
import requests
import pandas as pd
from tqdm import tqdm
from pathlib import Path
import sys
from etl.etl_logger import log_success, log_error, log_not_found, log_skipped, log_timeout, timer

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import (
    DADATA_TOKEN, ALL_INNS_FILE, EMITENTS_FILE,
    DADATA_RAW_FILE, DADATA_FEATURES_FILE,
    REQUEST_DELAY, BATCH_SIZE
)


SOURCE = 'dadata'


# Вспомогательные функции

def normalize_inn(value) -> str | None:
    if pd.isna(value):
        return None
    s = str(value).strip()
    if "." in s:
        s = s.split(".")[0]
    return s if s else None


def _clean_inn_col(series: pd.Series) -> pd.Series:
    return series.apply(
        lambda x: str(int(float(str(x).split(".")[0])))
        if pd.notna(x) and str(x) not in ("None", "nan", "")
        else None
    )


def flatten_json(y: dict, parent_key: str = "", sep: str = ".") -> dict:
    items = []
    if isinstance(y, dict):
        for k, v in y.items():
            new_key = f"{parent_key}{sep}{k}" if parent_key else k
            items.extend(flatten_json(v, new_key, sep).items())
    elif isinstance(y, list):
        for i, v in enumerate(y):
            items.extend(flatten_json(v, f"{parent_key}[{i}]", sep).items())
    else:
        items.append((parent_key, y))
    return dict(items)


DATE_MS_COLUMNS = [
    "management.start_date",
    "state.actuality_date",
    "state.registration_date",
    "state.liquidation_date",
    "ogrn_date",
]


def convert_dates(df: pd.DataFrame) -> pd.DataFrame:
    for col in DATE_MS_COLUMNS:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], unit="ms", errors="coerce")
    return df


def _load_inns() -> list[str]:
    if ALL_INNS_FILE.exists():
        df = pd.read_excel(ALL_INNS_FILE)
        col = df.columns[0]
        inns = df[col].apply(normalize_inn).dropna().unique().tolist()
        print(f"Источник ИНН: {ALL_INNS_FILE.name} ({len(inns)} уникальных ИНН)")
    else:
        df = pd.read_excel(EMITENTS_FILE).iloc[1:].reset_index(drop=True)
        inns = df["Эмитент.ИНН"].apply(normalize_inn).dropna().unique().tolist()
        print(f"Источник ИНН: {EMITENTS_FILE.name} ({len(inns)} уникальных ИНН)")
    return inns


# Запрос к DaData

def fetch_company(query: str) -> dict | None:
    url = "https://suggestions.dadata.ru/suggestions/api/4_1/rs/findById/party"
    headers = {
        "Authorization": f"Token {DADATA_TOKEN}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    try:
        r = requests.post(
            url,
            json={"query": query, "branch_type": "MAIN", "type": "LEGAL"},
            headers=headers,
            timeout=10,
        )
        if r.status_code != 200:
            return None
        suggestions = r.json().get("suggestions", [])
        return suggestions[0]["data"] if suggestions else None
    except Exception:
        return None


# Основной ETL

def run_dadata_etl():
    PROCESSED_DIR = DADATA_RAW_FILE.parent
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    inns = _load_inns()

    # Resume
    processed_inns: set = set()
    existing_df = None

    if DADATA_RAW_FILE.exists():
        existing_df = pd.read_excel(DADATA_RAW_FILE)
        if "source_inn" in existing_df.columns:
            existing_df["source_inn"] = _clean_inn_col(
                existing_df["source_inn"].astype(str)
            )
            processed_inns = set(existing_df["source_inn"].dropna().astype(str))
        print(f"Resume: уже обработано {len(processed_inns)} ИНН")
        print(f"Осталось добрать: {len(set(inns) - processed_inns)} ИНН")

    batch = []

    for inn in tqdm(inns, desc="DaData ETL"):
        if inn in processed_inns:
            log_skipped(SOURCE, inn)
            continue

        with timer() as t:
            try:
                data = fetch_company(inn)
            except requests.exceptions.Timeout:
                log_timeout(SOURCE, inn, t.elapsed_ms)
                time.sleep(REQUEST_DELAY)
                processed_inns.add(inn)
                continue
            except Exception as e:
                log_error(SOURCE, inn, str(e), t.elapsed_ms)
                time.sleep(REQUEST_DELAY)
                processed_inns.add(inn)
                continue

        if not data:
            log_not_found(SOURCE, inn, t.elapsed_ms)
            batch.append({"source_inn": inn})
        else:
            log_success(SOURCE, inn, t.elapsed_ms)
            flat = flatten_json(data)
            flat["source_inn"] = inn
            batch.append(flat)

        processed_inns.add(inn)

        if len(batch) >= BATCH_SIZE:
            existing_df = _flush(batch, existing_df)
            batch = []

        time.sleep(REQUEST_DELAY)

    if batch:
        existing_df = _flush(batch, existing_df)

    print(f"\nГотово. Raw-файл: {DADATA_RAW_FILE}")

    from etl.etl_logger import print_stats
    print_stats(SOURCE)

    return existing_df


def _flush(batch: list, existing_df) -> pd.DataFrame:
    temp = convert_dates(pd.DataFrame(batch))
    for col in ["source_inn", "source_ogrn", "inn"]:
        if col in temp.columns:
            temp[col] = _clean_inn_col(temp[col].astype(str))

    if existing_df is not None:
        existing_df = pd.concat([existing_df, temp], ignore_index=True)
    else:
        existing_df = temp

    existing_df.to_excel(DADATA_RAW_FILE, index=False, engine="openpyxl")
    return existing_df


# Извлечение признаков

FEATURE_MAP = {
    "inn":                          "inn",
    "ogrn":                         "ogrn",
    "state.status":                 "status",
    "state.registration_date":      "registration_date",
    "state.liquidation_date":       "liquidation_date",
    "opf.short":                    "opf_short",
    "opf.code":                     "opf_code",
    "okved":                        "okved_main",
    "okved_type":                   "okved_type",
    "address.data.region":          "region",
    "address.data.city":            "city",
    "address.data.fias_level":      "fias_level",
    "address.data.qc":              "address_qc",
    "management.name":              "director_name",
    "management.post":              "director_post",
    "management.start_date":        "director_start_date",
    "finance.tax_system":           "tax_system",
    "finance.income":               "finance_income",
    "finance.expense":              "finance_expense",
    "finance.debt":                 "finance_debt",
    "finance.penalty":              "finance_penalty",
    "branch_count":                 "branch_count",
    "source_inn":                   "source_inn",
    "source_name":                  "source_name",
}


def build_dadata_features() -> pd.DataFrame:
    if not DADATA_RAW_FILE.exists():
        raise FileNotFoundError(f"Raw-файл не найден: {DADATA_RAW_FILE}")

    raw = pd.read_excel(DADATA_RAW_FILE)
    for col in ["source_inn", "source_ogrn", "inn"]:
        if col in raw.columns:
            raw[col] = _clean_inn_col(raw[col].astype(str))

    cols = {src: dst for src, dst in FEATURE_MAP.items() if src in raw.columns}
    features = raw[list(cols.keys())].rename(columns=cols).copy()

    if "inn" not in features.columns or features["inn"].isna().all():
        features["inn"] = features["source_inn"]
    else:
        features["inn"] = features["inn"].fillna(features["source_inn"])

    ref_date = pd.Timestamp("2025-12-31")

    if "registration_date" in features.columns:
        features["registration_date"] = pd.to_datetime(
            features["registration_date"], errors="coerce"
        )
        features["company_age_years"] = (
            (ref_date - features["registration_date"]).dt.days / 365.25
        ).round(1)

    if "director_start_date" in features.columns:
        features["director_start_date"] = pd.to_datetime(
            features["director_start_date"], errors="coerce"
        )
        features["director_tenure_years"] = (
            (ref_date - features["director_start_date"]).dt.days / 365.25
        ).round(1)

    if "status" in features.columns:
        features["is_active"]      = (features["status"] == "ACTIVE").astype(int)
        features["is_liquidating"] = (features["status"] == "LIQUIDATING").astype(int)
        features["is_bankrupt"]    = (features["status"] == "BANKRUPT").astype(int)

    if "okved_main" in features.columns:
        features["okved_section"] = features["okved_main"].astype(str).str[:2]

    if "address_qc" in features.columns:
        features["bad_address"] = (
            pd.to_numeric(features["address_qc"], errors="coerce") != 0
        ).astype(int)

    drop_cols = ["registration_date", "liquidation_date", "director_start_date", "status"]
    features.drop(columns=[c for c in drop_cols if c in features.columns], inplace=True)

    PROCESSED_DIR = DADATA_FEATURES_FILE.parent
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    features.to_csv(DADATA_FEATURES_FILE, index=False, encoding="utf-8-sig")
    print(f"DaData признаки: {len(features)} строк → {DADATA_FEATURES_FILE}")
    return features


if __name__ == "__main__":
    print("Шаг 1: DaData ETL")
    run_dadata_etl()
    print("Шаг 2: Признаки")
    build_dadata_features()