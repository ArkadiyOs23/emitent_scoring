"""
Модуль сбора данных из Федресурса (bankrot.fedresurs.ru).

Использование:
    python -m etl.fedresurs_client
"""

import time
import requests
import pandas as pd
from tqdm import tqdm
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import (
    ALL_INNS_FILE, EMITENTS_FILE,
    FEDRESURS_FEATURES_FILE, PROCESSED_DIR, REQUEST_DELAY
)
from etl.etl_logger import log_success, log_error, log_not_found, log_skipped, log_timeout, timer, print_stats

SOURCE   = 'fedresurs'
BASE_URL = "https://bankrot.fedresurs.ru/backend/cmpbankrupts"
HEADERS  = {
    "User-Agent":    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36 Edg/146.0.0.0",
    "Accept":        "application/json, text/plain, */*",
    "Accept-Language": "ru,en;q=0.9",
    "Referer":       "https://bankrot.fedresurs.ru/bankrupts?searchString=",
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


def fetch_fedresurs(inn: str, timeout: int = 10) -> dict:
    result = {
        "inn":                       inn,
        "fedresurs_found":           0,
        "fedresurs_total":           0,
        "fedresurs_has_active_case": 0,
        "fedresurs_status_code":     None,
        "fedresurs_last_case_date":  None,
        "fedresurs_watching":        0,
        "fedresurs_bankruptcy_proc": 0,
        "fedresurs_terminated":      0,
    }

    try:
        r = requests.get(
            BASE_URL,
            params={"searchString": inn, "limit": 15, "offset": 0},
            headers={**HEADERS, "Referer": f"https://bankrot.fedresurs.ru/bankrupts?searchString={inn}"},
            timeout=timeout,
        )
        if r.status_code != 200:
            return result

        data  = r.json()
        items = data.get("pageData") or []
        total = data.get("total", 0)

        if not items or total == 0:
            return result

        result["fedresurs_found"] = 1
        result["fedresurs_total"] = total

        active_statuses = {"Watching", "Rehabilitation", "Management", "Bankruptcy"}

        for item in items:
            last_case   = item.get("lastLegalCase") or {}
            status_info = last_case.get("status") or {}
            status_code = status_info.get("code", "")
            case_date   = last_case.get("date")

            if case_date and result["fedresurs_last_case_date"] is None:
                result["fedresurs_last_case_date"] = case_date[:10]
            if status_code and result["fedresurs_status_code"] is None:
                result["fedresurs_status_code"] = status_code
            if status_code in active_statuses:
                result["fedresurs_has_active_case"] = 1
            if status_code == "Watching":
                result["fedresurs_watching"] = 1
            if status_code == "Bankruptcy":
                result["fedresurs_bankruptcy_proc"] = 1
            if status_code == "Terminated":
                result["fedresurs_terminated"] = 1

    except Exception:
        pass

    return result


def run_fedresurs_etl() -> pd.DataFrame:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    inns = _load_inns()

    processed: set = set()
    existing_rows: list = []
    if FEDRESURS_FEATURES_FILE.exists():
        ex = pd.read_csv(FEDRESURS_FEATURES_FILE, dtype={"inn": str})
        processed = set(ex["inn"].dropna().tolist())
        existing_rows = ex.to_dict("records")
        print(f"Resume: уже обработано {len(processed)} ИНН")
        print(f"Осталось добрать: {len(set(inns) - processed)} ИНН")

    rows = existing_rows.copy()

    for inn in tqdm(inns, desc="Федресурс ETL"):
        if inn in processed:
            log_skipped(SOURCE, inn)
            continue

        with timer() as t:
            try:
                row = fetch_fedresurs(inn)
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

        if row["fedresurs_found"] == 0:
            log_not_found(SOURCE, inn, t.elapsed_ms)
        else:
            log_success(SOURCE, inn, t.elapsed_ms)

        rows.append(row)
        processed.add(inn)

        if len(rows) % 100 == 0:
            pd.DataFrame(rows).to_csv(FEDRESURS_FEATURES_FILE, index=False, encoding="utf-8-sig")

        time.sleep(REQUEST_DELAY)

    result_df = pd.DataFrame(rows)
    result_df.to_csv(FEDRESURS_FEATURES_FILE, index=False, encoding="utf-8-sig")

    found  = result_df["fedresurs_found"].sum()
    active = result_df["fedresurs_has_active_case"].sum()
    print(f"\nФедресурс: {len(result_df)} эмитентов обработано")
    print(f"  Найдено в реестре: {found} ({found/len(result_df):.1%})")
    print(f"  Активные дела:     {active} ({active/len(result_df):.1%})")
    print(f"  Файл: {FEDRESURS_FEATURES_FILE}")
    print_stats(SOURCE)

    return result_df


if __name__ == "__main__":
    run_fedresurs_etl()