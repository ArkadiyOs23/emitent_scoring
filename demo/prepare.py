"""Builds the demo: made-up data, the feature store, both models and a demo user.

    createdb emitent_demo
    python -m demo.prepare

The data goes through the same code as real data: etl.pipeline, db.loader and model.train.
Only LightGBM is trained here, without the comparison with other algorithms, to keep it fast.
"""
import numpy as np
import pandas as pd

from demo.companies import COMPANIES
from demo.setup import use_demo_config

config = use_demo_config()

N = 600
YEARS = [2022, 2023, 2024, 2025]
REGIONS = ["Московская", "Тверская", "Рязанская", "Самарская", "Омская"]
OKVED = ["28.99", "52.29", "46.90", "68.20", "41.20"]


def make_companies(rng):
    """Every feature depends on one hidden risk, so the models have a signal to find."""
    risk = rng.beta(1.6, 3.2, N)
    assets = np.exp(rng.normal(11.2, 1.3, N))
    equity = np.clip(rng.normal(0.65 - 0.9 * risk, 0.15), -0.5, 0.95)
    df = pd.DataFrame({
        "inn": [f"00{i:08d}" for i in range(100, 100 + N)],
        "risk": risk,
        "opf_short": "АО", "opf_code": 12267, "okved_main": rng.choice(OKVED, N), "okved_type": 2014,
        "region": rng.choice(REGIONS, N), "fias_level": 8, "address_qc": 0, "bad_address": 0, "branch_count": 0,
        "company_age_years": np.clip(rng.normal(22 - 20 * risk, 5), 0.5, 34).round(1),
        "director_tenure_years": np.clip(rng.normal(9 - 9 * risk, 2.5), 0.1, 25).round(1),
        "is_bankrupt": (rng.random(N) < 0.12 * risk).astype(int),
        "assets": assets, "equity_ratio": equity,
        "roa": rng.normal(0.10 - 0.28 * risk, 0.06), "current_ratio": np.clip(rng.normal(2.3 - 2 * risk, 0.4), 0.1, 6),
        "case": (rng.random(N) < 0.35 * risk ** 2).astype(int),
        "arrear": (rng.random(N) < risk).astype(int), "offense": (rng.random(N) < 0.5 * risk).astype(int),
    })
    df["city"] = df["region"]
    df["okved_section"] = df["okved_main"].str[:2]
    df["is_liquidating"] = 0
    df["is_active"] = 1 - df["is_bankrupt"]
    return df


def write_sources(df, rng):
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    issuers = pd.DataFrame({"Эмитент.ИНН": df["inn"], "Эмитент.ОГРН": "000" + df["inn"],
                            "Эмитент.Наименование": [f"АО Демо {i}" for i in range(1, N + 1)]})
    pd.concat([issuers.iloc[:1], issuers]).to_excel(config.EMITENTS_FILE, index=False)

    debt = np.zeros(N)
    for period, (turnover_file, terms_file, _) in config.HISTORICAL_DZ.items():
        sold = np.exp(rng.normal(11.5, 0.8, N)).round(2)
        problem = rng.random(N) < np.clip(1.6 * (df["risk"] - 0.28), 0.01, 0.95)
        paid = (sold * np.where(problem, rng.uniform(0.3, 0.8, N), rng.uniform(0.9, 1.0, N))).round(2)
        overdue = np.where(problem, sold * rng.uniform(0.08, 0.6, N), 0).round(2)
        start, debt = debt, (overdue + sold * rng.uniform(0, 0.08, N)).round(2)
        pd.DataFrame({"ИНН": df["inn"], "Состояние реестра": "Ведется", "Продано": sold, "Оплачено": paid,
                      "Долг на начало": start, "Долг на конец": debt}).to_excel(turnover_file, index=False)
        terms = pd.DataFrame({"Покупатель": "АО Демо", "ИНН": df["inn"], "ОГРН": "", "Состояние реестра": "Ведется",
                              "Общая задолженность": debt, "До 90 дней": debt - overdue, "Свыше 90 дней": overdue})
        terms.to_excel(terms_file, index=False, startrow=1)

    df[["inn", "opf_short", "opf_code", "okved_main", "okved_type", "okved_section", "region", "city", "fias_level",
        "address_qc", "bad_address", "branch_count", "company_age_years", "director_tenure_years", "is_active",
        "is_liquidating", "is_bankrupt"]].to_csv(config.DADATA_FEATURES_FILE, index=False)
    pd.DataFrame({"inn": df["inn"], "fedresurs_found": df["case"], "fedresurs_total": df["case"],
                  "fedresurs_has_active_case": df["case"], "fedresurs_watching": 0,
                  "fedresurs_bankruptcy_proc": df["case"], "fedresurs_terminated": 0,
                  }).to_csv(config.FEDRESURS_FEATURES_FILE, index=False)
    pd.DataFrame({"inn": df["inn"], "egrul_found": 1, "egrul_kpp": "101001", "egrul_region": df["region"],
                  "egrul_entity_type": "ul", "egrul_total_records": 1, "egrul_has_multiple": 0,
                  "egrul_age_years": df["company_age_years"]}).to_csv(config.EGRUL_FEATURES_FILE, index=False)

    reports = []
    for year in YEARS[:-1]:
        growth = np.exp(rng.normal(0.10 - 0.25 * df["risk"], 0.08) * (year - YEARS[0]))
        assets = df["assets"] * growth
        revenue = assets * rng.uniform(0.8, 1.8, N)
        current = assets * 0.55
        reports.append(pd.DataFrame({
            "inn": df["inn"], "girbo_found": 1, "girbo_org_id": range(N), "period": year,
            "girbo_revenue": revenue, "girbo_cost": revenue * 0.8, "girbo_gross_profit": revenue * 0.2,
            "girbo_sales_profit": assets * df["roa"] * 1.3, "girbo_net_profit": assets * df["roa"],
            "girbo_assets": assets, "girbo_non_current": assets - current, "girbo_current": current,
            "girbo_equity": assets * df["equity_ratio"], "girbo_lt_debt": assets * 0.05,
            "girbo_st_debt": current / df["current_ratio"], "girbo_receivables": current * 0.4,
            "girbo_payables": current * 0.3}))
    from etl.girbo_client import build_girbo_features
    build_girbo_features(pd.concat(reports)).to_csv(config.PROCESSED_DIR / "girbo_features.csv", index=False)

    revenue = reports[-1]["girbo_revenue"].values * 1000
    pd.DataFrame({"inn": df["inn"], "pb_has_arrear": df["arrear"],
                  "pb_arrear_total": df["arrear"] * rng.uniform(1e4, 1e6, N), "pb_has_offense": df["offense"],
                  "pb_offense_count": df["offense"], "pb_revenue": revenue, "pb_expense": revenue * 0.95,
                  "pb_profit": revenue * 0.05, "pb_fin_year": "2024", "pb_taxpaysum": revenue * 0.07,
                  "pb_tax_nds": revenue * 0.04, "pb_tax_profit": revenue * 0.01, "pb_tax_insurance": revenue * 0.02,
                  "pb_sschr": np.clip(revenue / 4e6, 1, None).round(), "pb_sschr_year": "2024",
                  }).to_csv(config.PROCESSED_DIR / "pb_opendata_features.csv", index=False)


def add_showcase():
    """Payment history and tax data for the three companies you can score in the interface."""
    from sqlalchemy import text
    from db.connection import get_session
    history = {"0000000001": [(4.1, 4.0, 0.1), (4.6, 4.6, 0.1), (5.2, 5.1, 0.2), (5.9, 5.9, 0.2)],
               "0000000002": [(1.2, 1.1, 0.1), (1.5, 1.2, 0.4), (1.6, 1.2, 0.8), (1.4, 1.1, 1.1)],
               "0000000003": [(0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.6, 0.3, 0.3), (0.7, 0.1, 0.9)]}
    with get_session() as s:
        for inn, company in COMPANIES.items():
            tax = {"inn": inn, "pb_fin_year": "2024", **company["tax"]}
            s.execute(text("DELETE FROM pb_features WHERE inn = :inn"), {"inn": inn})
            s.execute(text(f"INSERT INTO pb_features ({', '.join(tax)}) VALUES ({', '.join(':' + k for k in tax)})"), tax)
            for year, (sold, paid, debt) in zip(YEARS, history[inn]):
                s.execute(text("""INSERT INTO dz_data (inn, period, sold, paid, debt_end, debt_start)
                                  VALUES (:inn, :period, :sold, :paid, :debt, 0) ON CONFLICT DO NOTHING"""),
                          {"inn": inn, "period": f"{year}-12-31", "sold": sold * 1e6, "paid": paid * 1e6, "debt": debt * 1e6})
            report = company["girbo"]
            for year, share in zip(YEARS[:-1], (0.78, 0.9, 1.0)):
                s.execute(text("""INSERT INTO girbo_features (inn, period, girbo_revenue, girbo_net_profit, girbo_assets, girbo_equity)
                                  VALUES (:inn, :year, :revenue, :profit, :assets, :equity) ON CONFLICT DO NOTHING"""),
                          {"inn": inn, "year": year, "revenue": report["girbo_revenue"] * share,
                           "profit": report["girbo_net_profit"] * share, "assets": report["girbo_assets"] * share,
                           "equity": report["girbo_equity"] * share})


def train_models():
    from model import train
    df = train.load_from_db()
    y = df[train.TARGET_COL].astype(int)
    for path, threshold_path, drop in [
        (train.MODEL_NEW_FILE, train.THRESHOLD_NEW_FILE, train.INTERNAL_COLS),
        (train.MODEL_MONITOR_FILE, train.THRESHOLD_MON_FILE, []),
    ]:
        x, encoders, medians = train.prepare(df, drop_extra=drop)
        model = train.get_models()["LightGBM"]
        threshold = train.fit_and_threshold(model, x, y)
        train.save_artifact(model, encoders, medians, threshold, "LightGBM", list(x.columns), path, threshold_path)


def main():
    from auth.auth import create_user
    from db import loader
    from db.connection import init_schema
    from etl.pipeline import build_feature_store

    init_schema()
    rng = np.random.default_rng(42)
    write_sources(make_companies(rng), rng)
    build_feature_store()

    loader.load_emitents()
    loader.load_dadata_features()
    loader.load_fedresurs_features()
    loader.load_egrul_features()
    loader.load_girbo_features()
    loader.load_pb_features()
    loader.load_all_historical()
    loader.load_feature_store()
    add_showcase()

    train_models()
    create_user("demo", "demo123", "Демо Аналитик", "admin")
    print("\nDemo is ready: streamlit run demo/app.py (login demo, password demo123)")
    print("Companies to try:", ", ".join(COMPANIES))


if __name__ == "__main__":
    main()
