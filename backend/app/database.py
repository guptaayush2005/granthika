from contextlib import contextmanager
from typing import Generator
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from app.config import get_settings


class Base(DeclarativeBase):
    pass


settings = get_settings()

def _build_engine():
    url = settings.sqlalchemy_database_url
    kwargs = {"pool_pre_ping": True}
    if url.startswith("mysql"):
        kwargs.update({
            "pool_size": 10,
            "max_overflow": 20,
            "pool_recycle": 1800,
        })
    elif url.startswith("sqlite"):
        kwargs.update({"connect_args": {"check_same_thread": False}})
    return create_engine(url, **kwargs)


engine = _build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def transaction_scope(db: Session):
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise


def check_db_connection() -> dict:
    try:
        with engine.connect() as conn:
            result = conn.execute(text("SELECT 1")).scalar()
            return {"connected": result == 1, "dialect": engine.dialect.name}
    except Exception as exc:
        return {"connected": False, "dialect": engine.dialect.name, "error": str(exc)}
