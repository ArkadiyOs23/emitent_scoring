"""
Модуль авторизации и управления пользователями.
Файл: auth/auth.py
"""

import bcrypt
import streamlit as st
from sqlalchemy import text
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from db.connection import get_session

ROLES = {
    'admin':    'Администратор',
    'manager':  'Руководитель',
    'analyst':  'Аналитик',
}

ROLE_PERMISSIONS = {
    'admin':   ['evaluate', 'monitor', 'history_all', 'history_own', 'admin_panel'],
    'manager': ['monitor', 'history_all'],
    'analyst': ['evaluate', 'monitor', 'history_own'],
}


def has_permission(role: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, [])


def verify_password(username: str, password: str):
    with get_session() as s:
        q = text("""
            SELECT id, username, password_hash, full_name, role, is_active, status
            FROM users WHERE username = :u
        """)
        row = s.execute(q, {'u': username}).fetchone()

    if row is None:
        return None

    user_id, uname, pw_hash, full_name, role, is_active, status = row

    if status == 'pending':
        return 'pending'
    if status == 'rejected':
        return 'rejected'
    if not is_active:
        return None

    if bcrypt.checkpw(password.encode('utf-8'), pw_hash.encode('utf-8')):
        return {
            'id': user_id,
            'username': uname,
            'full_name': full_name,
            'role': role,
            'role_label': ROLES.get(role, role),
        }
    return None


def register_user(username: str, password: str, full_name: str, requested_role: str = 'analyst') -> tuple:
    if len(password) < 6:
        return False, 'Пароль должен содержать не менее 6 символов'
    try:
        pw_hash = bcrypt.hashpw(
            password.encode('utf-8'), bcrypt.gensalt()
        ).decode('utf-8')
        with get_session() as s:
            exists = s.execute(
                text('SELECT id FROM users WHERE username = :u'),
                {'u': username}
            ).fetchone()
            if exists:
                return False, 'Пользователь с таким логином уже существует'
            q = text("""
                INSERT INTO users (username, password_hash, full_name, role, is_active, status, requested_role)
                VALUES (:u, :h, :f, 'analyst', false, 'pending', :rr)
            """)
            s.execute(q, {'u': username, 'h': pw_hash, 'f': full_name, 'rr': requested_role})
            s.commit()
        return True, None
    except Exception as e:
        return False, str(e)


def create_user(username: str, password: str, full_name: str, role: str) -> bool:
    try:
        pw_hash = bcrypt.hashpw(
            password.encode('utf-8'), bcrypt.gensalt()
        ).decode('utf-8')
        with get_session() as s:
            q = text("""
                INSERT INTO users (username, password_hash, full_name, role, is_active, status)
                VALUES (:u, :h, :f, :r, true, NULL)
            """)
            s.execute(q, {'u': username, 'h': pw_hash, 'f': full_name, 'r': role})
            s.commit()
        return True
    except Exception:
        return False


def get_all_users():
    with get_session() as s:
        q = text("""
            SELECT id, username, full_name, role, is_active, created_at
            FROM users
            WHERE status IS NULL
            ORDER BY id
        """)
        return s.execute(q).fetchall()


def get_pending_users():
    with get_session() as s:
        q = text("""
            SELECT id, username, full_name, requested_role, created_at
            FROM users
            WHERE status = 'pending'
            ORDER BY created_at
        """)
        return s.execute(q).fetchall()


def approve_user(user_id: int, role: str):
    with get_session() as s:
        s.execute(text("""
            UPDATE users
            SET is_active = true, status = NULL, role = :role
            WHERE id = :id
        """), {'id': user_id, 'role': role})
        s.commit()


def reject_user(user_id: int):
    with get_session() as s:
        s.execute(text("""
            UPDATE users SET status = 'rejected' WHERE id = :id
        """), {'id': user_id})
        s.commit()


def deactivate_user(user_id: int):
    with get_session() as s:
        s.execute(text('UPDATE users SET is_active=false WHERE id=:id'), {'id': user_id})
        s.commit()


def change_password(user_id: int, new_password: str):
    pw_hash = bcrypt.hashpw(new_password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    with get_session() as s:
        s.execute(text('UPDATE users SET password_hash=:h WHERE id=:id'), {'h': pw_hash, 'id': user_id})
        s.commit()


def show_login_screen():
    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Geologica:wght@300;400;500;600;700;800&display=swap');
    [data-testid="stAppViewContainer"] {
        background: #f0f4f8 !important;
        font-family: 'Geologica', sans-serif !important;
    }
    .block-container { padding: 2rem 1rem 1rem !important; max-width: 100% !important; }
    [data-testid="stHeader"], [data-testid="stToolbar"], #MainMenu, footer { display: none !important; }

    .auth-wrap {
        max-width: 480px;
        margin: 60px auto 0;
        padding: 0 16px;
    }
    .auth-header {
        text-align: center;
        padding: 0 0 32px;
    }
    .auth-icon {
        width: 64px; height: 64px;
        background: linear-gradient(135deg, #1e3a6e 0%, #2563eb 100%);
        border-radius: 18px;
        display: flex; align-items: center; justify-content: center;
        font-size: 30px;
        margin: 0 auto 16px;
        box-shadow: 0 4px 20px rgba(37,99,235,0.3);
    }
    .auth-title {
        font-size: 26px; font-weight: 800;
        color: #1a2540; margin-bottom: 4px;
        letter-spacing: -0.3px;
    }
    .auth-card {
        background: #ffffff;
        border-radius: 20px;
        padding: 32px;
        box-shadow: 0 4px 24px rgba(0,0,0,0.08), 0 1px 4px rgba(0,0,0,0.04);
        border: 1px solid #e2eaf4;
    }
    .auth-tabs {
        display: flex; gap: 8px;
        background: #f0f4f8;
        border-radius: 12px;
        padding: 4px;
        margin-bottom: 24px;
    }
    .auth-tab {
        flex: 1; text-align: center;
        padding: 10px 0;
        border-radius: 9px;
        font-size: 15px; font-weight: 600;
        cursor: pointer;
        transition: all 0.15s;
        color: #4a6080;
        border: none; background: transparent;
    }
    .auth-tab.active {
        background: #2563eb;
        color: #fff;
        box-shadow: 0 2px 8px rgba(37,99,235,0.25);
    }
    .auth-label {
        font-size: 14px; font-weight: 600;
        color: #4a6080; margin-bottom: 6px;
        display: block;
    }
    .auth-input {
        width: 100%;
        padding: 12px 16px;
        border: 1.5px solid #d1dce8;
        border-radius: 10px;
        font-size: 16px;
        font-family: 'Geologica', sans-serif;
        color: #1a2540;
        background: #ffffff;
        outline: none;
        transition: all 0.15s;
        margin-bottom: 16px;
        box-sizing: border-box;
    }
    .auth-input:focus {
        border-color: #2563eb;
        box-shadow: 0 0 0 3px rgba(37,99,235,0.12);
    }
    .auth-input::placeholder { color: #8faabf; }
    .auth-btn {
        width: 100%;
        padding: 14px;
        background: #2563eb;
        color: #fff;
        border: none;
        border-radius: 10px;
        font-size: 16px; font-weight: 700;
        font-family: 'Geologica', sans-serif;
        cursor: pointer;
        margin-top: 8px;
        box-shadow: 0 2px 10px rgba(37,99,235,0.3);
        transition: all 0.15s;
    }
    .auth-btn:hover { background: #1d4ed8; transform: translateY(-1px); }
    .auth-divider { height: 1px; background: #e8eef5; margin: 20px 0; }

    /* Streamlit form elements внутри auth */
    [data-testid="stTextInput"] > div > div {
        background: #ffffff !important;
        border: 1.5px solid #d1dce8 !important;
        border-radius: 10px !important;
    }
    [data-testid="stTextInput"] > div > div:focus-within {
        border-color: #2563eb !important;
        box-shadow: 0 0 0 3px rgba(37,99,235,0.12) !important;
    }
    [data-testid="stTextInput"] input {
        background: #ffffff !important;
        color: #1a2540 !important;
        font-size: 16px !important;
    }
    [data-testid="stSelectbox"] > div > div {
        background: #ffffff !important;
        border: 1.5px solid #d1dce8 !important;
        border-radius: 10px !important;
    }
    [data-testid="stButton"] > button {
        background: #2563eb !important;
        color: #fff !important;
        border: none !important;
        border-radius: 10px !important;
        font-size: 16px !important;
        font-weight: 700 !important;
        padding: 14px 0 !important;
        box-shadow: 0 2px 10px rgba(37,99,235,0.3) !important;
        margin-top: 8px !important;
    }
    [data-testid="stButton"] > button:hover {
        background: #1d4ed8 !important;
        transform: translateY(-1px) !important;
    }
    /* Кнопка-вкладка неактивная */
    [data-testid="stButton"] > button[kind="secondary"] {
        background: transparent !important;
        color: #4a6080 !important;
        box-shadow: none !important;
        border: 1.5px solid #d1dce8 !important;
    }
    </style>

    <div class="auth-wrap">
        <div class="auth-header">
            <div class="auth-icon">📊</div>
            <div class="auth-title">Система оценки эмитентов</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    _, center, _ = st.columns([1, 2, 1])

    with center:
        tab = st.session_state.get('auth_tab', 'login')

        c1, c2 = st.columns(2)
        with c1:
            if st.button('Вход', key='tab_login', use_container_width=True,
                         type='primary' if tab == 'login' else 'secondary'):
                st.session_state['auth_tab'] = 'login'
                st.rerun()
        with c2:
            if st.button('Регистрация', key='tab_register', use_container_width=True,
                         type='primary' if tab == 'register' else 'secondary'):
                st.session_state['auth_tab'] = 'register'
                st.rerun()

        st.markdown('<div style="height:8px;"></div>', unsafe_allow_html=True)

        if tab == 'login':
            _show_login_form()
        else:
            _show_register_form()


def _show_login_form():
    with st.form('login_form'):
        username = st.text_input('Логин', placeholder='Введите логин')
        password = st.text_input('Пароль', type='password', placeholder='Введите пароль')
        submitted = st.form_submit_button('Войти', use_container_width=True)

    if submitted:
        if not username or not password:
            st.error('Введите логин и пароль')
            return

        result = verify_password(username, password)

        if result == 'pending':
            st.warning('⏳ Ваша заявка ожидает одобрения администратора.')
        elif result == 'rejected':
            st.error('❌ Ваша заявка была отклонена. Обратитесь к администратору.')
        elif result is None:
            st.error('Неверный логин или пароль')
        else:
            st.session_state['user'] = result
            st.session_state['authenticated'] = True
            st.rerun()


def _show_register_form():
    with st.form('register_form'):
        full_name = st.text_input('Полное имя', placeholder='Иванов Иван Иванович')
        username  = st.text_input('Логин', placeholder='Придумайте логин')
        requested_role = st.selectbox(
            'Запрашиваемая роль',
            options=['analyst', 'manager'],
            format_func=lambda x: ROLES[x]
        )
        password  = st.text_input('Пароль', type='password', placeholder='Не менее 6 символов')
        password2 = st.text_input('Повторите пароль', type='password', placeholder='Повторите пароль')
        submitted = st.form_submit_button('Отправить заявку', use_container_width=True)

    if submitted:
        if not full_name or not username or not password or not password2:
            st.error('Заполните все поля')
            return
        if password != password2:
            st.error('Пароли не совпадают')
            return

        ok, err = register_user(username, password, full_name, requested_role)
        if ok:
            st.success('✅ Заявка отправлена. Администратор рассмотрит её и активирует учётную запись.')
            st.session_state['auth_tab'] = 'login'
        else:
            st.error(err)


def get_current_user():
    return st.session_state.get('user')


def logout():
    for key in ['user', 'authenticated', 'result', 'monitor_result',
                'search_results', 'selected_inn',
                'search_results2', 'selected_inn2']:
        st.session_state.pop(key, None)
    st.rerun()


def require_auth():
    if not st.session_state.get('authenticated'):
        show_login_screen()
        st.stop()
    return st.session_state.get('user')