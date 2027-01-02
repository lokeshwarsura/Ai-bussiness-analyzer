"""Periods, sign-in tokens, settings, export safety and the demo files."""

import time
from datetime import UTC, date, datetime
from decimal import Decimal

import jwt
import pytest
from demo.generator import generate
from pydantic import ValidationError

from app.analytics.minimums import MINIMUMS
from app.auth.identity import InvalidToken, verify_token
from app.core.config import Settings
from app.core.numbers import plain
from app.metrics.figure import Figure, Provenance
from app.metrics.period import Period, resolve, year_before
from app.organisations.export import safe_cell
from tests.helpers import make_token

DATA = Period(date(2024, 1, 1), date(2026, 2, 10))


@pytest.mark.parametrize(
    ("preset", "start"),
    [
        ("last_30_days", date(2026, 1, 12)),
        ("last_90_days", date(2025, 11, 13)),
        ("last_12_months", date(2025, 2, 11)),
        ("financial_year", date(2025, 4, 1)),
        ("all", date(2024, 1, 1)),
    ],
)
def test_presets_end_on_the_latest_order(preset, start):
    assert resolve(preset, DATA, 4) == Period(start, DATA.end)


def test_comparison_periods():
    march = Period(date(2026, 3, 1), date(2026, 3, 31))
    assert march.previous() == Period(date(2026, 1, 29), date(2026, 2, 28))
    assert march.last_year() == Period(date(2025, 3, 1), date(2025, 3, 31))


def test_leap_day_has_no_twin():
    assert year_before(date(2024, 2, 29)) == date(2023, 2, 28)


def test_period_cannot_run_backwards():
    with pytest.raises(ValueError, match="before the start"):
        Period(date(2026, 2, 2), date(2026, 2, 1))


@pytest.mark.parametrize(
    "changes",
    [
        {"exp": int(time.time()) - 60},
        {"aud": "someone-else"},
        {"iss": "http://elsewhere"},
        {"role": "anon"},
        {"is_anonymous": True},
        {"email": None},
        {"sub": "not-a-uuid"},
        {"sub": None},
        {"secret": "another-secret-another-secret-12345678"},
    ],
)
def test_bad_tokens_are_refused(changes):
    with pytest.raises(InvalidToken):
        verify_token(make_token("asha@example.com", **changes))


def test_unsigned_tokens_are_refused():
    claims = jwt.decode(make_token("asha@example.com"), options={"verify_signature": False})
    with pytest.raises(InvalidToken):
        verify_token(jwt.encode(claims, None, algorithm="none"))


def test_good_token():
    assert verify_token(make_token("Asha@Example.com")).email == "asha@example.com"


def _settings(**changes) -> Settings:
    return Settings(
        **{
            "environment": "production",
            "database_url": "postgresql://a:strong@db/x",
            "worker_database_url": "postgresql://b:strong@db/x",
            "auth_issuer": "https://x/auth/v1",
            "auth_jwks_url": "https://x/keys",
            "auth_jwt_secret": None,
            **changes,
        }
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"auth_jwks_url": None},
        {"auth_jwt_secret": "x" * 40},
        {"auth_jwks_url": None, "auth_jwt_secret": "short"},
        {"auth_jwks_url": None, "auth_jwt_secret": "local-only-sign-in-secret-change-me-please"},
        {"database_url": "postgresql://a:local-only-app@db/x"},
    ],
)
def test_production_refuses_unsafe_settings(changes):
    _settings()
    with pytest.raises(ValidationError):
        _settings(**changes)


def test_a_figure_cannot_be_blank_without_a_reason():
    source = Provenance(
        definition="x",
        period=None,
        records_used=0,
        record_name="order lines",
        excluded=[],
        uploads=[],
        calculated_at=datetime.now(UTC),
    )
    with pytest.raises(ValidationError, match="value or a reason"):
        Figure(
            key="revenue",
            label="Revenue",
            unit="money",
            currency="INR",
            value=None,
            provenance=source,
        )


def test_exact_decimals_as_text():
    assert plain(Decimal("1E+3")) == "1000"
    assert plain(Decimal("10.500")) == "10.5"
    assert plain(Decimal("-0.00")) == "0"


def test_exported_formulas_cannot_run():
    assert safe_cell("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert safe_cell("@x") == "'@x"
    assert safe_cell(Decimal("-5.10")) == "-5.1"


def test_minimums_match_the_spec():
    assert (MINIMUMS.segments_customers, MINIMUMS.forecast_weeks) == (100, 26)
    assert MINIMUMS.pairs_multi_item_orders == 500


def test_demo_files_are_the_same_every_time():
    end = date(2026, 6, 30)
    assert list(generate(end)) == list(generate(end))
