"""Points the project at the demo database and folder instead of config.py."""
import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
DATA = ROOT / "demo" / "data"
DB_URL = os.getenv("DEMO_DB_URL", "postgresql+psycopg2://postgres:postgres@localhost:5432/emitent_demo")


def use_demo_config():
    spec = importlib.util.spec_from_file_location("config", ROOT / "config.example.py")
    config = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(config)
    for name, value in list(vars(config).items()):
        if isinstance(value, Path) and value.is_relative_to(ROOT / "data"):
            setattr(config, name, DATA / value.relative_to(ROOT / "data"))
    config.HISTORICAL_DZ = {
        period: tuple(DATA / path.relative_to(ROOT / "data") for path in files)
        for period, files in config.HISTORICAL_DZ.items()
    }
    config.DB_URL = DB_URL
    sys.modules["config"] = config
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    return config
