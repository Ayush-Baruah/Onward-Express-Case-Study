from datetime import datetime, timezone
from movie_budget_enrichment.models import ResearchOutcome
from pydantic import ValidationError

import pytest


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

    assert outcome.imdb_id == "tt1234567"
    assert outcome.status == "not_found"
    assert outcome.notes == "No reliable production budget located."


def test_research_outcome_accepts_found():
    outcome = ResearchOutcome(
        imdb_id="tt1234567",
        status="found",
        searched_at=datetime.now(timezone.utc),
    )

    assert outcome.status == "found"
    assert outcome.imdb_id == "tt1234567"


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

def test_research_outcome_accepts_failed():
    outcome = ResearchOutcome(
        imdb_id="tt1234567",
        status="failed",
        searched_at=datetime.now(timezone.utc),
        notes="Research interrupted by an unexpected error.",
    )

    assert outcome.status == "failed"