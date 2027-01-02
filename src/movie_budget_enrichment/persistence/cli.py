"""Command-line entry point for candidate-population enrichment."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv

from movie_budget_enrichment.database.connection import (
    create_database_engine,
    create_session_factory,
)
from movie_budget_enrichment.persistence.pipeline import (
    load_candidate_population,
    run_candidate_population,
)


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(
        description="Enrich missing movie financial metrics using Exa and MySQL."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/input/movie_candidate_population_1980_2019.csv"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/output/candidate_population_enrichment"),
    )
    parser.add_argument("--batch-size", type=int, default=2)
    args = parser.parse_args()

    api_key = os.getenv("EXA_KEY") or os.getenv("EXA_API_KEY")
    if not api_key:
        raise SystemExit("Set EXA_KEY or EXA_API_KEY in your environment/.env")

    candidates = load_candidate_population(args.input)
    if not candidates:
        raise SystemExit("Candidate population CSV contains no movies.")

    from exa_py import Exa

    engine = create_database_engine()
    try:
        run_candidate_population(
            Exa(api_key=api_key),
            candidates,
            args.output,
            create_session_factory(engine),
            batch_size=args.batch_size,
        )
    finally:
        engine.dispose()

    print(json.dumps({
        "candidate_movies": len(candidates),
        "missing_production_budget": sum(
            "production_budget" in candidate.missing_metrics
            for candidate in candidates
        ),
        "missing_worldwide_gross": sum(
            "worldwide_gross" in candidate.missing_metrics
            for candidate in candidates
        ),
        "output_directory": str(args.output),
        "batch_size": args.batch_size,
    }, indent=2))


if __name__ == "__main__":
    main()
