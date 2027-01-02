"""End-to-end orchestration for resumable candidate-population enrichment."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Callable

from sqlalchemy.orm import Session

from movie_budget_enrichment.exa_pilot import run_pilot
from movie_budget_enrichment.models import Movie
from movie_budget_enrichment.persistence.batch_runner import run_batches
from movie_budget_enrichment.persistence.repository import (
    load_terminal_metrics,
    persist_pilot_output,
)


FINANCIAL_COLUMNS = {
    "production_budget": "production_budget",
    "worldwide_gross": "worldwide_gross",
}
_MISSING_VALUES = {"", "na", "n/a", "nan", "null", "none"}


@dataclass(frozen=True)
class CandidateMovie:
    """Movie metadata plus the financial metrics absent from its source row."""

    movie: Movie
    missing_metrics: frozenset[str]


def _is_missing(value: str | None) -> bool:
    return value is None or value.strip().casefold() in _MISSING_VALUES


def _parse_array(value: str | None, column: str) -> list[str]:
    if _is_missing(value):
        return []
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Column '{column}' must contain a JSON array; got {value!r}"
        ) from exc
    if not isinstance(parsed, list) or any(
        not isinstance(item, str) for item in parsed
    ):
        raise ValueError(f"Column '{column}' must contain a JSON string array")
    return parsed


def load_candidate_population(csv_path: Path) -> list[CandidateMovie]:
    """Load and validate the candidate population, preserving known metrics.

    A zero financial value is considered present. Only blank/NA-like values
    are eligible for enrichment.
    """
    candidates: list[CandidateMovie] = []
    seen_ids: set[str] = set()

    with Path(csv_path).open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        required = {
            "imdb_id", "title", "release_year",
            "production_budget", "worldwide_gross",
        }
        missing_columns = required - set(reader.fieldnames or [])
        if missing_columns:
            raise ValueError(
                f"Candidate CSV missing columns: {sorted(missing_columns)}"
            )

        for line_number, row in enumerate(reader, start=2):
            imdb_id = (row.get("imdb_id") or "").strip()
            if imdb_id in seen_ids:
                raise ValueError(
                    f"Duplicate IMDb ID '{imdb_id}' on CSV line {line_number}"
                )
            seen_ids.add(imdb_id)

            movie = Movie.model_validate({
                "imdb_id": imdb_id,
                "title": (row.get("title") or "").strip(),
                "release_year": int(row["release_year"]),
                "genres": _parse_array(row.get("genres"), "genres"),
                "interests": _parse_array(row.get("interests"), "interests"),
                "primary_genre": (
                    None
                    if _is_missing(row.get("primary_genre"))
                    else row.get("primary_genre")
                ),
            })
            missing_metrics = frozenset(
                metric
                for metric, column in FINANCIAL_COLUMNS.items()
                if _is_missing(row.get(column))
            )
            candidates.append(CandidateMovie(movie, missing_metrics))

    return candidates


def run_candidate_population(
    exa_client,
    candidates: list[CandidateMovie],
    output_dir: Path,
    session_factory: Callable[[], Session],
    *,
    batch_size: int = 2,
) -> None:
    """Research missing metrics and persist each completed batch atomically.

    Research artifacts are stored per IMDb ID so each movie can be resumed
    independently. Database terminal outcomes are the durable checkpoint;
    failed and invalid-output metrics remain retryable.
    """
    missing_by_id = {
        candidate.movie.imdb_id: candidate.missing_metrics
        for candidate in candidates
    }
    output_dir = Path(output_dir)

    def research_one(movie: Movie, pending_metrics: frozenset[str]) -> Path:
        movie_output = output_dir / "movies" / movie.imdb_id
        run_pilot(
            exa_client,
            [movie],
            movie_output,
            metrics_by_movie={movie.imdb_id: pending_metrics},
        )
        return movie_output

    def read_checkpoint(
        movie_batch: list[Movie],
    ) -> dict[str, set[str]]:
        with session_factory() as session:
            return load_terminal_metrics(
                session,
                [movie.imdb_id for movie in movie_batch],
            )

    def persist_outputs(session: Session, output_dirs: list[Path]) -> None:
        for movie_output in output_dirs:
            persist_pilot_output(session, movie_output)

    run_batches(
        [candidate.movie for candidate in candidates],
        research_movie=research_one,
        session_factory=session_factory,
        persist_batch=persist_outputs,
        load_terminal_metrics=read_checkpoint,
        candidate_missing_metrics=lambda movie: missing_by_id[movie.imdb_id],
        batch_size=batch_size,
    )
