"""
Загрузчик данных из CSV/xlsx в PostgreSQL.

Использование:
    python -m db.loader --all
    python -m db.loader --historical
    python -m db.loader --features
    python -m db.loader --girbo
"""

import sys
import argparse
import numpy as np
import pandas as pd
from pathlib import Path
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import (
    EMITENTS_FILE, DZ_FILE, DZ_TERMS_FILE,
    DADATA_FEATURES_FILE, FEDRESURS_FEATURES_FILE,
    EGRUL_FEATURES_FILE, FEATURE_STORE_FILE,
    BAD_DEBT_THRESHOLD, DEFAULT_PERIOD, PROCESSED_DIR,
)
from db.connection import get_engine


# Вспомогательные функции

def _clean_inn(series: pd.Series) -> pd.Series:
    def _parse(x):
        if pd.isna(x) or str(x).strip() in ("None", "nan", ""):
            return None
        s = str(x).strip().split(".")[0]
        return s if s.isdigit() else None
    return series.apply(_parse)


def _to_int(df: pd.DataFrame, cols: list) -> pd.DataFrame:
    for col in cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)
    return df


def _upsert(df: pd.DataFrame, table: str, pk: list):
    if df.empty:
        print(f"  [{table}] пустой DataFrame, пропускаем")
        return

    cols       = list(df.columns)
    non_pk     = [c for c in cols if c not in pk]
    pk_clause  = ", ".join(pk)
    upd_clause = ", ".join([f"{c} = EXCLUDED.{c}" for c in non_pk])
    vals       = ", ".join([f":{c}" for c in cols])
    col_names  = ", ".join(cols)

    sql = f"""
        INSERT INTO {table} ({col_names})
        VALUES ({vals})
        ON CONFLICT ({pk_clause})
        DO UPDATE SET {upd_clause}
    """

    records = df.where(df.notna(), None).to_dict("records")
    with get_engine().begin() as conn:
        conn.execute(text(sql), records)

    print(f"  [{table}] загружено {len(df)} строк")


# Загрузка справочника эмитентов

def load_emitents():
    print("Загрузка справочника эмитентов...")
    df = pd.read_excel(EMITENTS_FILE, dtype=str).iloc[1:].reset_index(drop=True)
    df["inn"]  = _clean_inn(df["Эмитент.ИНН"].astype(str))
    df["ogrn"] = _clean_inn(df.get("Эмитент.ОГРН", pd.Series(dtype=str)).astype(str))
    df["name"] = df.get("Эмитент.Наименование", None)

    result = df[["inn", "ogrn", "name"]].dropna(subset=["inn"]).drop_duplicates("inn").copy()
    result["status"] = "ACTIVE"
    _upsert(result, "emitents", ["inn"])


# Загрузка признаков из CSV

def load_dadata_features():
    print("Загрузка признаков DaData...")
    if not DADATA_FEATURES_FILE.exists():
        print(f"  Файл не найден: {DADATA_FEATURES_FILE}"); return

    df = pd.read_csv(DADATA_FEATURES_FILE, dtype={"inn": str})
    df["inn"] = df["inn"].str.strip()

    cols = ["inn", "opf_short", "opf_code", "okved_main", "okved_type",
            "okved_section", "region", "city", "fias_level", "address_qc",
            "bad_address", "branch_count", "company_age_years",
            "director_tenure_years", "is_active", "is_liquidating", "is_bankrupt"]
    df = df[[c for c in cols if c in df.columns]].dropna(subset=["inn"])

    df = _to_int(df, ["opf_code", "okved_type", "fias_level", "address_qc",
                       "bad_address", "branch_count", "is_active",
                       "is_liquidating", "is_bankrupt"])

    if "okved_section" in df.columns:
        df["okved_section"] = df["okved_section"].apply(
            lambda x: str(int(float(x))) if pd.notna(x) and str(x) not in ("nan", "") else None
        )

    _upsert(df, "dadata_features", ["inn"])


def load_fedresurs_features():
    print("Загрузка признаков Федресурс...")
    if not FEDRESURS_FEATURES_FILE.exists():
        print(f"  Файл не найден: {FEDRESURS_FEATURES_FILE}"); return

    df = pd.read_csv(FEDRESURS_FEATURES_FILE, dtype={"inn": str})
    df["inn"] = df["inn"].str.strip()

    cols = ["inn", "fedresurs_found", "fedresurs_total",
            "fedresurs_has_active_case", "fedresurs_watching",
            "fedresurs_bankruptcy_proc", "fedresurs_terminated"]
    df = df[[c for c in cols if c in df.columns]].dropna(subset=["inn"])

    df = _to_int(df, ["fedresurs_found", "fedresurs_total",
                       "fedresurs_has_active_case", "fedresurs_watching",
                       "fedresurs_bankruptcy_proc", "fedresurs_terminated"])

    _upsert(df, "fedresurs_features", ["inn"])


def load_egrul_features():
    print("Загрузка признаков ЕГРЮЛ ФНС...")
    if not EGRUL_FEATURES_FILE.exists():
        print(f"  Файл не найден: {EGRUL_FEATURES_FILE}"); return

    df = pd.read_csv(EGRUL_FEATURES_FILE, dtype={"inn": str})
    df["inn"] = df["inn"].str.strip()

    if "egrul_capital" in df.columns and "egrul_kpp" not in df.columns:
        df["egrul_kpp"] = df["egrul_capital"].apply(
            lambda x: str(int(float(x))) if pd.notna(x) and str(x) not in ("nan", "") else None
        )
        df = df.drop(columns=["egrul_capital"])
    if "egrul_capital_log" in df.columns:
        df = df.drop(columns=["egrul_capital_log"])

    if "egrul_kpp" in df.columns:
        df["egrul_kpp_prefix"] = (
            df["egrul_kpp"].astype(str).str[:4]
            .apply(pd.to_numeric, errors="coerce").fillna(0).astype(int)
        )

    cols = ["inn", "egrul_found", "egrul_kpp", "egrul_region",
            "egrul_entity_type", "egrul_total_records",
            "egrul_has_multiple", "egrul_age_years", "egrul_kpp_prefix"]
    df = df[[c for c in cols if c in df.columns]].dropna(subset=["inn"])

    df = _to_int(df, ["egrul_found", "egrul_total_records",
                       "egrul_has_multiple", "egrul_kpp_prefix"])

    _upsert(df, "egrul_features", ["inn"])


def load_girbo_features():
    print("Загрузка признаков ГИР БО...")
    girbo_file = PROCESSED_DIR / "girbo_features.csv"
    if not girbo_file.exists():
        print(f"  Файл не найден: {girbo_file}"); return

    df = pd.read_csv(girbo_file, dtype={"inn": str})
    df["inn"] = df["inn"].str.strip()
    df = df[df["girbo_found"] == 1].copy()

    if "period" in df.columns:
        df["period"] = pd.to_numeric(df["period"], errors="coerce")
        df = df.dropna(subset=["period"])
        df["period"] = df["period"].astype(int)

    cols = ["inn", "period", "girbo_found", "girbo_org_id",
            "girbo_revenue", "girbo_cost", "girbo_gross_profit",
            "girbo_sales_profit", "girbo_net_profit", "girbo_assets",
            "girbo_non_current", "girbo_current", "girbo_equity",
            "girbo_lt_debt", "girbo_st_debt", "girbo_receivables",
            "girbo_payables", "girbo_roa", "girbo_current_ratio",
            "girbo_equity_ratio"]
    df = df[[c for c in cols if c in df.columns]].dropna(subset=["inn", "period"])
    df = df.drop_duplicates(subset=["inn", "period"])

    _upsert(df, "girbo_features", ["inn", "period"])


def load_pb_features():
    print("Загрузка признаков Прозрачного бизнеса (открытые данные ФНС)...")
    pb_file = PROCESSED_DIR / "pb_opendata_features.csv"
    if not pb_file.exists():
        print(f"  Файл не найден: {pb_file}"); return

    df = pd.read_csv(pb_file, dtype={"inn": str})
    df["inn"] = df["inn"].str.strip()
    df = df.dropna(subset=["inn"])

    keep_cols = [
        "inn", "pb_has_arrear", "pb_arrear_total",
        "pb_has_offense", "pb_offense_count",
        "pb_revenue", "pb_expense", "pb_profit", "pb_fin_year",
        "pb_taxpaysum", "pb_tax_nds", "pb_tax_profit", "pb_tax_insurance",
        "pb_sschr", "pb_sschr_year",
    ]
    df = df[[c for c in keep_cols if c in df.columns]]
    df = _to_int(df, ["pb_has_arrear", "pb_has_offense", "pb_offense_count"])

    df = df.where(pd.notna(df), other=None)

    _upsert(df, "pb_features", ["inn"])


# Загрузка ДЗ

def load_dz(file_path: Path = None, period: str = None):
    file_path = file_path or DZ_FILE
    period    = period    or DEFAULT_PERIOD
    print(f"Загрузка ДЗ из {file_path.name} за период {period}...")

    if not file_path.exists():
        print(f"  Файл не найден: {file_path}"); return

    df = pd.read_excel(file_path, dtype=str)
    df["inn"] = _clean_inn(df["ИНН"].astype(str))
    df = df[df["inn"].notna()].copy()
    df = df[df["Состояние реестра"] == "Ведется"].copy()

    sold_col  = next((c for c in df.columns if "Продано"  in c), None)
    paid_col  = next((c for c in df.columns if "Оплачено" in c), None)
    end_col   = next((c for c in df.columns if "31.12" in c or "конец"  in c.lower()), None)
    start_col = next((c for c in df.columns if "01.01" in c or "начало" in c.lower()), None)

    for col in [sold_col, paid_col, end_col, start_col]:
        if col:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    result = pd.DataFrame({
        "inn":        df["inn"],
        "period":     period,
        "sold":       df[sold_col]  if sold_col  else 0,
        "paid":       df[paid_col]  if paid_col  else 0,
        "debt_end":   df[end_col]   if end_col   else 0,
        "debt_start": df[start_col] if start_col else 0,
    }).dropna(subset=["inn"])

    _upsert(result, "dz_data", ["inn", "period"])


def load_dz_terms(file_path: Path = None, period: str = None):
    file_path = file_path or DZ_TERMS_FILE
    period    = period    or DEFAULT_PERIOD
    print(f"Загрузка ДЗ по срокам из {file_path.name} за период {period}...")

    if not file_path.exists():
        print(f"  Файл не найден: {file_path}"); return

    df = pd.read_excel(file_path, skiprows=1, dtype=str)
    df.columns = [
        'Покупатель', 'ИНН', 'ОГРН', 'Состояние реестра',
        'Общая задолженность', 'До 90 дней', 'Свыше 90 дней'
    ]
    df["inn"] = _clean_inn(df["ИНН"].astype(str))
    df = df[df["inn"].notna()].copy()
    df = df[df["Состояние реестра"] == "Ведется"].copy()

    df["До 90 дней"]    = pd.to_numeric(df["До 90 дней"],    errors="coerce").fillna(0)
    df["Свыше 90 дней"] = pd.to_numeric(df["Свыше 90 дней"], errors="coerce").fillna(0)
    df["bad_debt"]      = df["Свыше 90 дней"]

    try:
        paid_df = pd.read_sql(
            f"SELECT inn, paid FROM dz_data WHERE period = '{period}'",
            get_engine()
        )
        df = df.merge(paid_df, on="inn", how="left")
    except Exception:
        df["paid"] = 0
    df["paid"] = pd.to_numeric(df.get("paid", 0), errors="coerce").fillna(0)

    df["bad_debt_rate"] = np.where(
        df["paid"] > 0,
        df["bad_debt"] / df["paid"],
        np.where(df["bad_debt"] > 0, 1.0, 0.0)
    )
    df["has_bad_debt"] = (df["bad_debt_rate"] > BAD_DEBT_THRESHOLD).astype(int)

    result = pd.DataFrame({
        "inn":          df["inn"],
        "period":       period,
        "debt_0_90":    df["До 90 дней"],
        "debt_over_90": df["Свыше 90 дней"],
        "bad_debt":     df["bad_debt"],
        "bad_debt_rate": df["bad_debt_rate"].round(6),
        "has_bad_debt": df["has_bad_debt"],
    }).dropna(subset=["inn"])

    _upsert(result, "dz_terms", ["inn", "period"])


# Загрузка витрины признаков

def load_feature_store():
    print("Загрузка витрины признаков...")

    if not FEATURE_STORE_FILE.exists():
        print(f"  Файл не найден: {FEATURE_STORE_FILE}"); return

    df = pd.read_csv(FEATURE_STORE_FILE, dtype={"inn": str})
    df["inn"] = df["inn"].str.strip()

    if "schema_version" in df.columns:
        df = df.drop(columns=["schema_version"])

    if "egrul_kpp" in df.columns:
        df["egrul_kpp"] = df["egrul_kpp"].apply(
            lambda x: str(int(float(x))) if pd.notna(x) and str(x) not in ("nan", "") else None
        )

    if "egrul_kpp" in df.columns and "egrul_kpp_prefix" not in df.columns:
        df["egrul_kpp_prefix"] = (
            df["egrul_kpp"].astype(str).str[:4]
            .apply(pd.to_numeric, errors="coerce").fillna(0).astype(int)
        )

    if "okved_section" in df.columns:
        df["okved_section"] = df["okved_section"].apply(
            lambda x: str(int(float(x))) if pd.notna(x) and str(x) not in ("nan", "") else None
        )

    flag_cols = [
        "girbo_available", "is_negative_profit", "is_low_equity",
        "is_bad_liquidity", "is_young_company", "is_new_director",
        "has_bankruptcy_risk", "pb_has_arrear", "pb_has_offense",
    ]
    for col in flag_cols:
        if col in df.columns:
            df[col] = df[col].fillna(0)

    df = _to_int(df, [
        "has_bad_debt", "has_debt_over_90",
        "opf_code", "okved_type", "fias_level", "address_qc",
        "bad_address", "branch_count",
        "is_active", "is_liquidating", "is_bankrupt",
        "fedresurs_found", "fedresurs_total", "fedresurs_has_active_case",
        "fedresurs_watching", "fedresurs_bankruptcy_proc", "fedresurs_terminated",
        "egrul_found", "egrul_total_records", "egrul_has_multiple", "egrul_kpp_prefix",
        "pb_offense_count",
    ] + flag_cols)

    df = df.dropna(subset=["inn"])

    engine = get_engine()

    with engine.connect() as conn:
        exists = conn.execute(text(
            "SELECT EXISTS (SELECT FROM information_schema.tables "
            "WHERE table_name = 'feature_store')"
        )).scalar()

    if not exists:
        print("  Создаём таблицу feature_store...")
        df.to_sql("feature_store", engine, if_exists="replace",
                  index=False, method="multi", chunksize=500)
        with engine.begin() as conn:
            conn.execute(text(
                "ALTER TABLE feature_store "
                "ADD CONSTRAINT feature_store_pk PRIMARY KEY (inn, period)"
            ))
        print(f"  [feature_store] создано {len(df)} строк")
    else:
        if "period" in df.columns:
            for period, grp in df.groupby("period"):
                print(f"  Период {period}: {len(grp)} строк")
                _upsert(grp, "feature_store", ["inn", "period"])
        else:
            df["period"] = DEFAULT_PERIOD
            _upsert(df, "feature_store", ["inn", "period"])


# Загрузка исторических данных за все периоды

def load_all_historical():
    from config import HISTORICAL_DZ

    for period, (dz_file, terms_file, _) in HISTORICAL_DZ.items():
        print(f"\nПериод: {period}")
        load_dz(file_path=dz_file, period=period)
        load_dz_terms(file_path=terms_file, period=period)


# Точка входа

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Загрузчик данных в PostgreSQL")
    parser.add_argument("--all",        action="store_true", help="Загрузить все данные")
    parser.add_argument("--historical", action="store_true", help="Загрузить исторические данные")
    parser.add_argument("--features",   action="store_true", help="Загрузить признаки из CSV")
    parser.add_argument("--girbo",      action="store_true", help="Загрузить признаки ГИР БО")
    parser.add_argument("--pb",         action="store_true", help="Загрузить признаки ПБ")
    parser.add_argument("--dz",         action="store_true", help="Загрузить ДЗ")
    parser.add_argument("--dz-terms",   action="store_true", help="Загрузить ДЗ по срокам")
    parser.add_argument("--file",       type=str, default=None, help="Путь к файлу")
    parser.add_argument("--period",     type=str, default=None, help="Период YYYY-MM-DD")
    args = parser.parse_args()

    file_path = Path(args.file) if args.file else None
    period    = args.period

    if args.all:
        load_emitents()
        load_dadata_features()
        load_fedresurs_features()
        load_egrul_features()
        load_girbo_features()
        load_pb_features()
        load_dz(period=period)
        load_dz_terms(period=period)
        load_feature_store()

    elif args.historical:
        load_all_historical()

    elif args.features:
        load_dadata_features()
        load_fedresurs_features()
        load_egrul_features()
        load_girbo_features()
        load_pb_features()
        load_feature_store()

    elif args.girbo:
        load_girbo_features()

    elif args.pb:
        load_pb_features()

    elif args.dz:
        load_dz(file_path=file_path, period=period)

    elif getattr(args, "dz_terms", False):
        load_dz_terms(file_path=file_path, period=period)

    else:
        parser.print_help()