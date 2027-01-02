from datetime import date

import pytest
from pydantic import ValidationError

from movie_budget_enrichment.models import Evidence, BudgetClaimSourceEvidence


def test_evidence_accepts_quote_and_optional_published_date():
    evidence = Evidence(
        evidence_id="evidence_001",
        source_id="source_001",
        evidence_quote="The film had a budget of $85 million.",
        published_date=date(2019, 5, 10),
    )

    assert evidence.evidence_id == "evidence_001"
    assert evidence.source_id == "source_001"
    assert evidence.evidence_quote == "The film had a budget of $85 million."
    assert evidence.published_date == date(2019, 5, 10)


@pytest.mark.parametrize("field", ["evidence_id", "source_id", "evidence_quote"])
def test_evidence_rejects_blank_required_text(field):
    data = {
        "evidence_id": "evidence_001",
        "source_id": "source_001",
        "evidence_quote": "The reported budget was $85 million.",
    }
    data[field] = "   "

    with pytest.raises(ValidationError):
        Evidence(**data)


def test_claim_evidence_association_accepts_valid_ids():
    association = BudgetClaimSourceEvidence(
        claim_id="claim_001",
        evidence_id="evidence_001",
    )

    assert association.claim_id == "claim_001"
    assert association.evidence_id == "evidence_001"
