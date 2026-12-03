"""Streamlit entry point and Flask routes for the savings calculator.

Flask URLs look like /fr/calcul, /en/calcul, /aeb/calcul.
Run the Streamlit interface with:  streamlit run app.py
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


def error_text(err, lang=None):
    """Translate a FinanceError into a sentence for the user."""
    lang = lang or g.lang
    label = translate(lang, f"field_{err.field}") if err.field else ""
    return translate(lang, f"err_{err.code}", field=label)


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


def _render_streamlit_home(st, t):
    st.title(t("home_title"))
    st.write(t("home_intro"))
    st.subheader(t("home_formulas"))
    for key in ("home_formula_years", "home_formula_months", "home_formula_days",
                "home_formula_final"):
        st.markdown(f"- {t(key)}")
    st.caption(t("home_formula_legend"))

    st.subheader(t("home_tools"))
    cards = (
        ("nav_calc", "home_card_calc", "calcul"),
        ("nav_account", "home_card_account", "compte"),
        ("nav_compare", "home_card_compare", "comparaison"),
    )
    for column, (title_key, description_key, page) in zip(st.columns(3), cards):
        with column:
            st.markdown(f"### {t(title_key)}")
            st.write(t(description_key))
            if st.button(t("open_tool"), key=f"open-{page}"):
                st.session_state["page"] = page
                st.rerun()


def _render_streamlit_calculator(st, t, lang):
    from datetime import date, timedelta

    st.title(t("calc_title"))
    st.write(t("calc_intro"))

    unknowns = ("interest", "capital", "rate", "duration")
    unknown = st.radio(
        t("find_label"), unknowns, format_func=lambda key: t(f"find_{key}"),
        horizontal=True, key="calc_unknown",
    )
    mode = "unit"
    if unknown != "duration":
        mode = st.radio(
            t("label_duration"), ("unit", "dates"),
            format_func=lambda key: t(f"mode_{key}"), horizontal=True,
            key="calc_mode",
        )

    with st.form("calc-form"):
        capital = rate = given_interest = ""
        columns = st.columns(3)
        if unknown != "capital":
            capital = columns[0].text_input(t("label_capital"), value="1000")
        if unknown != "rate":
            rate = columns[1].text_input(t("label_rate"), value="4")
        if unknown in ("capital", "rate", "duration"):
            given_interest = columns[2].text_input(t("label_interest"), value="")

        duration = unit = ""
        start = end = None
        if unknown != "duration":
            if mode == "unit":
                duration_column, unit_column = st.columns(2)
                duration = duration_column.text_input(t("label_duration"), value="6")
                units = ("years", "months", "days")
                unit = unit_column.selectbox(
                    t("label_duration"), units,
                    format_func=lambda key: t(f"unit_{key}"),
                    index=1, key="calc_unit",
                )
            else:
                today = date.today()
                start_column, end_column = st.columns(2)
                start = start_column.date_input(
                    t("label_start"), value=today - timedelta(days=180),
                )
                end = end_column.date_input(t("label_end"), value=today)

        conventions = tuple(fin.CONVENTIONS)
        convention = st.selectbox(
            t("label_convention"), conventions,
            format_func=lambda key: t(f"conv_{key}"),
            index=conventions.index(fin.DEFAULT_CONVENTION),
        )
        submitted = st.form_submit_button(t("btn_compute"))

    if not submitted:
        return

    form = {
        "unknown": unknown,
        "capital": capital,
        "rate": rate,
        "interest": given_interest,
        "mode": mode,
        "duration": duration,
        "unit": unit,
        "convention": convention,
    }
    if mode == "dates" and start is not None and end is not None:
        form["start"] = start.isoformat()
        form["end"] = end.isoformat()

    try:
        result = compute_single(form)
    except fin.FinanceError as err:
        st.error(error_text(err, lang))
        return

    st.subheader(t("res_title"))
    columns = st.columns(3)
    columns[0].metric(t("res_capital"), f"{format_number(result['capital'], lang)} DT")
    columns[1].metric(t("res_rate"), f"{format_number(result['rate'], lang)} %")
    columns[2].metric(t("res_interest"), f"{format_number(result['interest'], lang)} DT")
    st.metric(t("res_final"), f"{format_number(result['final'], lang)} DT")
    st.write(
        f"**{t('res_duration')}:** "
        + t(
            "res_duration_value",
            years=format_number(result["years"], lang, 4),
            months=format_number(result["months"], lang, 3),
            days=format_number(result["days"], lang, 1),
            base=result["base"],
        )
    )


def _render_streamlit_account(st, t, lang):
    st.title(t("acc_title"))
    st.write(t("acc_intro"))

    if "operation_rows" not in st.session_state:
        st.session_state["operation_rows"] = 5
    if st.button(t("btn_add_row"), key="add-operation-row"):
        st.session_state["operation_rows"] += 1
        st.rerun()

    defaults = [
        ("2026-01-01", "deposit", "1000"),
        ("2026-03-01", "deposit", "500"),
        ("2026-07-01", "withdrawal", "200"),
    ]
    with st.form("account-form"):
        columns = st.columns(3)
        rate = columns[0].text_input(t("label_rate_short"), value="3.5")
        closing_date = columns[1].text_input(t("label_closing"), value="2026-12-31")
        conventions = tuple(fin.CONVENTIONS)
        convention = columns[2].selectbox(
            t("label_convention"), conventions,
            format_func=lambda key: t(f"conv_{key}"),
            index=conventions.index(fin.DEFAULT_CONVENTION),
        )

        st.subheader(t("op_title"))
        rows = []
        for index in range(st.session_state["operation_rows"]):
            default = defaults[index] if index < len(defaults) else ("", "deposit", "")
            date_column, type_column, amount_column = st.columns(3)
            day = date_column.text_input(
                t("op_date"), value=default[0], key=f"op-date-{index}",
                placeholder="YYYY-MM-DD",
            )
            kind = type_column.selectbox(
                t("op_type"), ("deposit", "withdrawal"),
                format_func=lambda key: t(f"op_{key}"),
                index=0 if default[1] == "deposit" else 1,
                key=f"op-type-{index}",
            )
            amount = amount_column.text_input(
                t("op_amount"), value=default[2], key=f"op-amount-{index}",
            )
            rows.append((day, kind, amount))

        submitted = st.form_submit_button(t("btn_compute"))

    if not submitted:
        return

    try:
        statement = compute_statement(
            {"rate": rate, "end": closing_date, "convention": convention}, rows,
        )
    except fin.FinanceError as err:
        st.error(error_text(err, lang))
        return

    st.subheader(t("res_title"))
    statement_rows = [
        {
            t("tbl_date"): line.day.strftime("%d/%m/%Y"),
            t("tbl_operation"): (
                f"{'+' if line.amount > 0 else '-'} "
                f"{format_number(abs(line.amount), lang)}"
            ),
            t("tbl_balance"): format_number(line.balance, lang),
            t("tbl_days"): line.days,
            t("tbl_nombres"): format_number(line.nombre, lang, 0),
        }
        for line in statement.lines
    ]
    st.table(statement_rows)
    columns = st.columns(2)
    columns[0].metric(t("acc_total_nombres"), format_number(statement.total_nombres, lang, 0))
    columns[1].metric(t("acc_divisor"), format_number(statement.divisor, lang, 2))
    columns[0].metric(t("acc_interest"), f"{format_number(statement.interest, lang)} DT")
    columns[1].metric(t("acc_closing"), f"{format_number(statement.closing_balance, lang)} DT")


def _render_streamlit_comparison(st, t, lang):
    st.title(t("cmp_title"))
    st.write(t("cmp_intro"))

    with st.form("comparison-form"):
        columns = st.columns(3)
        capital = columns[0].text_input(t("label_capital"), value="100")
        rate = columns[1].text_input(t("label_rate"), value="4")
        years = columns[2].text_input(t("label_years"), value="3")
        submitted = st.form_submit_button(t("btn_compute"))

    if not submitted:
        return

    try:
        capital_value = fin.parse_decimal(capital, "capital")
        rate_value = fin.parse_decimal(rate, "rate")
        years_value = fin.parse_decimal(years, "duration")
        rows = fin.compare_simple_compound(capital_value, rate_value, years_value)
    except fin.FinanceError as err:
        st.error(error_text(err, lang))
        return

    simple_label = t("legend_simple")
    compound_label = t("legend_compound")
    st.subheader(t("res_title"))
    st.line_chart(
        {
            "time": [float(row["t"]) for row in rows],
            simple_label: [float(row["simple"]) for row in rows],
            compound_label: [float(row["compound"]) for row in rows],
        },
        x="time", y=[simple_label, compound_label], height=300,
    )
    st.table([
        {
            t("tbl_time"): format_number(row["t"], lang, 3),
            t("tbl_simple"): format_number(row["simple"], lang),
            t("tbl_compound"): format_number(row["compound"], lang),
            t("tbl_gap"): format_number(row["gap"], lang),
        }
        for row in rows
    ])


def run_streamlit():
    import streamlit as st

    st.set_page_config(
        page_title=translate(DEFAULT_LANGUAGE, "site_title"),
        layout="wide",
    )
    lang = st.sidebar.selectbox(
        "Language", tuple(LANGUAGES), index=tuple(LANGUAGES).index(DEFAULT_LANGUAGE),
        format_func=lambda code: LANGUAGES[code],
    )
    t = lambda key, **values: translate(lang, key, **values)
    pages = {
        "home": "nav_home",
        "calcul": "nav_calc",
        "compte": "nav_account",
        "comparaison": "nav_compare",
    }
    page = st.sidebar.radio(
        t("nav_home"), tuple(pages),
        format_func=lambda key: t(pages[key]), key="page",
    )
    st.sidebar.caption(t("footer"))

    if page == "home":
        _render_streamlit_home(st, t)
    elif page == "calcul":
        _render_streamlit_calculator(st, t, lang)
    elif page == "compte":
        _render_streamlit_account(st, t, lang)
    else:
        _render_streamlit_comparison(st, t, lang)


if __name__ == "__main__":
    run_streamlit()
