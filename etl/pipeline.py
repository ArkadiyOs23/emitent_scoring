"""
Главный ETL-пайплайн.

Запускает все источники данных последовательно и собирает витрину признаков.

Таргет: has_bad_debt = 1 если долг_старше_90_дней / Оплачено > 5%

Использование:
    python -m etl.pipeline              # полный прогон всех источников
    python -m etl.pipeline --features   # только сборка витрины (данные уже собраны)
    python -m etl.pipeline --stats      # только статистика ETL-логов
"""

import sys
import argparse
import pandas as pd
import numpy as np
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import (
    HISTORICAL_DZ,
    DADATA_FEATURES_FILE,
    FEDRESURS_FEATURES_FILE,
    EGRUL_FEATURES_FILE,
    FEATURE_STORE_FILE,
    PROCESSED_DIR,
    BAD_DEBT_THRESHOLD,
)

GIRBO_FEATURES_FILE = PROCESSED_DIR / "girbo_features.csv"
PB_FEATURES_FILE    = PROCESSED_DIR / "pb_opendata_features.csv"


# Вспомогательные функции

def _load_dz_period(dz_file, dz_terms_file, emitents_file, period_date: str) -> pd.DataFrame:
    try:
        df_em = pd.read_excel(emitents_file, dtype=str).iloc[1:].reset_index(drop=True)
        df_em['inn'] = df_em['Эмитент.ИНН'].astype(str).str.strip()
        df_em = df_em[df_em['inn'].str.isdigit()].copy()
    except Exception as e:
        print(f"  [пропуск] {emitents_file.name}: {e}")
        return pd.DataFrame()

    try:
        df_dz = pd.read_excel(dz_file, dtype=str)
        df_dz['inn'] = df_dz['ИНН'].astype(str).str.strip()
        df_dz = df_dz[df_dz['inn'].str.isdigit()].copy()
        df_dz = df_dz[df_dz['Состояние реестра'] == 'Ведется'].copy()

        sold_col   = [c for c in df_dz.columns if 'Продано'      in c]
        paid_col   = [c for c in df_dz.columns if 'Оплачено'     in c]
        debt_end   = [c for c in df_dz.columns if 'Долг на 31'   in c or 'Долг на конец'  in c]
        debt_start = [c for c in df_dz.columns if 'Долг на 01'   in c or 'Долг на начало' in c]

        for col in sold_col + paid_col + debt_end + debt_start:
            df_dz[col] = pd.to_numeric(df_dz[col], errors='coerce').fillna(0)

        dz_rename = {}
        if sold_col:   dz_rename[sold_col[0]]   = 'sold'
        if paid_col:   dz_rename[paid_col[0]]   = 'paid'
        if debt_end:   dz_rename[debt_end[0]]   = 'debt_end'
        if debt_start: dz_rename[debt_start[0]] = 'debt_start'
        df_dz = df_dz.rename(columns=dz_rename)

    except Exception as e:
        print(f"  [пропуск] {dz_file.name}: {e}")
        return pd.DataFrame()

    try:
        df_terms = pd.read_excel(dz_terms_file, skiprows=1, dtype=str)
        df_terms.columns = [
            'Покупатель', 'ИНН', 'ОГРН', 'Состояние реестра',
            'Общая задолженность', 'До 90 дней', 'Свыше 90 дней'
        ]
        df_terms['inn'] = df_terms['ИНН'].astype(str).str.strip()
        df_terms = df_terms[df_terms['inn'].str.isdigit()].copy()
        df_terms = df_terms[df_terms['Состояние реестра'] == 'Ведется'].copy()

        df_terms['До 90 дней']    = pd.to_numeric(df_terms['До 90 дней'],    errors='coerce').fillna(0)
        df_terms['Свыше 90 дней'] = pd.to_numeric(df_terms['Свыше 90 дней'], errors='coerce').fillna(0)

        df_terms['bad_debt']         = df_terms['Свыше 90 дней']
        df_terms['has_debt_over_90'] = (df_terms['Свыше 90 дней'] > 0).astype(int)

    except Exception as e:
        print(f"  [пропуск] {dz_terms_file.name}: {e}")
        return pd.DataFrame()

    base = df_em[['inn']].copy()

    dz_keep = ['inn'] + [c for c in ['sold', 'paid', 'debt_end', 'debt_start'] if c in df_dz.columns]
    base = base.merge(df_dz[dz_keep], on='inn', how='left')

    terms_cols = ['inn', 'bad_debt', 'has_debt_over_90']
    base = base.merge(df_terms[terms_cols], on='inn', how='left')

    fill_cols = ['sold', 'paid', 'debt_end', 'debt_start', 'bad_debt', 'has_debt_over_90']
    for col in fill_cols:
        if col in base.columns:
            base[col] = pd.to_numeric(base[col], errors='coerce').fillna(0)

    if 'debt_end' in base.columns and 'debt_start' in base.columns:
        base['debt_change'] = base['debt_end'] - base['debt_start']

    if 'sold' in base.columns and 'paid' in base.columns:
        base['payment_rate'] = np.where(
            base['sold'] > 0, base['paid'] / base['sold'], np.nan
        )

    if 'bad_debt' in base.columns and 'paid' in base.columns:
        base['bad_debt_rate'] = np.where(
            base['paid'] > 0,
            base['bad_debt'] / base['paid'],
            np.where(base['bad_debt'] > 0, 1.0, 0.0)
        )
        base['has_bad_debt'] = (base['bad_debt_rate'] > BAD_DEBT_THRESHOLD).astype(int)

    base['period'] = period_date
    return base


# Построение таргета по всем периодам

def build_target() -> pd.DataFrame:
    all_periods = []

    for period_date, (dz_file, dz_terms_file, emitents_file) in HISTORICAL_DZ.items():
        print(f"  Период {period_date}...")
        df = _load_dz_period(dz_file, dz_terms_file, emitents_file, period_date)
        if not df.empty:
            all_periods.append(df)
            bad = df['has_bad_debt'].sum() if 'has_bad_debt' in df.columns else '?'
            print(f"    → {len(df)} эмитентов, проблемный долг: {bad}")

    if not all_periods:
        raise ValueError("Нет данных ни за один период")

    base = pd.concat(all_periods, ignore_index=True)
    base = base.drop_duplicates(subset=['inn', 'period'])

    vc    = base['has_bad_debt'].value_counts()
    total = len(base)
    print(f"\nТаргет по всем периодам (порог {BAD_DEBT_THRESHOLD:.0%}):")
    print(f"  Всего записей:             {total}")
    print(f"  Уникальных ИНН:            {base['inn'].nunique()}")
    print(f"  Без проблемного долга (0): {vc.get(0,0)} ({vc.get(0,0)/total:.1%})")
    print(f"  С проблемным долгом  (1):  {vc.get(1,0)} ({vc.get(1,0)/total:.1%})")

    return base


# Сборка витрины признаков

def load_features(path: Path) -> pd.DataFrame | None:
    if not path.exists():
        print(f"  [пропуск] файл не найден: {path.name}")
        return None
    df = pd.read_csv(path, dtype={"inn": str})
    df["inn"] = df["inn"].str.strip()
    print(f"  [OK] {path.name}: {len(df)} строк, {len(df.columns)} колонок")
    return df


def _build_girbo_features(girbo_df: pd.DataFrame) -> pd.DataFrame:
    girbo = girbo_df[girbo_df["girbo_found"] == 1].copy()

    if "period" in girbo.columns:
        girbo["period"] = pd.to_numeric(girbo["period"], errors="coerce")
        girbo = girbo.dropna(subset=["period"])
        girbo = girbo.sort_values(["inn", "period"])

    fin_cols = ["girbo_revenue", "girbo_net_profit", "girbo_assets", "girbo_equity"]
    for col in fin_cols:
        girbo[f"{col}_yoy"] = (
            girbo.groupby("inn")[col]
            .pct_change()
            .clip(-5, 5)
        )

    girbo_last = girbo.sort_values("period", ascending=False).drop_duplicates("inn", keep="first")

    dadata = pd.read_csv(DADATA_FEATURES_FILE, dtype={"inn": str})[["inn", "okved_main"]]
    girbo_last = girbo_last.merge(dadata, on="inn", how="left")
    girbo_last["okved2"] = girbo_last["okved_main"].astype(str).str[:2]

    sector_cols = ["girbo_revenue", "girbo_assets", "girbo_roa",
                   "girbo_equity_ratio", "girbo_net_profit"]
    for col in sector_cols:
        if col in girbo_last.columns:
            med = girbo_last.groupby("okved2")[col].transform("median")
            girbo_last[f"{col}_vs_sector"] = (girbo_last[col] / (med + 1e-9)).clip(-10, 10)

    girbo_last["girbo_available"]    = 1
    girbo_last["is_negative_profit"] = (girbo_last["girbo_net_profit"] < 0).astype(int)
    girbo_last["is_low_equity"]      = (girbo_last["girbo_equity_ratio"] < 0.1).astype(int)
    girbo_last["is_bad_liquidity"]   = (girbo_last["girbo_current_ratio"] < 1.0).astype(int)

    drop = ["girbo_found", "girbo_org_id", "period", "okved_main", "okved2"]
    girbo_last = girbo_last.drop(columns=[c for c in drop if c in girbo_last.columns])

    yoy_cols          = [f"{c}_yoy" for c in fin_cols]
    sector_cols_final = [f"{c}_vs_sector" for c in sector_cols if c in girbo_last.columns]
    flag_cols         = ["girbo_available", "is_negative_profit", "is_low_equity", "is_bad_liquidity"]
    print(f"    Динамические признаки (yoy): {len(yoy_cols)}")
    print(f"    Отраслевые признаки: {len(sector_cols_final)}")
    print(f"    Флаги риска: {len(flag_cols)}")

    return girbo_last


def build_feature_store() -> pd.DataFrame:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    print("Строим таргет по всем периодам")
    base = build_target()

    print("Подгружаем внешние признаки")

    point_sources = [
        (DADATA_FEATURES_FILE,    "DaData"),
        (FEDRESURS_FEATURES_FILE, "Федресурс"),
        (EGRUL_FEATURES_FILE,     "ЕГРЮЛ ФНС"),
    ]

    for path, name in point_sources:
        df = load_features(path)
        if df is None:
            continue
        overlap = [c for c in df.columns if c in base.columns and c != "inn"]
        if overlap:
            df = df.drop(columns=overlap)
        base = base.merge(df, on="inn", how="left")
        print(f"  После мержа с {name}: {len(base.columns)} колонок")

    girbo_df = load_features(GIRBO_FEATURES_FILE)
    if girbo_df is not None:
        print("  Строим расширенные признаки ГИР БО...")
        girbo_last = _build_girbo_features(girbo_df)

        overlap = [c for c in girbo_last.columns if c in base.columns and c != "inn"]
        if overlap:
            girbo_last = girbo_last.drop(columns=overlap)

        base = base.merge(girbo_last, on="inn", how="left")
        base["girbo_available"] = base["girbo_available"].fillna(0).astype(int)

        covered = base["girbo_revenue"].notna().sum()
        print(f"  После мержа с ГИР БО: {len(base.columns)} колонок")
        print(f"    Покрытие ГИР БО: {covered} из {len(base)} записей ({covered/len(base):.1%})")

    pb_df = load_features(PB_FEATURES_FILE)
    if pb_df is not None:
        overlap = [c for c in pb_df.columns if c in base.columns and c != "inn"]
        if overlap:
            pb_df = pb_df.drop(columns=overlap)
        base = base.merge(pb_df, on="inn", how="left")

        for col in ["pb_has_arrear", "pb_has_offense", "pb_offense_count"]:
            if col in base.columns:
                base[col] = base[col].fillna(0).astype(int)

        if "pb_revenue" in base.columns and "girbo_revenue" in base.columns:
            base["girbo_revenue"] = base["girbo_revenue"].fillna(base["pb_revenue"])
            base["girbo_net_profit"] = base["girbo_net_profit"].fillna(base["pb_profit"])

        pb_arrear = (base["pb_has_arrear"] == 1).sum()
        pb_tax    = base["pb_taxpaysum"].notna().sum()
        pb_sschr  = base["pb_sschr"].notna().sum()
        print(f"  После мержа с ПБ: {len(base.columns)} колонок")
        print(f"    pb_has_arrear:  {pb_arrear} ({pb_arrear/len(base):.1%})")
        print(f"    pb_taxpaysum:   {pb_tax}    ({pb_tax/len(base):.1%})")
        print(f"    pb_sschr:       {pb_sschr}  ({pb_sschr/len(base):.1%})")

    base["is_young_company"]    = (base["company_age_years"] < 3).astype(int)
    base["is_new_director"]     = (base["director_tenure_years"] < 1).astype(int)
    base["has_bankruptcy_risk"] = (
        (base.get("fedresurs_has_active_case", 0) == 1) |
        (base.get("is_bankrupt", 0) == 1) |
        (base.get("is_liquidating", 0) == 1)
    ).astype(int)

    drop_cols = [
        "source_name", "source_inn", "source_ogrn",
        "director_name", "director_post",
        "egrul_reg_date", "fedresurs_last_case_date",
        "fedresurs_status_code",
        "finance_penalty", "tax_system",
        "finance_income", "finance_expense", "finance_debt",
        "pb_fin_year", "pb_sschr_year",
    ]
    base.drop(columns=[c for c in drop_cols if c in base.columns], inplace=True)

    base['schema_version'] = 'v2'

    base.to_csv(FEATURE_STORE_FILE, index=False, encoding="utf-8-sig")

    print(f"\nВитрина признаков готова: {FEATURE_STORE_FILE}")
    print(f"  Строк: {len(base)} | Колонок: {len(base.columns)}")
    print(f"  Уникальных ИНН: {base['inn'].nunique()}")

    miss = base.isnull().mean().sort_values(ascending=False)
    miss = miss[(miss > 0.3) & (miss.index != "schema_version")]
    if not miss.empty:
        print(f"\n  Колонки с пропусками >30%:")
        print(miss.to_string())

    return base


# Запуск всех источников

def run_all_etl():
    from etl.dadata_client import run_dadata_etl, build_dadata_features
    from etl.fedresurs_client import run_fedresurs_etl
    from etl.egrul_client import run_egrul_etl
    from etl.girbo_client import run_girbo_etl
    from etl.pb_opendata_client import run_pb_opendata_etl
    from etl.etl_logger import print_stats

    print("Шаг 1/5: DaData")
    run_dadata_etl()
    build_dadata_features()

    print("Шаг 2/5: Федресурс")
    run_fedresurs_etl()

    print("Шаг 3/5: ЕГРЮЛ ФНС")
    run_egrul_etl()

    print("Шаг 4/5: ГИР БО")
    run_girbo_etl()

    print("Шаг 5/5: Открытые данные ФНС")
    run_pb_opendata_etl()

    print("Сборка витрины признаков")
    build_feature_store()

    print("Статистика ETL-логов")
    print_stats()


# Точка входа

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ETL-пайплайн системы оценки эмитентов")
    parser.add_argument("--features", action="store_true",
                        help="Только сборка витрины признаков")
    parser.add_argument("--stats",    action="store_true",
                        help="Только статистика ETL-логов")
    args = parser.parse_args()

    if args.stats:
        from etl.etl_logger import print_stats
        print_stats()
    elif args.features:
        build_feature_store()
    else:
        run_all_etl()