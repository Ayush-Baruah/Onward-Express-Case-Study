from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from itertools import islice
from typing import Any, TypeVar

from sqlalchemy.orm import Session

from movie_budget_enrichment.models import Movie


ResearchResult = TypeVar("ResearchResult")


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
    research_movie: Callable[[Movie], ResearchResult],
    session_factory: Callable[[], Session],
    persist_batch: Callable[[Session, list[ResearchResult]], Any],
    batch_size: int = 2,
) -> None:
    """
    Research and persist movies in atomic, independently committed batches.

    All research in a batch completes before a database session is opened.
    A research exception therefore leaves that batch untouched. Each completed
    batch is persisted in one session and committed once; persistence or commit
    failures trigger rollback and are re-raised.
    """
    if isinstance(batch_size, bool) or not isinstance(batch_size, int):
        raise ValueError("batch_size must be a positive integer")

    if batch_size <= 0:
        raise ValueError("batch_size must be a positive integer")

    for movie_batch in _iter_batches(movies, batch_size):
        # Keep all external research outside the database transaction.
        results = [
            research_movie(movie)
            for movie in movie_batch
        ]

        # A single transaction is the persistence boundary for this batch.
        with session_factory() as session:
            try:
                persist_batch(session, results)
                session.commit()
            except Exception:
                session.rollback()
                raise
