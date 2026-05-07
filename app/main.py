"""
Streamlit-приложение системы оценки эмитентов.
Запуск: streamlit run app/main.py
"""

import sys
import time
import requests
import numpy as np
import pandas as pd
from pathlib import Path
import streamlit as st
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import MODELS_DIR, DADATA_TOKEN
from db.connection import get_session
from auth.auth import (
    require_auth, logout, has_permission, ROLES,
    get_all_users, create_user, approve_user, reject_user,
    get_pending_users, verify_password, change_password,
)

st.set_page_config(
    page_title="Система оценки эмитентов",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

user = require_auth()

MODEL_NEW_FILE     = MODELS_DIR / "model_new.pkl"
MODEL_MONITOR_FILE = MODELS_DIR / "model_monitor.pkl"

pending_count = 0
if has_permission(user['role'], 'admin_panel'):
    try:
        pending_count = len(get_pending_users())
    except Exception:
        pending_count = 0

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Geologica:wght@300;400;500;600;700;800&family=DM+Mono:wght@400;500&display=swap');
:root {
    --bg:#f0f4f8; --bg2:#e8eef5; --surface:#ffffff; --surface2:#f5f8fc;
    --border:#d1dce8; --border2:#b0c4dc; --accent:#2563eb; --accent2:#1d4ed8;
    --accent-bg:#eff6ff; --text:#1a2540; --text-dim:#4a6080; --text-mute:#8faabf;
    --green:#16a34a; --green-bg:#f0fdf4; --green-bd:#bbf7d0;
    --yellow:#b45309; --yellow-bg:#fffbeb; --yellow-bd:#fde68a;
    --orange:#c2410c; --orange-bg:#fff7ed; --orange-bd:#fed7aa;
    --red:#dc2626; --red-bg:#fef2f2; --red-bd:#fecaca;
    --shadow-sm: 0 1px 4px rgba(0,0,0,0.06);
    --shadow-md: 0 4px 16px rgba(0,0,0,0.08);
}
* { box-sizing: border-box; }
html, body, [data-testid="stAppViewContainer"] {
    background: var(--bg) !important;
    color: var(--text) !important;
    font-family: 'Geologica', sans-serif !important;
    font-size: 16px !important;
}
[data-testid="stAppViewContainer"] > .main { background: var(--bg) !important; padding-top: 0 !important; }
.block-container { padding: 0 2.5rem 2.5rem !important; max-width: 100% !important; }
[data-testid="stHeader"], [data-testid="stToolbar"], #MainMenu, footer { display: none !important; }

/* Шапка */
.app-header {
    background: linear-gradient(135deg, #1e3a6e 0%, #2563eb 100%);
    padding: 16px 40px; margin: 0 -2.5rem 0;
    display: flex; align-items: center; justify-content: space-between;
}
.header-left { display: flex; align-items: center; gap: 16px; }
.header-icon {
    width: 44px; height: 44px;
    background: rgba(255,255,255,0.2); border-radius: 12px;
    display: flex; align-items: center; justify-content: center; font-size: 22px;
}
.header-title { font-size: 22px; font-weight: 800; color: #fff; letter-spacing: -0.3px; }
.header-sub { font-size: 13px; color: rgba(255,255,255,0.75); margin-top: 2px; }
.header-right { display: flex; align-items: center; gap: 12px; }
.header-user {
    background: rgba(255,255,255,0.12); border: 1px solid rgba(255,255,255,0.25);
    border-radius: 12px; padding: 8px 16px; font-size: 14px; color: #fff;
}
.header-user b { font-weight: 700; }
.header-role { font-size: 12px; color: rgba(255,255,255,0.65); margin-top: 2px; }

/* Вкладки */
[data-testid="stTabs"] [role="tablist"] {
    background: var(--surface) !important; border-radius: 12px !important;
    padding: 5px !important; border: 1px solid var(--border) !important;
    gap: 4px !important; margin: 20px 0 22px !important;
    box-shadow: var(--shadow-sm) !important;
}
[data-testid="stTabs"] [role="tab"] {
    background: transparent !important; color: var(--text-dim) !important;
    border-radius: 8px !important; font-family: 'Geologica', sans-serif !important;
    font-size: 15px !important; font-weight: 500 !important;
    padding: 10px 24px !important; border: none !important; transition: all 0.15s !important;
}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] {
    background: var(--accent) !important; color: #fff !important; font-weight: 700 !important;
}

/* Карточки */
.card {
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 16px; padding: 28px 32px; margin-bottom: 16px;
    box-shadow: var(--shadow-sm);
}
.card-label {
    font-size: 12px; font-weight: 700; color: var(--accent);
    text-transform: uppercase; letter-spacing: 2px; margin-bottom: 18px;
}

/* Поля ввода — белые */
[data-testid="stTextInput"] > div > div {
    background: #ffffff !important; border: 1.5px solid var(--border) !important;
    border-radius: 10px !important; transition: all 0.15s !important;
}
[data-testid="stTextInput"] > div > div:focus-within {
    border-color: var(--accent) !important;
    box-shadow: 0 0 0 3px rgba(37,99,235,0.12) !important;
}
[data-testid="stTextInput"] input {
    color: var(--text) !important; font-family: 'Geologica', sans-serif !important;
    font-size: 16px !important; font-weight: 500 !important;
    background: #ffffff !important; border: none !important; padding: 13px 16px !important;
}
[data-testid="stTextInput"] input::placeholder { color: var(--text-mute) !important; }
[data-testid="stTextInput"] label {
    color: var(--text-dim) !important; font-size: 14px !important;
    font-weight: 600 !important; letter-spacing: 0.3px !important;
}

/* Селект */
[data-testid="stSelectbox"] > div > div {
    background: #ffffff !important; border: 1.5px solid var(--border) !important;
    border-radius: 10px !important; color: var(--text) !important; font-size: 16px !important;
}
[data-testid="stSelectbox"] label {
    color: var(--text-dim) !important; font-size: 14px !important; font-weight: 600 !important;
}

/* Number input */
[data-testid="stNumberInput"] > div {
    background: #ffffff !important; border: 1.5px solid var(--border) !important;
    border-radius: 10px !important;
}
[data-testid="stNumberInput"] input {
    color: var(--text) !important; font-family: 'Geologica', sans-serif !important;
    font-size: 16px !important; background: #ffffff !important;
}
[data-testid="stNumberInput"] label {
    color: var(--text-dim) !important; font-size: 14px !important; font-weight: 600 !important;
}

/* Кнопки — основные */
[data-testid="stButton"] > button {
    background: var(--accent) !important; color: #fff !important;
    border: none !important; border-radius: 10px !important;
    font-family: 'Geologica', sans-serif !important;
    font-size: 16px !important; font-weight: 700 !important;
    padding: 13px 20px !important; width: 100% !important;
    box-shadow: 0 2px 10px rgba(37,99,235,0.25) !important;
    transition: all 0.15s !important; margin-top: 8px !important;
}
[data-testid="stButton"] > button:hover {
    background: var(--accent2) !important; transform: translateY(-1px) !important;
}

/* Карточка эмитента */
.company-name { font-size: 22px; font-weight: 800; color: var(--text); line-height: 1.3; margin-bottom: 8px; }
.company-ids  { font-size: 15px; color: var(--text-dim); margin-bottom: 14px; }
.status-pill  { display: inline-block; padding: 5px 14px; border-radius: 20px; font-size: 13px; font-weight: 700; margin-bottom: 18px; }
.pill-active  { background: var(--green-bg); color: var(--green); border: 1px solid var(--green-bd); }
.pill-bad     { background: var(--red-bg);   color: var(--red);   border: 1px solid var(--red-bd); }
.pill-other   { background: var(--bg2);      color: var(--text-dim); border: 1px solid var(--border); }
.info-grid { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 12px; }
.info-cell { background: var(--surface2); border: 1px solid var(--border); border-radius: 12px; padding: 15px 18px; }
.info-cell-label { font-size: 12px; font-weight: 700; color: var(--text-mute); text-transform: uppercase; letter-spacing: 1px; margin-bottom: 6px; }
.info-cell-value { font-size: 16px; font-weight: 600; color: var(--text); }
.fin-grid { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; }
.fin-cell { background: var(--accent-bg); border: 1px solid #bfdbfe; border-radius: 10px; padding: 12px 14px; }
.fin-cell-label { font-size: 11px; font-weight: 700; color: var(--accent); text-transform: uppercase; letter-spacing: 1px; margin-bottom: 4px; }
.fin-cell-value { font-size: 14px; font-weight: 600; color: var(--text); font-family: 'DM Mono', monospace; }

/* Блок риска */
.risk-block { border-radius: 16px; padding: 28px 32px; margin-bottom: 16px; border: 2px solid; }
.risk-green  { background: var(--green-bg);  border-color: var(--green-bd); }
.risk-yellow { background: var(--yellow-bg); border-color: var(--yellow-bd); }
.risk-orange { background: var(--orange-bg); border-color: var(--orange-bd); }
.risk-red    { background: var(--red-bg);    border-color: var(--red-bd); }
.risk-lbl   { font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 2px; opacity: 0.7; margin-bottom: 8px; }
.risk-title { font-size: 28px; font-weight: 800; margin-bottom: 12px; }
.risk-prob  { font-size: 68px; font-weight: 800; line-height: 1; margin-bottom: 10px; }
.risk-desc  { font-size: 16px; margin-bottom: 14px; }
.risk-green  .risk-lbl, .risk-green  .risk-title, .risk-green  .risk-prob { color: var(--green); }
.risk-yellow .risk-lbl, .risk-yellow .risk-title, .risk-yellow .risk-prob { color: var(--yellow); }
.risk-orange .risk-lbl, .risk-orange .risk-title, .risk-orange .risk-prob { color: var(--orange); }
.risk-red    .risk-lbl, .risk-red    .risk-title, .risk-red    .risk-prob { color: var(--red); }
.risk-green  .risk-desc { color: #166534; } .risk-yellow .risk-desc { color: #92400e; }
.risk-orange .risk-desc { color: #9a3412; } .risk-red    .risk-desc { color: #991b1b; }
.pbar-wrap { background: rgba(0,0,0,0.08); border-radius: 6px; height: 8px; overflow: hidden; margin-bottom: 8px; }
.pbar-fill { height: 100%; border-radius: 6px; }

/* Факторы риска */
.flag-item { display: flex; align-items: center; gap: 12px; padding: 13px 0; border-bottom: 1px solid var(--border); font-size: 15px; color: var(--text); }
.flag-item:last-child { border-bottom: none; }
.flag-dot  { width: 10px; height: 10px; border-radius: 50%; flex-shrink: 0; }

/* Результаты поиска */
.search-result { background: var(--surface2); border: 1px solid var(--border); border-radius: 10px; padding: 13px 18px; margin-bottom: 8px; }
.sr-name { font-size: 16px; font-weight: 600; color: var(--text); margin-bottom: 4px; }
.sr-meta { font-size: 13px; color: var(--text-dim); }

/* История */
.hist-row { display: grid; grid-template-columns: 1fr 200px 160px 140px; align-items: center; gap: 16px; padding: 16px 0; border-bottom: 1px solid var(--border); }
.hist-row:last-child { border-bottom: none; }
.hist-name { font-size: 16px; font-weight: 600; color: var(--text); margin-bottom: 4px; }
.hist-inn  { font-size: 13px; color: var(--text-dim); }
.hist-risk { text-align: center; }
.hist-risk-label { font-size: 16px; font-weight: 700; }
.hist-risk-pct   { font-size: 14px; color: var(--text-dim); margin-top: 3px; }
.hist-analyst { font-size: 13px; color: var(--text-dim); text-align: center; }
.hist-time { font-size: 13px; color: var(--text-mute); text-align: right; }

/* Метрики мониторинга */
.metrics-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 12px; }
.metric-cell  { background: var(--surface2); border: 1px solid var(--border); border-radius: 12px; padding: 16px 20px; }
.metric-val   { font-family: 'DM Mono', monospace; font-size: 24px; font-weight: 500; color: var(--text); }
.metric-lbl   { font-size: 12px; color: var(--text-mute); margin-top: 4px; text-transform: uppercase; letter-spacing: 0.8px; }

/* Роли */
.role-badge { display: inline-block; padding: 3px 10px; border-radius: 20px; font-size: 12px; font-weight: 700; }
.role-admin   { background: #fef3c7; color: #92400e; }
.role-manager { background: #ede9fe; color: #5b21b6; }
.role-analyst { background: #dbeafe; color: #1e40af; }

/* О системе */
.about-step { display: flex; gap: 16px; align-items: flex-start; padding: 16px 0; border-bottom: 1px solid var(--border); }
.about-step:last-child { border-bottom: none; }
.step-num { width: 36px; height: 36px; background: var(--accent-bg); border: 1.5px solid #bfdbfe; border-radius: 10px; display: flex; align-items: center; justify-content: center; font-size: 15px; font-weight: 800; color: var(--accent); flex-shrink: 0; }
.step-title { font-size: 17px; font-weight: 700; color: var(--text); margin-bottom: 4px; }
.step-desc  { font-size: 15px; color: var(--text-dim); line-height: 1.6; }
.src-row { display: flex; gap: 14px; align-items: flex-start; padding: 15px 0; border-bottom: 1px solid var(--border); }
.src-row:last-child { border-bottom: none; }
.src-dot  { width: 9px; height: 9px; margin-top: 7px; background: var(--accent); border-radius: 50%; flex-shrink: 0; }
.src-name { font-size: 17px; font-weight: 700; color: var(--text); margin-bottom: 3px; }
.src-desc { font-size: 14px; color: var(--text-dim); }

/* Анимации */
@keyframes spin { to { transform: rotate(360deg); } }
.spinner { width: 44px; height: 44px; border: 3px solid var(--border); border-top-color: var(--accent); border-radius: 50%; animation: spin 0.8s linear infinite; margin: 0 auto 16px; }
@keyframes fadein { from { opacity:0; transform:translateY(6px); } to { opacity:1; transform:none; } }
.fadein { animation: fadein 0.3s ease; }

/* Пустое состояние */
.empty-state { text-align: center; padding: 70px 30px; }
.empty-icon  { font-size: 56px; margin-bottom: 16px; opacity: 0.2; }
.empty-title { font-size: 20px; font-weight: 700; color: var(--text-dim); margin-bottom: 8px; }
.empty-desc  { font-size: 16px; color: var(--text-mute); line-height: 1.7; }

/* Значок модели */
.model-badge { display: inline-block; font-size: 11px; background: var(--accent-bg); border: 1px solid #bfdbfe; border-radius: 8px; padding: 2px 8px; color: var(--accent); margin-left: 8px; vertical-align: middle; }

/* Скроллбар */
::-webkit-scrollbar { width: 5px; }
::-webkit-scrollbar-track { background: var(--bg); }
::-webkit-scrollbar-thumb { background: var(--border2); border-radius: 5px; }

/* Кнопка выхода в шапке */
[data-testid="column"]:last-child [data-testid="stButton"] > button {
    background: rgba(255,255,255,0.15) !important; color: #ffffff !important;
    border: 1px solid rgba(255,255,255,0.3) !important; box-shadow: none !important;
    font-size: 13px !important; font-weight: 600 !important; padding: 8px 16px !important;
    margin-top: 0 !important; border-radius: 20px !important;
}
[data-testid="column"]:last-child [data-testid="stButton"] > button:hover {
    background: rgba(255,255,255,0.25) !important;
}

/* Поиск в истории */
.hist-search { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 16px 20px; margin-bottom: 16px; display: flex; gap: 12px; align-items: flex-end; flex-wrap: wrap; }
</style>
""", unsafe_allow_html=True)

# Session state

for k, v in [("result", None), ("monitor_result", None),
              ("search_results", []), ("selected_inn", None),
              ("search_results2", []), ("selected_inn2", None),
              ("show_history", False),
              ("hist_search_name", ""), ("hist_search_analyst", ""), ("hist_search_date", None)]:
    if k not in st.session_state:
        st.session_state[k] = v

# Вспомогательные функции

def search_by_name(query):
    url = "https://suggestions.dadata.ru/suggestions/api/4_1/rs/suggest/party"
    headers = {"Authorization": f"Token {DADATA_TOKEN}", "Content-Type": "application/json", "Accept": "application/json"}
    try:
        r = requests.post(url, json={"query": query, "count": 8, "type": "LEGAL", "status": ["ACTIVE"]}, headers=headers, timeout=10)
        if r.status_code != 200:
            return []
        return [{"name": s.get("value", ""), "inn": s.get("data", {}).get("inn", ""),
                 "address": s.get("data", {}).get("address", {}).get("value", "")}
                for s in r.json().get("suggestions", [])]
    except Exception:
        return []


def fmt_money(val):
    if val is not None and float(val) != 0:
        v = float(val)
        if abs(v) >= 1_000_000_000:
            return f"{v/1_000_000_000:.1f} млрд ₽"
        if abs(v) >= 1_000_000:
            return f"{v/1_000_000:.1f} млн ₽"
        return f"{int(v):,} ₽".replace(",", " ")
    return "—"


def fmt_money_thousands(val):
    if val is None:
        return "—"
    try:
        if float(val) == 0:
            return "—"
    except Exception:
        return "—"
    v = float(val) * 1000
    if abs(v) >= 1_000_000_000:
        return f"{v/1_000_000_000:.1f} млрд ₽"
    if abs(v) >= 1_000_000:
        return f"{v/1_000_000:.1f} млн ₽"
    return f"{int(v):,} ₽"


def fmt_pct(val):
    if val is not None:
        return f"{float(val)*100:.1f}%"
    return "—"


def risk_style(cat):
    return {
        "green":  ("#16a34a", "✅", "Низкий риск"),
        "yellow": ("#b45309", "⚠️", "Средний риск"),
        "orange": ("#c2410c", "🔶", "Повышенный риск"),
        "red":    ("#dc2626", "🔴", "Высокий риск"),
    }.get(cat, ("#8faabf", "⚪", cat))


def status_pill(status):
    return {
        "ACTIVE":       ("Действующая",   "pill-active"),
        "LIQUIDATING":  ("Ликвидируется", "pill-bad"),
        "LIQUIDATED":   ("Ликвидирована", "pill-bad"),
        "BANKRUPT":     ("Банкрот",        "pill-bad"),
        "REORGANIZING": ("Реорганизация",  "pill-other"),
    }.get(status, ("—", "pill-other"))


def save_to_history(res, model_type):
    try:
        with get_session() as s:
            q = text("""
                INSERT INTO scoring_history
                    (inn, ogrn, company_name, model_type, probability,
                     risk_category, risk_label, threshold,
                     sold, paid, debt_end, analyst_id)
                VALUES
                    (:inn, :ogrn, :company_name, :model_type, :probability,
                     :risk_category, :risk_label, :threshold,
                     :sold, :paid, :debt_end, :analyst_id)
            """)
            s.execute(q, {
                "inn":           res.get("inn"),
                "ogrn":          res.get("ogrn"),
                "company_name":  res.get("company_name"),
                "model_type":    model_type,
                "probability":   float(res.get("probability", 0)),
                "risk_category": res.get("risk_category"),
                "risk_label":    res.get("risk_label"),
                "threshold":     float(res.get("threshold", 0)),
                "sold":          float(res.get("sold", 0) or 0),
                "paid":          float(res.get("paid", 0) or 0),
                "debt_end":      float(res.get("debt_end", 0) or 0),
                "analyst_id":    user["id"],
            })
            s.commit()
    except Exception as e:
        st.warning(f"Не удалось сохранить в историю: {e}")


def load_history(own_only=True, analyst_only=False):
    try:
        with get_session() as s:
            if own_only:
                q = text("""
                    SELECT sh.company_name, sh.inn, sh.risk_label, sh.risk_category,
                           sh.probability, sh.model_type, sh.created_at,
                           u.full_name AS analyst_name
                    FROM scoring_history sh
                    LEFT JOIN users u ON u.id = sh.analyst_id
                    WHERE sh.analyst_id = :uid
                    ORDER BY sh.created_at DESC LIMIT 200
                """)
                return s.execute(q, {"uid": user["id"]}).fetchall()
            elif analyst_only:
                q = text("""
                    SELECT sh.company_name, sh.inn, sh.risk_label, sh.risk_category,
                           sh.probability, sh.model_type, sh.created_at,
                           u.full_name AS analyst_name
                    FROM scoring_history sh
                    LEFT JOIN users u ON u.id = sh.analyst_id
                    WHERE u.role IN ('analyst', 'manager')
                    ORDER BY sh.created_at DESC LIMIT 500
                """)
                return s.execute(q).fetchall()
            else:
                q = text("""
                    SELECT sh.company_name, sh.inn, sh.risk_label, sh.risk_category,
                           sh.probability, sh.model_type, sh.created_at,
                           u.full_name AS analyst_name
                    FROM scoring_history sh
                    LEFT JOIN users u ON u.id = sh.analyst_id
                    ORDER BY sh.created_at DESC LIMIT 500
                """)
                return s.execute(q).fetchall()
    except Exception:
        return []


def load_emitent_history(inn: str) -> dict:
    result = {"dz": [], "girbo": []}
    if not inn:
        return result
    try:
        with get_session() as s:
            dz = s.execute(text("""
                SELECT period, sold, paid, debt_end
                FROM dz_data WHERE inn = :inn ORDER BY period
            """), {"inn": inn}).fetchall()
            result["dz"] = [
                {"year": row[0].year, "sold": float(row[1] or 0),
                 "paid": float(row[2] or 0), "debt": float(row[3] or 0)}
                for row in dz
            ]
            girbo = s.execute(text("""
                SELECT period, girbo_revenue, girbo_net_profit,
                       girbo_assets, girbo_equity
                FROM girbo_features WHERE inn = :inn ORDER BY period
            """), {"inn": inn}).fetchall()
            result["girbo"] = [
                {"year": row[0],
                 "revenue":    float(row[1]) if row[1] is not None else None,
                 "net_profit": float(row[2]) if row[2] is not None else None,
                 "assets":     float(row[3]) if row[3] is not None else None,
                 "equity":     float(row[4]) if row[4] is not None else None}
                for row in girbo
            ]
    except Exception as e:
        st.warning(f"Не удалось загрузить историю: {e}")
    return result


def render_history_charts(inn: str):
    data  = load_emitent_history(inn)
    dz    = data["dz"]
    girbo = data["girbo"]
    has_dz    = len(dz) > 0
    has_girbo = len(girbo) > 0

    if not has_dz and not has_girbo:
        st.markdown("""
        <div style="background:var(--bg2);border:1px solid var(--border);border-radius:12px;
                    padding:20px 24px;color:var(--text-dim);font-size:15px;text-align:center;">
            Исторические данные по данному эмитенту отсутствуют в базе
        </div>
        """, unsafe_allow_html=True)
        return

    W, H = 760, 200

    def _y(v, max_v):
        return max(8, H - int(v / max(max_v, 0.001) * (H - 16)))

    def _points(vals, max_v):
        n = len(vals)
        if n == 1:
            return f"{W//2},{_y(vals[0], max_v)}"
        step = W // (n - 1)
        return " ".join(f"{i*step},{_y(v, max_v)}" for i, v in enumerate(vals))

    def _circles(vals, max_v, color):
        n = len(vals)
        step = W // max(n - 1, 1)
        return "".join(
            f'<circle cx="{i*step}" cy="{_y(v, max_v)}" r="5" '
            f'fill="{color}" stroke="#fff" stroke-width="2"/>'
            for i, v in enumerate(vals)
        )

    def _val_labels(vals, max_v, color, fmt="{:.1f}"):
        n = len(vals)
        step = W // max(n - 1, 1)
        out = []
        for i, v in enumerate(vals):
            cy = _y(v, max_v)
            anchor = "middle"
            if i == 0: anchor = "start"
            if i == n - 1: anchor = "end"
            out.append(
                f'<text x="{i*step}" y="{cy-9}" text-anchor="{anchor}" '
                f'font-size="11" fill="{color}" font-weight="600">'
                f'{fmt.format(v)}</text>'
            )
        return "".join(out)

    def _labels_x(years):
        n = len(years)
        step = W // max(n - 1, 1)
        return "".join(
            f'<text x="{i*step}" y="{H+26}" text-anchor="middle" '
            f'font-size="13" fill="#8faabf">{y}</text>'
            for i, y in enumerate(years)
        )

    def _grid(max_v):
        fracs = [0, 0.25, 0.5, 0.75, 1.0]
        lines, labels = [], []
        for frac in fracs:
            y = _y(max_v * frac, max_v)
            lines.append(f'<line x1="0" y1="{y}" x2="{W}" y2="{y}" stroke="#e8eef5" stroke-width="1"/>')
            val = max_v * frac
            lbl = f"{val:.0f}" if val >= 10 else f"{val:.1f}"
            labels.append(f'<text x="-8" y="{y+4}" text-anchor="end" font-size="11" fill="#8faabf">{lbl}</text>')
        return "".join(lines), "".join(labels)

    if has_dz:
        years     = [str(r["year"]) for r in dz]
        sold_vals = [r["sold"] / 1_000_000 for r in dz]
        paid_vals = [r["paid"] / 1_000_000 for r in dz]
        debt_vals = [r["debt"] / 1_000_000 for r in dz]
        max_dz    = max(max(sold_vals), max(paid_vals), max(debt_vals), 0.001)
        gl, yl    = _grid(max_dz)

        st.markdown(f"""
        <div class="card fadein">
            <div class="card-label">Динамика дебиторской задолженности (млн ₽)</div>
            <svg viewBox="0 0 820 240" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto;overflow:visible;">
                <g transform="translate(48,12)">
                    {gl}{yl}
                    <polyline points="{_points(sold_vals, max_dz)}" fill="none" stroke="#2563eb" stroke-width="2.5" stroke-linejoin="round"/>
                    <polyline points="{_points(paid_vals, max_dz)}" fill="none" stroke="#16a34a" stroke-width="2.5" stroke-linejoin="round" stroke-dasharray="8,4"/>
                    <polyline points="{_points(debt_vals, max_dz)}" fill="none" stroke="#dc2626" stroke-width="2.5" stroke-linejoin="round"/>
                    {_circles(sold_vals, max_dz, "#2563eb")}
                    {_circles(paid_vals, max_dz, "#16a34a")}
                    {_circles(debt_vals, max_dz, "#dc2626")}
                    {_val_labels(sold_vals, max_dz, "#2563eb")}
                    {_val_labels(debt_vals, max_dz, "#dc2626")}
                    {_labels_x(years)}
                </g>
            </svg>
            <div style="display:flex;gap:20px;margin-top:12px;flex-wrap:wrap;align-items:center;">
                <span style="font-size:13px;color:var(--text-dim);display:flex;align-items:center;gap:8px;"><span style="display:inline-block;width:26px;height:3px;background:#2563eb;border-radius:2px;"></span>Продано</span>
                <span style="font-size:13px;color:var(--text-dim);display:flex;align-items:center;gap:8px;"><span style="display:inline-block;width:26px;height:3px;background:repeating-linear-gradient(90deg,#16a34a 0,#16a34a 8px,transparent 8px,transparent 12px);border-radius:2px;"></span>Оплачено</span>
                <span style="font-size:13px;color:var(--text-dim);display:flex;align-items:center;gap:8px;"><span style="display:inline-block;width:26px;height:3px;background:#dc2626;border-radius:2px;"></span>Долг на конец периода</span>
            </div>
        </div>
        """, unsafe_allow_html=True)

    if has_girbo:
        g_years    = [str(r["year"]) for r in girbo]
        rev_vals   = [r["revenue"]    / 1_000_000 if r["revenue"]    is not None else 0 for r in girbo]
        asset_vals = [r["assets"]     / 1_000_000 if r["assets"]     is not None else 0 for r in girbo]
        prof_vals  = [r["net_profit"] / 1_000_000 if r["net_profit"] is not None else 0 for r in girbo]

        max_main   = max(max(rev_vals), max(asset_vals), 0.001)
        gl2, yl2   = _grid(max_main)
        max_prof   = max(max(abs(v) for v in prof_vals), 0.001)
        prof_norm  = [v / max_prof * max_main for v in prof_vals]
        has_profit = any(v != 0 for v in prof_vals)

        right_labels = ""
        if has_profit:
            for frac in [0, 0.25, 0.5, 0.75, 1.0]:
                y   = _y(max_main * frac, max_main)
                val = max_prof * frac
                lbl = f"{val:.0f}" if val >= 10 else f"{val:.1f}"
                right_labels += f'<text x="{W+10}" y="{y+4}" text-anchor="start" font-size="11" fill="#f59e0b">{lbl}</text>'

        prof_svg = ""
        if has_profit:
            prof_svg = (
                f'<polyline points="{_points(prof_norm, max_main)}" fill="none" stroke="#f59e0b" stroke-width="2" stroke-linejoin="round" stroke-dasharray="5,3"/>'
                + _circles(prof_norm, max_main, "#f59e0b")
                + _val_labels(prof_vals, max_prof, "#f59e0b")
            )

        profit_display      = "flex" if has_profit else "none"
        profit_note_display = "block" if has_profit else "none"

        st.markdown(f"""
        <div class="card fadein">
            <div class="card-label">Динамика финансовых показателей ГИР БО (млн ₽)</div>
            <svg viewBox="0 0 880 240" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto;overflow:visible;">
                <g transform="translate(48,12)">
                    {gl2}{yl2}{right_labels}
                    <polyline points="{_points(rev_vals, max_main)}" fill="none" stroke="#2563eb" stroke-width="2.5" stroke-linejoin="round"/>
                    <polyline points="{_points(asset_vals, max_main)}" fill="none" stroke="#7c3aed" stroke-width="2.5" stroke-linejoin="round" stroke-dasharray="8,4"/>
                    {prof_svg}
                    {_circles(rev_vals,   max_main, "#2563eb")}
                    {_circles(asset_vals, max_main, "#7c3aed")}
                    {_val_labels(rev_vals, max_main, "#2563eb")}
                    {_labels_x(g_years)}
                </g>
            </svg>
            <div style="display:flex;gap:20px;margin-top:12px;flex-wrap:wrap;align-items:center;">
                <span style="font-size:13px;color:var(--text-dim);display:flex;align-items:center;gap:8px;"><span style="display:inline-block;width:26px;height:3px;background:#2563eb;border-radius:2px;"></span>Выручка</span>
                <span style="font-size:13px;color:var(--text-dim);display:flex;align-items:center;gap:8px;"><span style="display:inline-block;width:26px;height:3px;background:repeating-linear-gradient(90deg,#7c3aed 0,#7c3aed 8px,transparent 8px,transparent 12px);border-radius:2px;"></span>Активы</span>
                <span style="font-size:13px;color:var(--text-dim);display:{profit_display};align-items:center;gap:8px;"><span style="display:inline-block;width:26px;height:3px;background:repeating-linear-gradient(90deg,#f59e0b 0,#f59e0b 5px,transparent 5px,transparent 8px);border-radius:2px;"></span>Чистая прибыль (своя ось)</span>
            </div>
            <div style="font-size:12px;color:var(--text-mute);display:{profit_note_display};margin-top:6px;">
                * Чистая прибыль отображается в отдельном масштабе (правая ось)
            </div>
        </div>
        """, unsafe_allow_html=True)


# Рендер компонентов

def render_company(res):
    s_label, s_class = status_pill(res.get("status", ""))
    age    = res.get("company_age_years")
    kpp    = res.get("kpp")
    roa    = res.get("girbo_roa")
    eq_r   = res.get("girbo_equity_ratio")
    cr     = res.get("girbo_current_ratio")
    rev    = res.get("girbo_revenue")
    profit = res.get("girbo_net_profit")
    assets = res.get("girbo_assets")
    has_fin = any(v is not None for v in [roa, eq_r, cr, rev, profit, assets])

    st.markdown(f"""
    <div class="card fadein">
        <div class="card-label">Карточка эмитента</div>
        <div class="company-name">{res.get("company_name", "—")}</div>
        <div class="company-ids">ИНН: <b>{res.get("inn") or "—"}</b> &nbsp;·&nbsp; ОГРН: <b>{res.get("ogrn") or "—"}</b></div>
        <span class="status-pill {s_class}">{s_label}</span>
        <div class="info-grid">
            <div class="info-cell"><div class="info-cell-label">Регион</div><div class="info-cell-value">{res.get("region") or "—"}</div></div>
            <div class="info-cell"><div class="info-cell-label">ОКВЭД</div><div class="info-cell-value">{res.get("okved_main") or "—"}</div></div>
            <div class="info-cell"><div class="info-cell-label">Возраст компании</div><div class="info-cell-value">{f"{age} лет" if age else "—"}</div></div>
            <div class="info-cell"><div class="info-cell-label">Руководитель</div><div class="info-cell-value">{res.get("director_name") or "—"}</div></div>
            <div class="info-cell"><div class="info-cell-label">Должность</div><div class="info-cell-value">{res.get("director_post") or "—"}</div></div>
            <div class="info-cell"><div class="info-cell-label">КПП</div><div class="info-cell-value">{kpp or "—"}</div></div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    def _empty(v):
        return not v or str(v).strip() in ("—", "None", "")

    if _empty(res.get("region")) and _empty(res.get("okved_main")) and _empty(res.get("director_name")):
        st.markdown("""
        <div style="background:#fffbeb;border:1.5px solid #fde68a;border-radius:12px;
                    padding:14px 20px;color:#92400e;font-size:14px;margin-top:-10px;margin-bottom:16px;">
            ⚠️ <b>Данные из открытых источников недоступны</b> — компания не найдена в реестре DaData.
            Оценка выполнена на основе ограниченного набора признаков и может быть неточной.
        </div>
        """, unsafe_allow_html=True)

    if has_fin:
        girbo_period = res.get("girbo_period")
        period_str = f" · {str(girbo_period)[:4]} г." if girbo_period else ""
        st.markdown(f"""
        <div class="card fadein" style="margin-top:-10px;">
            <div class="card-label">Финансовые показатели (ГИР БО){period_str}</div>
            <div class="fin-grid">
                <div class="fin-cell"><div class="fin-cell-label">Выручка</div><div class="fin-cell-value">{fmt_money_thousands(rev)}</div></div>
                <div class="fin-cell"><div class="fin-cell-label">Чистая прибыль</div><div class="fin-cell-value">{fmt_money_thousands(profit)}</div></div>
                <div class="fin-cell"><div class="fin-cell-label">Активы</div><div class="fin-cell-value">{fmt_money_thousands(assets)}</div></div>
                <div class="fin-cell"><div class="fin-cell-label">ROA</div><div class="fin-cell-value">{fmt_pct(roa)}</div></div>
                <div class="fin-cell"><div class="fin-cell-label">Коэф. автономии</div><div class="fin-cell-value">{fmt_pct(eq_r)}</div></div>
                <div class="fin-cell"><div class="fin-cell-label">Текущая ликвидность</div><div class="fin-cell-value">{f"{float(cr):.2f}" if cr is not None else "—"}</div></div>
            </div>
        </div>
        """, unsafe_allow_html=True)

    pb_arrear  = res.get("pb_has_arrear")
    pb_offense = res.get("pb_has_offense")
    pb_taxpay  = res.get("pb_taxpaysum")
    pb_sschr   = res.get("pb_sschr")
    pb_revenue = res.get("pb_revenue")
    has_pb = any(v is not None for v in [pb_arrear, pb_offense, pb_taxpay, pb_sschr])

    if has_pb:
        arrear_html = (
            '<span style="color:var(--red);font-weight:700;">⚠️ Есть недоимки</span>'
            if pb_arrear else
            '<span style="color:var(--green);font-weight:700;">✅ Нет недоимок</span>'
        )
        offense_count = res.get("pb_offense_count", 0) or 0
        offense_html = (
            f'<span style="color:var(--red);font-weight:700;">⚠️ Есть ({int(offense_count)} факт.)</span>'
            if pb_offense else
            '<span style="color:var(--green);font-weight:700;">✅ Нет нарушений</span>'
        )
        sschr_str   = f"{int(pb_sschr)} чел." if pb_sschr is not None else "—"
        revenue_str = fmt_money(pb_revenue)
        taxpay_str  = fmt_money(pb_taxpay)

        st.markdown(f"""
        <div class="card fadein" style="margin-top:-10px;">
            <div class="card-label">Данные ФНС (Прозрачный бизнес)</div>
            <div class="fin-grid">
                <div class="fin-cell"><div class="fin-cell-label">Налоговые недоимки</div><div class="fin-cell-value">{arrear_html}</div></div>
                <div class="fin-cell"><div class="fin-cell-label">Правонарушения</div><div class="fin-cell-value">{offense_html}</div></div>
                <div class="fin-cell"><div class="fin-cell-label">Уплачено налогов</div><div class="fin-cell-value">{taxpay_str}</div></div>
                <div class="fin-cell"><div class="fin-cell-label">Среднесписочная численность</div><div class="fin-cell-value">{sschr_str}</div></div>
                <div class="fin-cell"><div class="fin-cell-label">Доходы (ФНС)</div><div class="fin-cell-value">{revenue_str}</div></div>
            </div>
        </div>
        """, unsafe_allow_html=True)


def render_risk(res, prefix="Результат оценки"):
    cat = res["risk_category"]
    pct = int(res["probability"] * 100)
    col, icon, label = risk_style(cat)
    bc = {"green": "#16a34a", "yellow": "#b45309", "orange": "#c2410c", "red": "#dc2626"}.get(cat, "#8faabf")
    st.markdown(f"""
    <div class="risk-block risk-{cat} fadein">
        <div class="risk-lbl">{prefix}</div>
        <div class="risk-title">{icon} {label}</div>
        <div class="risk-prob">{pct}%</div>
        <div class="risk-desc">Вероятность проблемной дебиторской задолженности</div>
        <div class="pbar-wrap"><div class="pbar-fill" style="width:{pct}%;background:{bc};"></div></div>
    </div>
    """, unsafe_allow_html=True)


def render_flags(res):
    age    = res.get("company_age_years")
    tenure = res.get("director_tenure_years")
    eq_r   = res.get("girbo_equity_ratio")
    cr     = res.get("girbo_current_ratio")
    profit = res.get("girbo_net_profit")

    factors = [
        (res.get("is_active") == 1,
         "Компания является действующей",
         "Компания не является действующей"),
        (not res.get("is_bankrupt"),
         "Признаков банкротства не обнаружено",
         "Компания в статусе банкротства"),
        (not res.get("fedresurs_has_active_case"),
         "Активных дел в реестре банкротств нет",
         "Обнаружено активное дело в реестре банкротств"),
        (bool(age and float(age) > 3),
         f"Компания работает более 3 лет ({age} лет)" if age else "Возраст компании не определён",
         f"Компания моложе 3 лет ({age} лет)" if age else "Компания моложе 3 лет"),
        (bool(tenure and float(tenure) >= 1),
         f"Руководитель работает более года ({tenure} лет)" if tenure else "Стаж руководителя не определён",
         f"Новый руководитель — стаж менее года ({tenure} лет)" if tenure else "Данные о руководителе недоступны"),
    ]

    if profit is not None:
        factors.append((
            float(profit) >= 0,
            f"Чистая прибыль положительная ({fmt_money_thousands(profit)})",
            f"Компания убыточна — чистый убыток {fmt_money_thousands(abs(float(profit)))}",
        ))
    if eq_r is not None:
        factors.append((
            float(eq_r) >= 0.1,
            f"Коэффициент автономии в норме ({fmt_pct(eq_r)})",
            f"Низкий коэффициент автономии — высокая зависимость от заёмных средств ({fmt_pct(eq_r)})",
        ))
    if cr is not None:
        factors.append((
            float(cr) >= 1.0,
            f"Текущая ликвидность удовлетворительная ({float(cr):.2f})",
            f"Недостаточная текущая ликвидность ({float(cr):.2f} < 1.0)",
        ))

    pb_arrear     = res.get("pb_has_arrear")
    pb_offense    = res.get("pb_has_offense")
    offense_count = res.get("pb_offense_count", 0) or 0

    if pb_arrear is not None:
        factors.append((
            pb_arrear == 0,
            "Налоговых недоимок не обнаружено",
            "Обнаружены налоговые недоимки — задолженность перед бюджетом",
        ))
    if pb_offense is not None:
        factors.append((
            pb_offense == 0,
            "Налоговых правонарушений не зафиксировано",
            f"Зафиксированы налоговые правонарушения ({int(offense_count)} факт.)",
        ))

    items_html = ""
    for ok, good, bad in factors:
        dot = "#16a34a" if ok else "#dc2626"
        txt = good if ok else bad
        clr = "var(--text)" if ok else "#dc2626"
        items_html += (
            f'<div class="flag-item">'
            f'<div class="flag-dot" style="background:{dot};"></div>'
            f'<span style="color:{clr};">{txt}</span>'
            f'</div>'
        )

    st.markdown(f"""
    <div class="card fadein">
        <div class="card-label">Факторы риска</div>
        {items_html}
    </div>
    """, unsafe_allow_html=True)


def render_search_results(results, key_prefix, target_key):
    if not results:
        return
    st.markdown('<div class="card"><div class="card-label">Результаты поиска</div>', unsafe_allow_html=True)
    for i, item in enumerate(results):
        c1, c2 = st.columns([3, 1])
        with c1:
            st.markdown(
                f'<div class="search-result"><div class="sr-name">{item["name"]}</div>'
                f'<div class="sr-meta">ИНН: {item["inn"]} · {item["address"][:65]}...</div></div>',
                unsafe_allow_html=True,
            )
        with c2:
            suffix = "2" if "2" in key_prefix else ""
            if st.button("Выбрать", key=f"{key_prefix}_{item['inn']}_{i}"):
                st.session_state[target_key] = item["inn"]
                st.session_state[f"search_results{suffix}"] = []
                st.rerun()
    st.markdown('</div>', unsafe_allow_html=True)


def do_predict(inn, ogrn, model_path, steps):
    from model.predict import predict_emitent
    ph = st.empty()
    with ph.container():
        st.markdown(
            '<div class="card" style="text-align:center;padding:60px;">'
            '<div class="spinner"></div>'
            '<div style="font-size:18px;font-weight:700;color:var(--text);">Собираем данные</div></div>',
            unsafe_allow_html=True,
        )
        pb  = st.progress(0)
        st2 = st.empty()
    result = None
    try:
        for i, step in enumerate(steps):
            st2.markdown(
                f'<div style="font-size:14px;color:var(--text-dim);text-align:center;margin-top:8px;">{step}</div>',
                unsafe_allow_html=True,
            )
            pb.progress((i + 1) * (80 // len(steps)))
            time.sleep(0.2)
        result = predict_emitent(inn=inn, ogrn=ogrn, model_path=model_path)
        pb.progress(100)
    except Exception as e:
        ph.empty()
        st.markdown(
            f'<div style="background:var(--red-bg);border:1.5px solid var(--red-bd);'
            f'border-radius:12px;padding:18px 22px;color:var(--red);font-size:16px;">⚠️ {e}</div>',
            unsafe_allow_html=True,
        )
        return None
    ph.empty()
    return result


# Шапка

st.markdown(f"""
<div class="app-header">
    <div class="header-left">
        <div class="header-icon">📊</div>
        <div>
            <div class="header-title">Система оценки эмитентов</div>
            <div class="header-sub">Предварительная оценка на основе открытых данных</div>
        </div>
    </div>
    <div class="header-right">
        <div class="header-user">
            <b>{user['full_name']}</b>
            <div class="header-role">{user['role_label']}</div>
        </div>
    </div>
</div>
""", unsafe_allow_html=True)

# Вкладки

tabs_config = []
if has_permission(user['role'], 'evaluate'):
    tabs_config.append("  Оценка эмитента  ")
if has_permission(user['role'], 'monitor'):
    tabs_config.append("  Мониторинг  ")
if has_permission(user['role'], 'history_own') or has_permission(user['role'], 'history_all'):
    tabs_config.append("  История  ")
tabs_config.append("  О системе  ")
tabs_config.append("  Профиль  ")
if has_permission(user['role'], 'admin_panel'):
    admin_tab_label = (
        "  Администрирование  🔴  " if pending_count > 0
        else "  Администрирование  "
    )
    tabs_config.append(admin_tab_label)

tabs    = st.tabs(tabs_config)
tab_map = {name.strip(): tab for name, tab in zip(tabs_config, tabs)}
admin_key = next((k for k in tab_map if "Администрирование" in k), None)

# Вкладка: Оценка эмитента

if "Оценка эмитента" in tab_map:
    with tab_map["Оценка эмитента"]:
        L, R = st.columns([1, 1.6], gap="large")
        with L:
            st.markdown('<div class="card"><div class="card-label">Поиск эмитента</div>', unsafe_allow_html=True)
            mode = st.selectbox("Способ поиска", ["По ИНН", "По ОГРН", "По названию"], key="mode1")
            if mode == "По ИНН":
                v_inn = st.text_input("ИНН", placeholder="Например: 7707049388", key="inn1",
                                      help="10 или 12 цифр")
                v_ogrn = v_name = None
            elif mode == "По ОГРН":
                v_ogrn = st.text_input("ОГРН", placeholder="Например: 1027700198767", key="ogrn1",
                                       help="13 цифр")
                v_inn = v_name = None
            else:
                v_name = st.text_input("Название компании", placeholder="Например: Ростелеком", key="name1")
                v_inn = v_ogrn = None
            btn1 = st.button("Найти и оценить", key="btn1")
            st.markdown('</div>', unsafe_allow_html=True)

        with R:
            if btn1 and mode == "По названию" and v_name:
                with st.spinner("Ищем..."):
                    st.session_state.search_results = search_by_name(v_name.strip())
                st.session_state.result = None
            render_search_results(st.session_state.search_results, "s1", "selected_inn")

            if btn1 and mode != "По названию":
                st.session_state.search_results = []
                from model.predict import validate_identifier
                err = None
                if mode == "По ИНН":
                    if not v_inn: err = "Введите ИНН"
                    else:
                        ok, msg = validate_identifier(v_inn.strip(), "inn")
                        if not ok: err = msg
                else:
                    if not v_ogrn: err = "Введите ОГРН"
                    else:
                        ok, msg = validate_identifier(v_ogrn.strip(), "ogrn")
                        if not ok: err = msg
                if err:
                    st.markdown(f'<div style="background:var(--red-bg);border:1.5px solid var(--red-bd);border-radius:12px;padding:16px 20px;color:var(--red);font-size:15px;">⚠️ {err}</div>', unsafe_allow_html=True)
                else:
                    res = do_predict(
                        v_inn.strip() if v_inn else None,
                        v_ogrn.strip() if v_ogrn else None,
                        MODEL_NEW_FILE,
                        ["Запрос к DaData...", "Федресурс...", "ЕГРЮЛ ФНС...", "ГИР БО...", "Применение модели..."]
                    )
                    if res:
                        st.session_state.result = res
                        save_to_history(res, "new_emitent")

            if st.session_state.selected_inn:
                res = do_predict(
                    st.session_state.selected_inn, None, MODEL_NEW_FILE,
                    ["Запрос к DaData...", "Федресурс...", "ЕГРЮЛ ФНС...", "ГИР БО...", "Применение модели..."]
                )
                st.session_state.selected_inn = None
                if res:
                    st.session_state.result = res
                    save_to_history(res, "new_emitent")

            res = st.session_state.result
            if res:
                render_company(res)
                def _empty(v):
                    return not v or str(v).strip() in ("—", "None", "")
                data_available = not (
                    _empty(res.get("region")) and
                    _empty(res.get("okved_main")) and
                    _empty(res.get("director_name"))
                )
                if data_available:
                    render_risk(res, "Оценка нового эмитента")
                    render_flags(res)
            else:
                st.markdown('<div class="card"><div class="empty-state"><div class="empty-icon">📊</div><div class="empty-title">Найдите эмитента</div><div class="empty-desc">Введите ИНН, ОГРН или название компании.<br>Система оценит вероятность проблемной задолженности.</div></div></div>', unsafe_allow_html=True)

# Вкладка: Мониторинг

if "Мониторинг" in tab_map:
    with tab_map["Мониторинг"]:
        L2, R2 = st.columns([1, 1.6], gap="large")
        with L2:
            st.markdown('<div class="card"><div class="card-label">Мониторинг эмитента</div>', unsafe_allow_html=True)
            mode2 = st.selectbox("Способ поиска", ["По ИНН", "По ОГРН", "По названию"], key="mode2")
            if mode2 == "По ИНН":
                v2_inn = st.text_input("ИНН", placeholder="Например: 7707049388", key="inn2", help="10 или 12 цифр")
                v2_ogrn = v2_name = None
            elif mode2 == "По ОГРН":
                v2_ogrn = st.text_input("ОГРН", placeholder="Например: 1027700198767", key="ogrn2", help="13 цифр")
                v2_inn = v2_name = None
            else:
                v2_name = st.text_input("Название компании", placeholder="Например: Ростелеком", key="name2")
                v2_inn = v2_ogrn = None
            st.markdown('</div>', unsafe_allow_html=True)

            st.markdown('<div class="card"><div class="card-label">Внутренние данные</div>', unsafe_allow_html=True)
            sold2     = st.number_input("Продано за период (₽)", min_value=0, value=0, step=10000, key="sold2")
            paid2     = st.number_input("Оплачено за период (₽)", min_value=0, value=0, step=10000, key="paid2")
            debt_end2 = st.number_input("Долг на конец периода (₽)", min_value=0, value=0, step=10000, key="dend2")
            debt_st2  = st.number_input("Долг на начало периода (₽)", min_value=0, value=0, step=10000, key="dst2")
            btn2 = st.button("Оценить (мониторинг)", key="btn2")
            st.markdown('</div>', unsafe_allow_html=True)

        with R2:
            if btn2 and mode2 == "По названию" and v2_name:
                with st.spinner("Ищем..."):
                    st.session_state.search_results2 = search_by_name(v2_name.strip())
            render_search_results(st.session_state.search_results2, "s2", "selected_inn2")

            if btn2 and mode2 != "По названию":
                st.session_state.search_results2 = []
                from model.predict import validate_identifier, predict_emitent_monitor
                err2 = None
                if mode2 == "По ИНН":
                    if not v2_inn: err2 = "Введите ИНН"
                    else:
                        ok, msg = validate_identifier(v2_inn.strip(), "inn")
                        if not ok: err2 = msg
                else:
                    if not v2_ogrn: err2 = "Введите ОГРН"
                    else:
                        ok, msg = validate_identifier(v2_ogrn.strip(), "ogrn")
                        if not ok: err2 = msg
                if err2:
                    st.markdown(f'<div style="background:var(--red-bg);border:1.5px solid var(--red-bd);border-radius:12px;padding:16px 20px;color:var(--red);font-size:15px;">⚠️ {err2}</div>', unsafe_allow_html=True)
                else:
                    ph2 = st.empty()
                    with ph2.container():
                        st.markdown('<div class="card" style="text-align:center;padding:60px;"><div class="spinner"></div><div style="font-size:18px;font-weight:700;color:var(--text);">Анализируем эмитента</div></div>', unsafe_allow_html=True)
                        pb2 = st.progress(0)
                    try:
                        pb2.progress(40)
                        res2 = predict_emitent_monitor(
                            inn=v2_inn.strip() if v2_inn else None,
                            ogrn=v2_ogrn.strip() if v2_ogrn else None,
                            internal_data={"sold": float(sold2), "paid": float(paid2),
                                           "debt_end": float(debt_end2), "debt_start": float(debt_st2)},
                            model_path=MODEL_MONITOR_FILE
                        )
                        pb2.progress(100)
                        ph2.empty()
                        st.session_state.monitor_result = res2
                        st.session_state.show_history   = False
                        save_to_history(res2, "monitoring")
                    except Exception as e:
                        ph2.empty()
                        st.markdown(f'<div style="background:var(--red-bg);border:1.5px solid var(--red-bd);border-radius:12px;padding:16px 20px;color:var(--red);font-size:15px;">⚠️ {e}</div>', unsafe_allow_html=True)

            if st.session_state.selected_inn2:
                from model.predict import predict_emitent_monitor
                ph2b = st.empty()
                with ph2b.container():
                    st.markdown('<div class="card" style="text-align:center;padding:60px;"><div class="spinner"></div></div>', unsafe_allow_html=True)
                    pb2b = st.progress(0)
                try:
                    pb2b.progress(40)
                    res2b = predict_emitent_monitor(
                        inn=st.session_state.selected_inn2, ogrn=None,
                        internal_data={"sold": float(sold2), "paid": float(paid2),
                                       "debt_end": float(debt_end2), "debt_start": float(debt_st2)},
                        model_path=MODEL_MONITOR_FILE
                    )
                    pb2b.progress(100)
                    ph2b.empty()
                    st.session_state.selected_inn2  = None
                    st.session_state.monitor_result = res2b
                    st.session_state.show_history   = False
                    save_to_history(res2b, "monitoring")
                except Exception as e:
                    ph2b.empty()
                    st.session_state.selected_inn2 = None
                    st.markdown(f'<div style="background:var(--red-bg);border:1.5px solid var(--red-bd);border-radius:12px;padding:16px 20px;color:var(--red);">⚠️ {e}</div>', unsafe_allow_html=True)

            res2 = st.session_state.monitor_result
            if res2:
                render_company(res2)
                def _empty2(v):
                    return not v or str(v).strip() in ("—", "None", "")
                data_available2 = not (
                    _empty2(res2.get("region")) and
                    _empty2(res2.get("okved_main")) and
                    _empty2(res2.get("director_name"))
                )
                if data_available2:
                    render_risk(res2, "Мониторинг — результат оценки")

                st.markdown('<div class="card fadein"><div class="card-label">Внутренние показатели</div>', unsafe_allow_html=True)
                debt_change = res2.get("debt_change", 0) or 0
                dc_color = "#dc2626" if float(debt_change) > 0 else "#16a34a"
                dc_sign  = "▲" if float(debt_change) > 0 else "▼"
                st.markdown(f"""<div class="metrics-grid">
                    <div class="metric-cell"><div class="metric-val">{fmt_money(res2.get("sold"))}</div><div class="metric-lbl">Продано за период</div></div>
                    <div class="metric-cell"><div class="metric-val">{fmt_money(res2.get("paid"))}</div><div class="metric-lbl">Оплачено за период</div></div>
                    <div class="metric-cell"><div class="metric-val">{fmt_money(res2.get("debt_end"))}</div><div class="metric-lbl">Долг на конец периода</div></div>
                    <div class="metric-cell"><div class="metric-val" style="color:{dc_color};">{dc_sign} {fmt_money(abs(float(debt_change)))}</div><div class="metric-lbl">Изменение долга</div></div>
                </div>""", unsafe_allow_html=True)
                st.markdown('</div>', unsafe_allow_html=True)

                render_flags(res2)

                history_label = "Скрыть историческую динамику" if st.session_state.get("show_history") else "Показать историческую динамику"
                if st.button(history_label, key="btn_history"):
                    st.session_state["show_history"] = not st.session_state.get("show_history", False)
                    st.rerun()

                if st.session_state.get("show_history") and res2.get("inn"):
                    render_history_charts(res2["inn"])
            else:
                st.markdown('<div class="card"><div class="empty-state"><div class="empty-icon">📈</div><div class="empty-title">Мониторинг действующего эмитента</div><div class="empty-desc">Введите ИНН или ОГРН и укажите внутренние данные об оборотах.<br>Модель использует полный набор признаков.</div></div></div>', unsafe_allow_html=True)

# Вкладка: История

if "История" in tab_map:
    with tab_map["История"]:
        role = user['role']

        st.markdown('<div class="card"><div class="card-label">История запросов</div></div>', unsafe_allow_html=True)

        fc1, fc2, fc3 = st.columns([2, 2, 1])
        with fc1:
            filter_name = st.text_input("Поиск по компании", placeholder="Введите название...", key="hist_filter_name")
        with fc2:
            if role in ('manager', 'admin'):
                filter_analyst = st.text_input("Поиск по аналитику", placeholder="Введите имя...", key="hist_filter_analyst")
            else:
                filter_analyst = ""
        with fc3:
            if role == 'manager':
                show_all = st.checkbox("Все аналитики", value=True, key="hist_show_all")
                own_only     = not show_all
                analyst_only = show_all
            elif role == 'admin':
                show_all = st.checkbox("Все пользователи", value=True, key="hist_show_all")
                own_only     = not show_all
                analyst_only = False
            else:
                own_only     = True
                analyst_only = False

        history = load_history(own_only=own_only, analyst_only=analyst_only)

        if filter_name:
            history = [h for h in history if filter_name.lower() in (h[0] or "").lower()]
        if filter_analyst:
            history = [h for h in history if filter_analyst.lower() in (h[7] or "").lower()]

        st.markdown(f'<div style="font-size:13px;color:var(--text-mute);margin-bottom:12px;">Найдено записей: {len(history)}</div>', unsafe_allow_html=True)

        if not history:
            st.markdown('<div style="text-align:center;padding:40px 0;color:var(--text-mute);font-size:16px;">Записи не найдены</div>', unsafe_allow_html=True)
        else:
            for h in history:
                company_name, inn, risk_label, risk_category, probability, model_type, created_at, analyst_name = h
                col, _, label = risk_style(risk_category)
                model_label = {"new_emitent": "Новый эмитент", "monitoring": "Мониторинг"}.get(model_type, model_type)
                badge = f'<span class="model-badge">{model_label}</span>'
                ts = created_at.strftime("%d.%m.%Y %H:%M") if created_at else "—"
                st.markdown(f"""<div class="hist-row">
                    <div><div class="hist-name">{company_name}{badge}</div><div class="hist-inn">ИНН: {inn or "—"}</div></div>
                    <div class="hist-risk"><div class="hist-risk-label" style="color:{col};">{label}</div><div class="hist-risk-pct">{int(probability * 100)}%</div></div>
                    <div class="hist-analyst">{analyst_name or "—"}</div>
                    <div class="hist-time">{ts}</div>
                </div>""", unsafe_allow_html=True)

        st.markdown('</div>', unsafe_allow_html=True)

# Вкладка: О системе

if "О системе" in tab_map:
    with tab_map["О системе"]:
        c1, c2 = st.columns(2, gap="large")
        with c1:
            st.markdown("""<div class="card">
                <div class="card-label">О системе</div>
                <div style="font-size:15px;color:var(--text-dim);line-height:1.8;margin-bottom:22px;">
                    Прототип информационной системы предварительной оценки эмитентов ценных бумаг.
                    Система автоматически собирает данные из открытых источников и применяет модели
                    машинного обучения для оценки вероятности возникновения проблемной дебиторской задолженности.
                </div>
                <div class="card-label">Источники данных</div>
                <div class="src-row"><div class="src-dot"></div><div><div class="src-name">DaData (ЕГРЮЛ)</div><div class="src-desc">Статус, ОКВЭД, регион, руководитель, ОПФ, возраст компании</div></div></div>
                <div class="src-row"><div class="src-dot"></div><div><div class="src-name">Федресурс</div><div class="src-desc">Процедуры банкротства и ликвидации, активные дела</div></div></div>
                <div class="src-row"><div class="src-dot"></div><div><div class="src-name">ЕГРЮЛ ФНС</div><div class="src-desc">КПП, дата регистрации, регион, тип юрлица</div></div></div>
                <div class="src-row"><div class="src-dot"></div><div><div class="src-name">ГИР БО (bo.nalog.gov.ru)</div><div class="src-desc">Бухгалтерская отчётность: выручка, прибыль, активы, ROA, ликвидность</div></div></div>
                <div class="src-row"><div class="src-dot"></div><div><div class="src-name">Открытые данные ФНС</div><div class="src-desc">Налоговые недоимки, правонарушения, уплаченные налоги, численность сотрудников, доходы и расходы</div></div></div>
            </div>
            <div class="card">
                <div class="card-label">Две модели оценки</div>
                <div class="src-row"><div class="src-dot"></div><div><div class="src-name">Новый эмитент</div><div class="src-desc">Внешние признаки + ГИР БО + данные ФНС + динамические и отраслевые показатели. LightGBM, AUC = 0.8776, 74 признака</div></div></div>
                <div class="src-row"><div class="src-dot"></div><div><div class="src-name">Мониторинг</div><div class="src-desc">Все признаки включая внутренние данные оборотов и данные ФНС. LightGBM, AUC = 0.9989, 81 признак</div></div></div>
            </div>""", unsafe_allow_html=True)
        with c2:
            st.markdown("""<div class="card">
                <div class="card-label">Методология</div>
                <div class="about-step"><div class="step-num">1</div><div><div class="step-title">Сбор данных</div><div class="step-desc">По ИНН, ОГРН или названию запрашиваются сведения из открытых источников в реальном времени</div></div></div>
                <div class="about-step"><div class="step-num">2</div><div><div class="step-title">Формирование признаков</div><div class="step-desc">Извлекаются числовые и категориальные признаки: статус, возраст, ОКВЭД, КПП, банкротства, финансовые коэффициенты, динамика и отраслевые отклонения</div></div></div>
                <div class="about-step"><div class="step-num">3</div><div><div class="step-title">Предсказание модели</div><div class="step-desc">Модель оценивает вероятность проблемной задолженности (долг старше 90 дней / оплата &gt; 5%)</div></div></div>
                <div class="about-step"><div class="step-num">4</div><div><div class="step-title">Категория риска</div><div class="step-desc">
                    <span style="color:#16a34a;font-weight:700;">● Низкий</span> &lt;35% &nbsp;
                    <span style="color:#b45309;font-weight:700;">● Средний</span> 35–55% &nbsp;
                    <span style="color:#c2410c;font-weight:700;">● Повышенный</span> 55–70% &nbsp;
                    <span style="color:#dc2626;font-weight:700;">● Высокий</span> &gt;70%
                </div></div></div>
            </div>""", unsafe_allow_html=True)

# Вкладка: Профиль

if "Профиль" in tab_map:
    with tab_map["Профиль"]:
        c1, c2 = st.columns(2, gap="large")
        with c1:
            st.markdown(f"""
            <div class="card">
                <div class="card-label">Моя учётная запись</div>
                <div class="info-grid">
                    <div class="info-cell"><div class="info-cell-label">Полное имя</div><div class="info-cell-value">{user['full_name']}</div></div>
                    <div class="info-cell"><div class="info-cell-label">Логин</div><div class="info-cell-value">@{user['username']}</div></div>
                    <div class="info-cell"><div class="info-cell-label">Роль</div><div class="info-cell-value">{user['role_label']}</div></div>
                </div>
            </div>
            """, unsafe_allow_html=True)

            if st.button("Выйти из системы", key="logout_profile", use_container_width=True):
                logout()

        with c2:
            st.markdown('<div class="card"><div class="card-label">Сменить пароль</div>', unsafe_allow_html=True)
            with st.form("change_password_form"):
                old_password  = st.text_input("Текущий пароль", type="password", placeholder="Введите текущий пароль")
                new_password  = st.text_input("Новый пароль", type="password", placeholder="Не менее 6 символов")
                new_password2 = st.text_input("Повторите новый пароль", type="password", placeholder="Повторите новый пароль")
                submitted = st.form_submit_button("Сменить пароль", use_container_width=True)
                if submitted:
                    if not old_password or not new_password or not new_password2:
                        st.error("Заполните все поля")
                    elif len(new_password) < 6:
                        st.error("Новый пароль должен содержать не менее 6 символов")
                    elif new_password != new_password2:
                        st.error("Новые пароли не совпадают")
                    else:
                        check = verify_password(user['username'], old_password)
                        if not check or isinstance(check, str):
                            st.error("Текущий пароль введён неверно")
                        else:
                            change_password(user['id'], new_password)
                            st.success("✅ Пароль успешно изменён")
            st.markdown('</div>', unsafe_allow_html=True)

# Вкладка: Администрирование

if admin_key and admin_key in tab_map:
    with tab_map[admin_key]:

        pending = get_pending_users()
        if pending:
            st.markdown(f'<div class="card"><div class="card-label">Заявки на регистрацию <span style="background:#dc2626;color:#fff;border-radius:20px;padding:2px 10px;font-size:11px;margin-left:8px;">{len(pending)}</span></div>', unsafe_allow_html=True)
            for p in pending:
                uid, uname, full_name, requested_role, created_at = p
                ts = created_at.strftime("%d.%m.%Y %H:%M") if created_at else "—"
                ca, cb, cc = st.columns([3, 1, 1])
                with ca:
                    req_label = ROLES.get(requested_role, requested_role or "—")
                    st.markdown(f'<div style="padding:8px 0;"><b>{full_name}</b><br><span style="font-size:13px;color:var(--text-mute);">@{uname} · {ts}</span><br><span style="font-size:12px;color:var(--accent);">Запрошена роль: {req_label}</span></div>', unsafe_allow_html=True)
                with cb:
                    role_choice = st.selectbox(
                        "Назначить роль", options=list(ROLES.keys()),
                        format_func=lambda x: ROLES[x],
                        index=list(ROLES.keys()).index(requested_role) if requested_role in ROLES else 2,
                        key=f"role_{uid}"
                    )
                with cc:
                    st.markdown('<div style="height:28px;"></div>', unsafe_allow_html=True)
                    col_approve, col_reject = st.columns(2)
                    with col_approve:
                        if st.button("✓", key=f"approve_{uid}", help="Одобрить"):
                            approve_user(uid, role_choice)
                            st.success(f"{full_name} активирован как {ROLES[role_choice]}")
                            st.rerun()
                    with col_reject:
                        if st.button("✗", key=f"reject_{uid}", help="Отклонить"):
                            reject_user(uid)
                            st.warning(f"Заявка {full_name} отклонена")
                            st.rerun()
            st.markdown('</div>', unsafe_allow_html=True)

        st.markdown('<div class="card"><div class="card-label">Пользователи системы</div>', unsafe_allow_html=True)
        users_list = get_all_users()
        role_badge_map = {"admin": "role-admin", "manager": "role-manager", "analyst": "role-analyst"}

        for u in users_list:
            uid, uname, full_name, role, is_active, created_at = u
            status_txt   = "Активен" if is_active else "Отключён"
            status_color = "var(--green)" if is_active else "var(--red)"
            badge_class  = role_badge_map.get(role, "role-analyst")
            role_label   = ROLES.get(role, role)
            ts = created_at.strftime("%d.%m.%Y") if created_at else "—"

            ca, cb, cc, cd, ce = st.columns([3, 2, 1, 1, 1])
            with ca:
                st.markdown(f"""
                <div style="padding:10px 0;">
                    <b>{full_name}</b>
                    <span class="role-badge {badge_class}" style="margin-left:8px;">{role_label}</span><br>
                    <span style="font-size:13px;color:var(--text-mute);">@{uname} · {ts}</span><br>
                    <span style="font-size:12px;color:{status_color};font-weight:600;">{status_txt}</span>
                </div>
                """, unsafe_allow_html=True)
            with cb:
                if uid != user['id']:
                    current_idx = list(ROLES.keys()).index(role) if role in ROLES else 2
                    new_role_choice = st.selectbox(
                        "Роль", options=list(ROLES.keys()), format_func=lambda x: ROLES[x],
                        index=current_idx,
                        key=f"change_role_{uid}", label_visibility="collapsed"
                    )
                    role_changed = new_role_choice != role
                else:
                    new_role_choice = role
                    role_changed = False
                    st.markdown(f'<div style="padding:14px 0;font-size:14px;color:var(--text-mute);">{role_label}</div>', unsafe_allow_html=True)
            with cc:
                if uid != user['id']:
                    btn_style = (
                        "background:var(--accent)!important;color:#fff!important;"
                        if role_changed else
                        "background:#d1dce8!important;color:#8faabf!important;cursor:default!important;box-shadow:none!important;"
                    )
                    st.markdown(f'<style>#btn_role_{uid} button{{' + btn_style + '}</style>', unsafe_allow_html=True)
                    if st.button("Сменить роль", key=f"set_role_{uid}", use_container_width=True, disabled=not role_changed):
                        with get_session() as s:
                            s.execute(text('UPDATE users SET role=:r WHERE id=:id'), {'r': new_role_choice, 'id': uid})
                            s.commit()
                        st.success(f"Роль {full_name} изменена на {ROLES[new_role_choice]}")
                        st.rerun()
            with cd:
                if uid != user['id']:
                    btn_label = "Отключить" if is_active else "Включить"
                    if st.button(btn_label, key=f"toggle_{uid}", use_container_width=True):
                        with get_session() as s:
                            s.execute(text('UPDATE users SET is_active=:v WHERE id=:id'), {'v': not is_active, 'id': uid})
                            s.commit()
                        st.rerun()
            with ce:
                if uid != user['id']:
                    if st.button("🗑", key=f"del_{uid}", use_container_width=True, help="Удалить пользователя"):
                        st.session_state[f"confirm_delete_{uid}"] = True
                        st.rerun()

            if st.session_state.get(f"confirm_delete_{uid}"):
                st.warning(f"⚠️ Удалить пользователя **{full_name}** (@{uname})? Это действие необратимо.")
                c_yes, c_no, _ = st.columns([1, 1, 4])
                with c_yes:
                    if st.button("Да, удалить", key=f"confirm_yes_{uid}", type="primary"):
                        with get_session() as s:
                            s.execute(text('DELETE FROM users WHERE id=:id'), {'id': uid})
                            s.commit()
                        st.session_state.pop(f"confirm_delete_{uid}", None)
                        st.success(f"Пользователь {full_name} удалён")
                        st.rerun()
                with c_no:
                    if st.button("Отмена", key=f"confirm_no_{uid}"):
                        st.session_state.pop(f"confirm_delete_{uid}", None)
                        st.rerun()

            st.markdown('<hr style="border:none;border-top:1px solid var(--border);margin:0;">', unsafe_allow_html=True)

        st.markdown('</div>', unsafe_allow_html=True)

        st.markdown('<div class="card"><div class="card-label">Добавить пользователя вручную</div>', unsafe_allow_html=True)
        with st.form("add_user_form"):
            col1, col2 = st.columns(2)
            with col1:
                new_username  = st.text_input("Логин")
                new_full_name = st.text_input("Полное имя")
            with col2:
                new_password = st.text_input("Пароль", type="password")
                new_role     = st.selectbox("Роль", options=list(ROLES.keys()), format_func=lambda x: ROLES[x])
            submitted = st.form_submit_button("Создать пользователя", use_container_width=True)
            if submitted:
                if not new_username or not new_password or not new_full_name:
                    st.error("Заполните все поля")
                else:
                    ok = create_user(new_username, new_password, new_full_name, new_role)
                    if ok:
                        st.success(f"Пользователь @{new_username} создан")
                        st.rerun()
                    else:
                        st.error("Ошибка — возможно, логин уже занят")
        st.markdown('</div>', unsafe_allow_html=True)