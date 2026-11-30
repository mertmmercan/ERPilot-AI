import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from database import connection  # noqa: E402
from database.models import Base  # noqa: E402


@pytest.fixture(autouse=True)
def memory_db(monkeypatch):
    """Her test için temiz, bellek içi SQLite veritabanı."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    monkeypatch.setattr(connection, "SessionLocal", sessionmaker(bind=engine, expire_on_commit=False))
    yield engine
    engine.dispose()


@pytest.fixture
def category_id():
    from services import product_service

    return product_service.create_category("Kırtasiye")
