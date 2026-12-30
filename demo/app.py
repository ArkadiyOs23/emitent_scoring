"""The same interface with made-up companies instead of requests to external services.

    streamlit run demo/app.py
"""
import runpy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from demo.companies import COMPANIES
from demo.setup import ROOT, use_demo_config

if "config" not in sys.modules or not hasattr(sys.modules["config"], "IS_DEMO"):
    use_demo_config().IS_DEMO = True

from model import predict


def find(query):
    for inn, item in COMPANIES.items():
        if query in (inn, item["dadata"]["ogrn"]):
            return item
    return None


def part(name, default):
    return lambda query, *args, **kwargs: dict((find(query) or {}).get(name, default))


predict.fetch_company = lambda query: (find(query) or {}).get("dadata")
predict.fetch_fedresurs = part("fedresurs", {})
predict.fetch_egrul = part("egrul", {})
predict._fetch_girbo = part("girbo", {})

runpy.run_path(str(ROOT / "app" / "main.py"), run_name="__main__")
