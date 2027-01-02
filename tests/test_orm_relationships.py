
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from sqlalchemy import create_engine, event, select, func
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from movie_budget_enrichment.database.orm_models import (
    Base,
    Movie,
    Source,
    BudgetClaim,
    BudgetClaimSource,
    Evidence,
    BudgetClaimSourceEvidence,
    ResearchOutcome,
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


def create_movie_graph(session):
    movie = Movie(
        imdb_id="tt1234567",
        title="Test Movie",
        release_year=2020,
        genres=["Drama"],
        interests=["Test"],
        primary_genre="Drama",
    )

    source = Source(
        source_id="source_001",
        source_publisher="Test Publication",
        source_author="Test Author",
        source_url="https://example.com/article",
        source_type="trade_publication",
        source_reliability="high",
    )

    claim = BudgetClaim(
        claim_id="claim_001",
        imdb_id="tt1234567",
        financial_metric="production_budget",
        amount=Decimal("10000000"),
        currency="USD",
        budget_type="production",
        budget_basis="gross",
        claim_confidence="high",
        verification_status="verified",
    )

    research = ResearchOutcome(
        attempt_id="attempt_001",
        imdb_id="tt1234567",
        financial_metric="production_budget",
        status="found",
        searched_at=datetime.now(timezone.utc),
    )

    junction = BudgetClaimSource(
        claim_id="claim_001",
        source_id="source_001",
    )

    evidence = Evidence(
        evidence_id="evidence_001",
        source_id="source_001",
        evidence_quote="The film had a production budget of $10 million.",
        published_date=date(2020, 1, 1),
    )

    evidence_association = BudgetClaimSourceEvidence(
        claim_id=claim.claim_id,
        evidence_id=evidence.evidence_id,
        source_id=source.source_id,
    )

    session.add_all([
        movie,
        source,
        claim,
        research,
        junction,
        evidence,
        evidence_association,
    ])

    session.commit()

    return movie, source, claim, research, junction


def test_movie_can_have_multiple_claims_and_research_outcomes(session):
    movie, _, _, _, _ = create_movie_graph(session)

    second_claim = BudgetClaim(
        claim_id="claim_002",
        imdb_id=movie.imdb_id,
        financial_metric="production_budget",
        amount=Decimal("12000000"),
        currency="USD",
        budget_type="production",
        budget_basis="gross",
        claim_confidence="medium",
        verification_status="unverified",
    )

    second_research = ResearchOutcome(
        attempt_id="attempt_002",
        imdb_id=movie.imdb_id,
        financial_metric="worldwide_gross",
        status="not_found",
        searched_at=datetime.now(timezone.utc),
    )

    session.add_all([second_claim, second_research])
    session.commit()
    session.refresh(movie)

    assert len(movie.budget_claims) == 2
    assert len(movie.research_outcomes) == 2


def test_one_attempt_can_store_two_metric_outcomes(session):
    movie, _, _, _, _ = create_movie_graph(session)

    gross_outcome = ResearchOutcome(
        attempt_id="attempt_001",
        imdb_id=movie.imdb_id,
        financial_metric="worldwide_gross",
        status="invalid_output",
        searched_at=datetime.now(timezone.utc),
    )
    session.add(gross_outcome)
    session.commit()

    outcomes = session.query(ResearchOutcome).filter_by(
        attempt_id="attempt_001"
    ).all()

    assert {outcome.financial_metric for outcome in outcomes} == {
        "production_budget",
        "worldwide_gross",
    }


def test_claim_can_have_multiple_supporting_sources(session):
    _, _, claim, _, _ = create_movie_graph(session)

    second_source = Source(
        source_id="source_002",
        source_publisher="Second Publication",
        source_author="Second Author",
        source_url="https://example.com/second",
        source_type="news_publication",
        source_reliability="medium",
    )

    second_junction = BudgetClaimSource(
        claim_id=claim.claim_id,
        source_id=second_source.source_id,
    )

    session.add_all([second_source, second_junction])
    session.commit()
    session.refresh(claim)

    assert len(claim.budget_claim_sources) == 2


def test_claim_can_have_multiple_evidence_records(session):
    _, source, claim, _, _ = create_movie_graph(session)

    evidence = Evidence(
        evidence_id="evidence_002",
        source_id=source.source_id,
        evidence_quote="A second exact quotation.",
    )
    association = BudgetClaimSourceEvidence(
        claim_id=claim.claim_id,
        evidence_id=evidence.evidence_id,
        source_id=source.source_id,
    )
    session.add_all([evidence, association])
    session.commit()
    session.refresh(claim)

    assert len(claim.budget_claim_source_evidence) == 2

def test_claim_cannot_be_associated_with_evidence_from_unlinked_source(session):
    _, _, claim, _, _ = create_movie_graph(session)

    unrelated_source = Source(
        source_id="source_002",
        source_publisher="Unrelated Publication",
        source_author="Unrelated Author",
        source_url="https://example.com/unrelated",
        source_type="news_publication",
        source_reliability="medium",
    )

    unrelated_evidence = Evidence(
        evidence_id="evidence_002",
        source_id=unrelated_source.source_id,
        evidence_quote="This evidence belongs to an unrelated source.",
    )

    invalid_association = BudgetClaimSourceEvidence(
        claim_id=claim.claim_id,
        evidence_id=unrelated_evidence.evidence_id,
    )

    session.add_all([
        unrelated_source,
        unrelated_evidence,
        invalid_association,
    ])

    with pytest.raises(IntegrityError):
        session.commit()

    session.rollback()

def test_deleting_movie_cascades_to_claims_and_research(session):
    movie, _, _, _, _ = create_movie_graph(session)

    movie_id = movie.imdb_id

    # Reload the movie with its relationships unloaded.
    session.expire_all()
    movie = session.get(Movie, movie_id)

    session.delete(movie)
    session.commit()

    assert session.get(Movie, movie_id) is None

    remaining_claims = session.scalar(
        select(func.count()).select_from(BudgetClaim)
    )

    remaining_research = session.scalar(
        select(func.count()).select_from(ResearchOutcome)
    )

    remaining_junctions = session.scalar(
        select(func.count()).select_from(BudgetClaimSource)
    )

    assert remaining_claims == 0
    assert remaining_research == 0
    assert remaining_junctions == 0

    # The source itself must survive.
    assert session.get(Source, "source_001") is not None


def test_deleting_source_preserves_claim(session):
    _, source, claim, _, _ = create_movie_graph(session)

    source_id = source.source_id
    claim_id = claim.claim_id

    session.expire_all()
    source = session.get(Source, source_id)

    session.delete(source)
    session.commit()

    assert session.get(Source, source_id) is None
    assert session.get(BudgetClaim, claim_id) is not None

    remaining_junctions = session.scalar(
        select(func.count()).select_from(BudgetClaimSource)
    )

    assert remaining_junctions == 0
