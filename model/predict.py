"""
Модуль предсказания для нового эмитента.

Функции:
    predict_emitent(inn, ogrn, model_path)
    predict_emitent_monitor(inn, ogrn, internal_data, model_path)

Использование:
    from model.predict import predict_emitent, predict_emitent_monitor
    result = predict_emitent(inn="7707049388")
"""

import sys
import joblib
import requests
import numpy as np
import pandas as pd
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import MODELS_DIR
from etl.dadata_client import fetch_company, flatten_json, normalize_inn
from etl.fedresurs_client import fetch_fedresurs
from etl.egrul_client import fetch_egrul, build_egrul_features

MODEL_NEW_FILE     = MODELS_DIR / "model_new.pkl"
MODEL_MONITOR_FILE = MODELS_DIR / "model_monitor.pkl"

GIRBO_BASE_URL = "https://bo.nalog.gov.ru"
GIRBO_HEADERS  = {
    "User-Agent":      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept":          "*/*",
    "Accept-Language": "ru-RU,ru;q=0.9",
    "Referer":         "https://bo.nalog.gov.ru/",
}


# Валидация

def validate_identifier(value: str, id_type: str) -> tuple:
    digits = "".join(c for c in str(value).strip() if c.isdigit())
    if not digits:
        return False, "Поле не должно быть пустым"
    if id_type == "inn":
        if len(digits) not in (10, 12):
            return False, f"ИНН должен содержать 10 или 12 цифр. Введено: {len(digits)}"
        return True, ""
    elif id_type == "ogrn":
        if len(digits) != 13:
            return False, f"ОГРН должен содержать 13 цифр. Введено: {len(digits)}"
        return True, ""
    return False, f"Неизвестный тип: {id_type}"


def clean_digits(value: str) -> str:
    return "".join(c for c in str(value).strip() if c.isdigit())


# Кэш моделей

_cache: dict = {}


def _load(path: Path) -> dict:
    key = str(path)
    if key not in _cache:
        if not path.exists():
            raise FileNotFoundError(
                f"Модель не найдена: {path}. Запустите: python -m model.train"
            )
        _cache[key] = joblib.load(path)
    return _cache[key]


# ГИР БО — получение финансовых данных

def _fetch_girbo(inn: str) -> dict:
    import re

    def _clean_inn_tag(raw):
        return re.sub(r"<[^>]+>", "", str(raw)).strip()

    girbo = {}
    try:
        session = requests.Session()
        r = session.get(
            f"{GIRBO_BASE_URL}/advanced-search/organizations/search",
            params={"query": inn, "page": 0, "size": 20},
            headers=GIRBO_HEADERS,
            timeout=15,
        )
        if r.status_code != 200:
            return girbo

        content = r.json().get("content", [])
        org_id  = None
        for item in content:
            if _clean_inn_tag(item.get("inn", "")) == inn:
                org_id = item["id"]
                break
        if not org_id:
            return girbo

        r2 = session.get(
            f"{GIRBO_BASE_URL}/nbo/organizations/{org_id}/bfo/",
            headers=GIRBO_HEADERS,
            timeout=20,
        )
        if r2.status_code != 200:
            return girbo

        bfo_list = r2.json()
        if not bfo_list:
            return girbo

        bfo = sorted(bfo_list, key=lambda x: x.get("period", 0), reverse=True)[0]
        girbo["girbo_period"] = bfo.get("period")
        corrections = bfo.get("typeCorrections", [])
        fr  = {}
        bal = {}
        if corrections:
            correction = corrections[0].get("correction", {})
            fr  = correction.get("financialResult", {}) or {}
            bal = correction.get("balance", {})        or {}

        gain_sum = bfo.get("gainSum")
        actives  = bfo.get("actives")

        girbo["girbo_revenue"]      = fr.get("current2110") or gain_sum
        girbo["girbo_cost"]         = fr.get("current2120")
        girbo["girbo_gross_profit"] = fr.get("current2100")
        girbo["girbo_sales_profit"] = fr.get("current2200")
        girbo["girbo_net_profit"]   = fr.get("current2400")
        girbo["girbo_assets"]       = bal.get("current1600") or actives
        girbo["girbo_non_current"]  = bal.get("current1100")
        girbo["girbo_current"]      = bal.get("current1200")
        girbo["girbo_equity"]       = bal.get("current1300")
        girbo["girbo_lt_debt"]      = bal.get("current1400")
        girbo["girbo_st_debt"]      = bal.get("current1500")
        girbo["girbo_receivables"]  = bal.get("current1230")
        girbo["girbo_payables"]     = bal.get("current1520")

        assets = girbo.get("girbo_assets")
        net    = girbo.get("girbo_net_profit")
        cur    = girbo.get("girbo_current")
        st     = girbo.get("girbo_st_debt")
        eq     = girbo.get("girbo_equity")

        girbo["girbo_roa"]           = round(net / assets, 4) if assets and assets != 0 and net is not None else None
        girbo["girbo_current_ratio"] = round(cur / st, 4)    if st    and st    != 0 and cur is not None else None
        girbo["girbo_equity_ratio"]  = round(eq  / assets, 4) if assets and assets != 0 and eq  is not None else None

    except Exception:
        pass

    return girbo


# Прозрачный бизнес — загрузка из БД

def _fetch_pb_features(inn: str) -> dict:
    import math

    def _clean(v):
        if v is None:
            return None
        if isinstance(v, float) and math.isnan(v):
            return None
        return v

    pb = {}
    try:
        from db.connection import get_session
        from sqlalchemy import text
        with get_session() as s:
            row = s.execute(text("""
                SELECT pb_has_arrear, pb_arrear_total, pb_has_offense,
                    pb_offense_count, pb_taxpaysum, pb_revenue,
                    pb_expense, pb_profit, pb_sschr,
                    pb_tax_nds, pb_tax_profit, pb_tax_insurance,
                    pb_fin_year
                FROM pb_features WHERE inn = :inn
            """), {"inn": inn}).fetchone()

            if row:
                pb = {
                    "pb_has_arrear":    int(_clean(row[0]) or 0),
                    "pb_arrear_total":  _clean(row[1]),
                    "pb_has_offense":   int(_clean(row[2]) or 0),
                    "pb_offense_count": int(_clean(row[3]) or 0),
                    "pb_taxpaysum":     _clean(row[4]),
                    "pb_revenue":       _clean(row[5]),
                    "pb_expense":       _clean(row[6]),
                    "pb_profit":        _clean(row[7]),
                    "pb_sschr":         _clean(row[8]),
                    "pb_tax_nds":       _clean(row[9]),
                    "pb_tax_profit":    _clean(row[10]),
                    "pb_tax_insurance": _clean(row[11]),
                    "pb_fin_year":      _clean(row[12]),
                }
    except Exception:
        pass
    return pb


# Сбор внешних признаков

def collect_external_features(query: str) -> dict:
    features = {"inn": None}
    data = fetch_company(query)
    inn  = None

    if data:
        flat     = flatten_json(data)
        ref_date = pd.Timestamp("2025-12-31")
        inn      = normalize_inn(flat.get("inn"))

        features["inn"]               = inn
        features["opf_short"]         = flat.get("opf.short")
        features["opf_code"]          = flat.get("opf.code")
        features["okved_main"]        = flat.get("okved")
        features["okved_type"]        = flat.get("okved_type")
        features["okved_section"]     = str(flat.get("okved", ""))[:2]
        features["region"]            = flat.get("address.data.region")
        features["city"]              = flat.get("address.data.city")
        features["fias_level"]        = flat.get("address.data.fias_level")
        features["address_qc"]        = flat.get("address.data.qc")
        features["bad_address"]       = int(flat.get("address.data.qc", 0) != 0)
        features["branch_count"]      = flat.get("branch_count", 0)

        status = flat.get("state.status", "")
        features["is_active"]         = int(status == "ACTIVE")
        features["is_liquidating"]    = int(status == "LIQUIDATING")
        features["is_bankrupt"]       = int(status == "BANKRUPT")

        reg_ms = flat.get("state.registration_date")
        if reg_ms:
            reg_date = pd.to_datetime(reg_ms, unit="ms", errors="coerce")
            features["company_age_years"] = round(
                (ref_date - reg_date).days / 365.25, 1
            ) if pd.notna(reg_date) else None
        else:
            features["company_age_years"] = None

        mgmt_ms = flat.get("management.start_date")
        if mgmt_ms:
            mgmt_date = pd.to_datetime(mgmt_ms, unit="ms", errors="coerce")
            features["director_tenure_years"] = round(
                (ref_date - mgmt_date).days / 365.25, 1
            ) if pd.notna(mgmt_date) else None
        else:
            features["director_tenure_years"] = None

        features["_company_name"]  = flat.get("name.full_with_opf")
        features["_director_name"] = flat.get("management.name")
        features["_director_post"] = flat.get("management.post")
        features["_ogrn"]          = flat.get("ogrn")
        features["_dadata_status"] = status
    else:
        for col in ["opf_short", "opf_code", "okved_main", "okved_type",
                    "okved_section", "region", "city", "fias_level",
                    "address_qc", "bad_address", "branch_count",
                    "is_active", "is_liquidating", "is_bankrupt",
                    "company_age_years", "director_tenure_years"]:
            features[col] = None
        for k in ["_company_name", "_director_name", "_director_post",
                  "_ogrn", "_dadata_status"]:
            features[k] = None

    if inn:
        # Федресурс
        fed = fetch_fedresurs(inn)
        features.update({k: v for k, v in fed.items() if k != "inn"})

        # ЕГРЮЛ ФНС
        egrul    = fetch_egrul(inn)
        egrul_df = build_egrul_features(pd.DataFrame([egrul]))
        for col in ["egrul_found", "egrul_kpp", "egrul_region",
                    "egrul_entity_type", "egrul_total_records",
                    "egrul_has_multiple", "egrul_age_years", "egrul_kpp_prefix"]:
            features[col] = egrul_df[col].iloc[0] if col in egrul_df.columns else None

        features["_kpp_display"] = features.get("egrul_kpp") if features.get("egrul_found") else None

        # ГИР БО
        girbo = _fetch_girbo(inn)
        features.update(girbo)
        features["girbo_available"] = 1 if girbo else 0

        net = girbo.get("girbo_net_profit")
        eq  = girbo.get("girbo_equity_ratio")
        cr  = girbo.get("girbo_current_ratio")

        features["is_negative_profit"] = int(net < 0)   if net is not None else 0
        features["is_low_equity"]      = int(eq  < 0.1) if eq  is not None else 0
        features["is_bad_liquidity"]   = int(cr  < 1.0) if cr  is not None else 0

        age    = features.get("company_age_years")
        tenure = features.get("director_tenure_years")
        features["is_young_company"]    = int(age    < 3) if age    is not None else 0
        features["is_new_director"]     = int(tenure < 1) if tenure is not None else 0
        features["has_bankruptcy_risk"] = int(
            bool(features.get("fedresurs_has_active_case")) or
            bool(features.get("is_bankrupt")) or
            bool(features.get("is_liquidating"))
        )

        for col in ["girbo_revenue_yoy", "girbo_net_profit_yoy",
                    "girbo_assets_yoy", "girbo_equity_yoy",
                    "girbo_revenue_vs_sector", "girbo_assets_vs_sector",
                    "girbo_roa_vs_sector", "girbo_equity_ratio_vs_sector",
                    "girbo_net_profit_vs_sector"]:
            features[col] = None

        # Открытые данные ФНС
        pb = _fetch_pb_features(inn)
        features.update(pb)

    else:
        for col in ["fedresurs_found", "fedresurs_total", "fedresurs_has_active_case",
                    "fedresurs_status_code", "fedresurs_last_case_date",
                    "fedresurs_watching", "fedresurs_bankruptcy_proc",
                    "fedresurs_terminated"]:
            features[col] = None
        for col in ["egrul_found", "egrul_kpp", "egrul_region",
                    "egrul_entity_type", "egrul_total_records",
                    "egrul_has_multiple", "egrul_age_years", "egrul_kpp_prefix"]:
            features[col] = None
        features["_kpp_display"] = None

        for col in ["girbo_available", "is_negative_profit", "is_low_equity",
                    "is_bad_liquidity", "is_young_company", "is_new_director",
                    "has_bankruptcy_risk"]:
            features[col] = 0
        for col in ["girbo_revenue_yoy", "girbo_net_profit_yoy",
                    "girbo_assets_yoy", "girbo_equity_yoy",
                    "girbo_revenue_vs_sector", "girbo_assets_vs_sector",
                    "girbo_roa_vs_sector", "girbo_equity_ratio_vs_sector",
                    "girbo_net_profit_vs_sector"]:
            features[col] = None

    return features


# Применение модели

def _apply_model(raw_features: dict, artifact: dict) -> tuple:
    encoders     = artifact["encoders"]
    medians      = artifact.get("medians", pd.Series(dtype=float))
    threshold    = artifact["threshold"]
    drop_cols    = artifact["drop_cols"]
    cat_cols     = artifact["cat_cols"]
    feature_cols = artifact.get("feature_cols", [])
    model        = artifact["model"]

    X = pd.DataFrame([raw_features])

    drop = [c for c in drop_cols if c in X.columns] + ["has_bad_debt", "inn"]
    drop += [c for c in X.columns if c.startswith("_")]
    X = X.drop(columns=[c for c in drop if c in X.columns])

    for col in cat_cols:
        if col not in X.columns:
            continue
        le = encoders.get(col)
        if le is None:
            continue
        val = str(X[col].iloc[0]) if pd.notna(X[col].iloc[0]) else "unknown"
        if val not in le.classes_:
            val = "unknown" if "unknown" in le.classes_ else le.classes_[0]
        X[col] = le.transform([val])

    for col in X.select_dtypes(include=["object", "string"]).columns:
        X[col] = pd.to_numeric(X[col], errors="coerce")

    num_cols = X.select_dtypes(include=[np.number]).columns
    for col in num_cols:
        if X[col].isna().any():
            X[col] = X[col].fillna(float(medians.get(col, 0)))

    if feature_cols:
        for col in feature_cols:
            if col not in X.columns:
                X[col] = float(medians.get(col, 0))
        X = X[feature_cols]

    proba = float(model.predict_proba(X)[0, 1])
    return proba, threshold


def _make_result(proba: float, threshold: float, raw: dict, info: dict) -> dict:
    prediction = int(proba >= threshold)

    if proba < 0.35:
        cat, label = "green",  "Низкий риск"
    elif proba < 0.55:
        cat, label = "yellow", "Средний риск"
    elif proba < 0.70:
        cat, label = "orange", "Повышенный риск"
    else:
        cat, label = "red",    "Высокий риск"

    return {
        "inn":           raw.get("inn"),
        "ogrn":          info.get("_ogrn", "—"),
        "probability":   round(proba, 4),
        "prediction":    prediction,
        "risk_category": cat,
        "risk_label":    label,
        "threshold":     round(threshold, 3),
        "company_name":  info.get("_company_name") or "—",
        "director_name": info.get("_director_name") or "—",
        "director_post": info.get("_director_post") or "—",
        "status":        info.get("_dadata_status") or "—",
        "company_age_years":         raw.get("company_age_years"),
        "director_tenure_years":     raw.get("director_tenure_years"),
        "is_active":                 raw.get("is_active"),
        "is_bankrupt":               raw.get("is_bankrupt"),
        "region":                    raw.get("region"),
        "okved_main":                raw.get("okved_main"),
        "fedresurs_has_active_case": raw.get("fedresurs_has_active_case"),
        "kpp":                       info.get("_kpp_display"),
        "sold":        raw.get("sold"),
        "paid":        raw.get("paid"),
        "debt_end":    raw.get("debt_end"),
        "debt_change": raw.get("debt_change"),
        "girbo_revenue":       raw.get("girbo_revenue"),
        "girbo_net_profit":    raw.get("girbo_net_profit"),
        "girbo_assets":        raw.get("girbo_assets"),
        "girbo_roa":           raw.get("girbo_roa"),
        "girbo_equity_ratio":  raw.get("girbo_equity_ratio"),
        "girbo_current_ratio": raw.get("girbo_current_ratio"),
        "girbo_period":        raw.get("girbo_period"),
        "pb_has_arrear":    raw.get("pb_has_arrear"),
        "pb_arrear_total":  raw.get("pb_arrear_total"),
        "pb_has_offense":   raw.get("pb_has_offense"),
        "pb_offense_count": raw.get("pb_offense_count"),
        "pb_taxpaysum":     raw.get("pb_taxpaysum"),
        "pb_revenue":       raw.get("pb_revenue"),
        "pb_sschr":         raw.get("pb_sschr"),
        "pb_fin_year":      raw.get("pb_fin_year"),
    }


# Публичные функции

def predict_emitent(
    inn: str = None,
    ogrn: str = None,
    model_path: Path = None,
) -> dict:
    if not inn and not ogrn:
        raise ValueError("Необходимо указать ИНН или ОГРН")

    query   = clean_digits(inn if inn else ogrn)
    id_type = "inn" if inn else "ogrn"
    ok, err = validate_identifier(query, id_type)
    if not ok:
        raise ValueError(err)

    artifact = _load(model_path or MODEL_NEW_FILE)
    raw      = collect_external_features(query)
    info     = {k: raw.pop(k) for k in list(raw.keys()) if k.startswith("_")}

    proba, threshold = _apply_model(raw, artifact)
    return _make_result(proba, threshold, raw, info)


def predict_emitent_monitor(
    inn: str = None,
    ogrn: str = None,
    internal_data: dict = None,
    model_path: Path = None,
) -> dict:
    if not inn and not ogrn:
        raise ValueError("Необходимо указать ИНН или ОГРН")

    query   = clean_digits(inn if inn else ogrn)
    id_type = "inn" if inn else "ogrn"
    ok, err = validate_identifier(query, id_type)
    if not ok:
        raise ValueError(err)

    artifact = _load(model_path or MODEL_MONITOR_FILE)
    raw      = collect_external_features(query)
    info     = {k: raw.pop(k) for k in list(raw.keys()) if k.startswith("_")}

    internal = internal_data or {}
    sold     = float(internal.get("sold", 0))
    paid     = float(internal.get("paid", 0))
    debt_end = float(internal.get("debt_end", 0))
    debt_st  = float(internal.get("debt_start", 0))

    raw["sold"]             = sold
    raw["paid"]             = paid
    raw["debt_end"]         = debt_end
    raw["debt_start"]       = debt_st
    raw["debt_change"]      = debt_end - debt_st
    raw["payment_rate"]     = (paid / sold) if sold > 0 else 0.0
    raw["has_debt_over_90"] = int((debt_end - min(paid, sold)) > 0) if debt_end > 0 else 0

    proba, threshold = _apply_model(raw, artifact)
    result = _make_result(proba, threshold, raw, info)

    result["sold"]        = sold
    result["paid"]        = paid
    result["debt_end"]    = debt_end
    result["debt_change"] = debt_end - debt_st

    return result


# Точка входа

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Использование:")
        print("  python -m model.predict --inn 7707049388")
        print("  python -m model.predict --ogrn 1027700198767")
        sys.exit(1)

    arg_type  = sys.argv[1].lstrip("-")
    arg_value = sys.argv[2]

    try:
        result = predict_emitent(
            inn=arg_value  if arg_type == "inn"  else None,
            ogrn=arg_value if arg_type == "ogrn" else None,
        )
        print(f"\nКомпания:        {result['company_name']}")
        print(f"ИНН:             {result['inn']}")
        print(f"ОГРН:            {result['ogrn']}")
        print(f"КПП:             {result['kpp']}")
        print(f"Вероятность:     {result['probability']:.1%}")
        print(f"Категория риска: {result['risk_label']}")
        print(f"Недоимки ФНС:    {'Да' if result.get('pb_has_arrear') else 'Нет'}")
        print(f"Правонарушения:  {'Да' if result.get('pb_has_offense') else 'Нет'}")
    except ValueError as e:
        print(f"Ошибка: {e}")
        sys.exit(1)