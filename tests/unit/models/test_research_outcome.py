
from datetime import datetime, timezone, timedelta

import pytest
from pydantic import ValidationError

from movie_budget_enrichment.models import ResearchOutcome


# ============================================================
# Helpers
# ============================================================

def make_outcome(**overrides):
    data = {
        "attempt_id": "attempt_001",
        "imdb_id": "tt1234567",
        "financial_metric": "production_budget",
        "status": "found",
        "searched_at": datetime.now(timezone.utc),
        "notes": "Reliable production budget located.",
    }

    data.update(overrides)

    return ResearchOutcome(**data)


# ============================================================
# Valid Research Outcomes
# ============================================================

def test_research_outcome_accepts_found():
    outcome = make_outcome()

    assert outcome.attempt_id == "attempt_001"
    assert outcome.imdb_id == "tt1234567"
    assert outcome.financial_metric == "production_budget"
    assert outcome.status == "found"


def test_research_outcome_accepts_not_found():
    outcome = make_outcome(
        status="not_found",
        notes="No reliable production budget located.",
    )

    assert outcome.status == "not_found"


def test_research_outcome_accepts_failed():
    outcome = make_outcome(
        status="failed",
        notes="Research website was inaccessible.",
    )

    assert outcome.status == "failed"


def test_research_outcome_accepts_invalid_output():
    outcome = make_outcome(status="invalid_output")

    assert outcome.status == "invalid_output"


def test_research_outcome_accepts_omitted_notes():
    outcome = make_outcome(notes=None)

    assert outcome.notes is None


# ============================================================
# Field Validation
# ============================================================

def test_research_outcome_rejects_blank_attempt_id():
    with pytest.raises(ValidationError):
        make_outcome(attempt_id="   ")


def test_research_outcome_rejects_invalid_imdb_id():
    with pytest.raises(ValidationError):
        make_outcome(imdb_id="1234567")


def test_research_outcome_rejects_invalid_status():
    with pytest.raises(ValidationError):
        make_outcome(status="completed")


def test_research_outcome_rejects_invalid_financial_metric():
    with pytest.raises(ValidationError):
        make_outcome(financial_metric="marketing_budget")


def test_research_outcome_rejects_blank_notes():
    with pytest.raises(ValidationError):
        make_outcome(notes="   ")


# ============================================================
# Timestamp Validation
# ============================================================

def test_research_outcome_rejects_naive_timestamp():
    with pytest.raises(ValidationError):
        make_outcome(
            searched_at=datetime(2026, 12, 29, 12, 0)
        )


def test_research_outcome_accepts_utc_timestamp():
    timestamp = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)

    outcome = make_outcome(searched_at=timestamp)

    assert outcome.searched_at == timestamp


def test_research_outcome_accepts_other_timezone_offsets():
    timestamp = datetime(
        2026, 12, 29, 12, 0,
        tzinfo=timezone(timedelta(hours=-8))
    )

    outcome = make_outcome(searched_at=timestamp)

    assert outcome.searched_at == timestamp


# ============================================================
# Research History
# ============================================================

def test_research_outcome_allows_multiple_attempts_for_same_movie():
    first_attempt = make_outcome(
        attempt_id="attempt_001",
        status="not_found",
    )

    second_attempt = make_outcome(
        attempt_id="attempt_002",
        status="found",
    )

    assert first_attempt.imdb_id == second_attempt.imdb_id
    assert first_attempt.financial_metric == second_attempt.financial_metric

    assert first_attempt.status == "not_found"
    assert second_attempt.status == "found"


def test_research_outcome_allows_different_metrics_for_same_movie():
    budget_attempt = make_outcome(
        attempt_id="attempt_001",
        financial_metric="production_budget",
    )

    gross_attempt = make_outcome(
        attempt_id="attempt_002",
        financial_metric="worldwide_gross",
    )

    assert budget_attempt.imdb_id == gross_attempt.imdb_id
    assert budget_attempt.financial_metric != gross_attempt.financial_metric


def test_research_outcome_preserves_independent_attempt_data():
    first_attempt = make_outcome(
        attempt_id="attempt_001",
        status="not_found",
        notes="No budget information located.",
    )

    second_attempt = make_outcome(
        attempt_id="attempt_002",
        status="failed",
        notes="Research website inaccessible.",
    )

    assert first_attempt.status == "not_found"
    assert second_attempt.status == "failed"

    assert first_attempt.notes != second_attempt.notes
    assert first_attempt.attempt_id != second_attempt.attempt_id


def test_one_attempt_can_have_two_metric_outcomes():
    timestamp = datetime.now(timezone.utc)

    production = make_outcome(
        attempt_id="attempt_shared",
        financial_metric="production_budget",
        status="found",
        searched_at=timestamp,
    )
    gross = make_outcome(
        attempt_id="attempt_shared",
        financial_metric="worldwide_gross",
        status="invalid_output",
        searched_at=timestamp,
    )

    assert production.attempt_id == gross.attempt_id
    assert production.financial_metric == "production_budget"
    assert gross.financial_metric == "worldwide_gross"


outcome = make_outcome()

print(outcome)
print(outcome.model_dump())
print(hasattr(outcome, "attempt_id"))
print(hasattr(outcome, "financial_metric"))