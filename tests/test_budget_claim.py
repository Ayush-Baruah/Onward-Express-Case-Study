from decimal import Decimal
from movie_budget_enrichment.models import BudgetClaim
from pydantic import ValidationError

import pytest


# -------------------------
# Budget claim tests
# -------------------------


def valid_budget_claim_data():
    return {
        "claim_id": "claim_001",
        "imdb_id": "tt1234567",
        "financial_metric": "production_budget",
        "amount": Decimal("85000000"),
        "currency": "USD",
        "budget_type": "production",
        "budget_basis": "gross",
        "claim_confidence": "high",
        "confidence_score": 0.95,
        "verification_status": "verified",
    }


def test_budget_claim_accepts_valid_data():
    claim = BudgetClaim(**valid_budget_claim_data())

    assert claim.claim_id == "claim_001"
    assert claim.imdb_id == "tt1234567"
    assert claim.amount == Decimal("85000000")
    assert claim.currency == "USD"
    assert claim.budget_type == "production"
    assert claim.budget_basis == "gross"
    assert claim.claim_confidence == "high"
    assert claim.confidence_score == 0.95
    assert claim.verification_status == "verified"


def test_budget_claim_accepts_missing_exa_confidence_fields():
    data = valid_budget_claim_data()
    data.pop("claim_confidence")
    data.pop("confidence_score")
    data.pop("verification_status")

    claim = BudgetClaim(**data)

    assert claim.claim_confidence is None
    assert claim.confidence_score is None
    assert claim.verification_status is None


def test_total_budget_claim_can_define_its_scope():
    data = valid_budget_claim_data()
    data.update({
        "budget_type": "total",
        "budget_basis": "unspecified",
        "total_scope": ["production", "marketing"],
    })

    claim = BudgetClaim(**data)

    assert claim.total_scope == ["production", "marketing"]


def test_total_budget_claim_can_have_unknown_scope():
    data = valid_budget_claim_data()
    data.update({
        "budget_type": "total",
        "budget_basis": "unspecified",
        "total_scope": None,
    })

    claim = BudgetClaim(**data)

    assert claim.total_scope is None


def test_non_total_claim_cannot_define_total_scope():
    data = valid_budget_claim_data()
    data["total_scope"] = ["production", "marketing"]

    with pytest.raises(ValidationError):
        BudgetClaim(**data)


def test_budget_amount_cannot_be_negative():
    data = valid_budget_claim_data()
    data["amount"] = Decimal("-100")

    with pytest.raises(ValidationError):
        BudgetClaim(**data)


def test_currency_must_have_three_uppercase_letters():
    invalid_currencies = [
        "US",
        "USDD",
        "usd",
        "U1D",
    ]

    for currency in invalid_currencies:
        data = valid_budget_claim_data()
        data["currency"] = currency

        with pytest.raises(ValidationError):
            BudgetClaim(**data)


def test_budget_claim_rejects_invalid_imdb_id():
    data = valid_budget_claim_data()
    data["imdb_id"] = "1234567"

    with pytest.raises(ValidationError):
        BudgetClaim(**data)


def test_budget_claim_rejects_empty_claim_id():
    data = valid_budget_claim_data()
    data["claim_id"] = "   "

    with pytest.raises(ValidationError):
        BudgetClaim(**data)


@pytest.mark.parametrize(
    "confidence_score",
    [-0.1, 1.1, -1, 2],
)
def test_confidence_score_must_be_between_zero_and_one(confidence_score):
    data = valid_budget_claim_data()
    data["confidence_score"] = confidence_score

    with pytest.raises(ValidationError):
        BudgetClaim(**data)


@pytest.mark.parametrize(
    "field,value",
    [
        ("budget_type", "advertising"),
        ("budget_basis", "estimated"),
        ("claim_confidence", "excellent"),
        ("verification_status", "probably_true"),
    ],
)
def test_invalid_classification_values_are_rejected(field, value):
    data = valid_budget_claim_data()
    data[field] = value

    with pytest.raises(ValidationError):
        BudgetClaim(**data)


@pytest.mark.parametrize(
    "invalid_scope",
    [
        ["production", "advertising"],
        ["total"],
        ["unknown"],
    ],
)
def test_total_scope_rejects_invalid_budget_types(invalid_scope):
    data = valid_budget_claim_data()
    data.update({
        "budget_type": "total",
        "total_scope": invalid_scope,
    })

    with pytest.raises(ValidationError):
        BudgetClaim(**data)


# -------------------------
# Financial metric tests
# -------------------------


def test_worldwide_gross_claim_accepts_valid_data():
    data = valid_budget_claim_data()
    data.update({
        "financial_metric": "worldwide_gross",
        "amount": Decimal("450000000"),
        "budget_type": None,
        "budget_basis": None,
    })

    claim = BudgetClaim(**data)

    assert claim.financial_metric == "worldwide_gross"
    assert claim.amount == Decimal("450000000")
    assert claim.budget_type is None
    assert claim.budget_basis is None
    assert claim.total_scope is None


@pytest.mark.parametrize(
    "field,value",
    [
        ("budget_type", "production"),
        ("budget_basis", "gross"),
        ("total_scope", ["production", "marketing"]),
    ],
)
def test_worldwide_gross_rejects_budget_specific_fields(field, value):
    data = valid_budget_claim_data()
    data.update({
        "financial_metric": "worldwide_gross",
        "budget_type": None,
        "budget_basis": None,
        "total_scope": None,
    })
    data[field] = value

    with pytest.raises(ValidationError):
        BudgetClaim(**data)


def test_production_budget_requires_budget_type():
    data = valid_budget_claim_data()
    data["budget_type"] = None

    with pytest.raises(ValidationError):
        BudgetClaim(**data)


def test_production_budget_requires_budget_basis():
    data = valid_budget_claim_data()
    data["budget_basis"] = None

    with pytest.raises(ValidationError):
        BudgetClaim(**data)


def test_zero_budget_amount_is_accepted():
    data = valid_budget_claim_data()
    data["amount"] = Decimal("0")

    claim = BudgetClaim(**data)

    assert claim.amount == Decimal("0")


@pytest.mark.parametrize(
    "amount",
    [
        Decimal("NaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
    ],
)
def test_budget_amount_must_be_finite(amount):
    data = valid_budget_claim_data()
    data["amount"] = amount

    with pytest.raises(ValidationError):
        BudgetClaim(**data)


def test_total_scope_cannot_be_empty():
    data = valid_budget_claim_data()
    data.update({
        "budget_type": "total",
        "budget_basis": "unspecified",
        "total_scope": [],
    })

    with pytest.raises(ValidationError):
        BudgetClaim(**data)


def test_total_scope_cannot_contain_duplicates():
    data = valid_budget_claim_data()
    data.update({
        "budget_type": "total",
        "budget_basis": "unspecified",
        "total_scope": ["production", "production"],
    })

    with pytest.raises(ValidationError):
        BudgetClaim(**data)
