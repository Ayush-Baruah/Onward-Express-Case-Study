
from datetime import datetime, timezone, timedelta
from decimal import Decimal

import pytest

from sqlalchemy import JSON, Numeric, String, Enum

from movie_budget_enrichment.database.orm_models import (
    Movie,
    Source,
    BudgetClaim,
    BudgetClaimSource,
    ResearchOutcome,
    UTCDateTime,
)


def test_movie_list_fields_use_json():
    assert isinstance(Movie.__table__.c.genres.type, JSON)
    assert isinstance(Movie.__table__.c.interests.type, JSON)


def test_budget_claim_total_scope_uses_json():
    assert isinstance(BudgetClaim.__table__.c.total_scope.type, JSON)


def test_budget_claim_amount_uses_numeric():
    amount_type = BudgetClaim.__table__.c.amount.type

    assert isinstance(amount_type, Numeric)
    assert amount_type.precision == 20
    assert amount_type.scale == 4


def test_source_url_uses_string_with_expected_length():
    url_type = Source.__table__.c.source_url.type

    assert isinstance(url_type, String)
    assert url_type.length == 2048


def test_constrained_fields_use_enum_types():
    enum_columns = [
        Source.__table__.c.source_type,
        Source.__table__.c.source_reliability,
        BudgetClaim.__table__.c.financial_metric,
        BudgetClaim.__table__.c.budget_type,
        BudgetClaim.__table__.c.budget_basis,
        BudgetClaim.__table__.c.claim_confidence,
        BudgetClaim.__table__.c.verification_status,
        ResearchOutcome.__table__.c.financial_metric,
        ResearchOutcome.__table__.c.status,
    ]

    assert all(isinstance(column.type, Enum) for column in enum_columns)


def test_utc_datetime_converts_offset_to_utc():
    utc_type = UTCDateTime()

    original = datetime(
        2026, 12, 31, 12, 0,
        tzinfo=timezone(timedelta(hours=-8)),
    )

    stored = utc_type.process_bind_param(original, None)

    assert stored == datetime(2026, 12, 31, 20, 0)
    assert stored.tzinfo is None


def test_utc_datetime_rejects_naive_datetime():
    utc_type = UTCDateTime()

    naive_datetime = datetime(2026, 12, 31, 12, 0)

    with pytest.raises(ValueError, match="timezone-aware"):
        utc_type.process_bind_param(naive_datetime, None)


def test_utc_datetime_restores_timezone_when_reading():
    utc_type = UTCDateTime()

    stored = datetime(2026, 12, 31, 20, 0)

    result = utc_type.process_result_value(stored, None)

    assert result == datetime(
        2026, 12, 31, 20, 0,
        tzinfo=timezone.utc,
    )


def test_utc_datetime_preserves_none():
    utc_type = UTCDateTime()

    assert utc_type.process_bind_param(None, None) is None
    assert utc_type.process_result_value(None, None) is None
