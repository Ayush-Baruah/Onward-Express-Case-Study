from datetime import date
from decimal import Decimal
from movie_budget_enrichment.models import BudgetClaim
from pydantic import ValidationError

import pytest

# -------------------------
# Budget claim tests
# -------------------------


def test_valid_budget_claim():
    claim = BudgetClaim(
        imdb_id="tt1234567",
        amount=Decimal("85000000"),
        currency="USD",
        budget_type="production",
        budget_basis="gross",
        source_name="Example Trade Publication",
        source_url="https://example.com/movie-budget",
        source_type="trade_publication",
        evidence_quote="The film was produced on a budget of $85 million.",
        published_date=date(2019, 5, 10),
        source_reliability="high",
        claim_confidence="high",
        verification_status="verified",
    )

    assert claim.amount == Decimal("85000000")
    assert claim.currency == "USD"
    assert claim.budget_type == "production"
    assert claim.budget_basis == "gross"
    assert claim.source_type == "trade_publication"
    assert claim.source_reliability == "high"
    assert claim.claim_confidence == "high"
    assert claim.verification_status == "verified"


def test_total_budget_claim_can_define_its_scope():
    claim = BudgetClaim(
        imdb_id="tt1234567",
        amount=Decimal("120000000"),
        currency="USD",
        budget_type="total",
        budget_basis="unspecified",
        total_scope=["production", "marketing"],
        source_name="Example Publication",
        source_url="https://example.com/total-budget",
        source_type="news_publication",
        evidence_quote="The total cost of production and marketing was $120 million.",
        source_reliability="medium",
        claim_confidence="medium",
        verification_status="unverified",
    )

    assert claim.total_scope == ["production", "marketing"]


def test_total_budget_claim_can_have_unknown_scope():
    claim = BudgetClaim(
        imdb_id="tt1234567",
        amount=Decimal("120000000"),
        currency="USD",
        budget_type="total",
        budget_basis="unspecified",
        total_scope=None,
        source_name="Example Publication",
        source_url="https://example.com/total-budget",
        source_type="news_publication",
        evidence_quote="The film had a total budget of $120 million.",
        source_reliability="medium",
        claim_confidence="medium",
        verification_status="unverified",
    )

    assert claim.total_scope is None


def test_non_total_claim_cannot_define_total_scope():
    with pytest.raises(ValidationError):
        BudgetClaim(
            imdb_id="tt1234567",
            amount=Decimal("85000000"),
            currency="USD",
            budget_type="production",
            budget_basis="gross",
            total_scope=["production", "marketing"],
            source_name="Example Publication",
            source_url="https://example.com/budget",
            source_type="news_publication",
            evidence_quote="The film had a production budget of $85 million.",
            source_reliability="medium",
            claim_confidence="medium",
            verification_status="unverified",
        )


def test_budget_amount_must_be_positive():
    with pytest.raises(ValidationError):
        BudgetClaim(
            imdb_id="tt1234567",
            amount=Decimal("-100"),
            currency="USD",
            budget_type="production",
            budget_basis="gross",
            source_name="Example Publication",
            source_url="https://example.com/budget",
            source_type="news_publication",
            evidence_quote="The film had a production budget.",
            source_reliability="medium",
            claim_confidence="low",
            verification_status="unverified",
        )


def test_currency_must_have_three_letters():
    with pytest.raises(ValidationError):
        BudgetClaim(
            imdb_id="tt1234567",
            amount=Decimal("85000000"),
            currency="US",
            budget_type="production",
            budget_basis="gross",
            source_name="Example Publication",
            source_url="https://example.com/budget",
            source_type="news_publication",
            evidence_quote="The film had a production budget.",
            source_reliability="medium",
            claim_confidence="medium",
            verification_status="unverified",
        )


def test_evidence_quote_cannot_be_empty():
    with pytest.raises(ValidationError):
        BudgetClaim(
            imdb_id="tt1234567",
            amount=Decimal("85000000"),
            currency="USD",
            budget_type="production",
            budget_basis="gross",
            source_name="Example Publication",
            source_url="https://example.com/budget",
            source_type="news_publication",
            evidence_quote="   ",
            source_reliability="medium",
            claim_confidence="medium",
            verification_status="unverified",
        )


def test_source_url_must_be_valid():
    with pytest.raises(ValidationError):
        BudgetClaim(
            imdb_id="tt1234567",
            amount=Decimal("85000000"),
            currency="USD",
            budget_type="production",
            budget_basis="gross",
            source_name="Example Publication",
            source_url="not-a-url",
            source_type="news_publication",
            evidence_quote="The film had a production budget.",
            source_reliability="medium",
            claim_confidence="medium",
            verification_status="unverified",
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("budget_type", "advertising"),
        ("budget_basis", "estimated"),
        ("source_type", "excellent"),
        ("source_reliability", "excellent"),
        ("claim_confidence", "probably"),
        ("verification_status", "probably_true"),
    ],
)
def test_invalid_classification_values_are_rejected(field, value):
    data = {
        "imdb_id": "tt1234567",
        "amount": Decimal("85000000"),
        "currency": "USD",
        "budget_type": "production",
        "budget_basis": "gross",
        "source_name": "Example Publication",
        "source_url": "https://example.com/budget",
        "source_type": "news_publication",
        "evidence_quote": "The film had a production budget.",
        "source_reliability": "medium",
        "claim_confidence": "medium",
        "verification_status": "unverified",
    }

    data[field] = value

    with pytest.raises(ValidationError):
        BudgetClaim(**data)
