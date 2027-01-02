import pytest
import json

from pathlib import Path
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session

from movie_budget_enrichment.database.orm_models import (
    Base,
    BudgetClaim,
    BudgetClaimSource,
    BudgetClaimSourceEvidence,
    Evidence,
    Movie,
    ResearchOutcome,
    Source,
)
from movie_budget_enrichment.persistence.repository import (
    map_observation,
    persist_pilot_output,
)


@pytest.fixture
def session():
    engine = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    with Session(engine) as db_session:
        yield db_session
    Base.metadata.drop_all(engine)
    engine.dispose()


def gross_observation(**overrides):
    row = {
        "imdb_id": "tt1234567",
        "financial_metric": "worldwide_gross",
        "amount": "677800000",
        "currency": "USD",
        "budget_type": "production",
        "budget_basis": "unspecified",
        "total_scope": [],
        "source_name": "Wikipedia",
        "source_url": "https://example.com/film",
        "evidence_quote": "The worldwide gross was $677.8 million.",
        "source_author": None,
    }
    row.update(overrides)
    return row


def test_map_observation_normalizes_worldwide_gross_fields():
    mapped = map_observation(gross_observation())

    assert mapped.claim.budget_type is None
    assert mapped.claim.budget_basis is None
    assert mapped.claim.total_scope is None
    assert mapped.claim.claim_confidence is None
    assert mapped.claim.verification_status is None


def test_map_observation_does_not_invent_missing_source_metadata():
    mapped = map_observation(gross_observation(source_author=None))

    assert mapped.source.source_author is None
    assert mapped.source.source_type == "unknown"
    assert mapped.source.source_reliability == "unknown"


def test_repository_deduplicates_claim_and_preserves_evidence(session):
    first = gross_observation(evidence_quote="First exact quote.")
    second = gross_observation(evidence_quote="Second exact quote.")

    mapped_first = map_observation(first)
    mapped_second = map_observation(second)
    assert mapped_first.claim.claim_id == mapped_second.claim.claim_id
    assert mapped_first.evidence.evidence_id != mapped_second.evidence.evidence_id


def test_persist_pilot_output_maps_real_retry7_artifacts(session):
    output_dir = Path("data/output/exa_pilot_2016_retry7")

    summary = persist_pilot_output(session, output_dir)
    session.commit()

    assert summary.movies == 10
    assert summary.observations > 0
    assert summary.mapping_errors == []
    assert session.scalar(select(func.count()).select_from(Source)) > 0
    assert session.scalar(select(func.count()).select_from(BudgetClaim)) > 0
    assert session.scalar(select(func.count()).select_from(Evidence)) > 0
    assert session.scalar(select(func.count()).select_from(BudgetClaimSource)) > 0
    assert session.scalar(
        select(func.count()).select_from(BudgetClaimSourceEvidence)
    ) > 0
    assert session.scalar(select(func.count()).select_from(ResearchOutcome)) > 0

def test_persist_pilot_output_preserves_movie_metadata(session, tmp_path):
    output_dir = tmp_path / "pilot_output"
    result_dir = (
        output_dir
        / "tt1234567"
        / "attempt_001"
        / "results"
    )
    result_dir.mkdir(parents=True)

    record = {
        "attempt_id": "attempt-001",
        "imdb_id": "tt1234567",
        "title": "Example Movie",
        "release_year": 2016,
        "genres": ["Drama", "Crime"],
        "interests": ["Drama", "Crime", "Thriller"],
        "primary_genre": "Drama",
        "searched_at": "2026-12-31T12:00:00+00:00",
        "metric_outcomes": [],
        "observations": [],
    }

    (result_dir / "outcome.json").write_text(
        json.dumps(record),
        encoding="utf-8",
    )

    summary = persist_pilot_output(session, output_dir)

    movie = session.get(Movie, "tt1234567")

    assert summary.movies == 1
    assert movie is not None
    assert movie.genres == ["Drama", "Crime"]
    assert movie.interests == ["Drama", "Crime", "Thriller"]
    assert movie.primary_genre == "Drama"

def test_persist_pilot_output_preserves_existing_movie_metadata(
    session,
    tmp_path,
):
    movie = Movie(
        imdb_id="tt1234567",
        title="Example Movie",
        release_year=2016,
        genres=["Drama", "Crime"],
        interests=["Drama", "Crime", "Thriller"],
        primary_genre="Drama",
    )
    session.add(movie)
    session.flush()

    output_dir = tmp_path / "pilot_output"
    result_dir = (
        output_dir
        / "tt1234567"
        / "attempt_001"
        / "results"
    )
    result_dir.mkdir(parents=True)

    record = {
        "attempt_id": "attempt-001",
        "imdb_id": "tt1234567",
        "title": "Example Movie",
        "release_year": 2016,
        "searched_at": "2026-12-31T12:00:00+00:00",
        "metric_outcomes": [],
        "observations": [],
    }

    (result_dir / "outcome.json").write_text(
        json.dumps(record),
        encoding="utf-8",
    )

    persist_pilot_output(session, output_dir)

    persisted_movie = session.get(Movie, "tt1234567")

    assert persisted_movie.genres == ["Drama", "Crime"]
    assert persisted_movie.interests == [
        "Drama",
        "Crime",
        "Thriller",
    ]
    assert persisted_movie.primary_genre == "Drama"

def test_map_observation_maps_publisher_and_article_title():
    mapped = map_observation(gross_observation(
        source_name="Variety",
        retrieved_title="How the Film Became a Global Hit",
    ))

    assert mapped.source.source_publisher == "Variety"
    assert (
        mapped.source.source_article_title
        == "How the Film Became a Global Hit"
    )


def test_map_observation_maps_publication_date_to_evidence():
    mapped = map_observation(gross_observation(
        published_date="2016-11-04",
    ))

    assert mapped.evidence.published_date.isoformat() == "2016-11-04"


def test_map_observation_preserves_missing_publication_date_as_null():
    mapped = map_observation(gross_observation(
        published_date=None,
    ))

    assert mapped.evidence.published_date is None


def test_map_observation_allows_missing_article_title():
    mapped = map_observation(gross_observation(
        retrieved_title=None,
    ))

    assert mapped.source.source_article_title is None

def test_persist_pilot_output_preserves_invalid_output_diagnostic(
    session,
    tmp_path,
):
    output_dir = tmp_path / "pilot_output"
    result_dir = (
        output_dir
        / "tt1234567"
        / "attempt_001"
        / "results"
    )
    result_dir.mkdir(parents=True)

    record = {
        "attempt_id": "attempt-invalid-output",
        "imdb_id": "tt1234567",
        "title": "Example Movie",
        "release_year": 2016,
        "searched_at": "2026-12-31T12:00:00+00:00",
        "error": "The Exa response did not match the expected schema.",
        "metric_outcomes": [
            {
                "financial_metric": "production_budget",
                "status": "invalid_output",
            },
        ],
        "observations": [],
    }
    (result_dir / "outcome.json").write_text(
        json.dumps(record),
        encoding="utf-8",
    )

    persist_pilot_output(session, output_dir)

    outcome = session.get(
        ResearchOutcome,
        ("attempt-invalid-output", "production_budget"),
    )

    assert outcome.status == "invalid_output"
    assert outcome.notes == record["error"]
