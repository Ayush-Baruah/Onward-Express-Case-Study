from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from pydantic import  Field, BaseModel, HttpUrl, field_validator, model_validator

import re


# ============================================================
# Shared Types
# ============================================================

Genre = Literal[
    "Drama",
    "Comedy",
    "Thriller",
    "Romance",
    "Action",
    "Crime",
    "Horror",
    "Documentary",
    "Mystery",
    "Adventure",
    "Fantasy",
    "Sci-Fi",
    "Family",
    "Biography",
    "History",
    "Music",
    "War",
    "Animation",
    "Musical",
    "Sport",
    "Western",
    "News",
    "Reality-TV",
]


BudgetType = Literal[
    "production",
    "marketing",
    "distribution",
    "acquisition",
    "total",
]

FinancialMetric = Literal[
    "production_budget",
    "worldwide_gross",
]

BudgetBasis = Literal[
    "gross",
    "net",
    "unspecified",
]

ReliabilityLevel = Literal[
    "high",
    "medium",
    "low",
    "unknown",
]

ResearchMethod = Literal[
    "manual",
    "automated",
    "hybrid",
]

ResearchStatus = Literal[
    "found",
    "not_found",
    "failed",
    "invalid_output",
    "consistently_not_found",
]

SourceType = Literal[
    "official_source",
    "trade_publication",
    "industry_database",
    "news_publication",
    "financial_filing",
    "interview",
    "academic_source",
    "aggregator",
    "unknown",
]

TotalScope = list[
    Literal[
        "production",
        "marketing",
        "distribution",
        "acquisition",
    ]
]

VerificationStatus = Literal[
    "verified",
    "unverified",
    "contested",
]

ValidationStatus = Literal[
    "pending",
    "accepted",
    "rejected",
]


# ============================================================
# Movie Model
# ============================================================

class Movie(BaseModel):
    imdb_id: str
    title: str
    release_year: int

    # Original IMDb classifications
    genres: list[Genre] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)

    # Derived classification
    primary_genre: Genre | None = None

    @field_validator("imdb_id")
    @classmethod
    def validate_imdb_id(cls, value):
        if not re.fullmatch(r"tt\d{7,10}", value):
            raise ValueError("Invalid IMDb ID")
        return value

    @field_validator("title")
    @classmethod
    def validate_title(cls, value):
        if not value.strip():
            raise ValueError("Title cannot be empty")
        return value

    @field_validator("release_year")
    @classmethod
    def validate_release_year(cls, value):
        if not 1888 <= value <= 2100:
            raise ValueError("Invalid release year")
        return value

    @field_validator("interests")
    @classmethod
    def validate_interests(cls, value):
        if any(not interest.strip() for interest in value):
            raise ValueError("Interests cannot contain empty strings")
        return value

    @model_validator(mode="after")
    def validate_primary_genre(self):

        if (
            self.primary_genre is not None
            and self.primary_genre not in self.genres
        ):
            raise ValueError(
                "Primary genre must also appear in the movie's genres"
            )

        return self



# ============================================================
# Source Model
# ============================================================

class Source(BaseModel):
    source_id: str
    source_name: str
    source_author: str | None = None
    source_url: HttpUrl
    source_type: SourceType = "unknown"
    source_reliability: ReliabilityLevel = "unknown"

    @field_validator("source_id", "source_name")
    @classmethod
    def validate_nonempty_text(cls, value):
        if not value.strip():
            raise ValueError("Field cannot be empty")
        return value

    @field_validator("source_author")
    @classmethod
    def validate_source_author(cls, value):
        if value is not None and not value.strip():
            raise ValueError("Source author cannot be blank")
        return value


# ============================================================
# Evidence Model
# ============================================================

class Evidence(BaseModel):
    evidence_id: str
    source_id: str
    evidence_quote: str
    published_date: date | None = None

    @field_validator("evidence_id", "source_id", "evidence_quote")
    @classmethod
    def validate_nonempty_text(cls, value):
        if not value.strip():
            raise ValueError("Field cannot be blank")
        return value


# ============================================================
# Budget Claim Model
# ============================================================


class BudgetClaim(BaseModel):
    claim_id: str
    imdb_id: str

    # Financial information
    financial_metric: FinancialMetric
    amount: Decimal
    currency: str

    # Budget-specific classification
    budget_type: BudgetType | None = None
    budget_basis: BudgetBasis | None = None
    total_scope: TotalScope | None = None

    # Confidence and verification
    claim_confidence: ReliabilityLevel | None = None
    confidence_score: float | None = None
    verification_status: VerificationStatus | None = None

    @field_validator("claim_id")
    @classmethod
    def validate_claim_id(cls, value):
        if not value.strip():
            raise ValueError("Claim ID cannot be blank")
        return value

    @field_validator("imdb_id")
    @classmethod
    def validate_imdb_id(cls, value):
        if not re.fullmatch(r"tt\d{7,10}", value):
            raise ValueError("Invalid IMDb ID")
        return value

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, value):
        if not value.is_finite():
            raise ValueError("Amount must be finite")

        if value < 0:
            raise ValueError("Amount cannot be negative")

        return value

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value):
        if not re.fullmatch(r"[A-Z]{3}", value):
            raise ValueError("Currency must be a 3-letter uppercase code")
        return value

    @field_validator("confidence_score")
    @classmethod
    def validate_confidence_score(cls, value):
        if value is None:
            return value
        if not 0 <= value <= 1:
            raise ValueError("Confidence score must be between 0 and 1")
        return value

    @model_validator(mode="after")
    def validate_budget_fields(self):

        if self.financial_metric == "production_budget":

            if self.budget_type is None:
                raise ValueError(
                    "Production budget claims require a budget type"
                )

            if self.budget_basis is None:
                raise ValueError(
                    "Production budget claims require a budget basis"
                )

            if self.budget_type != "total" and self.total_scope is not None:
                raise ValueError(
                    "Total scope can only be specified for total budgets"
                )

            if self.total_scope is not None:
                if not self.total_scope:
                    raise ValueError(
                        "Total scope cannot be an empty list"
                    )

                if len(self.total_scope) != len(set(self.total_scope)):
                    raise ValueError(
                        "Total scope cannot contain duplicates"
                    )

        elif self.financial_metric == "worldwide_gross":

            if any([
                self.budget_type is not None,
                self.budget_basis is not None,
                self.total_scope is not None,
            ]):
                raise ValueError(
                    "Worldwide gross claims cannot have budget-specific fields"
                )

        return self



# ============================================================
# Budget Claim <--> Source Junction Model
# ============================================================

class BudgetClaimSource(BaseModel):
    claim_id: str
    source_id: str

    @field_validator("claim_id", "source_id")
    @classmethod
    def validate_nonempty_text(cls, value):
        if not value.strip():
            raise ValueError("Field cannot be empty")
        return value


# ============================================================
# Budget Claim <--> Evidence Junction Model
# ============================================================

class BudgetClaimSourceEvidence(BaseModel):
    claim_id: str
    evidence_id: str

    @field_validator("claim_id", "evidence_id")
    @classmethod
    def validate_nonempty_text(cls, value):
        if not value.strip():
            raise ValueError("Field cannot be blank")
        return value


# ============================================================
# Research Outcome Model
# ============================================================

class ResearchOutcome(BaseModel):
    attempt_id: str
    imdb_id: str
    financial_metric: FinancialMetric
    status: ResearchStatus
    searched_at: datetime
    notes: str | None = None

    @field_validator("attempt_id")
    @classmethod
    def validate_attempt_id(cls, value):
        if not value.strip():
            raise ValueError("Attempt ID cannot be blank")
        return value

    @field_validator("imdb_id")
    @classmethod
    def validate_imdb_id(cls, value):
        if not re.fullmatch(r"tt\d{7,10}", value):
            raise ValueError("Invalid IMDb ID")
        return value

    @field_validator("searched_at")
    @classmethod
    def validate_searched_at(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(
                "Searched timestamp must be timezone-aware"
            )
        return value

    @field_validator("notes")
    @classmethod
    def validate_notes(cls, value):
        if value is not None and not value.strip():
            raise ValueError("Notes cannot be blank")
        return value