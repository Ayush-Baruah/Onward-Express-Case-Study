import csv
import json
from unittest.mock import Mock

import pytest

from movie_budget_enrichment.models import Movie
from movie_budget_enrichment.persistence.pipeline import (
    CandidateMovie,
    load_candidate_population,
    run_candidate_population,
)


def write_candidate_csv(path, rows):
    fields = [
        "imdb_id", "title", "release_year", "genres", "interests",
        "primary_genre", "production_budget", "worldwide_gross",
    ]
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_loader_marks_only_blank_financial_metrics_as_missing(tmp_path):
    path = tmp_path / "candidates.csv"
    write_candidate_csv(path, [{
        "imdb_id": "tt0000001",
        "title": "Candidate Film",
        "release_year": "2016",
        "genres": json.dumps(["Drama"]),
        "interests": json.dumps(["Drama", "Coming of Age"]),
        "primary_genre": "Drama",
        "production_budget": "0",
        "worldwide_gross": "",
    }])

    candidates = load_candidate_population(path)

    assert len(candidates) == 1
    assert candidates[0].movie == Movie(
        imdb_id="tt0000001",
        title="Candidate Film",
        release_year=2016,
        genres=["Drama"],
        interests=["Drama", "Coming of Age"],
        primary_genre="Drama",
    )
    assert candidates[0].missing_metrics == frozenset({"worldwide_gross"})


def test_loader_rejects_duplicate_imdb_ids(tmp_path):
    path = tmp_path / "candidates.csv"
    row = {
        "imdb_id": "tt0000001",
        "title": "Candidate Film",
        "release_year": "2016",
        "genres": json.dumps(["Drama"]),
        "interests": json.dumps(["Drama"]),
        "primary_genre": "Drama",
        "production_budget": "",
        "worldwide_gross": "",
    }
    write_candidate_csv(path, [row, row])

    with pytest.raises(ValueError, match="Duplicate IMDb ID"):
        load_candidate_population(path)


class FakeSession:
    def __init__(self):
        self.commit = Mock()
        self.rollback = Mock()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False


def test_orchestrator_passes_only_missing_and_uncheckpointed_metrics(
    tmp_path, monkeypatch
):
    import movie_budget_enrichment.persistence.pipeline as pipeline

    movie = Movie(
        imdb_id="tt0000001",
        title="Candidate Film",
        release_year=2016,
        genres=["Drama"],
        interests=["Drama"],
        primary_genre="Drama",
    )
    candidate = CandidateMovie(
        movie=movie,
        missing_metrics=frozenset({"production_budget", "worldwide_gross"}),
    )
    sessions = [FakeSession(), FakeSession()]
    session_factory = Mock(side_effect=sessions)
    exa_calls = []
    persisted = []

    monkeypatch.setattr(
        pipeline,
        "load_terminal_metrics",
        lambda session, imdb_ids: {"tt0000001": {"production_budget"}},
    )
    monkeypatch.setattr(
        pipeline,
        "run_pilot",
        lambda client, movies, output, **kwargs: exa_calls.append(
            (movies[0].imdb_id, kwargs["metrics_by_movie"][movies[0].imdb_id])
        ),
    )
    monkeypatch.setattr(
        pipeline,
        "persist_pilot_output",
        lambda session, output: persisted.append(output),
    )

    run_candidate_population(
        object(),
        [candidate],
        tmp_path / "output",
        session_factory,
        batch_size=2,
    )

    assert exa_calls == [
        ("tt0000001", frozenset({"worldwide_gross"})),
    ]
    assert len(persisted) == 1
    sessions[1].commit.assert_called_once_with()
