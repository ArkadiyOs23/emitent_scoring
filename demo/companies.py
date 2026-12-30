"""Three made-up companies for the demo. Tax IDs start with 00, a region code that does not exist."""


def company(name, inn, ogrn, region, okved, registered, director_since, status="ACTIVE",
            bankruptcy=0, finance=None, tax=None):
    revenue, profit, assets, current, equity, short_debt = finance
    return {
        "dadata": {
            "inn": inn, "ogrn": ogrn, "okved": okved, "okved_type": "2014", "branch_count": 0,
            "opf": {"short": "АО", "code": "12267"},
            "name": {"full_with_opf": name},
            "management": {"name": "Демонстрационный Директор", "post": "ГЕНЕРАЛЬНЫЙ ДИРЕКТОР",
                           "start_date": director_since},
            "state": {"status": status, "registration_date": registered},
            "address": {"data": {"region": region, "city": region, "fias_level": "8", "qc": "0"}},
        },
        "fedresurs": {"inn": inn, "fedresurs_found": bankruptcy, "fedresurs_total": bankruptcy,
                      "fedresurs_has_active_case": bankruptcy, "fedresurs_watching": 0,
                      "fedresurs_bankruptcy_proc": bankruptcy, "fedresurs_terminated": 0},
        "egrul": {"inn": inn, "egrul_found": 1, "egrul_kpp": "000101001", "egrul_reg_date": None,
                  "egrul_region": region, "egrul_entity_type": "ul", "egrul_total_records": 1,
                  "egrul_has_multiple": 0},
        "girbo": {"girbo_period": 2024, "girbo_revenue": revenue, "girbo_cost": revenue * 0.8,
                  "girbo_gross_profit": revenue * 0.2, "girbo_sales_profit": profit * 1.3,
                  "girbo_net_profit": profit, "girbo_assets": assets, "girbo_non_current": assets - current,
                  "girbo_current": current, "girbo_equity": equity, "girbo_lt_debt": assets - equity - short_debt,
                  "girbo_st_debt": short_debt, "girbo_receivables": current * 0.4, "girbo_payables": short_debt * 0.6,
                  "girbo_roa": round(profit / assets, 4), "girbo_current_ratio": round(current / short_debt, 4),
                  "girbo_equity_ratio": round(equity / assets, 4)},
        "tax": tax,
    }


YEAR = 31_557_600_000  # milliseconds
END_2025 = 1_767_139_200_000

COMPANIES = {c["dadata"]["inn"]: c for c in [
    company('АКЦИОНЕРНОЕ ОБЩЕСТВО "ДЕМО СЕВЕР"', "0000000001", "0000000000001", "Московская", "28.99",
            END_2025 - 21 * YEAR, END_2025 - 9 * YEAR,
            finance=(812_000, 64_000, 540_000, 310_000, 356_000, 141_000),
            tax={"pb_has_arrear": 0, "pb_arrear_total": None, "pb_has_offense": 0, "pb_offense_count": 0,
                 "pb_revenue": 812e6, "pb_profit": 64e6, "pb_taxpaysum": 71.4e6, "pb_sschr": 214}),
    company('АКЦИОНЕРНОЕ ОБЩЕСТВО "ДЕМО ВОСТОК"', "0000000002", "0000000000002", "Тверская", "52.29",
            END_2025 - 8 * YEAR, END_2025 - 3.4 * YEAR,
            finance=(147_700, -900, 89_700, 50_200, 34_500, 41_400),
            tax={"pb_has_arrear": 1, "pb_arrear_total": 184_000, "pb_has_offense": 0, "pb_offense_count": 0,
                 "pb_revenue": 147.7e6, "pb_profit": 0.4e6, "pb_taxpaysum": 9.1e6, "pb_sschr": 48}),
    company('АКЦИОНЕРНОЕ ОБЩЕСТВО "ДЕМО ЗАПАД"', "0000000003", "0000000000003", "Рязанская", "46.90",
            END_2025 - 2.1 * YEAR, END_2025 - 0.4 * YEAR, bankruptcy=1,
            finance=(6_300, -4_800, 9_100, 3_200, -3_700, 12_100),
            tax={"pb_has_arrear": 1, "pb_arrear_total": 1_260_000, "pb_has_offense": 1, "pb_offense_count": 2,
                 "pb_revenue": 6.3e6, "pb_profit": -4.8e6, "pb_taxpaysum": 0.2e6, "pb_sschr": 3}),
]}
