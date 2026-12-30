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

def make_budget_observation():
    return {
        "financial_metric": "production_budget",
        "amount": 25_000_000,
        "currency": "USD",
        "budget_type": "production",
        "budget_basis": "unspecified",
        "total_scope": None,
        "source_name": "Example Publication",
        "source_url": "https://example.com/film",
        "evidence_quote": "The film had a production budget of $25 million.",
    }


def make_gross_observation():
    return {
        "financial_metric": "worldwide_gross",
        "amount": 73_000_000,
        "currency": "USD",
        "budget_type": None,
        "budget_basis": None,
        "total_scope": None,
        "source_name": "Example Publication",
        "source_url": "https://example.com/film",
        "evidence_quote": "Its worldwide box office gross was $73 million.",
    }


def read_attempt_records(output_dir, imdb_id):
    movie_dir = output_dir / imdb_id

    return [
        json.loads(
            (attempt_dir / "results" / "outcome.json").read_text(
                encoding="utf-8"
            )
        )
        for attempt_dir in sorted(movie_dir.glob("attempt_*"))
    ]


def get_metric_statuses(record):
    return {
        outcome["financial_metric"]: outcome["status"]
        for outcome in record["metric_outcomes"]
    }


class FakeExa:
    def __init__(self, response):
        self.responses = [response]
        self.calls = []

    def search(self, **kwargs):
        self.calls.append(kwargs)

        if not self.responses:
            raise AssertionError("FakeExa has no more responses configured.")

        response = self.responses.pop(0)

        if isinstance(response, BaseException):
            raise response

        return response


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


def test_source_url_not_returned_by_exa_is_recorded_as_validation_error():
    content = {"observations": [{
        "financial_metric": "worldwide_gross", "amount": 73_000_000,
        "currency": "USD", "budget_type": None, "budget_basis": None,
        "total_scope": None, "source_name": "Other Source",
        "source_url": "https://not-retrieved.example/film",
        "evidence_quote": "Worldwide gross was $73 million.",
    }]}
    result = research_movie(FakeExa(make_response(content)), make_movie())

    assert result["observations"] == []
    assert len(result["validation_errors"]) == 1
    assert "absent from Exa" in result["validation_errors"][0]["error"]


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


def test_failed_research_is_eligible_for_retry(tmp_path):
    from movie_budget_enrichment.exa_pilot import run_pilot

    movie = make_movie()
    output_dir = tmp_path / "research"

    # First request fails.
    failing_client = FakeExa(RuntimeError("Exa request failed"))

    first_summary = run_pilot(failing_client, [movie], output_dir)

    assert first_summary["failed"] == 1

    # Second request should retry the same movie.
    successful_client = FakeExa(make_response({"observations": []}))

    second_summary = run_pilot(successful_client, [movie], output_dir)

    assert second_summary["completed"] == 1
    assert len(successful_client.calls) == 1

    # Both research attempts must remain preserved.
    movie_dir = output_dir / movie.imdb_id
    attempts = list(movie_dir.glob("attempt_*"))

    assert len(attempts) == 2

def test_metric_outcomes_are_recorded_independently(tmp_path):
    from movie_budget_enrichment.exa_pilot import run_pilot

    movie = make_movie()
    output_dir = tmp_path / "research"

    content = {
        "observations": [make_budget_observation()]
    }

    client = FakeExa(make_response(content))

    summary = run_pilot(client, [movie], output_dir)

    assert summary["completed"] == 1

    records = read_attempt_records(output_dir, movie.imdb_id)

    assert len(records) == 1

    statuses = get_metric_statuses(records[0])

    assert statuses == {
        "production_budget": "found",
        "worldwide_gross": "not_found",
    }

    assert len(records[0]["observations"]) == 1

def test_only_missing_metric_is_researched_on_rerun(tmp_path):
    from movie_budget_enrichment.exa_pilot import run_pilot

    movie = make_movie()
    output_dir = tmp_path / "research"

    client = FakeExa(
        make_response({
            "observations": [make_budget_observation()]
        })
    )

    first_summary = run_pilot(client, [movie], output_dir)

    assert first_summary["completed"] == 1

    # The second response supplies the previously missing gross.
    client.responses.append(
        make_response({
            "observations": [make_gross_observation()]
        })
    )

    second_summary = run_pilot(client, [movie], output_dir)

    assert second_summary["completed"] == 1
    assert len(client.calls) == 2

    # The second request must specifically target worldwide gross.
    second_query = client.calls[1]["query"].casefold()

    assert "worldwide" in second_query
    assert "gross" in second_query
    assert "production budget" not in second_query

    records = read_attempt_records(output_dir, movie.imdb_id)

    assert len(records) == 2

    # The original budget observation must remain preserved.
    assert records[0]["observations"][0]["financial_metric"] == (
        "production_budget"
    )

    # The second attempt should only contain the gross outcome.
    assert get_metric_statuses(records[1]) == {
        "worldwide_gross": "found",
    }

def test_both_missing_metrics_are_researched_on_rerun(tmp_path):
    from movie_budget_enrichment.exa_pilot import run_pilot

    movie = make_movie()
    output_dir = tmp_path / "research"

    client = FakeExa(
        make_response({"observations": []})
    )

    first_summary = run_pilot(client, [movie], output_dir)

    assert first_summary["completed"] == 1

    client.responses.append(
        make_response({
            "observations": [
                make_budget_observation(),
                make_gross_observation(),
            ]
        })
    )

    second_summary = run_pilot(client, [movie], output_dir)

    assert second_summary["completed"] == 1
    assert len(client.calls) == 2

    # The second request must target both metrics.
    second_query = client.calls[1]["query"].casefold()

    assert "production budget" in second_query
    assert "worldwide" in second_query
    assert "gross" in second_query

    records = read_attempt_records(output_dir, movie.imdb_id)

    assert len(records) == 2

    assert get_metric_statuses(records[0]) == {
        "production_budget": "not_found",
        "worldwide_gross": "not_found",
    }

    assert get_metric_statuses(records[1]) == {
        "production_budget": "found",
        "worldwide_gross": "found",
    }

def test_failed_metric_research_does_not_erase_found_metric(tmp_path):
    from movie_budget_enrichment.exa_pilot import run_pilot

    movie = make_movie()
    output_dir = tmp_path / "research"

    client = FakeExa(
        make_response({
            "observations": [make_budget_observation()]
        })
    )

    first_summary = run_pilot(client, [movie], output_dir)

    assert first_summary["completed"] == 1

    # The follow-up request for worldwide gross fails.
    client.responses.append(
        RuntimeError("Exa request failed")
    )

    second_summary = run_pilot(client, [movie], output_dir)

    assert second_summary["failed"] == 1
    assert len(client.calls) == 2

    records = read_attempt_records(output_dir, movie.imdb_id)

    assert len(records) == 2

    # Original budget result remains intact.
    assert records[0]["observations"][0]["financial_metric"] == (
        "production_budget"
    )

    assert get_metric_statuses(records[0]) == {
        "production_budget": "found",
        "worldwide_gross": "not_found",
    }

    # The failed follow-up must not overwrite the original outcome.
    assert get_metric_statuses(records[1]) == {
        "worldwide_gross": "failed",
    }


def test_metric_becomes_consistently_not_found_after_three_attempts(tmp_path):
    from movie_budget_enrichment.exa_pilot import run_pilot

    movie = make_movie()
    output_dir = tmp_path / "research"

    client = FakeExa(make_response({"observations": []}))

    # First unsuccessful attempt.
    first = run_pilot(client, [movie], output_dir)
    assert first["completed"] == 1

    # Second unsuccessful attempt.
    client.responses.append(make_response({"observations": []}))
    second = run_pilot(client, [movie], output_dir)
    assert second["completed"] == 1

    # Third unsuccessful attempt reaches the threshold.
    client.responses.append(make_response({"observations": []}))
    third = run_pilot(client, [movie], output_dir)
    assert third["completed"] == 1

    records = read_attempt_records(output_dir, movie.imdb_id)

    assert len(records) == 3

    assert get_metric_statuses(records[0]) == {
        "production_budget": "not_found",
        "worldwide_gross": "not_found",
    }

    assert get_metric_statuses(records[1]) == {
        "production_budget": "not_found",
        "worldwide_gross": "not_found",
    }

    assert get_metric_statuses(records[2]) == {
        "production_budget": "consistently_not_found",
        "worldwide_gross": "consistently_not_found",
    }

    # Both metrics are terminal, so another normal run should skip.
    fourth = run_pilot(client, [movie], output_dir)

    assert fourth["skipped_existing"] == 1
    assert len(client.calls) == 3


def test_failed_attempt_does_not_count_toward_not_found_threshold(tmp_path):
    from movie_budget_enrichment.exa_pilot import run_pilot

    movie = make_movie()
    output_dir = tmp_path / "research"

    client = FakeExa(make_response({"observations": []}))

    # First completed attempt: both metrics not found.
    first = run_pilot(client, [movie], output_dir)
    assert first["completed"] == 1

    # Second attempt fails. It must not count toward the threshold.
    client.responses.append(RuntimeError("Exa request failed"))

    second = run_pilot(client, [movie], output_dir)
    assert second["failed"] == 1

    # Third attempt is only the second completed not_found attempt.
    client.responses.append(make_response({"observations": []}))

    third = run_pilot(client, [movie], output_dir)
    assert third["completed"] == 1

    records = read_attempt_records(output_dir, movie.imdb_id)

    assert len(records) == 3

    assert get_metric_statuses(records[0]) == {
        "production_budget": "not_found",
        "worldwide_gross": "not_found",
    }

    assert records[1]["status"] == "failed"

    assert get_metric_statuses(records[2]) == {
        "production_budget": "not_found",
        "worldwide_gross": "not_found",
    }

    # A fourth completed unsuccessful attempt should reach the threshold.
    client.responses.append(make_response({"observations": []}))

    fourth = run_pilot(client, [movie], output_dir)

    assert fourth["completed"] == 1

    records = read_attempt_records(output_dir, movie.imdb_id)

    assert get_metric_statuses(records[3]) == {
        "production_budget": "consistently_not_found",
        "worldwide_gross": "consistently_not_found",
    }


def test_consistently_not_found_is_independent_between_metrics(tmp_path):
    from movie_budget_enrichment.exa_pilot import run_pilot

    movie = make_movie()
    output_dir = tmp_path / "research"

    client = FakeExa(
        make_response({
            "observations": [make_budget_observation()]
        })
    )

    # First attempt finds budget but not gross.
    first = run_pilot(client, [movie], output_dir)
    assert first["completed"] == 1

    # Three subsequent attempts search only for the missing gross.
    for _ in range(3):
        client.responses.append(
            make_response({"observations": []})
        )

        summary = run_pilot(client, [movie], output_dir)
        assert summary["completed"] == 1

    records = read_attempt_records(output_dir, movie.imdb_id)

    assert len(records) == 4

    # The original budget result remains found.
    assert get_metric_statuses(records[0]) == {
        "production_budget": "found",
        "worldwide_gross": "not_found",
    }

    # Follow-up attempts concern only worldwide gross.
    assert get_metric_statuses(records[1]) == {
        "worldwide_gross": "not_found",
    }

    assert get_metric_statuses(records[2]) == {
        "worldwide_gross": "not_found",
    }

    assert get_metric_statuses(records[3]) == {
        "worldwide_gross": "consistently_not_found",
    }

    # Both metrics are now terminal, so no further search is needed.
    final_summary = run_pilot(client, [movie], output_dir)

    assert final_summary["skipped_existing"] == 1
    assert len(client.calls) == 4


def test_research_movie_keeps_valid_observations_when_another_is_invalid():
    invalid_gross = make_gross_observation()
    invalid_gross["budget_type"] = "production"
    invalid_gross["budget_basis"] = "gross"

    result = research_movie(
        FakeExa(make_response({
            "observations": [make_budget_observation(), invalid_gross]
        })),
        make_movie(),
    )

    assert [item["financial_metric"] for item in result["observations"]] == [
        "production_budget"
    ]
    assert len(result["validation_errors"]) == 1
    error = result["validation_errors"][0]
    assert error["observation_index"] == 1
    assert error["financial_metric"] == "worldwide_gross"
    assert error["error_type"] == "ValidationError"
    assert error["raw_observation"] == invalid_gross


def test_invalid_source_url_is_recorded_without_discarding_other_observations():
    invalid_gross = make_gross_observation()
    invalid_gross["source_url"] = "https://not-retrieved.example/film"

    result = research_movie(
        FakeExa(make_response({
            "observations": [make_budget_observation(), invalid_gross]
        })),
        make_movie(),
    )

    assert [item["financial_metric"] for item in result["observations"]] == [
        "production_budget"
    ]
    assert len(result["validation_errors"]) == 1
    assert result["validation_errors"][0]["observation_index"] == 1
    assert result["validation_errors"][0]["financial_metric"] == "worldwide_gross"
    assert "absent from Exa" in result["validation_errors"][0]["error"]


def test_unattributable_invalid_observation_marks_unresolved_metric_outputs(tmp_path):
    from movie_budget_enrichment.exa_pilot import run_pilot

    malformed = {
        "financial_metric": "unknown_metric",
        "amount": 73_000_000,
        "currency": "USD",
    }
    output_dir = tmp_path / "research"

    summary = run_pilot(
        FakeExa(make_response({"observations": [malformed]})),
        [make_movie()],
        output_dir,
    )

    assert summary["completed"] == 1
    record = read_attempt_records(output_dir, make_movie().imdb_id)[0]
    assert get_metric_statuses(record) == {
        "production_budget": "invalid_output",
        "worldwide_gross": "invalid_output",
    }
    assert len(record["validation_errors"]) == 1


def test_invalid_output_does_not_count_toward_not_found_threshold(tmp_path):
    from movie_budget_enrichment.exa_pilot import run_pilot

    movie = make_movie()
    output_dir = tmp_path / "research"
    invalid_gross = make_gross_observation()
    invalid_gross["budget_type"] = "production"
    invalid_gross["budget_basis"] = "gross"

    client = FakeExa(make_response({
        "observations": [make_budget_observation(), invalid_gross]
    }))

    first = run_pilot(client, [movie], output_dir)
    assert first["completed"] == 1

    first_record = read_attempt_records(output_dir, movie.imdb_id)[0]
    assert get_metric_statuses(first_record) == {
        "production_budget": "found",
        "worldwide_gross": "invalid_output",
    }

    # Only the unresolved gross is researched again. A genuine empty result
    # should be its first not_found attempt, not its second.
    client.responses.append(make_response({"observations": []}))
    second = run_pilot(client, [movie], output_dir)

    assert second["completed"] == 1
    assert "worldwide box-office gross" in client.calls[1]["query"]
    second_record = read_attempt_records(output_dir, movie.imdb_id)[1]
    assert get_metric_statuses(second_record) == {
        "worldwide_gross": "not_found",
    }


def test_valid_observation_wins_over_invalid_observation_for_same_metric(tmp_path):
    from movie_budget_enrichment.exa_pilot import run_pilot

    movie = make_movie()
    output_dir = tmp_path / "research"
    invalid_budget = make_budget_observation()
    invalid_budget["budget_type"] = None

    client = FakeExa(make_response({
        "observations": [invalid_budget, make_budget_observation()]
    }))

    summary = run_pilot(client, [movie], output_dir)

    assert summary["completed"] == 1
    record = read_attempt_records(output_dir, movie.imdb_id)[0]
    assert get_metric_statuses(record) == {
        "production_budget": "found",
        "worldwide_gross": "not_found",
    }
    assert len(record["observations"]) == 1
    assert len(record["validation_errors"]) == 1
