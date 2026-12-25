
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from movie_budget_enrichment.models import (
    Movie,
    BudgetClaim,
    ResearchOutcome,
)


# -------------------------
# Movie tests
# -------------------------

def test_movie_accepts_valid_data():
    movie = Movie(
        imdb_id="tt1234567",
        title="Example Movie",
        release_year=2019,
    )

    assert movie.imdb_id == "tt1234567"
    assert movie.title == "Example Movie"
    assert movie.release_year == 2019


def test_movie_rejects_invalid_imdb_id():
    with pytest.raises(ValidationError):
        Movie(
            imdb_id="1234567",
            title="Example Movie",
            release_year=2019,
        )


def test_movie_rejects_invalid_release_year():
    with pytest.raises(ValidationError):
        Movie(
            imdb_id="tt1234567",
            title="Example Movie",
            release_year=1800,
        )


def test_movie_rejects_empty_title():
    with pytest.raises(ValidationError):
        Movie(
            imdb_id="tt1234567",
            title="",
            release_year=2019,
        )


# -------------------------
# Budget claim tests
# -------------------------

def test_budget_claim_accepts_valid_data():
    claim = BudgetClaim(
        imdb_id="tt1234567",
        amount=Decimal("85000000"),
        currency="USD",
        budget_type="production",
        source_name="Example Trade Publication",
        source_url="https://example.com/movie-budget",
        evidence_quote="The film was produced on a budget of $85 million.",
        published_date=date(2019, 5, 10),
        source_reliability="trade_publication",
        verification_status="verified",
    )

    assert claim.amount == Decimal("85000000")
    assert claim.currency == "USD"
    assert claim.source_reliability == "trade_publication"
    assert claim.verification_status == "verified"


def test_budget_claim_rejects_negative_amount():
    with pytest.raises(ValidationError):
        BudgetClaim(
            imdb_id="tt1234567",
            amount=Decimal("-1000000"),
            currency="USD",
            budget_type="production",
            source_name="Example Publication",
            source_url="https://example.com",
            evidence_quote="The budget was negative.",
            source_reliability="unknown",
            verification_status="unverified",
        )


def test_budget_claim_rejects_invalid_currency():
    with pytest.raises(ValidationError):
        BudgetClaim(
            imdb_id="tt1234567",
            amount=Decimal("1000000"),
            currency="US",
            budget_type="production",
            source_name="Example Publication",
            source_url="https://example.com",
            evidence_quote="The budget was $1 million.",
            source_reliability="unknown",
            verification_status="unverified",
        )


def test_budget_claim_rejects_missing_evidence():
    with pytest.raises(ValidationError):
        BudgetClaim(
            imdb_id="tt1234567",
            amount=Decimal("1000000"),
            currency="USD",
            budget_type="production",
            source_name="Example Publication",
            source_url="https://example.com",
            evidence_quote="",
            source_reliability="unknown",
            verification_status="unverified",
        )


def test_budget_claim_rejects_invalid_source_url():
    with pytest.raises(ValidationError):
        BudgetClaim(
            imdb_id="tt1234567",
            amount=Decimal("1000000"),
            currency="USD",
            budget_type="production",
            source_name="Example Publication",
            source_url="not-a-url",
            evidence_quote="The budget was $1 million.",
            source_reliability="unknown",
            verification_status="unverified",
        )


def test_budget_claim_rejects_invalid_source_reliability():
    with pytest.raises(ValidationError):
        BudgetClaim(
            imdb_id="tt1234567",
            amount=Decimal("1000000"),
            currency="USD",
            budget_type="production",
            source_name="Example Publication",
            source_url="https://example.com",
            evidence_quote="The budget was $1 million.",
            source_reliability="excellent",
            verification_status="unverified",
        )


def test_budget_claim_rejects_invalid_verification_status():
    with pytest.raises(ValidationError):
        BudgetClaim(
            imdb_id="tt1234567",
            amount=Decimal("1000000"),
            currency="USD",
            budget_type="production",
            source_name="Example Publication",
            source_url="https://example.com",
            evidence_quote="The budget was $1 million.",
            source_reliability="unknown",
            verification_status="probably_true",
        )


# -------------------------
# Research outcome tests
# -------------------------

def test_research_outcome_accepts_not_found():
    outcome = ResearchOutcome(
        imdb_id="tt1234567",
        status="not_found",
        searched_at=datetime.now(timezone.utc),
        notes="No reliable production budget located.",
    )

    assert outcome.status == "not_found"
    assert outcome.imdb_id == "tt1234567"


def test_research_outcome_accepts_found():
    outcome = ResearchOutcome(
        imdb_id="tt1234567",
        status="found",
        searched_at=datetime.now(timezone.utc),
    )

    assert outcome.status == "found"


def test_research_outcome_rejects_invalid_status():
    with pytest.raises(ValidationError):
        ResearchOutcome(
            imdb_id="tt1234567",
            status="completed",
            searched_at=datetime.now(timezone.utc),
        )


def test_research_outcome_rejects_invalid_imdb_id():
    with pytest.raises(ValidationError):
        ResearchOutcome(
            imdb_id="1234567",
            status="not_found",
            searched_at=datetime.now(timezone.utc),
        )
