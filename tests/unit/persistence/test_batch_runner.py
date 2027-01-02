from unittest.mock import Mock

import pytest

from movie_budget_enrichment.models import Movie
from movie_budget_enrichment.persistence.batch_runner import run_batches


def make_movie(imdb_id: str) -> Movie:
    return Movie(
        imdb_id=imdb_id,
        title=f"Movie {imdb_id}",
        release_year=2016,
        genres=["Drama"],
        interests=["Drama"],
        primary_genre="Drama",
    )


class FakeSession:
    def __init__(self):
        self.commit = Mock()
        self.rollback = Mock()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False


def test_researches_entire_batch_before_opening_database_session():
    movies = [make_movie("tt0000001"), make_movie("tt0000002")]
    events = []
    session = FakeSession()
    session_factory = Mock(side_effect=lambda: events.append("session") or session)

    def research_movie(movie, pending_metrics):
        events.append(f"research:{movie.imdb_id}")
        return {"imdb_id": movie.imdb_id}

    def persist_batch(db_session, results):
        events.append("persist")
        assert db_session is session
        assert [result["imdb_id"] for result in results] == [
            "tt0000001",
            "tt0000002",
        ]

    run_batches(
        movies,
        research_movie=research_movie,
        session_factory=session_factory,
        persist_batch=persist_batch,
        batch_size=2,
    )

    assert events == [
        "research:tt0000001",
        "research:tt0000002",
        "session",
        "persist",
    ]
    session.commit.assert_called_once_with()
    session.rollback.assert_not_called()


def test_does_not_open_database_session_if_research_fails_mid_batch():
    movies = [make_movie("tt0000001"), make_movie("tt0000002")]
    session_factory = Mock()
    persist_batch = Mock()

    def research_movie(movie, pending_metrics):
        if movie.imdb_id == "tt0000002":
            raise RuntimeError("Exa request failed")
        return {"imdb_id": movie.imdb_id}

    with pytest.raises(RuntimeError, match="Exa request failed"):
        run_batches(
            movies,
            research_movie=research_movie,
            session_factory=session_factory,
            persist_batch=persist_batch,
            batch_size=2,
        )

    session_factory.assert_not_called()
    persist_batch.assert_not_called()


def test_rolls_back_batch_when_database_persistence_fails():
    movies = [make_movie("tt0000001"), make_movie("tt0000002")]
    session = FakeSession()
    session_factory = Mock(return_value=session)

    def research_movie(movie, pending_metrics):
        return {"imdb_id": movie.imdb_id}

    def persist_batch(db_session, results):
        raise RuntimeError("database write failed")

    with pytest.raises(RuntimeError, match="database write failed"):
        run_batches(
            movies,
            research_movie=research_movie,
            session_factory=session_factory,
            persist_batch=persist_batch,
            batch_size=2,
        )

    session.commit.assert_not_called()
    session.rollback.assert_called_once_with()


def test_batch_size_is_configurable_and_each_batch_commits_once():
    movies = [
        make_movie("tt0000001"),
        make_movie("tt0000002"),
        make_movie("tt0000003"),
    ]
    sessions = [FakeSession(), FakeSession()]
    session_factory = Mock(side_effect=sessions)
    persisted_batches = []

    def research_movie(movie, pending_metrics):
        return {"imdb_id": movie.imdb_id}

    def persist_batch(db_session, results):
        persisted_batches.append(
            [result["imdb_id"] for result in results]
        )

    run_batches(
        movies,
        research_movie=research_movie,
        session_factory=session_factory,
        persist_batch=persist_batch,
        batch_size=2,
    )

    assert persisted_batches == [
        ["tt0000001", "tt0000002"],
        ["tt0000003"],
    ]
    assert session_factory.call_count == 2
    for session in sessions:
        session.commit.assert_called_once_with()
        session.rollback.assert_not_called()



def test_researches_only_metrics_without_terminal_outcomes():
    movies = [make_movie("tt0000001"), make_movie("tt0000002")]
    session = FakeSession()
    researched = []

    def load_terminal_metrics(movie_batch):
        assert [movie.imdb_id for movie in movie_batch] == [
            "tt0000001",
            "tt0000002",
        ]
        return {
            "tt0000001": {"production_budget"},
            "tt0000002": {
                "production_budget",
                "worldwide_gross",
            },
        }

    def research_movie(movie, pending_metrics):
        researched.append((movie.imdb_id, pending_metrics))
        return {"imdb_id": movie.imdb_id, "metrics": pending_metrics}

    persisted = []
    run_batches(
        movies,
        research_movie=research_movie,
        session_factory=lambda: session,
        persist_batch=lambda db_session, results: persisted.extend(results),
        load_terminal_metrics=load_terminal_metrics,
        batch_size=2,
    )

    assert researched == [
        ("tt0000001", frozenset({"worldwide_gross"})),
    ]
    assert len(persisted) == 1
    session.commit.assert_called_once_with()


def test_skips_fully_researched_batch_without_opening_write_session():
    movies = [make_movie("tt0000001"), make_movie("tt0000002")]
    session_factory = Mock()
    research_movie = Mock()
    persist_batch = Mock()

    run_batches(
        movies,
        research_movie=research_movie,
        session_factory=session_factory,
        persist_batch=persist_batch,
        load_terminal_metrics=lambda batch: {
            movie.imdb_id: {
                "production_budget",
                "worldwide_gross",
            }
            for movie in batch
        },
    )

    research_movie.assert_not_called()
    session_factory.assert_not_called()
    persist_batch.assert_not_called()



def test_researches_only_candidate_missing_metrics_not_terminal_in_database():
    movies = [make_movie("tt0000001"), make_movie("tt0000002")]
    session = FakeSession()
    researched = []

    def candidate_missing_metrics(movie):
        return {
            "tt0000001": {"worldwide_gross"},
            "tt0000002": {"production_budget", "worldwide_gross"},
        }[movie.imdb_id]

    def load_terminal_metrics(movie_batch):
        return {
            "tt0000001": {"production_budget"},
            "tt0000002": {"worldwide_gross"},
        }

    def research_movie(movie, pending_metrics):
        researched.append((movie.imdb_id, pending_metrics))
        return {"imdb_id": movie.imdb_id, "metrics": pending_metrics}

    run_batches(
        movies,
        research_movie=research_movie,
        session_factory=lambda: session,
        persist_batch=lambda db_session, results: None,
        load_terminal_metrics=load_terminal_metrics,
        candidate_missing_metrics=candidate_missing_metrics,
    )

    assert researched == [
        ("tt0000001", frozenset({"worldwide_gross"})),
        ("tt0000002", frozenset({"production_budget"})),
    ]
    session.commit.assert_called_once_with()



def test_rejects_unsupported_candidate_missing_metric():
    movie = make_movie("tt0000001")

    with pytest.raises(ValueError, match="unsupported metrics"):
        run_batches(
            [movie],
            research_movie=Mock(),
            session_factory=Mock(),
            persist_batch=Mock(),
            candidate_missing_metrics=lambda item: {"opening_weekend"},
        )
