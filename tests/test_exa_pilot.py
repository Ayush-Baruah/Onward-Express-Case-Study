from types import SimpleNamespace

import json
import pytest
from pydantic import ValidationError

from movie_budget_enrichment.exa_pilot import (
    EXA_OUTPUT_SCHEMA,
    ExaResearchError,
    FinancialObservation,
    research_movie,
)
from movie_budget_enrichment.models import Movie


def make_movie():
    return Movie(imdb_id="tt0111161", title="The Shawshank Redemption",
                 release_year=1994, genres=["Drama"])


def make_response(content):
    result = SimpleNamespace(
        url="https://example.com/film",
        title="Film financial details",
        author="Reporter Name",
        highlights=[
            "The film had a production budget of $25 million.",
            "Its worldwide box office gross was $73 million.",
        ],
    )
    return SimpleNamespace(output=SimpleNamespace(content=content), results=[result])


class FakeExa:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def search(self, **kwargs):
        self.calls.append(kwargs)
        return self.response


def test_output_schema_respects_exa_property_limit():
    items = EXA_OUTPUT_SCHEMA["properties"]["observations"]["items"]["properties"]
    assert len(EXA_OUTPUT_SCHEMA["properties"]) + len(items) == 10


def test_production_budget_requires_type_and_basis():
    with pytest.raises(ValidationError):
        FinancialObservation.model_validate({
            "financial_metric": "production_budget", "amount": 25_000_000,
            "currency": "USD", "budget_type": None, "budget_basis": None,
            "total_scope": None, "source_name": "Example",
            "source_url": "https://example.com/film",
            "evidence_quote": "Budget was $25 million.",
        })


def test_worldwide_gross_rejects_budget_fields():
    with pytest.raises(ValidationError):
        FinancialObservation.model_validate({
            "financial_metric": "worldwide_gross", "amount": 73_000_000,
            "currency": "USD", "budget_type": "production",
            "budget_basis": "gross", "total_scope": None,
            "source_name": "Example", "source_url": "https://example.com/film",
            "evidence_quote": "Worldwide gross was $73 million.",
        })


def test_single_search_returns_multiple_observations():
    content = {"observations": [
        {
            "financial_metric": "production_budget", "amount": 25_000_000,
            "currency": "USD", "budget_type": "production",
            "budget_basis": "unspecified", "total_scope": None,
            "source_name": "Example Publication",
            "source_url": "https://example.com/film",
            "evidence_quote": "The film had a production budget of $25 million.",
        },
        {
            "financial_metric": "worldwide_gross", "amount": 73_000_000,
            "currency": "USD", "budget_type": None, "budget_basis": None,
            "total_scope": None, "source_name": "Example Publication",
            "source_url": "https://example.com/film",
            "evidence_quote": "Its worldwide box office gross was $73 million.",
        },
    ]}
    client = FakeExa(make_response(content))
    result = research_movie(client, make_movie())

    assert len(client.calls) == 1
    assert client.calls[0]["type"] == "deep"
    assert client.calls[0]["contents"] == {"highlights": True}
    assert len(result["observations"]) == 2
    assert result["observations"][0]["source_author"] == "Reporter Name"
    assert result["observations"][0]["quote_found_in_highlights"] is True


def test_rejects_source_url_not_returned_by_exa():
    content = {"observations": [{
        "financial_metric": "worldwide_gross", "amount": 73_000_000,
        "currency": "USD", "budget_type": None, "budget_basis": None,
        "total_scope": None, "source_name": "Other Source",
        "source_url": "https://not-retrieved.example/film",
        "evidence_quote": "Worldwide gross was $73 million.",
    }]}
    with pytest.raises(ExaResearchError, match="absent from Exa"):
        research_movie(FakeExa(make_response(content)), make_movie())


def test_rejects_invalid_structured_output():
    with pytest.raises(ExaResearchError):
        research_movie(FakeExa(make_response("not json")), make_movie())

def test_research_attempts_are_preserved_independently(tmp_path):
    from movie_budget_enrichment.exa_pilot import run_pilot

    movie = make_movie()
    output_dir = tmp_path / "research"

    # First attempt: Exa returns invalid structured output.
    failed_client = FakeExa(make_response("not json"))

    first_summary = run_pilot(
        failed_client,
        [movie],
        output_dir,
    )

    assert first_summary["failed"] == 1

    # Second attempt: Exa returns valid financial observations.
    content = {"observations": [
        {
            "financial_metric": "production_budget",
            "amount": 25_000_000,
            "currency": "USD",
            "budget_type": "production",
            "budget_basis": "unspecified",
            "total_scope": None,
            "source_name": "Example Publication",
            "source_url": "https://example.com/film",
            "evidence_quote": "The film had a production budget of $25 million.",
        },
        {
            "financial_metric": "worldwide_gross",
            "amount": 73_000_000,
            "currency": "USD",
            "budget_type": None,
            "budget_basis": None,
            "total_scope": None,
            "source_name": "Example Publication",
            "source_url": "https://example.com/film",
            "evidence_quote": "Its worldwide box office gross was $73 million.",
        },
    ]}

    successful_client = FakeExa(make_response(content))

    second_summary = run_pilot(
        successful_client,
        [movie],
        output_dir,
    )

    assert second_summary["completed"] == 1

    movie_dir = output_dir / movie.imdb_id

    attempts = list(movie_dir.iterdir())
    assert len(attempts) == 2

    # Each attempt must have its own raw and results directories.
    for attempt_dir in attempts:
        assert (attempt_dir / "raw").is_dir()
        assert (attempt_dir / "results").is_dir()

    # Both attempts must have distinct IDs and preserved outcomes.
    result_files = [
        path
        for attempt_dir in attempts
        for path in (attempt_dir / "results").glob("*.json")
    ]

    assert len(result_files) == 2

    records = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in result_files
    ]

    assert len({record["attempt_id"] for record in records}) == 2

    failed_record = next(
        record for record in records
        if record["status"] == "failed"
    )
    successful_record = next(
        record for record in records
        if record["status"] != "failed"
    )

    assert failed_record["error"]
    assert len(successful_record["observations"]) == 2

def test_completed_research_is_skipped_on_rerun(tmp_path):
    from movie_budget_enrichment.exa_pilot import run_pilot

    movie = make_movie()
    output_dir = tmp_path / "research"

    content = {"observations": []}
    client = FakeExa(make_response(content))

    first_summary = run_pilot(client, [movie], output_dir)
    second_summary = run_pilot(client, [movie], output_dir)

    assert first_summary["completed"] == 1
    assert second_summary["skipped_existing"] == 1

    # Only one Exa request should have occurred.
    assert len(client.calls) == 1

    # Only one attempt directory should exist.
    movie_dir = output_dir / movie.imdb_id
    attempts = list(movie_dir.glob("attempt_*"))

    assert len(attempts) == 1