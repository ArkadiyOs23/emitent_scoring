"""
Модуль сбора финансовой отчётности из ГИР БО (bo.nalog.gov.ru).

Использование:
    python -m etl.girbo_client
"""

import re
import time
import requests
import pandas as pd
import numpy as np
from tqdm import tqdm
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import (
    ALL_INNS_FILE, EMITENTS_FILE,
    PROCESSED_DIR, REQUEST_DELAY,
)
from etl.etl_logger import log_success, log_error, log_not_found, log_skipped, log_timeout, timer, print_stats

SOURCE           = 'girbo'
GIRBO_FEATURES_FILE = PROCESSED_DIR / "girbo_features.csv"
BASE_URL         = "https://bo.nalog.gov.ru"
HEADERS          = {
    "User-Agent":      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36",
    "Accept":          "*/*",
    "Accept-Language": "ru-RU,ru;q=0.9",
    "Referer":         "https://bo.nalog.gov.ru/",
}


def normalize_inn(value) -> str | None:
    if pd.isna(value):
        return None
    s = str(value).strip()
    if "." in s:
        s = s.split(".")[0]
    return s if s else None


def _clean_inn(raw: str) -> str:
    return re.sub(r"<[^>]+>", "", str(raw)).strip()


def _load_inns() -> list:
    if ALL_INNS_FILE.exists():
        df  = pd.read_excel(ALL_INNS_FILE)
        col = df.columns[0]
        inns = df[col].apply(normalize_inn).dropna().unique().tolist()
        print(f"Источник ИНН: {ALL_INNS_FILE.name} ({len(inns)} уникальных ИНН)")
    else:
        df   = pd.read_excel(EMITENTS_FILE).iloc[1:].reset_index(drop=True)
        inns = df["Эмитент.ИНН"].apply(normalize_inn).dropna().unique().tolist()
        print(f"Источник ИНН: {EMITENTS_FILE.name} ({len(inns)} уникальных ИНН)")
    return inns


def _get_org_id(session: requests.Session, inn: str) -> int | None:
    try:
        r = session.get(
            f"{BASE_URL}/advanced-search/organizations/search",
            params={"query": inn, "page": 0, "size": 20},
            headers=HEADERS,
            timeout=15,
        )
        if r.status_code != 200:
            return None
        content = r.json().get("content", [])
        for item in content:
            if _clean_inn(item.get("inn", "")) == inn:
                return item["id"]
        return None
    except Exception:
        return None


def _get_bfo(session: requests.Session, org_id: int) -> list:
    try:
        r = session.get(
            f"{BASE_URL}/nbo/organizations/{org_id}/bfo/",
            headers=HEADERS,
            timeout=20,
        )
        if r.status_code == 200:
            return r.json()
        return []
    except Exception:
        return []


def fetch_girbo(inn: str, session: requests.Session) -> list:
    org_id = _get_org_id(session, inn)
    if not org_id:
        return [{"inn": inn, "girbo_found": 0, "period": None}]

    time.sleep(REQUEST_DELAY)
    bfo_list = _get_bfo(session, org_id)
    if not bfo_list:
        return [{"inn": inn, "girbo_found": 0, "period": None}]

    rows = []
    for bfo in bfo_list:
        period      = bfo.get("period")
        gain_sum    = bfo.get("gainSum")
        actives     = bfo.get("actives")
        corrections = bfo.get("typeCorrections", [])
        fr  = {}
        bal = {}
        if corrections:
            correction = corrections[0].get("correction", {})
            fr  = correction.get("financialResult", {}) or {}
            bal = correction.get("balance", {})        or {}

        rows.append({
            "inn":                inn,
            "girbo_found":        1,
            "girbo_org_id":       org_id,
            "period":             period,
            "girbo_revenue":      fr.get("current2110") or gain_sum,
            "girbo_cost":         fr.get("current2120"),
            "girbo_gross_profit": fr.get("current2100"),
            "girbo_sales_profit": fr.get("current2200"),
            "girbo_net_profit":   fr.get("current2400"),
            "girbo_assets":       bal.get("current1600") or actives,
            "girbo_non_current":  bal.get("current1100"),
            "girbo_current":      bal.get("current1200"),
            "girbo_equity":       bal.get("current1300"),
            "girbo_lt_debt":      bal.get("current1400"),
            "girbo_st_debt":      bal.get("current1500"),
            "girbo_receivables":  bal.get("current1230"),
            "girbo_payables":     bal.get("current1520"),
        })

    return rows


def build_girbo_features(df: pd.DataFrame) -> pd.DataFrame:
    df["girbo_roa"] = np.where(
        df["girbo_assets"].notna() & (df["girbo_assets"] != 0),
        df["girbo_net_profit"] / df["girbo_assets"], np.nan
    ).round(4)
    df["girbo_current_ratio"] = np.where(
        df["girbo_st_debt"].notna() & (df["girbo_st_debt"] != 0),
        df["girbo_current"] / df["girbo_st_debt"], np.nan
    ).round(4)
    df["girbo_equity_ratio"] = np.where(
        df["girbo_assets"].notna() & (df["girbo_assets"] != 0),
        df["girbo_equity"] / df["girbo_assets"], np.nan
    ).round(4)
    return df


def run_girbo_etl() -> pd.DataFrame:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    inns = _load_inns()

    processed: set = set()
    existing_rows: list = []
    if GIRBO_FEATURES_FILE.exists():
        ex = pd.read_csv(GIRBO_FEATURES_FILE, dtype={"inn": str})
        processed = set(ex["inn"].dropna().tolist())
        existing_rows = ex.to_dict("records")
        print(f"Resume: уже обработано {len(processed)} ИНН")

    new_inns = [inn for inn in inns if inn not in processed]
    print(f"Осталось добрать: {len(new_inns)} ИНН")

    if not new_inns:
        print("Все ИНН уже обработаны!")
        result_df = pd.DataFrame(existing_rows)
        return build_girbo_features(result_df)

    rows    = existing_rows.copy()
    session = requests.Session()

    for inn in tqdm(new_inns, desc="ГИР БО ETL"):
        if inn in processed:
            log_skipped(SOURCE, inn)
            continue

        with timer() as t:
            try:
                inn_rows = fetch_girbo(inn, session)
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

        if not inn_rows or inn_rows[0].get("girbo_found") == 0:
            log_not_found(SOURCE, inn, t.elapsed_ms)
        else:
            log_success(SOURCE, inn, t.elapsed_ms)

        rows.extend(inn_rows)
        processed.add(inn)

        if len(rows) % 500 == 0:
            pd.DataFrame(rows).to_csv(GIRBO_FEATURES_FILE, index=False, encoding="utf-8-sig")

        time.sleep(REQUEST_DELAY)

    result_df = pd.DataFrame(rows)
    result_df = build_girbo_features(result_df)
    result_df.to_csv(GIRBO_FEATURES_FILE, index=False, encoding="utf-8-sig")

    found   = (result_df["girbo_found"] == 1).sum()
    total   = result_df["inn"].nunique()
    periods = len(result_df[result_df["girbo_found"] == 1])
    print(f"\nГИР БО: {total} ИНН обработано")
    print(f"  Найдено в ГИР БО: {found} ({found/total:.1%})")
    print(f"  Всего записей:    {periods} (по периодам)")
    print(f"  Файл:             {GIRBO_FEATURES_FILE}")
    print_stats(SOURCE)

    return result_df


if __name__ == "__main__":
    run_girbo_etl()