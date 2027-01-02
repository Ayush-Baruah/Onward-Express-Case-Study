
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    JSON,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    relationship,
)
from sqlalchemy.types import TypeDecorator


# ============================================================
# Declarative Base
# ============================================================

class Base(DeclarativeBase):
    pass


# ============================================================
# UTC-Aware DateTime Type
# ============================================================

class UTCDateTime(TypeDecorator):
    """
    Store timestamps as UTC in MySQL DATETIME columns.

    MySQL DATETIME does not retain timezone information.
    This type normalizes incoming timestamps to UTC and
    restores UTC timezone information when reading them.
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None

        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Timestamp must be timezone-aware")

        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        if value is None:
            return None

        return value.replace(tzinfo=timezone.utc)


# ============================================================
# Movie
# ============================================================

class Movie(Base):
    __tablename__ = "movie"

    imdb_id: Mapped[str] = mapped_column(
        String(20),
        primary_key=True,
    )

    title: Mapped[str] = mapped_column(
        String(512),
        nullable=False,
    )

    release_year: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    genres: Mapped[list[str]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )

    interests: Mapped[list[str]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )

    primary_genre: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    budget_claims: Mapped[list["BudgetClaim"]] = relationship(
        back_populates="movie",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    research_outcomes: Mapped[list["ResearchOutcome"]] = relationship(
        back_populates="movie",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


# ============================================================
# Source
# ============================================================

class Source(Base):
    __tablename__ = "source"

    source_id: Mapped[str] = mapped_column(
        String(255),
        primary_key=True,
    )

    source_publisher: Mapped[str] = mapped_column(
        String(512),
        nullable=False,
    )

    source_author: Mapped[str | None] = mapped_column(
        String(512),
        nullable=True,
    )

    source_article_title: Mapped[str | None] = mapped_column(
        String(1024),
        nullable=True,
    )

    source_url: Mapped[str] = mapped_column(
        String(2048),
        nullable=False,
    )

    source_type: Mapped[str] = mapped_column(
        Enum(
            "official_source",
            "trade_publication",
            "industry_database",
            "news_publication",
            "financial_filing",
            "interview",
            "academic_source",
            "aggregator",
            "unknown",
            name="source_type_enum",
        ),
        default="unknown",
        nullable=False,
    )

    source_reliability: Mapped[str] = mapped_column(
        Enum(
            "high",
            "medium",
            "low",
            "unknown",
            name="reliability_level_enum",
        ),
        default="unknown",
        nullable=False,
    )

    budget_claim_sources: Mapped[list["BudgetClaimSource"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    evidence: Mapped[list["Evidence"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


# ============================================================
# Evidence
# ============================================================

class Evidence(Base):
    __tablename__ = "evidence"

    __table_args__ = (
        UniqueConstraint("evidence_id", "source_id"),
    )

    evidence_id: Mapped[str] = mapped_column(
        String(255),
        primary_key=True,
    )

    source_id: Mapped[str] = mapped_column(
        String(255),
        ForeignKey("source.source_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    evidence_quote: Mapped[str] = mapped_column(
        String(4096),
        nullable=False,
    )

    published_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    source: Mapped["Source"] = relationship(
        back_populates="evidence",
    )

    budget_claim_source_evidence: Mapped[list["BudgetClaimSourceEvidence"]] = relationship(
        back_populates="evidence",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


# ============================================================
# Budget Claim
# ============================================================

class BudgetClaim(Base):
    __tablename__ = "budget_claim"

    claim_id: Mapped[str] = mapped_column(
        String(255),
        primary_key=True,
    )

    imdb_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("movie.imdb_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    financial_metric: Mapped[str] = mapped_column(
        Enum(
            "production_budget",
            "worldwide_gross",
            name="financial_metric_enum",
        ),
        nullable=False,
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 4),
        nullable=False,
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
    )

    budget_type: Mapped[str | None] = mapped_column(
        Enum(
            "production",
            "marketing",
            "distribution",
            "acquisition",
            "total",
            name="budget_type_enum",
        ),
        nullable=True,
    )

    budget_basis: Mapped[str | None] = mapped_column(
        Enum(
            "gross",
            "net",
            "unspecified",
            name="budget_basis_enum",
        ),
        nullable=True,
    )

    total_scope: Mapped[list[str] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    claim_confidence: Mapped[str | None] = mapped_column(
        Enum(
            "high",
            "medium",
            "low",
            "unknown",
            name="claim_confidence_enum",
        ),
        nullable=True,
    )

    verification_status: Mapped[str | None] = mapped_column(
        Enum(
            "verified",
            "unverified",
            "contested",
            name="verification_status_enum",
        ),
        nullable=True,
    )

    movie: Mapped["Movie"] = relationship(
        back_populates="budget_claims",
    )

    budget_claim_sources: Mapped[list["BudgetClaimSource"]] = relationship(
        back_populates="budget_claim",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    budget_claim_source_evidence: Mapped[list["BudgetClaimSourceEvidence"]] = relationship(
        back_populates="budget_claim",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


# ============================================================
# Budget Claim <--> Source Junction
# ============================================================

class BudgetClaimSource(Base):
    __tablename__ = "budget_claim_source"

    claim_id: Mapped[str] = mapped_column(
        String(255),
        ForeignKey("budget_claim.claim_id", ondelete="CASCADE"),
        primary_key=True,
    )

    source_id: Mapped[str] = mapped_column(
        String(255),
        ForeignKey("source.source_id", ondelete="CASCADE"),
        primary_key=True,
    )

    budget_claim: Mapped["BudgetClaim"] = relationship(
        back_populates="budget_claim_sources",
    )

    source: Mapped["Source"] = relationship(
        back_populates="budget_claim_sources",
    )


# ============================================================
# Budget Claim <--> Evidence Junction
# ============================================================

class BudgetClaimSourceEvidence(Base):
    __tablename__ = "budget_claim_source_evidence"

    claim_id: Mapped[str] = mapped_column(
        String(255),
        ForeignKey("budget_claim.claim_id", ondelete="CASCADE"),
        primary_key=True,
    )

    evidence_id: Mapped[str] = mapped_column(
        String(255),
        primary_key=True,
    )

    source_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["claim_id", "source_id"],
            ["budget_claim_source.claim_id", "budget_claim_source.source_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["evidence_id", "source_id"],
            ["evidence.evidence_id", "evidence.source_id"],
            ondelete="CASCADE",
        ),
    )

    budget_claim: Mapped["BudgetClaim"] = relationship(
        back_populates="budget_claim_source_evidence",
    )

    evidence: Mapped["Evidence"] = relationship(
        back_populates="budget_claim_source_evidence",
    )


# ============================================================
# Research Outcome
# ============================================================

class ResearchOutcome(Base):
    __tablename__ = "research_outcome"

    attempt_id: Mapped[str] = mapped_column(
        String(255),
        primary_key=True,
    )

    imdb_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("movie.imdb_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    financial_metric: Mapped[str] = mapped_column(
        Enum(
            "production_budget",
            "worldwide_gross",
            name="research_financial_metric_enum",
        ),
        nullable=False,
        primary_key=True,
    )

    status: Mapped[str] = mapped_column(
        Enum(
            "found",
            "not_found",
            "failed",
            "invalid_output",
            "consistently_not_found",
            name="research_status_enum",
        ),
        nullable=False,
    )

    searched_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
    )

    notes: Mapped[str | None] = mapped_column(
        String(4096),
        nullable=True,
    )

    movie: Mapped["Movie"] = relationship(
        back_populates="research_outcomes",
    )
