"""Checks against the worked examples of Chapter 1 (and the site itself).

Run from the project folder with:   python -m unittest discover -s tests -v
"""
import sys
import unittest
from datetime import date
from decimal import Decimal as D
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import finance as fin
from i18n import LANGUAGES, TEXTS
from app import app


class CourseExamples(unittest.TestCase):
    def test_100_dinars_4pct_3_years(self):          # slide 21: C(3) = 112
        self.assertEqual(fin.money(fin.final_value(D(100), D(4), D(3))), D("112.000"))

    def test_100_dinars_4pct_6_months(self):         # slide 21: C(0.5) = 102
        n = fin.to_years(D(6), "months")
        self.assertEqual(fin.money(fin.final_value(D(100), D(4), n)), D("102.000"))

    def test_2500_at_7pct_2_years(self):             # slide 22: interest 350
        self.assertEqual(fin.money(fin.interest(D(2500), D(7), D(2))), D("350.000"))

    def test_4800_at_7pct_11_months(self):           # slide 22: interest 308
        n = fin.to_years(D(11), "months")
        self.assertEqual(fin.money(fin.interest(D(4800), D(7), n)), D("308.000"))

    def test_13_march_to_8_july(self):               # slide 23: 117 days, 227.500
        days = fin.count_days(date(2026, 3, 13), date(2026, 7, 8))
        self.assertEqual(days, 117)
        n = D(days) / 360
        self.assertEqual(fin.money(fin.interest(D(10000), D(7), n)), D("227.500"))


class Inverses(unittest.TestCase):
    def test_round_trip(self):
        n = D("0.5")
        i = fin.interest(D(1000), D(4), n)
        self.assertEqual(fin.solve_capital(i, D(4), n), D(1000))
        self.assertEqual(fin.solve_rate(i, D(1000), n), D(4))
        self.assertEqual(fin.solve_duration(i, D(1000), D(4)), n)

    def test_bad_values(self):
        with self.assertRaises(fin.FinanceError):
            fin.solve_rate(D(10), D(0), D(1))


class Conventions(unittest.TestCase):
    def test_30_360(self):
        self.assertEqual(fin.count_days(date(2026, 1, 31), date(2026, 3, 1), "30_360"), 31)

    def test_end_before_start(self):
        with self.assertRaises(fin.FinanceError):
            fin.count_days(date(2026, 5, 1), date(2026, 4, 1))


class Statement(unittest.TestCase):
    def ops(self):
        return [fin.Operation(date(2026, 1, 1), D(1000)),
                fin.Operation(date(2026, 3, 1), D(500)),
                fin.Operation(date(2026, 7, 1), D(-200))]

    def test_nombres_method(self):
        # nombres: 1000x59 + 1500x122 + 1300x183 = 479 900
        st = fin.savings_statement(self.ops(), D(4), date(2026, 12, 31))
        self.assertEqual([l.days for l in st.lines], [59, 122, 183])
        self.assertEqual(st.total_nombres, D(479900))
        self.assertEqual(st.interest, D("53.322"))           # 479900 x 4 / 36000
        self.assertEqual(st.closing_balance, D("1353.322"))
        self.assertEqual(st.divisor, D(9000))                # 36000 / 4

    def test_overdrawn(self):
        ops = self.ops() + [fin.Operation(date(2026, 8, 1), D(-5000))]
        with self.assertRaises(fin.FinanceError) as ctx:
            fin.savings_statement(ops, D(4), date(2026, 12, 31))
        self.assertEqual(ctx.exception.code, "overdrawn")

    def test_closing_before_last_operation(self):
        with self.assertRaises(fin.FinanceError):
            fin.savings_statement(self.ops(), D(4), date(2026, 6, 1))


class SimpleVsCompound(unittest.TestCase):
    def test_three_years(self):                       # slides 21 and 37: 112 vs 112.49
        rows = fin.compare_simple_compound(D(100), D(4), D(3))
        self.assertEqual(rows[-1]["simple"], D("112.000"))
        self.assertEqual(rows[-1]["compound"], D("112.486"))

    def test_equal_at_one_year_and_simple_wins_before(self):
        rows = fin.compare_simple_compound(D(100), D(4), D(1))
        self.assertEqual(rows[-1]["simple"], rows[-1]["compound"])
        self.assertTrue(all(r["simple"] >= r["compound"] for r in rows))


class Parsing(unittest.TestCase):
    def test_comma_and_spaces(self):
        self.assertEqual(fin.parse_decimal("1 000,5"), D("1000.5"))

    def test_garbage(self):
        with self.assertRaises(fin.FinanceError):
            fin.parse_decimal("abc")


class Translations(unittest.TestCase):
    def test_same_keys_everywhere(self):
        reference = set(TEXTS["fr"])
        for code in LANGUAGES:
            self.assertEqual(set(TEXTS[code]), reference, code)


class Site(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_every_page_in_every_language(self):
        for code in LANGUAGES:
            for path in ("", "calcul", "compte", "comparaison"):
                response = self.client.get(f"/{code}/{path}")
                self.assertEqual(response.status_code, 200, (code, path))

    def test_unknown_language(self):
        self.assertEqual(self.client.get("/xx/calcul").status_code, 404)

    def test_root_redirects(self):
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_calcul_post(self):
        response = self.client.post("/en/calcul", data={
            "unknown": "interest", "capital": "100", "rate": "4",
            "duration": "3", "unit": "years", "mode": "unit",
            "convention": "exact_360"})
        self.assertIn("112.000", response.get_data(as_text=True))

    def test_calcul_post_error_is_translated(self):
        response = self.client.post("/fr/calcul", data={
            "unknown": "interest", "capital": "", "rate": "4", "duration": "3",
            "unit": "years", "mode": "unit", "convention": "exact_360"})
        self.assertIn("Veuillez renseigner le capital", response.get_data(as_text=True))

    def test_compte_post(self):
        response = self.client.post("/fr/compte", data={
            "rate": "4", "end": "2026-12-31", "convention": "exact_360",
            "op_date": ["2026-01-01", "2026-03-01", "2026-07-01", ""],
            "op_type": ["deposit", "deposit", "withdrawal", "deposit"],
            "op_amount": ["1000", "500", "200", ""]})
        self.assertIn("53,322", response.get_data(as_text=True))

    def test_comparaison_post(self):
        response = self.client.post("/aeb/comparaison", data={
            "capital": "100", "rate": "4", "years": "3"})
        self.assertIn("112.486", response.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
