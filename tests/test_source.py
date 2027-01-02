from movie_budget_enrichment.models import Source
from pydantic import ValidationError

import pytest


# -------------------------
# Source tests
# -------------------------


def test_source_accepts_valid_data():
    source = Source(
        source_id="source_001",
        source_publisher="Variety",
        source_author="Jane Doe",
        source_url="https://variety.com/example",
        source_type="trade_publication",
        source_reliability="high",
    )

    assert source.source_id == "source_001"
    assert source.source_publisher == "Variety"
    assert source.source_author == "Jane Doe"
    assert str(source.source_url) == "https://variety.com/example"
    assert source.source_type == "trade_publication"
    assert source.source_reliability == "high"


def test_source_reliability_defaults_to_unknown():
    source = Source(
        source_id="source_001",
        source_publisher="Variety",
        source_author="Jane Doe",
        source_url="https://variety.com/example",
        source_type="trade_publication",
    )

    assert source.source_reliability == "unknown"


def test_source_accepts_missing_exa_author_and_type():
    source = Source(
        source_id="source_001",
        source_publisher="Example Publication",
        source_url="https://example.com/film",
        source_author=None,
    )

    assert source.source_author is None
    assert source.source_type == "unknown"


def test_source_rejects_empty_source_id():
    with pytest.raises(ValidationError):
        Source(
            source_id="   ",
            source_publisher="Variety",
            source_author="Jane Doe",
            source_url="https://variety.com/example",
            source_type="trade_publication",
        )


def test_source_rejects_empty_source_publisher():
    with pytest.raises(ValidationError):
        Source(
            source_id="source_001",
            source_publisher="   ",
            source_author="Jane Doe",
            source_url="https://variety.com/example",
            source_type="trade_publication",
        )


def test_source_rejects_invalid_url():
    with pytest.raises(ValidationError):
        Source(
            source_id="source_001",
            source_publisher="Variety",
            source_author="Jane Doe",
            source_url="not-a-url",
            source_type="trade_publication",
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_type", "blog"),
        ("source_reliability", "excellent"),
    ],
)
def test_source_rejects_invalid_classification_values(field, value):
    data = {
        "source_id": "source_001",
        "source_name": "Variety",
        "source_author": "Jane Doe",
        "source_url": "https://variety.com/example",
        "source_type": "trade_publication",
        "source_reliability": "high",
    }

    data[field] = value

    with pytest.raises(ValidationError):
        Source(**data)
