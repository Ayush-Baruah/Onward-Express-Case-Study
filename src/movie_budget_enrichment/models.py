from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, HttpUrl, field_validator, model_validator

import re


# ============================================================
# Shared Types
# ============================================================

BudgetType = Literal[
    "production",
    "marketing",
    "distribution",
    "acquisition",
    "total",
]

BudgetBasis = Literal[
    "gross",
    "net",
    "unspecified",
]

TotalScope = list[
    Literal[
        "production",
        "marketing",
        "distribution",
        "acquisition",
    ]
]

ResearchStatus = Literal[
    "found",
    "not_found",
    "failed",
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

ReliabilityLevel = Literal[
    "high",
    "medium",
    "low",
    "unknown",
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

ResearchMethod = Literal[
    "manual",
    "automated",
    "hybrid",
]


# ============================================================
# Movie Model
# ============================================================

class Movie(BaseModel):
    imdb_id: str
    title: str
    release_year: int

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


# ============================================================
# Source Model
# ============================================================

class Source(BaseModel):
    source_id: str
    source_name: str
    source_url: HttpUrl
    source_type: SourceType
    source_reliability: ReliabilityLevel = "unknown"

    @field_validator("source_id", "source_name")
    @classmethod
    def validate_nonempty_text(cls, value):
        if not value.strip():
            raise ValueError("Field cannot be empty")
        return value


# ============================================================
# Budget Claim Model
# ============================================================

class BudgetClaim(BaseModel):
    claim_id: str
    imdb_id: str

    amount: Decimal
    currency: str

    budget_type: BudgetType
    budget_basis: BudgetBasis
    total_scope: TotalScope | None = None

    claim_confidence: ReliabilityLevel
    confidence_score: float

    verification_status: VerificationStatus

    @field_validator("claim_id")
    @classmethod
    def validate_claim_id(cls, value):
        if not value.strip():
            raise ValueError("Claim ID cannot be empty")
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
        if value <= 0:
            raise ValueError("Budget amount must be positive")
        return value

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value):
        if not re.fullmatch(r"[A-Z]{3}", value):
            raise ValueError(
                "Currency must be a three-letter uppercase code"
            )
        return value

    @field_validator("confidence_score")
    @classmethod
    def validate_confidence_score(cls, value):
        if not 0 <= value <= 1:
            raise ValueError(
                "Confidence score must be between 0 and 1"
            )
        return value

    @model_validator(mode="after")
    def validate_total_scope(self):
        if self.budget_type != "total" and self.total_scope is not None:
            raise ValueError(
                "Only total budget claims can define total_scope"
            )
        return self


# ============================================================
# Budget Claim <--> Source Junction Model
# ============================================================

class BudgetClaimSource(BaseModel):
    claim_id: str
    source_id: str

    evidence_quote: str
    published_date: date | None = None

    @field_validator("claim_id", "source_id", "evidence_quote")
    @classmethod
    def validate_nonempty_text(cls, value):
        if not value.strip():
            raise ValueError("Field cannot be empty")
        return value


# ============================================================
# Research Outcome Model
# ============================================================

class ResearchOutcome(BaseModel):
    imdb_id: str
    status: ResearchStatus
    searched_at: datetime
    notes: str | None = None

    @field_validator("imdb_id")
    @classmethod
    def validate_imdb_id(cls, value):
        if not re.fullmatch(r"tt\d{7,10}", value):
            raise ValueError("Invalid IMDb ID")
        return value