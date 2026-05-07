"""
Модуль сбора данных из ЕГРЮЛ ФНС (egrul.nalog.ru).

Использование:
    python -m etl.egrul_client
"""

import time
import numpy as np
import requests
import pandas as pd
from tqdm import tqdm
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import (
    ALL_INNS_FILE, EMITENTS_FILE,
    PROCESSED_DIR, REQUEST_DELAY, EGRUL_FEATURES_FILE
)
from etl.etl_logger import log_success, log_error, log_not_found, log_skipped, log_timeout, timer, print_stats

SOURCE = 'egrul'

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Content-Type": "application/x-www-form-urlencoded",
    "Accept": "application/json, text/javascript, */*",
    "Referer": "https://egrul.nalog.ru/",
    "Origin": "https://egrul.nalog.ru",
}


def normalize_inn(value) -> str | None:
    if pd.isna(value):
        return None
    s = str(value).strip()
    if "." in s:
        s = s.split(".")[0]
    return s if s else None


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


def fetch_egrul(inn: str, timeout: int = 15) -> dict:
    result = {
        "inn":                 inn,
        "egrul_found":         0,
        "egrul_kpp":           None,
        "egrul_reg_date":      None,
        "egrul_region":        None,
        "egrul_entity_type":   None,
        "egrul_total_records": 0,
        "egrul_has_multiple":  0,
    }

    try:
        r1 = requests.post(
            "https://egrul.nalog.ru/",
            data={"query": inn},
            headers=HEADERS,
            timeout=timeout,
        )
        if r1.status_code != 200:
            return result

        data1 = r1.json()
        token = data1.get("t")
        if not token or data1.get("captchaRequired"):
            return result

        time.sleep(0.3)

        r2 = requests.get(
            f"https://egrul.nalog.ru/search-result/{token}",
            headers={**HEADERS, "Content-Type": "application/json"},
            timeout=timeout,
        )
        if r2.status_code != 200:
            return result

        data2 = r2.json()
        rows  = data2.get("rows", [])
        total = int(data2.get("tot", 0))

        if not rows:
            return result

        result["egrul_found"]         = 1
        result["egrul_total_records"] = total
        result["egrul_has_multiple"]  = int(total > 1)

        row = rows[0]
        result["egrul_kpp"]         = str(row.get("p", "")).strip() or None
        result["egrul_reg_date"]    = row.get("r")
        result["egrul_region"]      = row.get("rn")
        result["egrul_entity_type"] = row.get("k")

    except Exception:
        pass

    return result


def build_egrul_features(df: pd.DataFrame) -> pd.DataFrame:
    ref_date = pd.Timestamp("2025-12-31")
    reg_date_parsed = pd.to_datetime(df["egrul_reg_date"], format="%d.%m.%Y", errors="coerce")
    df["egrul_age_years"] = ((ref_date - reg_date_parsed).dt.days / 365.25).round(1)
    df["egrul_kpp_prefix"] = (
        df["egrul_kpp"].astype(str).str[:4].apply(pd.to_numeric, errors="coerce")
    )
    return df


def run_egrul_etl() -> pd.DataFrame:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    inns = _load_inns()

    processed: set = set()
    existing_rows: list = []
    if EGRUL_FEATURES_FILE.exists():
        ex = pd.read_csv(EGRUL_FEATURES_FILE, dtype={"inn": str})
        processed = set(ex["inn"].dropna().tolist())
        existing_rows = ex.to_dict("records")
        print(f"Resume: уже обработано {len(processed)} ИНН")
        print(f"Осталось добрать: {len(set(inns) - processed)} ИНН")

    rows = existing_rows.copy()

    for inn in tqdm(inns, desc="ЕГРЮЛ ФНС ETL"):
        if inn in processed:
            log_skipped(SOURCE, inn)
            continue

        with timer() as t:
            try:
                row = fetch_egrul(inn)
            except requests.exceptions.Timeout:
                log_timeout(SOURCE, inn, t.elapsed_ms)
                time.sleep(REQUEST_DELAY)
                processed.add(inn)
                continue
            except Exception as e:
                log_error(SOURCE, inn, str(e), t.elapsed_ms)
                time.sleep(REQUEST_DELAY)
                processed.add(inn)
                continue

        if row["egrul_found"] == 0:
            log_not_found(SOURCE, inn, t.elapsed_ms)
        else:
            log_success(SOURCE, inn, t.elapsed_ms)

        rows.append(row)
        processed.add(inn)

        if len(rows) % 100 == 0:
            pd.DataFrame(rows).to_csv(EGRUL_FEATURES_FILE, index=False, encoding="utf-8-sig")

        time.sleep(REQUEST_DELAY)

    result_df = pd.DataFrame(rows)
    result_df = build_egrul_features(result_df)
    result_df.to_csv(EGRUL_FEATURES_FILE, index=False, encoding="utf-8-sig")

    found = result_df["egrul_found"].sum()
    print(f"\nЕГРЮЛ ФНС: {len(result_df)} эмитентов обработано")
    print(f"  Найдено:  {found} ({found/len(result_df):.1%})")
    print(f"  Файл:     {EGRUL_FEATURES_FILE}")
    print_stats(SOURCE)

    return result_df


if __name__ == "__main__":
    run_egrul_etl()