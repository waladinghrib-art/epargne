"""Simple-interest calculations for a savings account.

Pure Python, no web code: everything here can be tested on its own.
The formulas follow Chapter 1 of the course ("L'intérêt"):

    I = C x i x n          (n in years)
    I = C x i x d / 36000  (d in days, i in %, commercial year of 360 days)
    I = C x i x m / 1200   (m in months, i in %)

Money is handled with Decimal to avoid floating-point noise, and rounded
to 3 decimals (the Tunisian dinar has 1000 millimes).
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

MILLIME = Decimal("0.001")

# convention name -> (how the days are counted, number of days in a year)
CONVENTIONS = {
    "exact_360": ("exact", 360),  # default in the course (commercial interest)
    "exact_365": ("exact", 365),
    "30_360": ("30", 360),        # every month has 30 days
}
DEFAULT_CONVENTION = "exact_360"


class FinanceError(Exception):
    """Input error. `code` is a translation key suffix (see translations/*.json)."""

    def __init__(self, code, field=None):
        super().__init__(code)
        self.code = code
        self.field = field


# --------------------------------------------------------------------------
# Parsing and rounding
# --------------------------------------------------------------------------
def parse_decimal(text, field=None):
    """'1 000,5' or '1000.5' -> Decimal('1000.5'). Raises FinanceError."""
    if text is None or str(text).strip() == "":
        raise FinanceError("missing", field)
    cleaned = str(text).replace(" ", "").replace(" ", "").replace(",", ".")
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        raise FinanceError("number", field) from None
    if not value.is_finite():
        raise FinanceError("number", field)
    return value


def parse_date(text, field=None):
    """'2026-03-13' (HTML date input) -> date. Raises FinanceError."""
    if not text:
        raise FinanceError("missing", field)
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise FinanceError("date", field) from None


def money(value):
    """Round to the millime (3 decimals), half up."""
    return Decimal(value).quantize(MILLIME, rounding=ROUND_HALF_UP)


# --------------------------------------------------------------------------
# Durations
# --------------------------------------------------------------------------
def year_base(convention):
    return CONVENTIONS[convention][1]


def count_days(start, end, convention=DEFAULT_CONVENTION):
    """Number of interest-bearing days between two dates.

    Only one of the two end dates earns interest (course, p.44), which is
    exactly what the plain difference of two dates gives.
    """
    if end < start:
        raise FinanceError("date_order")
    kind, _ = CONVENTIONS[convention]
    if kind == "exact":
        return (end - start).days
    # 30/360 (European): the 31st counts as the 30th
    d1, d2 = min(start.day, 30), min(end.day, 30)
    return 360 * (end.year - start.year) + 30 * (end.month - start.month) + (d2 - d1)


def to_years(amount, unit, convention=DEFAULT_CONVENTION):
    """Convert a duration given in years / months / days into years."""
    if unit == "years":
        return amount
    if unit == "months":
        return amount / 12
    if unit == "days":
        return amount / year_base(convention)
    raise FinanceError("unit")


def years_to_parts(n, convention=DEFAULT_CONVENTION):
    """Express a duration in years as (years, months, days) for display."""
    return n, n * 12, n * year_base(convention)


# --------------------------------------------------------------------------
# Simple interest: I = C * i * n  and its three inverses
# --------------------------------------------------------------------------
def _check_positive(value, field):
    if value <= 0:
        raise FinanceError("positive", field)


def interest(capital, rate_pct, years):
    """I = C x i x n"""
    return capital * (rate_pct / 100) * years


def final_value(capital, rate_pct, years):
    """C(n) = C(0) x (1 + i x n)"""
    return capital + interest(capital, rate_pct, years)


def solve_capital(interest_amount, rate_pct, years):
    _check_positive(rate_pct, "rate")
    _check_positive(years, "duration")
    return interest_amount / ((rate_pct / 100) * years)


def solve_rate(interest_amount, capital, years):
    """Returns the rate in %."""
    _check_positive(capital, "capital")
    _check_positive(years, "duration")
    return interest_amount / (capital * years) * 100


def solve_duration(interest_amount, capital, rate_pct):
    """Returns the duration in years."""
    _check_positive(capital, "capital")
    _check_positive(rate_pct, "rate")
    return interest_amount / (capital * (rate_pct / 100))


# --------------------------------------------------------------------------
# Savings account statement (méthode des nombres)
# --------------------------------------------------------------------------
@dataclass
class Operation:
    day: date
    amount: Decimal  # > 0 deposit, < 0 withdrawal


@dataclass
class Line:
    """One row of the statement: a balance that stays unchanged for `days`."""
    day: date
    amount: Decimal
    balance: Decimal
    days: int
    nombre: Decimal  # balance x days


@dataclass
class Statement:
    lines: list
    total_nombres: Decimal
    divisor: Decimal  # (360 or 365) x 100 / rate
    interest: Decimal
    closing_balance: Decimal


def savings_statement(operations, rate_pct, end_date, convention=DEFAULT_CONVENTION):
    """Interest earned by an account with several deposits / withdrawals.

    Between two operations the balance is constant, so each period gives a
    "nombre" = balance x days. The interest of the whole account is then
        I = (sum of nombres) x i / (100 x year base)
    which is the same as dividing by the fixed divisor 36000 / i of the course.
    """
    _check_positive(rate_pct, "rate")
    if not operations:
        raise FinanceError("no_operation")
    ops = sorted(operations, key=lambda o: o.day)  # stable: keeps same-day order
    if end_date < ops[-1].day:
        raise FinanceError("end_before_last")

    base = year_base(convention)
    lines, balance, total = [], Decimal(0), Decimal(0)
    for k, op in enumerate(ops):
        balance += op.amount
        if balance < 0:
            raise FinanceError("overdrawn")
        next_day = ops[k + 1].day if k + 1 < len(ops) else end_date
        days = count_days(op.day, next_day, convention)
        nombre = balance * days
        total += nombre
        lines.append(Line(op.day, op.amount, balance, days, nombre))

    earned = money(total * rate_pct / (100 * base))
    return Statement(
        lines=lines,
        total_nombres=total,
        divisor=Decimal(100 * base) / rate_pct,
        interest=earned,
        closing_balance=money(balance + earned),
    )


# --------------------------------------------------------------------------
# Simple vs compound interest (course, section 3)
# --------------------------------------------------------------------------
def compare_simple_compound(capital, rate_pct, years, steps=10):
    """Both values at `steps + 1` equally spaced instants between 0 and `years`."""
    _check_positive(capital, "capital")
    _check_positive(years, "duration")
    i = float(rate_pct) / 100
    rows = []
    for k in range(steps + 1):
        t = years * k / steps
        simple = money(final_value(capital, rate_pct, t))
        compound = money(Decimal(float(capital) * (1 + i) ** float(t)))
        rows.append({"t": t, "simple": simple, "compound": compound,
                     "gap": compound - simple})
    return rows
