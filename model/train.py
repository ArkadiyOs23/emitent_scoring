"""
Модуль обучения моделей оценки эмитентов.

Обучает две модели:
  1. model_new.pkl     — только внешние признаки (для новых эмитентов)
  2. model_monitor.pkl — все признаки включая внутренние (для мониторинга)

model.pkl — копия model_new.pkl, используется по умолчанию в интерфейсе.

Использование:
    python -m model.train
"""

import sys
import shutil
import joblib
import numpy as np
import pandas as pd
from pathlib import Path

from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import LabelEncoder
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.metrics import (
    roc_auc_score, f1_score, classification_report, roc_curve
)
import lightgbm as lgb

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import MODEL_FILE, THRESHOLD_FILE, MODELS_DIR
from db.connection import get_engine

# Константы

RANDOM_STATE = 42
CV_FOLDS     = 5
TARGET_COL   = "has_bad_debt"

CAT_COLS = [
    "opf_short", "region", "city", "okved_main",
    "okved_section", "okved_type", "egrul_region", "egrul_entity_type",
]

INTERNAL_COLS = [
    "sold", "paid", "debt_end", "debt_start",
    "debt_change", "payment_rate",
    "has_debt_over_90",
]

BASE_DROP_COLS = [
    "inn", "ogrn", "period",
    "source_inn", "source_name",
    "director_name", "director_post",
    "egrul_reg_date", "fedresurs_last_case_date",
    "fedresurs_status_code",
    "tax_system", "finance_income", "finance_expense",
    "finance_debt", "finance_penalty",
    TARGET_COL,
    "bad_debt", "bad_debt_rate",
    "pb_arrear_nds",   
    "pb_arrear_profit",
    "pb_offense_sum",
]

MODEL_NEW_FILE     = MODELS_DIR / "model_new.pkl"
MODEL_MONITOR_FILE = MODELS_DIR / "model_monitor.pkl"
THRESHOLD_NEW_FILE = MODELS_DIR / "threshold_new.txt"
THRESHOLD_MON_FILE = MODELS_DIR / "threshold_monitor.txt"

# Все колонки которые читаем из БД
DB_COLS = """
    inn, period, has_bad_debt, bad_debt_rate, bad_debt,
    sold, paid, debt_end, debt_start, debt_change, payment_rate, has_debt_over_90,
    ogrn, opf_short, opf_code, okved_main, okved_type, okved_section,
    region, city, fias_level, address_qc, bad_address, branch_count,
    company_age_years, director_tenure_years,
    is_active, is_liquidating, is_bankrupt,
    fedresurs_found, fedresurs_total, fedresurs_has_active_case,
    fedresurs_watching, fedresurs_bankruptcy_proc, fedresurs_terminated,
    egrul_found, egrul_kpp, egrul_kpp_prefix, egrul_region, egrul_entity_type,
    egrul_total_records, egrul_has_multiple, egrul_age_years,
    girbo_revenue, girbo_cost, girbo_gross_profit, girbo_sales_profit,
    girbo_net_profit, girbo_assets, girbo_non_current, girbo_current,
    girbo_equity, girbo_lt_debt, girbo_st_debt, girbo_receivables,
    girbo_payables, girbo_roa, girbo_current_ratio, girbo_equity_ratio,
    girbo_revenue_yoy, girbo_net_profit_yoy, girbo_assets_yoy, girbo_equity_yoy,
    girbo_revenue_vs_sector, girbo_assets_vs_sector, girbo_roa_vs_sector,
    girbo_equity_ratio_vs_sector, girbo_net_profit_vs_sector,
    girbo_available, is_negative_profit, is_low_equity, is_bad_liquidity,
    is_young_company, is_new_director, has_bankruptcy_risk,
    pb_has_arrear, pb_arrear_total, pb_has_offense, pb_offense_count,
    pb_revenue, pb_expense, pb_profit,
    pb_taxpaysum, pb_tax_nds, pb_tax_profit, pb_tax_insurance,
    pb_sschr
"""


# Загрузка данных из БД

def load_from_db() -> pd.DataFrame:
    print("Загрузка данных из PostgreSQL...")
    engine = get_engine()

    available = pd.read_sql("""
        SELECT column_name FROM information_schema.columns
        WHERE table_name = 'feature_store'
    """, engine)["column_name"].tolist()

    requested = [c.strip() for c in DB_COLS.split(",") if c.strip()]
    cols      = [c for c in requested if c in available]
    missing   = [c for c in requested if c not in available]

    if missing:
        print(f"  [предупреждение] колонки отсутствуют в БД: {missing}")

    query = f"SELECT {', '.join(cols)} FROM feature_store"
    df = pd.read_sql(query, engine, dtype={"inn": str})

    print(f"  Загружено: {len(df)} строк, {len(df.columns)} колонок")
    print(f"  Периоды: {sorted(df['period'].unique())}")
    return df


# Подготовка данных

def prepare(df: pd.DataFrame, drop_extra: list) -> tuple:
    drop = [c for c in BASE_DROP_COLS + drop_extra if c in df.columns]
    X = df.drop(columns=drop).copy()

    encoders = {}
    for col in CAT_COLS:
        if col not in X.columns:
            continue
        le = LabelEncoder()
        X[col] = X[col].astype(str).fillna("unknown")
        X[col] = le.fit_transform(X[col])
        encoders[col] = le
        print(f"  Label Encoded: {col} ({len(le.classes_)} категорий)")

    num_cols = X.select_dtypes(include=[np.number]).columns
    medians  = X[num_cols].median()
    X[num_cols] = X[num_cols].fillna(medians)

    for col in X.select_dtypes(include=["object", "string"]).columns:
        X[col] = pd.to_numeric(X[col], errors="coerce").fillna(0)

    return X, encoders, medians


# Модели

def get_models() -> dict:
    return {
        "LogisticRegression": LogisticRegression(
            max_iter=10000,
            solver="saga",
            random_state=RANDOM_STATE,
            class_weight="balanced",
        ),
        "RandomForest": RandomForestClassifier(
            n_estimators=300,
            max_depth=10,
            random_state=RANDOM_STATE,
            class_weight="balanced",
            n_jobs=-1,
        ),
        "LightGBM": lgb.LGBMClassifier(
            n_estimators=500,
            learning_rate=0.05,
            max_depth=6,
            num_leaves=31,
            min_child_samples=30,
            subsample=0.8,
            colsample_bytree=0.8,
            reg_alpha=0.1,
            reg_lambda=0.1,
            random_state=RANDOM_STATE,
            class_weight="balanced",
            n_jobs=-1,
            verbose=-1,
        ),
    }


# Кросс-валидация

def cross_val_balanced(model, X: pd.DataFrame, y: pd.Series,
                       cv: StratifiedKFold, scoring: str) -> np.ndarray:
    return cross_val_score(model, X, y, cv=cv, scoring=scoring, n_jobs=-1)


def evaluate_and_select(X: pd.DataFrame, y: pd.Series) -> tuple:
    cv = StratifiedKFold(n_splits=CV_FOLDS, shuffle=True, random_state=RANDOM_STATE)
    results = {}

    for name, model in get_models().items():
        auc_scores = cross_val_balanced(model, X, y, cv, "roc_auc")
        f1_scores  = cross_val_balanced(model, X, y, cv, "f1")
        results[name] = (auc_scores.mean(), f1_scores.mean(), model)
        print(f"\n  {name}:")
        print(f"    ROC-AUC : {auc_scores.mean():.4f} ± {auc_scores.std():.4f}")
        print(f"    F1      : {f1_scores.mean():.4f}  ± {f1_scores.std():.4f}")

    print("\n  Сводка:")
    for name, (auc, f1, _) in sorted(results.items(), key=lambda x: -x[1][0]):
        marker = " ← лучшая" if auc == max(v[0] for v in results.values()) else ""
        print(f"    {name:<25} AUC={auc:.4f}  F1={f1:.4f}{marker}")

    best_name  = max(results, key=lambda k: results[k][0])
    best_model = results[best_name][2]
    return best_model, best_name, results


# Финальное обучение и подбор порога

def fit_and_threshold(model, X: pd.DataFrame, y: pd.Series) -> float:
    model.fit(X, y)

    proba = model.predict_proba(X)[:, 1]
    _, _, thresholds = roc_curve(y, proba)

    f1s = [f1_score(y, (proba >= t).astype(int), zero_division=0)
           for t in thresholds]
    best_idx = np.argmax(f1s)
    best_t   = float(thresholds[best_idx])

    print(f"\n  Порог:    {best_t:.3f}")
    print(f"  F1 train: {f1s[best_idx]:.4f}")
    print(f"  AUC train:{roc_auc_score(y, proba):.4f}")

    preds = (proba >= best_t).astype(int)
    print(classification_report(
        y, preds,
        target_names=["Без проблемного долга", "С проблемным долгом"]
    ))
    return best_t


# Важность признаков

def print_importance(model, cols: list, top_n: int = 20):
    if not hasattr(model, "feature_importances_"):
        return
    imp = pd.Series(model.feature_importances_, index=cols)
    imp = imp.sort_values(ascending=False).head(top_n)
    print(f"\n  Топ-{top_n} важных признаков:")
    for feat, val in imp.items():
        bar = "█" * min(int(val * 100), 50)
        print(f"    {feat:<40} {val:.4f}  {bar}")


# Сохранение артефакта

def save_artifact(model, encoders, medians, threshold, model_name,
                  feature_cols, model_path, threshold_path):
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    artifact = {
        "model":        model,
        "encoders":     encoders,
        "medians":      medians,
        "threshold":    threshold,
        "model_name":   model_name,
        "cat_cols":     CAT_COLS,
        "drop_cols":    BASE_DROP_COLS,
        "feature_cols": feature_cols,
        "target_col":   TARGET_COL,
    }
    joblib.dump(artifact, model_path)
    with open(threshold_path, "w") as f:
        f.write(str(threshold))
    print(f"\n  Сохранено: {model_path}")
    print(f"  Признаков: {len(feature_cols)}")


# Точка входа

if __name__ == "__main__":
    df = load_from_db()
    y  = df[TARGET_COL].astype(int)

    print(f"\nВитрина: {len(df)} строк")
    print(f"Доля с проблемным долгом: {y.sum()} ({y.mean():.1%})\n")

    # МОДЕЛЬ 1 — новые эмитенты
    print("МОДЕЛЬ 1: Новые эмитенты")

    X1, enc1, med1 = prepare(df, drop_extra=INTERNAL_COLS)
    print(f"\nПризнаков: {X1.shape[1]}")

    print("Кросс-валидация")
    model1, name1, _ = evaluate_and_select(X1, y)

    print("Финальное обучение")
    t1 = fit_and_threshold(model1, X1, y)

    print_importance(model1, list(X1.columns))

    print("Сохранение")
    save_artifact(model1, enc1, med1, t1, name1,
                  list(X1.columns), MODEL_NEW_FILE, THRESHOLD_NEW_FILE)

    # МОДЕЛЬ 2 — мониторинг
    print("МОДЕЛЬ 2: Мониторинг")

    X2, enc2, med2 = prepare(df, drop_extra=[])
    print(f"\nПризнаков: {X2.shape[1]}")

    print("Кросс-валидация")
    model2, name2, _ = evaluate_and_select(X2, y)

    print("Финальное обучение")
    t2 = fit_and_threshold(model2, X2, y)

    print_importance(model2, list(X2.columns))

    print("Сохранение")
    save_artifact(model2, enc2, med2, t2, name2,
                  list(X2.columns), MODEL_MONITOR_FILE, THRESHOLD_MON_FILE)

    shutil.copy(MODEL_NEW_FILE, MODEL_FILE)
    shutil.copy(THRESHOLD_NEW_FILE, THRESHOLD_FILE)

    print("Готово.")
    print(f"  model_new.pkl     — для новых эмитентов (интерфейс)")
    print(f"  model_monitor.pkl — для мониторинга действующих")
    print(f"  model.pkl         — копия model_new.pkl")
    print("\nЗапустите интерфейс: streamlit run app/main.py")