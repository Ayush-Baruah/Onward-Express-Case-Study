import os

import pytest

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from movie_budget_enrichment.database.connection import (
    create_database_engine,
)
from movie_budget_enrichment.database.orm_models import Base


@pytest.fixture(scope="session")
def mysql_engine():
    url = os.getenv("TEST_DATABASE_URL")

    if not url:
        pytest.skip("TEST_DATABASE_URL is not configured.")

    parsed_url = make_url(url)

    if parsed_url.get_backend_name() != "mysql":
        pytest.fail("Integration tests require a MySQL database.")

    if parsed_url.get_driver_name() != "pymysql":
        pytest.fail("Integration tests require the PyMySQL driver.")

    if parsed_url.database != "onward_express_test":
        pytest.fail(
            "Refusing to run integration tests against an unexpected database."
        )

    if parsed_url.username != "onward_test":
        pytest.fail(
            "Refusing to run integration tests with an unexpected user."
        )

    engine = create_database_engine(url)

    try:
        with engine.connect() as connection:
            actual_database = connection.scalar(
                text("SELECT DATABASE()")
            )

            if actual_database != "onward_express_test":
                pytest.fail(
                    f"Connected to unexpected database: {actual_database}"
                )

        Base.metadata.create_all(engine)

        yield engine

    finally:
        engine.dispose()


@pytest.fixture
def mysql_session(mysql_engine):
    with Session(mysql_engine) as session:
        yield session
        session.rollback()