from movie_budget_enrichment.models import Movie
from pydantic import ValidationError

import pytest


# -------------------------
# Movie tests
# -------------------------


def test_movie_accepts_valid_data():
    movie = Movie(
        imdb_id="tt1234567",
        title="Example Movie",
        release_year=2019,
    )

    assert movie.imdb_id == "tt1234567"
    assert movie.title == "Example Movie"
    assert movie.release_year == 2019


def test_movie_rejects_invalid_imdb_id():
    with pytest.raises(ValidationError):
        Movie(
            imdb_id="1234567",
            title="Example Movie",
            release_year=2019,
        )


def test_movie_rejects_invalid_release_year():
    with pytest.raises(ValidationError):
        Movie(
            imdb_id="tt1234567",
            title="Example Movie",
            release_year=1800,
        )


def test_movie_rejects_empty_title():
    with pytest.raises(ValidationError):
        Movie(
            imdb_id="tt1234567",
            title="",
            release_year=2019,
        )