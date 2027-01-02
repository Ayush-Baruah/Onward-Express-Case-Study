
import pytest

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


def test_all_expected_tables_exist():
    expected_tables = {
        "movie",
        "source",
        "budget_claim",
        "budget_claim_source",
        "evidence",
        "budget_claim_source_evidence",
        "research_outcome",
    }

    assert set(Base.metadata.tables.keys()) == expected_tables


def test_movie_primary_key_and_columns():
    table = Movie.__table__

    assert [column.name for column in table.primary_key.columns] == [
        "imdb_id"
    ]

    expected_columns = {
        "imdb_id",
        "title",
        "release_year",
        "genres",
        "interests",
        "primary_genre",
    }

    assert set(table.columns.keys()) == expected_columns


def test_source_primary_key_and_columns():
    table = Source.__table__

    assert [column.name for column in table.primary_key.columns] == [
        "source_id"
    ]

    expected_columns = {
        "source_id",
        "source_publisher",
        "source_article_title",
        "source_author",
        "source_url",
        "source_type",
        "source_reliability",
    }

    assert set(table.columns.keys()) == expected_columns


def test_budget_claim_primary_key_and_columns():
    table = BudgetClaim.__table__

    assert [column.name for column in table.primary_key.columns] == [
        "claim_id"
    ]

    expected_columns = {
        "claim_id",
        "imdb_id",
        "financial_metric",
        "amount",
        "currency",
        "budget_type",
        "budget_basis",
        "total_scope",
        "claim_confidence",
        "verification_status",
    }

    assert set(table.columns.keys()) == expected_columns


def test_exa_optional_metadata_columns_are_nullable():
    assert Source.__table__.c.source_author.nullable is True
    assert BudgetClaim.__table__.c.claim_confidence.nullable is True
    assert BudgetClaim.__table__.c.verification_status.nullable is True


def test_budget_claim_source_has_composite_primary_key():
    table = BudgetClaimSource.__table__

    assert set(column.name for column in table.primary_key.columns) == {
        "claim_id",
        "source_id",
    }

    expected_columns = {
        "claim_id",
        "source_id",
    }

    assert set(table.columns.keys()) == expected_columns


def test_evidence_primary_key_and_columns():
    table = Evidence.__table__

    assert [column.name for column in table.primary_key.columns] == [
        "evidence_id"
    ]
    assert set(table.columns.keys()) == {
        "evidence_id",
        "source_id",
        "evidence_quote",
        "published_date",
    }


def test_claim_evidence_association_has_composite_primary_key():
    table = BudgetClaimSourceEvidence.__table__

    assert set(column.name for column in table.primary_key.columns) == {
        "claim_id",
        "evidence_id",
    }


def test_research_outcome_primary_key_and_columns():
    table = ResearchOutcome.__table__

    assert set(column.name for column in table.primary_key.columns) == {
        "attempt_id",
        "financial_metric",
    }

    expected_columns = {
        "attempt_id",
        "imdb_id",
        "financial_metric",
        "status",
        "searched_at",
        "notes",
    }

    assert set(table.columns.keys()) == expected_columns


def test_foreign_key_relationships():
    expected_foreign_keys = {
        "budget_claim": {"imdb_id": "movie.imdb_id"},
        "research_outcome": {"imdb_id": "movie.imdb_id"},
        "budget_claim_source": {
            "claim_id": "budget_claim.claim_id",
            "source_id": "source.source_id",
        },
    }

    for table_name, expected in expected_foreign_keys.items():
        table = Base.metadata.tables[table_name]

        actual = {
            fk.parent.name: fk.target_fullname
            for fk in table.foreign_keys
        }

        assert actual == expected


def test_movie_deletion_cascades_to_claims_and_research():
    claim_fk = next(
        fk
        for fk in BudgetClaim.__table__.foreign_keys
        if fk.parent.name == "imdb_id"
    )

    research_fk = next(
        fk
        for fk in ResearchOutcome.__table__.foreign_keys
        if fk.parent.name == "imdb_id"
    )

    assert claim_fk.ondelete == "CASCADE"
    assert research_fk.ondelete == "CASCADE"


def test_junction_deletion_cascades_from_claim_and_source():
    for fk in BudgetClaimSource.__table__.foreign_keys:
        assert fk.ondelete == "CASCADE"

def test_budget_claim_does_not_have_confidence_score():
    assert "confidence_score" not in BudgetClaim.__table__.columns