"""Auditable Exa Search API pilot for movie financial research."""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit, urlunsplit

from dotenv import load_dotenv
from pydantic import BaseModel, Field, HttpUrl, field_validator, model_validator

from movie_budget_enrichment.models import Movie


# Exa object output schemas allow at most 10 total properties.
# One top-level property + nine properties on each observation = 10.
EXA_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "observations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "financial_metric": {
                        "type": "string",
                        "enum": ["production_budget", "worldwide_gross"],
                    },
                    "amount": {"type": "number"},
                    "currency": {"type": "string"},
                    "budget_type": {
                        "type": "string",
                        "enum": ["production", "total"],
                        "nullable": True,
                    },
                    "budget_basis": {
                        "type": "string",
                        "enum": ["gross", "net", "unspecified"],
                        "nullable": True,
                    },
                    "total_scope": {
                        "type": "array",
                        "items": {
                            "type": "string",
                            "enum": [
                                "production", "marketing",
                                "distribution", "acquisition",
                            ],
                        },
                        "nullable": True,
                    },
                    "source_name": {"type": "string"},
                    "source_url": {"type": "string"},
                    "evidence_quote": {"type": "string"},
                },
                "required": [
                    "financial_metric", "amount", "currency", "budget_type",
                    "budget_basis", "total_scope", "source_name", "source_url",
                    "evidence_quote",
                ],
            },
        }
    },
    "required": ["observations"],
}


SYSTEM_PROMPT = """
Research only the financial metrics explicitly requested in the search
query for the specified film. Do not research or return unrequested metrics.

Return only figures explicitly reported by sources. Never estimate, infer,
calculate, or invent a figure.

Each observation must represent exactly ONE figure reported by ONE source.
Never merge sources, average values, reconcile disagreements, or select a
definitive figure. Preserve conflicting figures as separate observations.

OBSERVATION STRUCTURE:

Every observation must include:
- financial_metric: The requested metric being reported.
- amount: The exact reported numerical amount.
- currency: The original reported currency as a three-letter ISO currency code.
- source_name: The name of the source reporting the figure.
- source_url: The exact URL of the page supporting the figure.
- evidence_quote: A short, exact quotation from that same page directly
  supporting both the amount and what the amount represents.

Only include additional fields explicitly permitted by the rules for
the relevant financial metric. Do not apply fields from one metric
to another.

METRIC-SPECIFIC OUTPUT RULES:

1. production_budget

Return only production spending. Exclude marketing, distribution,
acquisition, and ambiguous all-in costs.

Production-budget observations must include budget_type and budget_basis.

For a production-only budget:
- Set budget_type to "production".
- Set budget_basis to "gross", "net", or "unspecified".
- Set total_scope to null. Do not populate this field for production-only budgets.

Use budget_type "total" only when the source explicitly reports a combined
budget and identifies the categories included in that total.
For such observations:
- Set budget_basis to "gross", "net", or "unspecified".
- Include total_scope with the explicitly reported categories.
- Do not infer or assume included categories.

If the source does not establish whether the budget is gross or net,
use "unspecified". Exclude ambiguous totals rather than guessing what
they represent.

2. worldwide_gross

For worldwide_gross observations:
- Set budget_type to null.
- Set budget_basis to null.
- Set total_scope to null.

These fields are not applicable to worldwide gross. They must always
be null and must never contain budget classifications or scope values.
Return worldwide theatrical box-office gross only.

The figure must represent the film's worldwide theatrical box-office
earnings. Do not confuse it with:
- Domestic or US/Canada box-office gross.
- Opening weekend gross.
- International-only box-office gross.
- Box-office rentals or distributor rentals.
- Streaming, television, or other distribution revenue.
- Franchise-wide or combined-film revenue.


If a source reports a worldwide gross but does not provide enough
evidence to establish that it is worldwide theatrical box-office gross,
do not return it as a worldwide_gross observation.

SOURCE AND EVIDENCE RULES:

Prefer official sources and reputable film-industry trade publications.
Retain other credible sources that directly report the figure.

Preserve the reported currency; never convert it.

Do not invent authors, publication dates, URLs, quotations, or source details.
The evidence quotation must come from the exact URL supplied and must
directly support the reported figure.

If no defensible figure is found for a requested metric, return no
observation for that metric. Never use zero to mean missing.

Failure to find a result is not proof that no figure exists. Do not
manufacture an observation to fill a requested metric.

Preserve genuinely different financial claims as separate observations,
even when they concern the same film and metric.
""".strip()



class FinancialObservation(BaseModel):
    financial_metric: Literal["production_budget", "worldwide_gross"]
    amount: Decimal = Field(ge=0)
    currency: str
    budget_type: Literal["production", "total"] | None = None
    budget_basis: Literal["gross", "net", "unspecified"] | None = None
    total_scope: list[
        Literal["production", "marketing", "distribution", "acquisition"]
    ] | None = None
    source_name: str
    source_url: HttpUrl
    evidence_quote: str

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Z]{3}", value):
            raise ValueError("Currency must be a three-letter uppercase code")
        return value

    @field_validator("source_name", "evidence_quote")
    @classmethod
    def validate_nonempty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Field cannot be blank")
        return value.strip()
    
    @model_validator(mode="after")
    def validate_metric_fields(self) -> "FinancialObservation":
        if self.financial_metric == "production_budget":
            if self.budget_type is None:
                raise ValueError(
                    "Production budgets require a budget type"
                )

            if self.budget_basis is None:
                raise ValueError(
                    "Production budgets require a budget basis"
                )

            if self.budget_type == "production" and self.total_scope:
                raise ValueError(
                    "Production-only budgets cannot have total_scope"
                )

            if self.budget_type == "total" and not self.total_scope:
                raise ValueError(
                    "Total budgets must identify their scope"
                )

        return self



class ExaResearchError(RuntimeError):
    """Exa did not return usable, source-attributable structured output."""

    def __init__(self, message: str, raw_response: Any = None):
        super().__init__(message)
        self.raw_response = raw_response


def _normalise_url(url: str) -> str:
    parts = urlsplit(str(url))
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    port = f":{parts.port}" if parts.port else ""
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), host + port, path, parts.query, ""))


def _jsonable(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if hasattr(value, "dict"):
        return value.dict()
    return json.loads(json.dumps(value, default=str))


def _structured_content(response: Any) -> dict[str, Any]:
    output = getattr(response, "output", None)
    content = getattr(output, "content", None) if output is not None else None
    if isinstance(content, str):
        try:
            content = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ExaResearchError("Exa output was not valid JSON") from exc
    if not isinstance(content, dict) or not isinstance(content.get("observations"), list):
        raise ExaResearchError("Exa returned no valid observations array")
    return content


def _retrieved_results(response: Any) -> dict[str, Any]:
    found = {}
    for item in getattr(response, "results", None) or []:
        url = getattr(item, "url", None)
        if url:
            found[_normalise_url(url)] = item
    return found


def _quote_match(quote: str, result: Any) -> bool | None:
    highlights = getattr(result, "highlights", None)
    if not highlights:
        return None
    text = highlights if isinstance(highlights, str) else " ".join(map(str, highlights))
    normalise = lambda value: " ".join(value.casefold().split())
    return normalise(quote) in normalise(text)


def _publication_date(value: Any) -> str | None:
    """Normalize Exa publication metadata to the date stored by Evidence."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10]).isoformat()
    except ValueError:
        return None


def _source_metadata(result: Any) -> tuple[str | None, str | None]:
    """Return a clean author and publication date from an Exa result.

    Prefer Exa's dedicated published_date field. Some Screen Daily results
    append an ISO timestamp to the author string, so use that only as a
    fallback date and remove it from the author value.
    """
    author_value = getattr(result, 'author', None)
    author = str(author_value).strip() if author_value is not None else None
    author = author or None
    published_date = getattr(result, 'published_date', None)
    extra = getattr(result, 'model_extra', None)
    if published_date is None and isinstance(extra, dict):
        published_date = extra.get('published_date')
    normalized_date = _publication_date(published_date)
    if author:
        match = re.search(r'\s+(\d{4}-\d{2}-\d{2})(?:T[^\s]*)?\s*    exa_client: Any,
    movie: Movie,
    metrics: list[str] | None = None,
) -> dict[str, Any]:
    """Make one deep Search API request for the requested financial metrics."""
    valid_metrics = {"production_budget", "worldwide_gross"}
    metrics = list(metrics or sorted(valid_metrics))
    if not metrics or any(metric not in valid_metrics for metric in metrics):
        raise ValueError(f"metrics must contain values from {sorted(valid_metrics)}")

    descriptions = {
        "production_budget": "production budget",
        "worldwide_gross": "worldwide box-office gross",
    }
    targets = " and ".join(descriptions[metric] for metric in metrics)
    query = (
        f"Find the documented {targets} for {movie.title} "
        f"({movie.release_year}), IMDb ID {movie.imdb_id}. "
        "Search only for these requested financial metrics. "
        "Return separate source-reported figures and direct supporting quotes."
    )
    response = exa_client.search(
        query=query,
        type="deep",
        system_prompt=SYSTEM_PROMPT,
        output_schema=EXA_OUTPUT_SCHEMA,
        contents={"highlights": True},
    )

    raw_response = _jsonable(response)
    try:
        content = _structured_content(response)
        retrieved = _retrieved_results(response)
        observations = []
        warnings = []
        validation_errors = []
        valid_metrics = {"production_budget", "worldwide_gross"}

        for index, raw in enumerate(content["observations"]):
            raw_metric = (
                raw.get("financial_metric")
                if isinstance(raw, dict)
                else None
            )
            try:
                observation = FinancialObservation.model_validate(raw)
                if observation.financial_metric not in metrics:
                    raise ValueError(
                        f"Exa returned unrequested metric: "
                        f"{observation.financial_metric}"
                    )

                if observation.financial_metric == "worldwide_gross":
                    observation = observation.model_copy(update={
                        "budget_type": None,
                        "budget_basis": None,
                        "total_scope": None,
                    })

                source_key = _normalise_url(str(observation.source_url))
                if source_key not in retrieved:
                    raise ValueError(
                        f"Observation {index} cites a URL absent from Exa's results: "
                        f"{observation.source_url}"
                    )

                source_result = retrieved[source_key]
                quote_found = _quote_match(
                    observation.evidence_quote,
                    source_result,
                )
                if quote_found is False:
                    warnings.append(
                        f"Observation {index}: quote not found in returned highlights; "
                        "manually inspect the source page."
                    )

                source_author, published_date = _source_metadata(source_result)
                observations.append({
                    **observation.model_dump(mode="json"),
                    "source_author": source_author,
                    "published_date": published_date,
                    "retrieved_title": getattr(source_result, "title", None),
                    "quote_found_in_highlights": quote_found,
                })
            except Exception as exc:
                validation_errors.append({
                    "observation_index": index,
                    "financial_metric": (
                        raw_metric
                        if isinstance(raw_metric, str) and raw_metric in valid_metrics
                        else None
                    ),
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "raw_observation": raw,
                })

        return {
            "status": "completed",
            "metrics_with_observations": sorted({
                item["financial_metric"] for item in observations
            }),
            "observations": observations,
            "validation_warnings": warnings,
            "validation_errors": validation_errors,
            "raw_response": raw_response,
        }
    except Exception as exc:
        if isinstance(exc, ExaResearchError):
            raise
        raise ExaResearchError(str(exc), raw_response=raw_response) from exc


def load_pilot_movies(csv_path: Path) -> list[Movie]:
    """Load movie metadata exported by the R pilot-selection script."""
    def parse_array(value: str | None) -> list[str]:
        if not value or not value.strip():
            return []
        parsed = json.loads(value)
        if not isinstance(parsed, list):
            raise ValueError("genres/interests must be JSON arrays")
        return parsed

    movies = []
    seen_ids = set()
    with csv_path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        required = {"imdb_id", "title", "release_year"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Pilot CSV missing columns: {sorted(missing)}")

        for row in reader:
            imdb_id = row["imdb_id"].strip()
            if imdb_id in seen_ids:
                raise ValueError(f"Duplicate IMDb ID: {imdb_id}")
            seen_ids.add(imdb_id)
            movies.append(Movie.model_validate({
                "imdb_id": imdb_id,
                "title": row["title"].strip(),
                "release_year": int(row["release_year"]),
                "genres": parse_array(row.get("genres")),
                "interests": parse_array(row.get("interests")),
                "primary_genre": row.get("primary_genre") or None,
            }))
    return movies


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
    )




def run_pilot(
    exa_client,
    movies: list[Movie],
    output_dir: Path,
    *,
    overwrite: bool = False,
) -> dict[str, int]:
    """Run metric-aware research attempts and preserve every attempt."""
    output_dir.mkdir(parents=True, exist_ok=True)
    completed = failed = skipped = 0
    all_metrics = ["production_budget", "worldwide_gross"]
    not_found_threshold = 3

    for movie in movies:
        movie_dir = output_dir / movie.imdb_id
        movie_dir.mkdir(parents=True, exist_ok=True)

        existing_attempts = sorted(
            path for path in movie_dir.glob("attempt_*")
            if path.is_dir() and path.name.removeprefix("attempt_").isdigit()
        )
        attempt_numbers = [
            int(path.name.removeprefix("attempt_"))
            for path in existing_attempts
        ]
        next_attempt_number = max(attempt_numbers, default=0) + 1

        records = []
        for attempt_dir in existing_attempts:
            outcome_path = attempt_dir / "results" / "outcome.json"
            if outcome_path.exists():
                records.append(
                    json.loads(outcome_path.read_text(encoding="utf-8"))
                )

        records.sort(key=lambda record: record.get("searched_at", ""))

        found_metrics = set()
        not_found_counts = {metric: 0 for metric in all_metrics}

        for record in records:
            outcomes = record.get("metric_outcomes", [])
            found_in_attempt = {
                outcome.get("financial_metric")
                for outcome in outcomes
                if outcome.get("status") == "found"
            }

            for outcome in outcomes:
                metric = outcome.get("financial_metric")
                status = outcome.get("status")

                if metric not in not_found_counts:
                    continue

                if status == "found":
                    found_metrics.add(metric)

                elif status == "not_found":
                    # A mixed initial search that found another metric is
                    # discovery, not a dedicated unsuccessful retry for this
                    # remaining metric. Start its retry threshold on the
                    # subsequent metric-specific searches.
                    if not found_in_attempt:
                        not_found_counts[metric] += 1

                elif status == "consistently_not_found":
                    not_found_counts[metric] = not_found_threshold

        if overwrite:
            metrics_to_research = list(all_metrics)
        else:
            metrics_to_research = [
                metric for metric in all_metrics
                if metric not in found_metrics
                and not_found_counts[metric] < not_found_threshold
            ]

        if not metrics_to_research:
            skipped += 1
            continue

        attempt_dir = movie_dir / f"attempt_{next_attempt_number:03d}"
        raw_dir = attempt_dir / "raw"
        result_dir = attempt_dir / "results"
        raw_dir.mkdir(parents=True)
        result_dir.mkdir(parents=True)

        raw_path = raw_dir / "exa_response.json"
        result_path = result_dir / "outcome.json"
        attempt_id = str(uuid.uuid4())
        searched_at = datetime.now(timezone.utc).isoformat()

        try:
            result = research_movie(
                exa_client,
                movie,
                metrics_to_research,
            )
            _write_json(raw_path, result.pop("raw_response"))

            found_now = set(result["metrics_with_observations"])
            validation_errors = result.get("validation_errors", [])

            has_unattributed_errors = any(
                error.get("financial_metric") not in metrics_to_research
                for error in validation_errors
            )
            invalid_metrics = {
                error.get("financial_metric")
                for error in validation_errors
                if error.get("financial_metric") in metrics_to_research
            }

            metric_outcomes = []
            for metric in metrics_to_research:
                if metric in found_now:
                    status = "found"
                elif metric in invalid_metrics or has_unattributed_errors:
                    status = "invalid_output"
                elif not_found_counts[metric] + 1 >= not_found_threshold:
                    status = "consistently_not_found"
                else:
                    status = "not_found"

                metric_outcomes.append({
                    "financial_metric": metric,
                    "status": status,
                })

            record = {
                "attempt_id": attempt_id,
                "imdb_id": movie.imdb_id,
                "title": movie.title,
                "release_year": movie.release_year,
                "genres": movie.genres,
                "interests": movie.interests,
                "primary_genre": movie.primary_genre,
                "searched_at": searched_at,
                **result,
                "metric_outcomes": metric_outcomes,
                "raw_response_file": str(raw_path),
            }
            completed += 1

        except Exception as exc:
            raw_response = getattr(exc, "raw_response", None)

            if raw_response is not None:
                _write_json(raw_path, raw_response)

            record = {
                "attempt_id": attempt_id,
                "imdb_id": movie.imdb_id,
                "title": movie.title,
                "release_year": movie.release_year,
                "genres": movie.genres,
                "interests": movie.interests,
                "primary_genre": movie.primary_genre,
                "searched_at": searched_at,
                "status": "failed",
                "error_type": type(exc).__name__,
                "error": str(exc),
                "metric_outcomes": [
                    {"financial_metric": metric, "status": "failed"}
                    for metric in metrics_to_research
                ],
            }

            if raw_response is not None:
                record["raw_response_file"] = str(raw_path)

            failed += 1

        _write_json(result_path, record)

    observation_count = 0
    with (output_dir / "observations.jsonl").open(
        "w",
        encoding="utf-8",
    ) as file:
        for result_path in sorted(
            output_dir.glob("*/attempt_*/results/outcome.json")
        ):
            record = json.loads(
                result_path.read_text(encoding="utf-8")
            )

            for observation in record.get("observations", []):
                row = {
                    "attempt_id": record["attempt_id"],
                    "imdb_id": record["imdb_id"],
                    "title": record["title"],
                    "release_year": record["release_year"],
                    **observation,
                }
                file.write(
                    json.dumps(row, ensure_ascii=False, default=str) + "\n"
                )
                observation_count += 1

    summary = {
        "movies_submitted": len(movies),
        "completed": completed,
        "failed": failed,
        "skipped_existing": skipped,
        "observations": observation_count,
    }
    _write_json(output_dir / "summary.json", summary)

    return summary



def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Run the Exa 2016 movie pilot.")
    parser.add_argument("--input", type=Path,
                        default=Path("data/input/exa_pilot_movies_2016.csv"))
    parser.add_argument("--output", type=Path, default=Path("data/output/exa_pilot"))
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    api_key = os.getenv("EXA_KEY") or os.getenv("EXA_API_KEY")
    if not api_key:
        raise SystemExit("Set EXA_KEY or EXA_API_KEY in your environment/.env")

    movies = load_pilot_movies(args.input)
    if not movies:
        raise SystemExit("Pilot CSV contains no movies.")
    if len(movies) > 10:
        raise SystemExit(f"Pilot accepts at most 10 movies, got {len(movies)}.")

    from exa_py import Exa
    summary = run_pilot(Exa(api_key=api_key), movies, args.output,
                        overwrite=args.overwrite)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
, author)
        if match:
            if normalized_date is None:
                normalized_date = _publication_date(match.group(1))
            author = author[:match.start()].strip() or None
    return author, normalized_date

def research_movie(
    exa_client: Any,
    movie: Movie,
    metrics: list[str] | None = None,
) -> dict[str, Any]:
    """Make one deep Search API request for the requested financial metrics."""
    valid_metrics = {"production_budget", "worldwide_gross"}
    metrics = list(metrics or sorted(valid_metrics))
    if not metrics or any(metric not in valid_metrics for metric in metrics):
        raise ValueError(f"metrics must contain values from {sorted(valid_metrics)}")

    descriptions = {
        "production_budget": "production budget",
        "worldwide_gross": "worldwide box-office gross",
    }
    targets = " and ".join(descriptions[metric] for metric in metrics)
    query = (
        f"Find the documented {targets} for {movie.title} "
        f"({movie.release_year}), IMDb ID {movie.imdb_id}. "
        "Search only for these requested financial metrics. "
        "Return separate source-reported figures and direct supporting quotes."
    )
    response = exa_client.search(
        query=query,
        type="deep",
        system_prompt=SYSTEM_PROMPT,
        output_schema=EXA_OUTPUT_SCHEMA,
        contents={"highlights": True},
    )

    raw_response = _jsonable(response)
    try:
        content = _structured_content(response)
        retrieved = _retrieved_results(response)
        observations = []
        warnings = []
        validation_errors = []
        valid_metrics = {"production_budget", "worldwide_gross"}

        for index, raw in enumerate(content["observations"]):
            raw_metric = (
                raw.get("financial_metric")
                if isinstance(raw, dict)
                else None
            )
            try:
                observation = FinancialObservation.model_validate(raw)
                if observation.financial_metric not in metrics:
                    raise ValueError(
                        f"Exa returned unrequested metric: "
                        f"{observation.financial_metric}"
                    )

                if observation.financial_metric == "worldwide_gross":
                    observation = observation.model_copy(update={
                        "budget_type": None,
                        "budget_basis": None,
                        "total_scope": None,
                    })

                source_key = _normalise_url(str(observation.source_url))
                if source_key not in retrieved:
                    raise ValueError(
                        f"Observation {index} cites a URL absent from Exa's results: "
                        f"{observation.source_url}"
                    )

                source_result = retrieved[source_key]
                quote_found = _quote_match(
                    observation.evidence_quote,
                    source_result,
                )
                if quote_found is False:
                    warnings.append(
                        f"Observation {index}: quote not found in returned highlights; "
                        "manually inspect the source page."
                    )

                observations.append({
                    **observation.model_dump(mode="json"),
                    "source_author": getattr(source_result, "author", None),
                    "retrieved_title": getattr(source_result, "title", None),
                    "quote_found_in_highlights": quote_found,
                })
            except Exception as exc:
                validation_errors.append({
                    "observation_index": index,
                    "financial_metric": (
                        raw_metric
                        if isinstance(raw_metric, str) and raw_metric in valid_metrics
                        else None
                    ),
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "raw_observation": raw,
                })

        return {
            "status": "completed",
            "metrics_with_observations": sorted({
                item["financial_metric"] for item in observations
            }),
            "observations": observations,
            "validation_warnings": warnings,
            "validation_errors": validation_errors,
            "raw_response": raw_response,
        }
    except Exception as exc:
        if isinstance(exc, ExaResearchError):
            raise
        raise ExaResearchError(str(exc), raw_response=raw_response) from exc


def load_pilot_movies(csv_path: Path) -> list[Movie]:
    """Load movie metadata exported by the R pilot-selection script."""
    def parse_array(value: str | None) -> list[str]:
        if not value or not value.strip():
            return []
        parsed = json.loads(value)
        if not isinstance(parsed, list):
            raise ValueError("genres/interests must be JSON arrays")
        return parsed

    movies = []
    seen_ids = set()
    with csv_path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        required = {"imdb_id", "title", "release_year"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Pilot CSV missing columns: {sorted(missing)}")

        for row in reader:
            imdb_id = row["imdb_id"].strip()
            if imdb_id in seen_ids:
                raise ValueError(f"Duplicate IMDb ID: {imdb_id}")
            seen_ids.add(imdb_id)
            movies.append(Movie.model_validate({
                "imdb_id": imdb_id,
                "title": row["title"].strip(),
                "release_year": int(row["release_year"]),
                "genres": parse_array(row.get("genres")),
                "interests": parse_array(row.get("interests")),
                "primary_genre": row.get("primary_genre") or None,
            }))
    return movies


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
    )




def run_pilot(
    exa_client,
    movies: list[Movie],
    output_dir: Path,
    *,
    overwrite: bool = False,
) -> dict[str, int]:
    """Run metric-aware research attempts and preserve every attempt."""
    output_dir.mkdir(parents=True, exist_ok=True)
    completed = failed = skipped = 0
    all_metrics = ["production_budget", "worldwide_gross"]
    not_found_threshold = 3

    for movie in movies:
        movie_dir = output_dir / movie.imdb_id
        movie_dir.mkdir(parents=True, exist_ok=True)

        existing_attempts = sorted(
            path for path in movie_dir.glob("attempt_*")
            if path.is_dir() and path.name.removeprefix("attempt_").isdigit()
        )
        attempt_numbers = [
            int(path.name.removeprefix("attempt_"))
            for path in existing_attempts
        ]
        next_attempt_number = max(attempt_numbers, default=0) + 1

        records = []
        for attempt_dir in existing_attempts:
            outcome_path = attempt_dir / "results" / "outcome.json"
            if outcome_path.exists():
                records.append(
                    json.loads(outcome_path.read_text(encoding="utf-8"))
                )

        records.sort(key=lambda record: record.get("searched_at", ""))

        found_metrics = set()
        not_found_counts = {metric: 0 for metric in all_metrics}

        for record in records:
            outcomes = record.get("metric_outcomes", [])
            found_in_attempt = {
                outcome.get("financial_metric")
                for outcome in outcomes
                if outcome.get("status") == "found"
            }

            for outcome in outcomes:
                metric = outcome.get("financial_metric")
                status = outcome.get("status")

                if metric not in not_found_counts:
                    continue

                if status == "found":
                    found_metrics.add(metric)

                elif status == "not_found":
                    # A mixed initial search that found another metric is
                    # discovery, not a dedicated unsuccessful retry for this
                    # remaining metric. Start its retry threshold on the
                    # subsequent metric-specific searches.
                    if not found_in_attempt:
                        not_found_counts[metric] += 1

                elif status == "consistently_not_found":
                    not_found_counts[metric] = not_found_threshold

        if overwrite:
            metrics_to_research = list(all_metrics)
        else:
            metrics_to_research = [
                metric for metric in all_metrics
                if metric not in found_metrics
                and not_found_counts[metric] < not_found_threshold
            ]

        if not metrics_to_research:
            skipped += 1
            continue

        attempt_dir = movie_dir / f"attempt_{next_attempt_number:03d}"
        raw_dir = attempt_dir / "raw"
        result_dir = attempt_dir / "results"
        raw_dir.mkdir(parents=True)
        result_dir.mkdir(parents=True)

        raw_path = raw_dir / "exa_response.json"
        result_path = result_dir / "outcome.json"
        attempt_id = str(uuid.uuid4())
        searched_at = datetime.now(timezone.utc).isoformat()

        try:
            result = research_movie(
                exa_client,
                movie,
                metrics_to_research,
            )
            _write_json(raw_path, result.pop("raw_response"))

            found_now = set(result["metrics_with_observations"])
            validation_errors = result.get("validation_errors", [])

            has_unattributed_errors = any(
                error.get("financial_metric") not in metrics_to_research
                for error in validation_errors
            )
            invalid_metrics = {
                error.get("financial_metric")
                for error in validation_errors
                if error.get("financial_metric") in metrics_to_research
            }

            metric_outcomes = []
            for metric in metrics_to_research:
                if metric in found_now:
                    status = "found"
                elif metric in invalid_metrics or has_unattributed_errors:
                    status = "invalid_output"
                elif not_found_counts[metric] + 1 >= not_found_threshold:
                    status = "consistently_not_found"
                else:
                    status = "not_found"

                metric_outcomes.append({
                    "financial_metric": metric,
                    "status": status,
                })

            record = {
                "attempt_id": attempt_id,
                "imdb_id": movie.imdb_id,
                "title": movie.title,
                "release_year": movie.release_year,
                "genres": movie.genres,
                "interests": movie.interests,
                "primary_genre": movie.primary_genre,
                "searched_at": searched_at,
                **result,
                "metric_outcomes": metric_outcomes,
                "raw_response_file": str(raw_path),
            }
            completed += 1

        except Exception as exc:
            raw_response = getattr(exc, "raw_response", None)

            if raw_response is not None:
                _write_json(raw_path, raw_response)

            record = {
                "attempt_id": attempt_id,
                "imdb_id": movie.imdb_id,
                "title": movie.title,
                "release_year": movie.release_year,
                "genres": movie.genres,
                "interests": movie.interests,
                "primary_genre": movie.primary_genre,
                "searched_at": searched_at,
                "status": "failed",
                "error_type": type(exc).__name__,
                "error": str(exc),
                "metric_outcomes": [
                    {"financial_metric": metric, "status": "failed"}
                    for metric in metrics_to_research
                ],
            }

            if raw_response is not None:
                record["raw_response_file"] = str(raw_path)

            failed += 1

        _write_json(result_path, record)

    observation_count = 0
    with (output_dir / "observations.jsonl").open(
        "w",
        encoding="utf-8",
    ) as file:
        for result_path in sorted(
            output_dir.glob("*/attempt_*/results/outcome.json")
        ):
            record = json.loads(
                result_path.read_text(encoding="utf-8")
            )

            for observation in record.get("observations", []):
                row = {
                    "attempt_id": record["attempt_id"],
                    "imdb_id": record["imdb_id"],
                    "title": record["title"],
                    "release_year": record["release_year"],
                    **observation,
                }
                file.write(
                    json.dumps(row, ensure_ascii=False, default=str) + "\n"
                )
                observation_count += 1

    summary = {
        "movies_submitted": len(movies),
        "completed": completed,
        "failed": failed,
        "skipped_existing": skipped,
        "observations": observation_count,
    }
    _write_json(output_dir / "summary.json", summary)

    return summary



def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Run the Exa 2016 movie pilot.")
    parser.add_argument("--input", type=Path,
                        default=Path("data/input/exa_pilot_movies_2016.csv"))
    parser.add_argument("--output", type=Path, default=Path("data/output/exa_pilot"))
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    api_key = os.getenv("EXA_KEY") or os.getenv("EXA_API_KEY")
    if not api_key:
        raise SystemExit("Set EXA_KEY or EXA_API_KEY in your environment/.env")

    movies = load_pilot_movies(args.input)
    if not movies:
        raise SystemExit("Pilot CSV contains no movies.")
    if len(movies) > 10:
        raise SystemExit(f"Pilot accepts at most 10 movies, got {len(movies)}.")

    from exa_py import Exa
    summary = run_pilot(Exa(api_key=api_key), movies, args.output,
                        overwrite=args.overwrite)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
