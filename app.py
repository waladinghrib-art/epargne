"""Flask application: routes, form handling and language selection.

URLs look like /fr/calcul, /en/calcul, /aeb/calcul.
Run with:  python app.py   then open http://127.0.0.1:5000
"""
from decimal import Decimal

from flask import Flask, abort, g, redirect, render_template, request, url_for

import finance as fin
from i18n import DEFAULT_LANGUAGE, LANGUAGES, format_number, translate

app = Flask(__name__)


# Language handling: every page lives under /<lang_code>/...

@app.url_value_preprocessor
def read_language(endpoint, values):
    """Take `lang_code` out of the URL and keep it in `g` for this request."""
    g.lang = DEFAULT_LANGUAGE
    if values and "lang_code" in values:
        code = values.pop("lang_code")
        if code not in LANGUAGES:
            abort(404)
        g.lang = code


@app.url_defaults
def add_language(endpoint, values):
    """url_for('calcul') automatically becomes /<current language>/calcul."""
    if "lang_code" not in values and app.url_map.is_endpoint_expecting(endpoint, "lang_code"):
        values["lang_code"] = g.lang


@app.context_processor
def template_helpers():
    """Functions and variables available in every template."""
    lang = g.get("lang", DEFAULT_LANGUAGE)
    return {
        "t": lambda key, **kw: translate(lang, key, **kw),
        "num": lambda value, decimals=3: format_number(value, lang, decimals),
        "lang": lang,
        "languages": LANGUAGES,
        "html_lang": "aeb-Latn" if lang == "aeb" else lang,
    }


def error_text(err):
    """Translate a FinanceError into a sentence for the user."""
    label = translate(g.lang, f"field_{err.field}") if err.field else ""
    return translate(g.lang, f"err_{err.code}", field=label)


# Pages

@app.route("/")
def root():
    """Send visitors to the best language (French unless the browser says English)."""
    best = request.accept_languages.best_match(["fr", "en"]) or DEFAULT_LANGUAGE
    return redirect(url_for("home", lang_code=best))


@app.route("/<lang_code>/")
def home():
    return render_template("index.html")


@app.route("/<lang_code>/calcul", methods=["GET", "POST"])
def calcul():
    """Find interest / final value, capital, rate or duration (any one of them)."""
    form = request.form if request.method == "POST" else {
        "unknown": "interest", "capital": "1000", "rate": "4",
        "duration": "6", "unit": "months", "mode": "unit",
        "convention": fin.DEFAULT_CONVENTION,
    }
    result = error = None
    if request.method == "POST":
        try:
            result = compute_single(form)
        except fin.FinanceError as err:
            error = error_text(err)
    return render_template("calcul.html", form=form, result=result, error=error,
                           conventions=fin.CONVENTIONS)


def compute_single(form):
    """Read the form, solve for the unknown, return a dict for the template."""
    unknown = form.get("unknown", "interest")
    convention = form.get("convention", fin.DEFAULT_CONVENTION)
    if convention not in fin.CONVENTIONS:
        raise fin.FinanceError("unit")

    # duration: either typed (value + unit) or computed from two dates
    n_years = None
    if unknown != "duration":
        if form.get("mode") == "dates":
            start = fin.parse_date(form.get("start"), "start")
            end = fin.parse_date(form.get("end"), "end")
            days = fin.count_days(start, end, convention)
            n_years = Decimal(days) / fin.year_base(convention)
        else:
            amount = fin.parse_decimal(form.get("duration"), "duration")
            n_years = fin.to_years(amount, form.get("unit", "years"), convention)
        if n_years <= 0:
            raise fin.FinanceError("positive", "duration")

    capital = rate = given_interest = None
    if unknown != "capital":
        capital = fin.parse_decimal(form.get("capital"), "capital")
        if capital <= 0:
            raise fin.FinanceError("positive", "capital")
    if unknown != "rate":
        rate = fin.parse_decimal(form.get("rate"), "rate")
        if rate <= 0:
            raise fin.FinanceError("positive", "rate")
    if unknown in ("capital", "rate", "duration"):
        given_interest = fin.parse_decimal(form.get("interest"), "interest")

    if unknown == "interest":
        pass
    elif unknown == "capital":
        capital = fin.solve_capital(given_interest, rate, n_years)
    elif unknown == "rate":
        rate = fin.solve_rate(given_interest, capital, n_years)
    elif unknown == "duration":
        n_years = fin.solve_duration(given_interest, capital, rate)
    else:
        raise fin.FinanceError("unit")

    earned = fin.interest(capital, rate, n_years)
    years, months, days = fin.years_to_parts(n_years, convention)
    return {
        "unknown": unknown,
        "capital": fin.money(capital),
        "rate": rate,
        "years": years, "months": months, "days": days,
        "interest": fin.money(earned),
        "final": fin.money(capital + earned),
        "base": fin.year_base(convention),
    }


@app.route("/<lang_code>/compte", methods=["GET", "POST"])
def compte():
    """Savings account with several deposits and withdrawals."""
    if request.method == "POST":
        form = request.form
        rows = list(zip(form.getlist("op_date"), form.getlist("op_type"),
                        form.getlist("op_amount")))
    else:
        form = {"rate": "3.5", "end": "2026-12-31",
                "convention": fin.DEFAULT_CONVENTION}
        rows = [("2026-01-01", "deposit", "1000"), ("2026-03-01", "deposit", "500"),
                ("2026-07-01", "withdrawal", "200")]
    # always show a few empty rows to fill in
    rows += [("", "deposit", "")] * max(0, 5 - len(rows))

    statement = error = None
    if request.method == "POST":
        try:
            statement = compute_statement(form, rows)
        except fin.FinanceError as err:
            error = error_text(err)
    return render_template("compte.html", form=form, rows=rows, statement=statement,
                           error=error, conventions=fin.CONVENTIONS)


def compute_statement(form, rows):
    convention = form.get("convention", fin.DEFAULT_CONVENTION)
    if convention not in fin.CONVENTIONS:
        raise fin.FinanceError("unit")
    rate = fin.parse_decimal(form.get("rate"), "rate")
    end = fin.parse_date(form.get("end"), "end")
    operations = []
    for day_text, kind, amount_text in rows:
        if not day_text.strip() and not amount_text.strip():
            continue  # empty row
        day = fin.parse_date(day_text, "op_date")
        amount = fin.parse_decimal(amount_text, "op_amount")
        if amount <= 0:
            raise fin.FinanceError("positive", "op_amount")
        operations.append(fin.Operation(day, -amount if kind == "withdrawal" else amount))
    return fin.savings_statement(operations, rate, end, convention)


@app.route("/<lang_code>/comparaison", methods=["GET", "POST"])
def comparaison():
    """Simple interest vs compound interest over the same duration."""
    form = request.form if request.method == "POST" else {
        "capital": "100", "rate": "4", "years": "3"}
    rows = chart = error = None
    if request.method == "POST":
        try:
            capital = fin.parse_decimal(form.get("capital"), "capital")
            rate = fin.parse_decimal(form.get("rate"), "rate")
            years = fin.parse_decimal(form.get("years"), "duration")
            rows = fin.compare_simple_compound(capital, rate, years)
            chart = build_chart(rows)
        except fin.FinanceError as err:
            error = error_text(err)
    return render_template("comparaison.html", form=form, rows=rows, chart=chart,
                           error=error)


def build_chart(rows):
    """Turn the comparison rows into SVG polyline points (no JS library needed)."""
    width, height, pad = 520, 260, 30
    lo = min(r["simple"] for r in rows)
    hi = max(max(r["simple"], r["compound"]) for r in rows)
    span = (hi - lo) or Decimal(1)
    last_t = rows[-1]["t"]

    def point(t, value):
        x = pad + (width - 2 * pad) * float(t / last_t)
        y = height - pad - (height - 2 * pad) * float((value - lo) / span)
        return f"{x:.1f},{y:.1f}"

    return {
        "width": width, "height": height, "pad": pad,
        "simple": " ".join(point(r["t"], r["simple"]) for r in rows),
        "compound": " ".join(point(r["t"], r["compound"]) for r in rows),
        "low": lo, "high": hi,
    }


if __name__ == "__main__":
    app.run(debug=True)
