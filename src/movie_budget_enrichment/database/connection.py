
import os

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker, Session


def create_database_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy engine using an explicit URL or DATABASE_URL."""

    url = database_url or os.getenv("DATABASE_URL")

    if not url or not url.strip():
        raise RuntimeError(
            "Database URL is missing. Set the DATABASE_URL environment variable "
            "or provide an explicit database URL."
        )

    return create_engine(url)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a session factory bound to the supplied engine."""

    return sessionmaker(bind=engine)
