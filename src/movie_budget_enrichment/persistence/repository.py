from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from movie_budget_enrichment.database.orm_models import (
    BudgetClaim as OrmBudgetClaim,
    BudgetClaimSource as OrmBudgetClaimSource,
    BudgetClaimSourceEvidence as OrmBudgetClaimSourceEvidence,
    Evidence as OrmEvidence,
    Movie as OrmMovie,
    ResearchOutcome as OrmResearchOutcome,
    Source as OrmSource,
)
from movie_budget_enrichment.models import (
    BudgetClaim,
    BudgetClaimSource,
    BudgetClaimSourceEvidence,
    Evidence,
    Source,
)


@dataclass(frozen=True)
class MappedObservation:
    source: Source
    evidence: Evidence
    claim: BudgetClaim
    claim_source: BudgetClaimSource
    claim_evidence: BudgetClaimSourceEvidence


@dataclass
class PilotPersistenceSummary:
    movies: int = 0
    observations: int = 0
    sources: int = 0
    claims: int = 0
    evidence: int = 0
    outcomes: int = 0
    mapping_errors: list[dict[str, Any]] = None

    def __post_init__(self) -> None:
        if self.mapping_errors is None:
            self.mapping_errors = []




TERMINAL_RESEARCH_STATUSES = frozenset({
    "found",
    "not_found",
    "consistently_not_found",
})


def load_terminal_metrics(
    session: Session,
    imdb_ids: list[str],
) -> dict[str, set[str]]:
    """Return terminally completed financial metrics for the requested movies.

    Failed and invalid_output outcomes are intentionally excluded so those
    metrics remain eligible for research on the next run.
    """
    completed = {imdb_id: set() for imdb_id in imdb_ids}
    if not imdb_ids:
        return completed

    rows = session.execute(
        select(
            OrmResearchOutcome.imdb_id,
            OrmResearchOutcome.financial_metric,
        ).where(
            OrmResearchOutcome.imdb_id.in_(imdb_ids),
            OrmResearchOutcome.status.in_(TERMINAL_RESEARCH_STATUSES),
        )
    )

    for imdb_id, financial_metric in rows:
        completed[imdb_id].add(financial_metric)

    return completed


def _normalise_url(url: str) -> str:
    parts = urlsplit(str(url).strip())
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    port = f":{parts.port}" if parts.port else ""
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), host + port, path, parts.query, ""))


def _stable_id(prefix: str, *parts: Any) -> str:
    canonical = "\x1f".join("" if part is None else str(part) for part in parts)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:20]
    return f"{prefix}_{digest}"


def map_observation(row: dict[str, Any]) -> MappedObservation:
    """Map one pilot observation while normalizing fields Exa does not supply."""
    financial_metric = row["financial_metric"]
    source_url = _normalise_url(str(row["source_url"]))
    source_id = _stable_id("source", source_url)
    evidence_id = _stable_id(
        "evidence",
        source_id,
        str(row["evidence_quote"]).strip(),
    )

    if financial_metric == "worldwide_gross":
        budget_type = None
        budget_basis = None
        total_scope = None
    else:
        budget_type = row.get("budget_type")
        budget_basis = row.get("budget_basis")
        total_scope = row.get("total_scope") or None

    claim_id = _stable_id(
        "claim",
        row["imdb_id"],
        financial_metric,
        Decimal(str(row["amount"])),
        str(row["currency"]).upper(),
        budget_type,
        budget_basis,
        tuple(total_scope or []),
    )

    source_author = row.get("source_author")
    if source_author is not None:
        source_author = str(source_author).strip() or None

    domain_source = Source(
        source_id=source_id,
        source_publisher=str(row["source_name"]).strip(),
        source_article_title=(
            str(row["retrieved_title"]).strip()
            if row.get("retrieved_title") is not None
            and str(row["retrieved_title"]).strip()
            else None
        ),
        source_author=source_author,
        source_url=source_url,
        source_type="unknown",
        source_reliability="unknown",
    )

    evidence = Evidence(
        evidence_id=evidence_id,
        source_id=source_id,
        evidence_quote=str(row["evidence_quote"]).strip(),
        published_date=row.get("published_date"),
    )

    domain_claim = BudgetClaim(
        claim_id=claim_id,
        imdb_id=row["imdb_id"],
        financial_metric=financial_metric,
        amount=Decimal(str(row["amount"])),
        currency=str(row["currency"]).upper(),
        budget_type=budget_type,
        budget_basis=budget_basis,
        total_scope=total_scope,
        claim_confidence=None,
        verification_status=None,
    )

    claim_source = BudgetClaimSource(
        claim_id=claim_id,
        source_id=source_id,
    )
    claim_evidence = BudgetClaimSourceEvidence(
        claim_id=claim_id,
        evidence_id=evidence_id,
    )

    return MappedObservation(
        source=Source(
            source_id=domain_source.source_id,
            source_publisher=domain_source.source_publisher,
            source_article_title=domain_source.source_article_title,
            source_author=domain_source.source_author,
            source_url=domain_source.source_url,
            source_type=domain_source.source_type,
            source_reliability=domain_source.source_reliability,
        ),
        evidence=Evidence(
            evidence_id=evidence.evidence_id,
            source_id=evidence.source_id,
            evidence_quote=evidence.evidence_quote,
            published_date=evidence.published_date,
        ),
        claim=domain_claim,
        claim_source=claim_source,
        claim_evidence=claim_evidence,
    )


def _merge_source(session: Session, model: Source) -> None:
    orm_source = session.get(OrmSource, model.source_id)
    if orm_source is None:
        session.add(OrmSource(
        source_id=model.source_id,
        source_publisher=model.source_publisher,
        source_article_title=model.source_article_title,
        source_author=model.source_author,
        source_url=str(model.source_url),
        source_type=model.source_type,
        source_reliability=model.source_reliability,
    ))


def _merge_evidence(session: Session, model: Evidence) -> None:
    if session.get(OrmEvidence, model.evidence_id) is None:
        session.add(OrmEvidence(
            evidence_id=model.evidence_id,
            source_id=model.source_id,
            evidence_quote=model.evidence_quote,
            published_date=model.published_date,
        ))


def _merge_claim(session: Session, model: BudgetClaim) -> None:
    if session.get(OrmBudgetClaim, model.claim_id) is not None:
        return
    session.add(OrmBudgetClaim(
        claim_id=model.claim_id,
        imdb_id=model.imdb_id,
        financial_metric=model.financial_metric,
        amount=model.amount,
        currency=model.currency,
        budget_type=model.budget_type,
        budget_basis=model.budget_basis,
        total_scope=model.total_scope,
        claim_confidence=model.claim_confidence,
        verification_status=model.verification_status,
    ))


def _merge_associations(
    session: Session,
    mapped: MappedObservation,
) -> None:
    if session.get(
        OrmBudgetClaimSource,
        (mapped.claim_source.claim_id, mapped.claim_source.source_id),
    ) is None:
        session.add(OrmBudgetClaimSource(
            claim_id=mapped.claim_source.claim_id,
            source_id=mapped.claim_source.source_id,
        ))

    if session.get(
        OrmBudgetClaimSourceEvidence,
        (mapped.claim_evidence.claim_id, mapped.claim_evidence.evidence_id),
    ) is None:
        session.add(OrmBudgetClaimSourceEvidence(
            claim_id=mapped.claim_evidence.claim_id,
            evidence_id=mapped.claim_evidence.evidence_id,
            source_id=mapped.source.source_id,
        ))


def persist_pilot_output(session: Session, output_dir: Path) -> PilotPersistenceSummary:
    """Persist outcome records and observations from an Exa pilot directory."""
    output_dir = Path(output_dir)
    summary = PilotPersistenceSummary()
    seen_movies: set[str] = set()
    seen_sources: set[str] = set()
    seen_claims: set[str] = set()
    seen_evidence: set[str] = set()

    for record_path in sorted(output_dir.glob("*/attempt_*/results/outcome.json")):
        record = json.loads(record_path.read_text(encoding="utf-8"))
        imdb_id = record["imdb_id"]
        if imdb_id not in seen_movies:
            if session.get(OrmMovie, imdb_id) is None:
                session.add(OrmMovie(
                    imdb_id=imdb_id,
                    title=record["title"],
                    release_year=int(record["release_year"]),
                    genres=record.get("genres") or [],
                    interests=record.get("interests") or [],
                    primary_genre=record.get("primary_genre"),
                ))
            seen_movies.add(imdb_id)

        searched_at = datetime.fromisoformat(str(record["searched_at"]))
        for outcome in record.get("metric_outcomes", []):
            status = outcome["status"]
            financial_metric = outcome["financial_metric"]
            key = (record["attempt_id"], financial_metric)
            if session.get(OrmResearchOutcome, key) is None:
                session.add(OrmResearchOutcome(
                    attempt_id=record["attempt_id"],
                    imdb_id=imdb_id,
                    financial_metric=financial_metric,
                    status=status,
                    searched_at=searched_at,
                    notes=(\n                        record.get("error")\n                        if status in {"failed", "invalid_output"}\n                        else None\n                    ),
                ))
                summary.outcomes += 1

        for index, row in enumerate(record.get("observations", [])):
            try:
                mapped = map_observation({
                    **row,
                    "imdb_id": row.get("imdb_id", imdb_id),
                })
            except (KeyError, TypeError, ValueError, ValidationError) as exc:
                summary.mapping_errors.append({
                    "outcome_file": str(record_path),
                    "observation_index": index,
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                })
                continue

            _merge_source(session, mapped.source)
            _merge_evidence(session, mapped.evidence)
            _merge_claim(session, mapped.claim)
            _merge_associations(session, mapped)

            summary.observations += 1
            seen_sources.add(mapped.source.source_id)
            seen_claims.add(mapped.claim.claim_id)
            seen_evidence.add(mapped.evidence.evidence_id)

    session.flush()
    summary.movies = len(seen_movies)
    summary.sources = len(seen_sources)
    summary.claims = len(seen_claims)
    summary.evidence = len(seen_evidence)
    return summary