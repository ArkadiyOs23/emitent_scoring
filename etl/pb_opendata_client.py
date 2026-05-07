"""
Парсер открытых данных ФНС (pb.nalog.gov.ru/opendata.html).

Наборы:
    №62 (OTKRDAN_5) — Доходы и расходы (fallback для ГИР БО)
    №63 (OTKRDAN_4) — Уплаченные налоги
    №64 (OTKRDAN_6) — Задолженность по налогам
    №65 (OTKRDAN_7) — Налоговые правонарушения
    №68 (OTKRDAN_3) — Среднесписочная численность

Использование:
    python -m etl.pb_opendata_client
"""

import xml.etree.ElementTree as ET
from pathlib import Path
import pandas as pd
import time
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))
from db.connection import get_engine, get_session
from sqlalchemy import text

RAW_DIR = Path("data/raw")

DATASET_DIRS = {
    62: None,
    63: None,
    64: None,
    65: None,
    68: None,
}

DATASET_FILE_PREFIXES = {
    64: "VO_OTKRDAN_6_",
    65: "VO_OTKRDAN_7_",
    63: "VO_OTKRDAN_4_",
    62: "VO_OTKRDAN_5_",
    68: "VO_OTKRDAN_3_",
}

BATCH_SIZE = 10_000


def _detect_dirs():
    for folder in RAW_DIR.iterdir():
        if not folder.is_dir():
            continue
        xml_files = list(folder.glob("*.xml"))
        if not xml_files:
            continue
        first_name = xml_files[0].name
        for dataset_num, prefix in DATASET_FILE_PREFIXES.items():
            if first_name.startswith(prefix):
                DATASET_DIRS[dataset_num] = folder
                print(f"  Набор №{dataset_num} → {folder.name}")
                break


def _create_table():
    with get_session() as s:
        s.execute(text("DROP TABLE IF EXISTS pb_features"))
        s.execute(text("""
            CREATE TABLE pb_features (
                inn              VARCHAR(12) PRIMARY KEY,
                pb_has_arrear    INTEGER DEFAULT 0,
                pb_arrear_total  DOUBLE PRECISION,
                pb_has_offense   INTEGER DEFAULT 0,
                pb_offense_count INTEGER DEFAULT 0,
                pb_revenue       DOUBLE PRECISION,
                pb_expense       DOUBLE PRECISION,
                pb_profit        DOUBLE PRECISION,
                pb_fin_year      VARCHAR(4),
                pb_taxpaysum     DOUBLE PRECISION,
                pb_tax_nds       DOUBLE PRECISION,
                pb_tax_profit    DOUBLE PRECISION,
                pb_tax_insurance DOUBLE PRECISION,
                pb_sschr         DOUBLE PRECISION,
                pb_sschr_year    VARCHAR(4)
            )
        """))
        s.execute(text("CREATE INDEX idx_pb_features_inn ON pb_features(inn)"))
        s.commit()
    print("✅ Таблица pb_features создана")


# Парсеры — собираем в общий индекс {inn: dict}

def _parse_all(dirs: dict) -> dict:
    index = {}

    # №68 — Численность
    if dirs.get(68):
        files = list(dirs[68].glob("*.xml"))
        print(f"\n №68 (численность): {len(files)} файлов...")
        t = time.time()
        count = 0
        for f in files:
            try:
                tree = ET.parse(f)
                root = tree.getroot()
                for doc in root.findall("Документ"):
                    np_node = doc.find("СведНП")
                    if np_node is None:
                        continue
                    inn = np_node.get("ИННЮЛ", "")
                    if not inn:
                        continue
                    sschr_node = doc.find("СведССЧР")
                    if sschr_node is None:
                        continue
                    year  = doc.get("ДатаСост", "")[:4]
                    sschr = float(sschr_node.get("КолРаб", 0) or 0)
                    if inn not in index:
                        index[inn] = {}
                    r = index[inn]
                    if r.get("pb_sschr_year", "0") < year:
                        r["pb_sschr"]      = sschr
                        r["pb_sschr_year"] = year
                    count += 1
            except Exception:
                continue
        print(f"  {count:,} записей за {time.time()-t:.1f} сек")

    # №64 — Задолженности
    if dirs.get(64):
        files = list(dirs[64].glob("*.xml"))
        print(f"\n №64 (задолженности): {len(files)} файлов...")
        t = time.time()
        count = 0
        for f in files:
            try:
                tree = ET.parse(f)
                root = tree.getroot()
                for doc in root.findall("Документ"):
                    np_node = doc.find("СведНП")
                    if np_node is None:
                        continue
                    inn = np_node.get("ИННЮЛ", "")
                    if not inn:
                        continue
                    if inn not in index:
                        index[inn] = {}
                    r = index[inn]
                    r["pb_has_arrear"] = 1
                    r.setdefault("pb_arrear_total", 0.0)
                    for ned in doc.findall("СведНедоим"):
                        total = float(ned.get("ОбщСумНедоим", 0) or 0)
                        r["pb_arrear_total"] += total
                    count += 1
            except Exception:
                continue
        print(f"  {count:,} записей за {time.time()-t:.1f} сек")

    # №65 — Правонарушения
    if dirs.get(65):
        files = list(dirs[65].glob("*.xml"))
        print(f"\n №65 (правонарушения): {len(files)} файлов...")
        t = time.time()
        count = 0
        for f in files:
            try:
                tree = ET.parse(f)
                root = tree.getroot()
                for doc in root.findall("Документ"):
                    np_node = doc.find("СведНП")
                    if np_node is None:
                        continue
                    inn = np_node.get("ИННЮЛ", "")
                    if not inn:
                        continue
                    if inn not in index:
                        index[inn] = {}
                    r = index[inn]
                    r["pb_has_offense"]   = 1
                    r["pb_offense_count"] = r.get("pb_offense_count", 0) + 1
                    count += 1
            except Exception:
                continue
        print(f"  {count:,} записей за {time.time()-t:.1f} сек")

    # №62 — Доходы/расходы
    if dirs.get(62):
        files = list(dirs[62].glob("*.xml"))
        print(f"\n №62 (доходы/расходы): {len(files)} файлов...")
        t = time.time()
        count = 0
        for f in files:
            try:
                tree = ET.parse(f)
                root = tree.getroot()
                for doc in root.findall("Документ"):
                    np_node = doc.find("СведНП")
                    if np_node is None:
                        continue
                    inn = np_node.get("ИННЮЛ", "")
                    if not inn:
                        continue
                    fin = doc.find("СведДохРасх")
                    if fin is None:
                        continue
                    year    = doc.get("ДатаСост", "")[:4]
                    revenue = float(fin.get("СумДоход",  0) or 0)
                    expense = float(fin.get("СумРасход", 0) or 0)
                    if inn not in index:
                        index[inn] = {}
                    r = index[inn]
                    if r.get("pb_fin_year", "0") < year:
                        r["pb_revenue"]  = revenue
                        r["pb_expense"]  = expense
                        r["pb_profit"]   = revenue - expense
                        r["pb_fin_year"] = year
                    count += 1
            except Exception:
                continue
        print(f"  {count:,} записей за {time.time()-t:.1f} сек")

    # №63 — Уплаченные налоги
    if dirs.get(63):
        files = list(dirs[63].glob("*.xml"))
        print(f"\n №63 (налоги): {len(files)} файлов...")
        t = time.time()
        count = 0
        for f in files:
            try:
                tree = ET.parse(f)
                root = tree.getroot()
                for doc in root.findall("Документ"):
                    np_node = doc.find("СведНП")
                    if np_node is None:
                        continue
                    inn = np_node.get("ИННЮЛ", "")
                    if not inn:
                        continue
                    if inn not in index:
                        index[inn] = {}
                    r = index[inn]
                    r.setdefault("pb_taxpaysum",     0.0)
                    r.setdefault("pb_tax_nds",       0.0)
                    r.setdefault("pb_tax_profit",    0.0)
                    r.setdefault("pb_tax_insurance", 0.0)
                    for tax in doc.findall("СвУплСумНал"):
                        val  = float(tax.get("СумУплНал", 0) or 0)
                        naim = tax.get("НаимНалог", "")
                        r["pb_taxpaysum"] += val
                        if "добавленную стоимость" in naim:
                            r["pb_tax_nds"]       += val
                        elif "прибыль" in naim:
                            r["pb_tax_profit"]    += val
                        elif "взнос" in naim.lower() or "страхов" in naim.lower():
                            r["pb_tax_insurance"] += val
                    count += 1
            except Exception:
                continue
        print(f"  {count:,} записей за {time.time()-t:.1f} сек")

    return index


# Загрузка в БД батчами

def _save_index_to_db(index: dict):
    engine = get_engine()
    total  = len(index)
    print(f"\nЗагружаем {total:,} записей в БД батчами по {BATCH_SIZE:,}...")

    rows = []
    saved = 0
    t = time.time()

    for inn, data in index.items():
        rows.append({
            "inn":              inn,
            "pb_has_arrear":    int(data.get("pb_has_arrear",    0)),
            "pb_arrear_total":  data.get("pb_arrear_total"),
            "pb_has_offense":   int(data.get("pb_has_offense",   0)),
            "pb_offense_count": int(data.get("pb_offense_count", 0)),
            "pb_revenue":       data.get("pb_revenue"),
            "pb_expense":       data.get("pb_expense"),
            "pb_profit":        data.get("pb_profit"),
            "pb_fin_year":      data.get("pb_fin_year"),
            "pb_taxpaysum":     data.get("pb_taxpaysum"),
            "pb_tax_nds":       data.get("pb_tax_nds"),
            "pb_tax_profit":    data.get("pb_tax_profit"),
            "pb_tax_insurance": data.get("pb_tax_insurance"),
            "pb_sschr":         data.get("pb_sschr"),
            "pb_sschr_year":    data.get("pb_sschr_year"),
        })

        if len(rows) >= BATCH_SIZE:
            df = pd.DataFrame(rows)
            df.to_sql("pb_features", engine, if_exists="append",
                      index=False, method="multi", chunksize=1000)
            saved += len(rows)
            rows   = []
            pct    = saved / total * 100
            elapsed = time.time() - t
            eta     = elapsed / saved * (total - saved) if saved > 0 else 0
            print(f"  {saved:,} / {total:,} ({pct:.1f}%) — ETA: {eta/60:.1f} мин")

    # Остаток
    if rows:
        df = pd.DataFrame(rows)
        df.to_sql("pb_features", engine, if_exists="append",
                  index=False, method="multi", chunksize=1000)
        saved += len(rows)

    print(f"\n✅ Загружено {saved:,} записей за {(time.time()-t)/60:.1f} мин")


# Точка входа

def run_pb_opendata_etl():
    print("Открытые данные ФНС: полная загрузка")

    print("Определяем папки наборов данных...")
    _detect_dirs()

    print("\nСоздаём таблицу...")
    _create_table()

    print("\nПарсим XML файлы...")
    t_start = time.time()
    index   = _parse_all(DATASET_DIRS)

    print(f"\n📊 Итого уникальных ИНН: {len(index):,}")
    print(f"   Время парсинга: {(time.time()-t_start)/60:.1f} мин")

    # Статистика покрытия
    has_arrear  = sum(1 for v in index.values() if v.get("pb_has_arrear"))
    has_offense = sum(1 for v in index.values() if v.get("pb_has_offense"))
    has_sschr   = sum(1 for v in index.values() if v.get("pb_sschr") is not None)
    has_taxpay  = sum(1 for v in index.values() if v.get("pb_taxpaysum") is not None)
    has_revenue = sum(1 for v in index.values() if v.get("pb_revenue") is not None)
    n = len(index)
    print(f"\n  pb_has_arrear:  {has_arrear:,}  ({has_arrear/n:.1%})")
    print(f"  pb_has_offense: {has_offense:,} ({has_offense/n:.1%})")
    print(f"  pb_sschr:       {has_sschr:,}  ({has_sschr/n:.1%})")
    print(f"  pb_taxpaysum:   {has_taxpay:,}  ({has_taxpay/n:.1%})")
    print(f"  pb_revenue:     {has_revenue:,}  ({has_revenue/n:.1%})")

    _save_index_to_db(index)
    return index


if __name__ == "__main__":
    run_pb_opendata_etl()