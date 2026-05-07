"""
Модуль логирования ETL-операций.
Файл: etl/etl_logger.py
"""

import time
from contextlib import contextmanager
from sqlalchemy import text
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from db.connection import get_session


def log_success(source: str, inn: str, duration_ms: int):
    _write(source, inn, 'success', None, duration_ms)


def log_error(source: str, inn: str, error: str, duration_ms: int = None):
    _write(source, inn, 'error', str(error)[:500], duration_ms)


def log_not_found(source: str, inn: str, duration_ms: int = None):
    _write(source, inn, 'not_found', None, duration_ms)


def log_timeout(source: str, inn: str, duration_ms: int = None):
    _write(source, inn, 'timeout', None, duration_ms)


def log_skipped(source: str, inn: str):
    _write(source, inn, 'skipped', None, None)


def _write(source, inn, status, error, duration_ms):
    try:
        with get_session() as s:
            s.execute(text("""
                INSERT INTO etl_log (source, inn, status, error, duration_ms)
                VALUES (:source, :inn, :status, :error, :duration_ms)
            """), {
                'source': source, 'inn': str(inn), 'status': status,
                'error': error, 'duration_ms': duration_ms,
            })
            s.commit()
    except Exception:
        pass


@contextmanager
def timer():
    """Контекстный менеджер для замера времени в мс."""
    class _T:
        elapsed_ms = None
    t = _T()
    start = time.monotonic()
    try:
        yield t
    finally:
        t.elapsed_ms = int((time.monotonic() - start) * 1000)


def get_etl_stats(source: str = None) -> dict:
    try:
        with get_session() as s:
            if source:
                q = text("""
                    SELECT status, COUNT(*) as cnt, AVG(duration_ms) as avg_ms
                    FROM etl_log WHERE source = :source
                    GROUP BY status ORDER BY cnt DESC
                """)
                rows = s.execute(q, {'source': source}).fetchall()
                result = {}
                for status, cnt, avg_ms in rows:
                    result[status] = {'count': cnt, 'avg_ms': round(avg_ms) if avg_ms else None}
            else:
                q = text("""
                    SELECT source, status, COUNT(*) as cnt, AVG(duration_ms) as avg_ms
                    FROM etl_log GROUP BY source, status ORDER BY source, cnt DESC
                """)
                rows = s.execute(q).fetchall()
                result = {}
                for src, status, cnt, avg_ms in rows:
                    if src not in result:
                        result[src] = {}
                    result[src][status] = {'count': cnt, 'avg_ms': round(avg_ms) if avg_ms else None}
        return result
    except Exception as e:
        return {'error': str(e)}


def get_failed_inns(source: str, limit: int = 100) -> list:
    """Возвращает ИНН с ошибками для повторной обработки."""
    try:
        with get_session() as s:
            q = text("""
                SELECT DISTINCT inn FROM etl_log
                WHERE source = :source AND status IN ('error', 'timeout')
                  AND inn NOT IN (
                      SELECT inn FROM etl_log
                      WHERE source = :source AND status = 'success'
                  )
                ORDER BY inn LIMIT :limit
            """)
            rows = s.execute(q, {'source': source, 'limit': limit}).fetchall()
        return [r[0] for r in rows]
    except Exception:
        return []


def print_stats(source: str = None):
    """Выводит статистику в консоль."""
    stats = get_etl_stats(source)
    if 'error' in stats:
        print(f'Ошибка: {stats["error"]}')
        return

    icons = {'success': '✅', 'error': '❌', 'timeout': '⏱', 'not_found': '🔍', 'skipped': '⏭'}

    if source:
        print(f'\n📊 Статистика ETL — {source}:')
        total = sum(v['count'] for v in stats.values())
        for status, data in stats.items():
            pct = round(data['count'] / total * 100) if total else 0
            avg = f"{data['avg_ms']} мс" if data['avg_ms'] else '—'
            print(f'  {icons.get(status, "•")} {status}: {data["count"]} ({pct}%) | среднее: {avg}')
        print(f'  Всего: {total}')
    else:
        print('\n📊 Статистика ETL по источникам:')
        for src, statuses in stats.items():
            total = sum(v['count'] for v in statuses.values())
            success = statuses.get('success', {}).get('count', 0)
            print(f'\n  [{src}] всего: {total}, успешно: {success}')
            for status, data in statuses.items():
                print(f'    {icons.get(status, "•")} {status}: {data["count"]}')