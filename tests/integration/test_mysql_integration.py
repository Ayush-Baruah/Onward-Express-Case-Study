from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, DataError
from uuid import uuid4

from sqlalchemy import select

from movie_budget_enrichment.database.orm_models import (
    Movie,
    Source,
    BudgetClaim,
    BudgetClaimSource,
    Evidence,
    BudgetClaimSourceEvidence,
    ResearchOutcome,
)


import pytest

pytestmark = pytest.mark.integration


def test_mysql_persists_and_retrieves_all_models(mysql_session):
    suffix = uuid4().hex[:12]

    movie_id = f"tt{suffix[:7]}"
    source_id = f"source_{suffix}"
    claim_id = f"claim_{suffix}"
    attempt_id = f"attempt_{suffix}"

    movie = Movie(
        imdb_id=movie_id,
        title="MySQL Integration Test Movie",
        release_year=2020,
        genres=["Drama", "Thriller"],
        interests=["Mystery"],
        primary_genre="Drama",
    )

    source = Source(
        source_id=source_id,
        source_name="Integration Test Publication",
        source_author="Test Author",
        source_url=f"https://example.com/{suffix}",
        source_type="trade_publication",
        source_reliability="high",
    )

    claim = BudgetClaim(
        claim_id=claim_id,
        imdb_id=movie_id,
        financial_metric="production_budget",
        amount=Decimal("12345678.1234"),
        currency="USD",
        budget_type="production",
        budget_basis="gross",
        claim_confidence="high",
        confidence_score=0.95,
        verification_status="verified",
        total_scope=None,
    )

    junction = BudgetClaimSource(
        claim_id=claim_id,
        source_id=source_id,
    )

    evidence = Evidence(
        evidence_id=f"evidence_{suffix}",
        source_id=source_id,
        evidence_quote="The film had a production budget of $12.3 million.",
        published_date=date(2020, 1, 1),
    )

    evidence_association = BudgetClaimSourceEvidence(
        claim_id=claim_id,
        evidence_id=evidence.evidence_id,
    )

    research = ResearchOutcome(
        attempt_id=attempt_id,
        imdb_id=movie_id,
        financial_metric="production_budget",
        status="found",
        searched_at=datetime.now(timezone.utc),
        notes="MySQL integration test",
    )

    mysql_session.add_all([
        movie,
        source,
        claim,
        junction,
        evidence,
        evidence_association,
        research,
    ])

    mysql_session.commit()

    # Expire cached ORM state so the following queries retrieve
    # persisted values from MySQL.
    mysql_session.expire_all()

    retrieved_movie = mysql_session.get(Movie, movie_id)
    retrieved_source = mysql_session.get(Source, source_id)
    retrieved_claim = mysql_session.get(BudgetClaim, claim_id)
    retrieved_junction = mysql_session.get(
        BudgetClaimSource,
        (claim_id, source_id),
    )
    retrieved_research = mysql_session.get(
        ResearchOutcome,
        (attempt_id, "production_budget"),
    )

    assert retrieved_movie is not None
    assert retrieved_source is not None
    assert retrieved_claim is not None
    assert retrieved_junction is not None
    assert retrieved_research is not None

    assert retrieved_movie.genres == ["Drama", "Thriller"]
    assert retrieved_movie.interests == ["Mystery"]

    assert retrieved_claim.amount == Decimal("12345678.1234")

    assert retrieved_research.status == "found"

    # Clean up the committed test records.
    mysql_session.delete(retrieved_movie)
    mysql_session.delete(retrieved_source)
    mysql_session.commit()

def test_mysql_preserves_decimal_precision(mysql_session):
    suffix = uuid4().hex[:12]
    movie_id = f"tt{suffix[:7]}"
    claim_id = f"claim_{suffix}"

    expected_amount = Decimal("9999999999999999.9999")

    movie = Movie(
        imdb_id=movie_id,
        title="Decimal Precision Test",
        release_year=2020,
    )

    claim = BudgetClaim(
        claim_id=claim_id,
        imdb_id=movie_id,
        financial_metric="production_budget",
        amount=expected_amount,
        currency="USD",
        budget_type="production",
        budget_basis="gross",
        claim_confidence="high",
        confidence_score=0.95,
        verification_status="verified",
    )

    mysql_session.add_all([movie, claim])
    mysql_session.commit()

    mysql_session.expire_all()

    retrieved_claim = mysql_session.get(BudgetClaim, claim_id)

    assert retrieved_claim is not None
    assert retrieved_claim.amount == expected_amount

    mysql_session.delete(mysql_session.get(Movie, movie_id))
    mysql_session.commit()

def test_mysql_preserves_utc_datetime(mysql_session):
    suffix = uuid4().hex[:12]
    movie_id = f"tt{suffix[:7]}"
    attempt_id = f"attempt_{suffix}"

    original_datetime = datetime(
        2026,
        12,
        31,
        12,
        30,
        tzinfo=timezone(timedelta(hours=-7)),
    )

    expected_datetime = datetime(
        2026,
        12,
        31,
        19,
        30,
        tzinfo=timezone.utc,
    )

    movie = Movie(
        imdb_id=movie_id,
        title="UTC Integration Test",
        release_year=2026,
    )

    research = ResearchOutcome(
        attempt_id=attempt_id,
        imdb_id=movie_id,
        financial_metric="production_budget",
        status="found",
        searched_at=original_datetime,
    )

    mysql_session.add_all([movie, research])
    mysql_session.commit()

    mysql_session.expire_all()

    retrieved_research = mysql_session.get(
        ResearchOutcome,
        (attempt_id, "production_budget"),
    )

    assert retrieved_research is not None
    assert retrieved_research.searched_at == expected_datetime
    assert retrieved_research.searched_at.tzinfo == timezone.utc

    mysql_session.delete(mysql_session.get(Movie, movie_id))
    mysql_session.commit()

def test_mysql_enforces_foreign_keys(mysql_session):
    suffix = uuid4().hex[:12]

    claim = BudgetClaim(
        claim_id=f"claim_{suffix}",
        imdb_id="tt9999999",
        financial_metric="production_budget",
        amount=Decimal("10000000.0000"),
        currency="USD",
        budget_type="production",
        budget_basis="gross",
        claim_confidence="high",
        confidence_score=0.95,
        verification_status="verified",
    )

    mysql_session.add(claim)

    with pytest.raises(IntegrityError):
        mysql_session.commit()

    mysql_session.rollback()

def test_mysql_cascades_movie_deletion(mysql_session):
    suffix = uuid4().hex[:12]

    movie_id = f"tt{suffix[:7]}"
    claim_id = f"claim_{suffix}"
    source_id = f"source_{suffix}"
    attempt_id = f"attempt_{suffix}"

    movie = Movie(
        imdb_id=movie_id,
        title="Cascade Integration Test",
        release_year=2020,
    )

    source = Source(
        source_id=source_id,
        source_name="Cascade Test Publication",
        source_author="Test Author",
        source_url=f"https://example.com/{suffix}",
        source_type="trade_publication",
        source_reliability="high",
    )

    claim = BudgetClaim(
        claim_id=claim_id,
        imdb_id=movie_id,
        financial_metric="production_budget",
        amount=Decimal("10000000.0000"),
        currency="USD",
        budget_type="production",
        budget_basis="gross",
        claim_confidence="high",
        confidence_score=0.95,
        verification_status="verified",
    )

    junction = BudgetClaimSource(
        claim_id=claim_id,
        source_id=source_id,
    )

    research = ResearchOutcome(
        attempt_id=attempt_id,
        imdb_id=movie_id,
        financial_metric="production_budget",
        status="found",
        searched_at=datetime.now(timezone.utc),
    )

    mysql_session.add_all([
        movie,
        source,
        claim,
        junction,
        research,
    ])

    mysql_session.commit()

    # Execute a direct SQL DELETE so SQLAlchemy's ORM relationship
    # cascade cannot be responsible for deleting the child records.
    from sqlalchemy import delete

    mysql_session.execute(
        delete(Movie).where(Movie.imdb_id == movie_id)
    )

    mysql_session.commit()
    mysql_session.expire_all()

    assert mysql_session.get(Movie, movie_id) is None
    assert mysql_session.get(BudgetClaim, claim_id) is None
    assert mysql_session.get(
        ResearchOutcome,
        (attempt_id, "production_budget"),
    ) is None
    assert mysql_session.get(
        BudgetClaimSource,
        (claim_id, source_id),
    ) is None

    # The independent source record must remain.
    assert mysql_session.get(Source, source_id) is not None

    mysql_session.delete(
        mysql_session.get(Source, source_id)
    )
    mysql_session.commit()

def test_mysql_rejects_invalid_enum_value(mysql_session):
    suffix = uuid4().hex[:12]

    statement = text("""
        INSERT INTO source (
            source_id,
            source_name,
            source_author,
            source_url,
            source_type,
            source_reliability
        )
        VALUES (
            :source_id,
            :source_name,
            :source_author,
            :source_url,
            :source_type,
            :source_reliability
        )
    """)

    with pytest.raises(DataError):
        mysql_session.execute(
            statement,
            {
                "source_id": f"invalid_{suffix}",
                "source_name": "Invalid ENUM Test",
                "source_author": "Test Author",
                "source_url": "https://example.com/invalid-enum",
                "source_type": "not_a_real_source_type",
                "source_reliability": "high",
            },
        )

    mysql_session.rollback()


def test_mysql_enforces_composite_primary_key(mysql_session):
    suffix = uuid4().hex[:12]
    movie_id = f"tt{suffix[:7]}"
    source_id = f"source_{suffix}"
    claim_id = f"claim_{suffix}"

    movie = Movie(
        imdb_id=movie_id,
        title="Composite Key Test",
        release_year=2026,
        genres=["Drama"],
        interests=[],
        primary_genre="Drama",
    )
    source = Source(
        source_id=source_id,
        source_name="Composite Key Test Source",
        source_author="Test Author",
        source_url=f"https://example.com/{suffix}",
        source_type="trade_publication",
        source_reliability="high",
    )
    claim = BudgetClaim(
        claim_id=claim_id,
        imdb_id=movie_id,
        financial_metric="production_budget",
        amount=Decimal("1000000.0000"),
        currency="USD",
        budget_type="production",
        budget_basis="gross",
        total_scope={},
        claim_confidence="high",
        confidence_score=0.95,
        verification_status="unverified",
    )

    mysql_session.add_all([movie, source, claim])
    mysql_session.flush()

    association = BudgetClaimSource(
        claim_id=claim_id,
        source_id=source_id,
    )

    mysql_session.add(association)
    mysql_session.flush()

    evidence = Evidence(
        evidence_id=f"evidence_{suffix}",
        source_id=source_id,
        evidence_quote="Test evidence.",
        published_date=date(2026, 12, 31),
    )
    evidence_association = BudgetClaimSourceEvidence(
        claim_id=claim_id,
        evidence_id=evidence.evidence_id,
    )
    mysql_session.add_all([evidence, evidence_association])
    mysql_session.flush()

    duplicate_association = BudgetClaimSourceEvidence(
        claim_id=claim_id,
        evidence_id=evidence.evidence_id,
    )
    mysql_session.add(duplicate_association)

    with pytest.raises(IntegrityError):
        mysql_session.flush()

    mysql_session.rollback()


def test_mysql_enforces_not_null_constraints(mysql_session):
    suffix = uuid4().hex[:12]

    statement = text("""
        INSERT INTO movie (
            imdb_id,
            title,
            release_year,
            genres,
            interests,
            primary_genre
        )
        VALUES (
            :imdb_id,
            NULL,
            2026,
            '[]',
            '[]',
            'Drama'
        )
    """)

    with pytest.raises(IntegrityError):
        mysql_session.execute(
            statement,
            {"imdb_id": f"tt{suffix[:7]}"},
        )

    mysql_session.rollback()

def test_mysql_rolls_back_transaction(mysql_session):
    suffix = uuid4().hex[:7]
    movie_id = f"tt{suffix}"

    movie = Movie(
        imdb_id=movie_id,
        title="Transaction Rollback Test",
        release_year=2026,
        genres=["Drama"],
        interests=[],
        primary_genre="Drama",
    )

    mysql_session.add(movie)
    mysql_session.flush()

    assert mysql_session.get(Movie, movie_id) is not None

    mysql_session.rollback()

    assert mysql_session.get(Movie, movie_id) is None
