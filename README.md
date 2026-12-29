# Onward-Express-Case-Study
A case study using a dataset of 100,000+ movies over 100+ years (1920-2026), documented as a collection of IMDb movie records. Onward Express is a small, new film studio with two successful films. Now trying to decide how to invest their capital, they hired me, Ayush Baruah, to help analyze it.

## Exa financial-research pilot

The first research pilot tests one Exa Search API request per movie. Each
request researches both production budget and worldwide box-office gross and
can return multiple source-specific observations. Conflicting reported figures
are retained separately.

### Run the 2016 sample

1. Install the project and development dependencies:

   ```bash
   python -m pip install -e ".[dev]"
   ```

2. Copy `.env.example` to `.env` and add your Exa key as `EXA_KEY`
   (or set `EXA_API_KEY` in your shell).

3. Run the R sample-selection script. It selects the ten highest-vote
   released movies from 2016 and writes
   `data/input/exa_pilot_movies_2016.csv`:

   ```r
   source("analysis/create_exa_pilot_sample.R")
   ```

4. Run the Python pilot:

   ```bash
   python -m movie_budget_enrichment.exa_pilot
   ```

5. Run the offline tests:

   ```bash
   pytest
   ```

The pilot writes raw Exa responses to `data/output/exa_pilot/raw/`,
per-movie research records to `data/output/exa_pilot/results/`, and a
source-specific `observations.jsonl` file. It does not create final
`BudgetClaim`, `Source`, or `ResearchOutcome` records. Review the raw
responses and extracted observations before designing that next step.

A completed movie is skipped on reruns to avoid unnecessary repeat API calls.
Use `--overwrite` to research completed movies again.

