from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping
from itertools import islice
from typing import Any, TypeVar

from sqlalchemy.orm import Session

from movie_budget_enrichment.models import Movie


ResearchResult = TypeVar("ResearchResult")

REQUIRED_FINANCIAL_METRICS = frozenset({
    "production_budget",
    "worldwide_gross",
})


def _iter_batches(
    movies: Iterable[Movie],
    batch_size: int,
) -> Iterator[list[Movie]]:
    """Yield bounded batches without materializing the full movie population."""
    iterator = iter(movies)

    while batch := list(islice(iterator, batch_size)):
        yield batch


def run_batches(
    movies: Iterable[Movie],
    *,
    research_movie: Callable[[Movie, frozenset[str]], ResearchResult],
    session_factory: Callable[[], Session],
    persist_batch: Callable[[Session, list[ResearchResult]], Any],
    load_terminal_metrics: (
        Callable[[list[Movie]], Mapping[str, set[str] | frozenset[str]]]
        | None
    ) = None,
    candidate_missing_metrics: (
        Callable[[Movie], set[str] | frozenset[str]] | None
    ) = None,
    batch_size: int = 2,
) -> None:
    """
    Research and persist movies in atomic, independently committed batches.

    When supplied, candidate_missing_metrics identifies metrics absent from
    the source candidate record. When supplied, load_terminal_metrics reads
    the existing checkpoint for the batch before research starts. Only metrics
    both missing from the candidate and without a terminal database outcome
    are passed to research_movie. The checkpoint callback should use a
    short-lived read-only session; no write transaction is opened until all
    research in the batch has completed.

    A metric is terminal only after found, not_found, or
    consistently_not_found. failed and invalid_output outcomes are deliberately
    retried on a later run. Each completed batch is persisted in one session
    and committed once; persistence or commit failures trigger rollback.
    """
    if isinstance(batch_size, bool) or not isinstance(batch_size, int):
        raise ValueError("batch_size must be a positive integer")

    if batch_size <= 0:
        raise ValueError("batch_size must be a positive integer")

    for movie_batch in _iter_batches(movies, batch_size):
        terminal_by_movie = (
            load_terminal_metrics(movie_batch)
            if load_terminal_metrics is not None
            else {}
        )

        results: list[ResearchResult] = []
        for movie in movie_batch:
            terminal = frozenset(
                terminal_by_movie.get(movie.imdb_id, set())
            )
            candidate_missing = (
                frozenset(candidate_missing_metrics(movie))
                if candidate_missing_metrics is not None
                else REQUIRED_FINANCIAL_METRICS
            )
            unexpected_metrics = candidate_missing - REQUIRED_FINANCIAL_METRICS
            if unexpected_metrics:
                raise ValueError(
                    "candidate_missing_metrics returned unsupported metrics: "
                    f"{sorted(unexpected_metrics)}"
                )

            pending_metrics = candidate_missing - terminal
            if not pending_metrics:
                continue
            results.append(research_movie(movie, frozenset(pending_metrics)))

        # A fully researched batch has nothing to write and needs no transaction.
        if not results:
            continue

        # All external research for this batch finishes before writes begin.
        with session_factory() as session:
            try:
                persist_batch(session, results)
                session.commit()
            except Exception:
                session.rollback()
                raise
