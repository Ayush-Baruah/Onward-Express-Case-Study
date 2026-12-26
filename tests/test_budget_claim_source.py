from datetime import date
from movie_budget_enrichment.models import BudgetClaimSource
from pydantic import ValidationError

import pytest


# -------------------------
# Budget claim source tests
# -------------------------


def test_budget_claim_source_accepts_valid_data():
    association = BudgetClaimSource(
        claim_id="claim_001",
        source_id="source_001",
        evidence_quote="The film was produced on a budget of $85 million.",
        published_date=date(2019, 5, 10),
    )

    assert association.claim_id == "claim_001"
    assert association.source_id == "source_001"
    assert association.evidence_quote == (
        "The film was produced on a budget of $85 million."
    )
    assert association.published_date == date(2019, 5, 10)


def test_published_date_can_be_omitted():
    association = BudgetClaimSource(
        claim_id="claim_001",
        source_id="source_001",
        evidence_quote="The film had a budget of $85 million.",
    )

    assert association.published_date is None


@pytest.mark.parametrize(
    "field",
    [
        "claim_id",
        "source_id",
        "evidence_quote",
    ],
)
def test_required_text_fields_cannot_be_empty(field):
    data = {
        "claim_id": "claim_001",
        "source_id": "source_001",
        "evidence_quote": "The film had a budget of $85 million.",
    }

    data[field] = "   "

    with pytest.raises(ValidationError):
        BudgetClaimSource(**data)


def test_published_date_must_be_valid():
    with pytest.raises(ValidationError):
        BudgetClaimSource(
            claim_id="claim_001",
            source_id="source_001",
            evidence_quote="The film had a budget of $85 million.",
            published_date="not-a-date",
        )