# Intérêts simples — compte d'épargne

Visit https://epargne-ad8mpninq3svdygganoeab.streamlit.app/ to view the frontend result.

Disclaimer: I had to implement the majority of my work in English for ease of use and conformity with the rest of my projects on GitHub.

Website (Python / Flask) for the financial-mathematics course, chapter 1 ("L'intérêt").
Topic chosen: **simple interest applied to a savings account**.
Available in **French**, **English** and **Tunisian** 

## Run it

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Run the tests (24 checks, including the worked examples of the course):

```bash
python -m unittest discover -s tests -v
```

## What the site does

| Page | Streamlit section | What it does |
|---|---|---|
| Home | Home page | Formulas used and links to the tools |
| Quick calculation | Calculator | Finds the interest + final value, **or** the capital, **or** the rate, **or** the duration (duration typed in years/months/days, or computed from two dates) |
| Savings account | Savings account | Statement of an account with dated deposits and withdrawals (méthode des nombres) |
| Simple vs compound | Comparison | Table and chart comparing both interest laws for the same capital and rate |

Choose French, English, or Tunisian in the sidebar.

## Formulas (from the course)

- `I = C × i × n` (n in years), `C(n) = C(0)(1 + i·n)`
- days: `I = C × i × d / 36000` · months: `I = C × i × m / 1200`
- day counts: exact/360 (course default), exact/365, 30/360; only one of the two end dates earns interest
- account with several operations: between two operations the balance is constant, `nombre = balance × days`, `I = Σ nombres × i / 36000` (fixed divisor `36000 / i`)
- simple interest for durations under one year, compound interest above (section 3)

## Files, one by one

### `finance.py` — the calculations (no web code)
- `parse_decimal`, `parse_date`: turn what the user typed (`"1 000,5"`, `"2026-03-13"`) into a `Decimal` / `date`, or raise `FinanceError`.
- `money`: rounds to 3 decimals (millimes), half up. `Decimal` is used instead of `float` so that 0.1 + 0.2 style errors cannot appear in money amounts.
- `CONVENTIONS`, `count_days`, `to_years`: the three day-count conventions and conversion of years/months/days into years.
- `interest`, `final_value`: `I = C·i·n` and `C(1 + i·n)`.
- `solve_capital`, `solve_rate`, `solve_duration`: the three inverses of the formula.
- `savings_statement`: sorts the operations, rejects an overdraft, computes the nombres period by period, then the interest and closing balance.
- `compare_simple_compound`: both laws at 11 equally spaced instants.
- `FinanceError`: carries a short code (`positive`, `overdrawn`…) that the web layer translates.

### `app.py` — the web layer (Streamlit and Flask)
- Streamlit is the deployment entry point; run it with `streamlit run app.py`.
- Flask routes remain available as `app:app` for the existing route tests and Flask hosts.
- `read_language` / `add_language`: every URL starts with the language (`/fr/...`); the code is stored in `g.lang` and added automatically by `url_for`, so templates never have to pass it.
- `template_helpers`: gives every template `t('key')` (translate), `num(x)` (format a number for the current language) and the list of languages.
- `calcul` + `compute_single`: reads the form, checks it, calls `finance.py`, returns the numbers to display.
- `compte` + `compute_statement`: builds the list of operations from the repeated form rows and calls `savings_statement`.
- `comparaison` + `build_chart`: computes the table and converts it to SVG coordinates (no JavaScript chart library).
- `root`: redirects `/` to French, or English if the browser prefers it.

### `i18n.py` — translation helper
Loads the three JSON files, `translate()` (falls back to French if a key is missing) and `format_number()` (French: `1 234,500`; English/Tunisian: `1,234.500`).

### `translations/fr.json`, `en.json`, `aeb.json`
All user-visible text, same keys in each file. A test checks that no key is missing in any language. **To change a sentence, edit it here only**, not in the templates.

### `templates/`
- `base.html`: page frame — header, menu, language switcher (keeps you on the same page), footer.
- `index.html`: home page with formulas and three cards.
- `calcul.html`: quick-calculation form and result.
- `compte.html`: account form (rate, closing date, rows of operations), statement table and result.
- `comparaison.html`: form, inline SVG chart, comparison table.

### `static/`
- `style.css`: layout and colours (responsive, no framework).
- `app.js`: two small helpers — "add a row" on the account page, and greying-out the fields that are not needed for the chosen unknown on the calculation page. The site still works without JavaScript.

### `tests/test_finance.py`
Unit tests built on the course's own examples (100 DT at 4 % → 112 after 3 years and 102 after 6 months; 2500 DT at 7 % for 2 years → 350; 13 March–8 July = 117 days → 227.500 DT…), plus a hand-checked account statement, error cases, translation completeness, and a request to every page in every language.

### `requirements.txt`, `.gitignore`
Dependencies: Flask and Streamlit. `.gitignore` keeps virtual environments and caches out of the repository.

## Notes

- **Tunisian text** (`translations/aeb.json`): written with the letters ħ ĝ ꝁ ğ š and doubled long vowels; vocabulary and spelling should be proofread against the full standard.
- **Hosting**: Streamlit Community Cloud can run this app with `app.py` as the entry point. GitHub Pages only serves static files and cannot run the app.
- Possible extensions from the same chapter: *taux moyen de placement*, *intérêts précomptés / TEG*.
