from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from movie_budget_enrichment.database.orm_models import (\n    Movie as OrmMovie,\n    ResearchOutcome as OrmResearchOutcome,\n)
from movie_budget_enrichment.models import Movie
from movie_budget_enrichment.persistence.batch_runner import run_batches\nfrom movie_budget_enrichment.persistence.repository import load_terminal_metrics


pytestmark = pytest.mark.integration


def make_movie(imdb_id: str) -> Movie:
    return Movie(
        imdb_id=imdb_id,
        title=f"Batch integration {imdb_id}",
        release_year=2016,
        genres=["Drama"],
        interests=["Drama"],
        primary_genre="Drama",
    )


def persist_movie_records(session, records):
    for record in records:
        session.add(OrmMovie(**record))


def test_completed_batches_remain_committed_when_later_research_fails(
    mysql_engine,
):
    suffix = str(int(uuid4().hex[:8], 16) % 1_000_000).zfill(6)
    imdb_ids = [f"tt{suffix}{index}" for index in range(3)]
    movies = [make_movie(imdb_id) for imdb_id in imdb_ids]
    session_factory = sessionmaker(bind=mysql_engine)

    def research_movie(movie, pending_metrics):
        if movie.imdb_id == imdb_ids[2]:
            raise RuntimeError("simulated Exa failure")
        return {
            "imdb_id": movie.imdb_id,
            "title": movie.title,
            "release_year": movie.release_year,
            "genres": movie.genres,
            "interests": movie.interests,
            "primary_genre": movie.primary_genre,
        }

    with pytest.raises(RuntimeError, match="simulated Exa failure"):
        run_batches(
            movies,
            research_movie=research_movie,
            session_factory=session_factory,
            persist_batch=persist_movie_records,
            batch_size=2,
        )

    with Session(mysql_engine) as session:
        persisted_ids = set(
            session.scalars(
                select(OrmMovie.imdb_id).where(
                    OrmMovie.imdb_id.in_(imdb_ids)
                )
            )
        )

        assert persisted_ids == set(imdb_ids[:2])

        for imdb_id in imdb_ids[:2]:
            session.delete(session.get(OrmMovie, imdb_id))
        session.commit()


def test_database_failure_rolls_back_every_movie_in_current_batch(
    mysql_engine,
):
    suffix = str(int(uuid4().hex[:8], 16) % 1_000_000).zfill(6)
    imdb_ids = [f"tt{suffix}{index}" for index in range(2)]
    movies = [make_movie(imdb_id) for imdb_id in imdb_ids]
    session_factory = sessionmaker(bind=mysql_engine)

    def research_movie(movie, pending_metrics):
        return {
            "imdb_id": movie.imdb_id,
            "title": movie.title,
            "release_year": movie.release_year,
            "genres": movie.genres,
            "interests": movie.interests,
            "primary_genre": movie.primary_genre,
        }

    def fail_after_first_insert(session, records):
        session.add(OrmMovie(**records[0]))
        session.flush()
        raise RuntimeError("simulated persistence failure")

    with pytest.raises(RuntimeError, match="simulated persistence failure"):
        run_batches(
            movies,
            research_movie=research_movie,
            session_factory=session_factory,
            persist_batch=fail_after_first_insert,
            batch_size=2,
        )

    with Session(mysql_engine) as session:
        persisted_ids = set(
            session.scalars(
                select(OrmMovie.imdb_id).where(
                    OrmMovie.imdb_id.in_(imdb_ids)
                )
            )
        )

    assert persisted_ids == set()



def test_repository_checkpoint_query_excludes_retryable_outcomes(mysql_engine):
    suffix = str(int(uuid4().hex[:8], 16) % 1_000_000).zfill(6)
    imdb_id = f"tt{suffix}0"
    now = datetime.now(timezone.utc)

    with Session(mysql_engine) as session:
        session.add(OrmMovie(
            imdb_id=imdb_id,
            title="Checkpoint integration test",
            release_year=2016,
            genres=["Drama"],
            interests=["Drama"],
            primary_genre="Drama",
        ))
        session.add_all([
            OrmResearchOutcome(
                attempt_id=f"checkpoint-{suffix}-budget",
                imdb_id=imdb_id,
                financial_metric="production_budget",
                status="found",
                searched_at=now,
            ),
            OrmResearchOutcome(
                attempt_id=f"checkpoint-{suffix}-gross",
                imdb_id=imdb_id,
                financial_metric="worldwide_gross",
                status="failed",
                searched_at=now,
            ),
        ])
        session.commit()

    with Session(mysql_engine) as session:
        completed = load_terminal_metrics(session, [imdb_id])

    assert completed == {imdb_id: {"production_budget"}}

    with Session(mysql_engine) as session:
        session.delete(session.get(OrmMovie, imdb_id))
        session.commit()
