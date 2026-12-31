
import pytest

from sqlalchemy.engine import Engine

from movie_budget_enrichment.database.connection import (
    create_database_engine,
    create_session_factory,
)


def test_database_engine_uses_database_url_environment_variable(
    monkeypatch,
):
    monkeypatch.setenv(
        "DATABASE_URL",
        "mysql+pymysql://test_user:test_password@localhost/onward_express",
    )

    engine = create_database_engine()

    assert isinstance(engine, Engine)
    assert engine.dialect.name == "mysql"
    assert engine.dialect.driver == "pymysql"

    engine.dispose()


def test_explicit_database_url_overrides_environment_variable(
    monkeypatch,
):
    monkeypatch.setenv(
        "DATABASE_URL",
        "mysql+pymysql://wrong_user:wrong_password@localhost/wrong_database",
    )

    engine = create_database_engine(
        "mysql+pymysql://test_user:test_password@localhost/onward_express"
    )

    assert engine.url.username == "test_user"
    assert engine.url.database == "onward_express"

    engine.dispose()


def test_database_engine_rejects_missing_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        create_database_engine()


def test_database_engine_rejects_blank_database_url(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "   ")

    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        create_database_engine()


def test_session_factory_can_create_sessions_without_connecting_to_database(
    monkeypatch,
):
    monkeypatch.setenv(
        "DATABASE_URL",
        "mysql+pymysql://test_user:test_password@localhost/onward_express",
    )

    engine = create_database_engine()
    session_factory = create_session_factory(engine)

    session = session_factory()

    assert session.bind is engine

    session.close()
    engine.dispose()
