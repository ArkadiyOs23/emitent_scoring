"""
Модуль подключения к PostgreSQL.

Использует SQLAlchemy + psycopg2.
Все параметры подключения берутся из config.py.

Использование:
    from db.connection import get_engine, get_session, test_connection
    engine = get_engine()
    with get_session() as session:
        session.execute(...)
"""

from contextlib import contextmanager
from pathlib import Path
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import DB_URL

# Engine

_engine = None


def get_engine():
    """Возвращает SQLAlchemy engine. Создаёт при первом вызове."""
    global _engine
    if _engine is None:
        _engine = create_engine(
            DB_URL,
            pool_size=5,
            max_overflow=10,
            pool_pre_ping=True,
            echo=False,
        )
    return _engine


# Session

def get_session_factory():
    return sessionmaker(bind=get_engine(), autocommit=False, autoflush=False)


@contextmanager
def get_session():
    factory = get_session_factory()
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


# Утилиты

def test_connection() -> bool:
    """Проверяет подключение к БД. Возвращает True если успешно."""
    try:
        with get_engine().connect() as conn:
            result = conn.execute(text("SELECT version()"))
            version = result.scalar()
            print(f"PostgreSQL подключён: {version}")
            return True
    except Exception as e:
        print(f"Ошибка подключения: {e}")
        return False


def init_schema(schema_path: Path = None):
    """Создаёт таблицы по schema.sql если они не существуют."""
    if schema_path is None:
        schema_path = Path(__file__).parent / "schema.sql"

    if not schema_path.exists():
        raise FileNotFoundError(f"Файл схемы не найден: {schema_path}")

    sql = schema_path.read_text(encoding="utf-8")

    with get_engine().connect() as conn:
        statements = [s.strip() for s in sql.split(";") if s.strip()]
        for stmt in statements:
            conn.execute(text(stmt))
        conn.commit()

    print(f"Схема БД применена: {schema_path}")


# Точка входа

if __name__ == "__main__":
    print("Проверка подключения к PostgreSQL...")
    if test_connection():
        print("\nИнициализация схемы...")
        init_schema()
        print("Готово.")