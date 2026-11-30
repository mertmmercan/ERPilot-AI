"""Veritabanı bağlantısı ve oturum yönetimi."""
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from config import DATABASE_URL
from database.models import Base

engine = create_engine(DATABASE_URL, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


@contextmanager
def get_session():
    """İşlem bloğu: hata olursa rollback, başarılıysa commit."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def ensure_database() -> None:
    """PostgreSQL üzerinde hedef veritabanı yoksa oluşturur."""
    url = make_url(DATABASE_URL)
    if not url.get_backend_name().startswith("postgresql"):
        return
    admin_engine = create_engine(
        url.set(database="postgres"), isolation_level="AUTOCOMMIT"
    )
    try:
        with admin_engine.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": url.database},
            ).scalar()
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    finally:
        admin_engine.dispose()


def init_db() -> None:
    ensure_database()
    Base.metadata.create_all(engine)
