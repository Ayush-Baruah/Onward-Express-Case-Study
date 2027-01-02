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
    )

    assert association.claim_id == "claim_001"
    assert association.source_id == "source_001"


@pytest.mark.parametrize(
    "field",
    [
        "claim_id",
        "source_id",
    ],
)
def test_required_text_fields_cannot_be_empty(field):
    data = {
        "claim_id": "claim_001",
        "source_id": "source_001",
    }

    data[field] = "   "

    with pytest.raises(ValidationError):
        BudgetClaimSource(**data)