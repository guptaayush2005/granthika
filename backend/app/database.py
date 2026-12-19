from contextlib import contextmanager
from typing import Generator
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse
import certifi
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from app.config import get_settings


class Base(DeclarativeBase):
    pass


settings = get_settings()


def _normalize_mysql_ssl(url: str) -> tuple[str, dict]:
    """Strip unsupported pymysql query params like ssl-mode and enable TLS via certifi when needed."""
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    ssl_requested = False
    for key in list(qs.keys()):
        if key.lower() in ("ssl", "ssl-mode", "ssl_mode", "sslmode"):
            val = (qs.pop(key)[0] or "").lower()
            if val not in ("false", "0", "disabled", "disable"):
                ssl_requested = True

    cloud_hosts = ("tidbcloud.com", "aivencloud.com", "psdb.cloud", "rds.amazonaws.com", "azure.com")
    if parsed.hostname and any(h in parsed.hostname.lower() for h in cloud_hosts):
        ssl_requested = True

    clean_query = urlencode(qs, doseq=True)
    clean_url = urlunparse(parsed._replace(query=clean_query))
    connect_args = {"ssl": {"ca": certifi.where()}} if ssl_requested else {}
    return clean_url, connect_args


def _build_engine():
    url = settings.sqlalchemy_database_url
    kwargs = {"pool_pre_ping": True}
    if url.startswith("mysql"):
        url, ssl_args = _normalize_mysql_ssl(url)
        connect_args = {
            "connect_timeout": 8,
            "read_timeout": 15,
            "write_timeout": 15,
        }
        if ssl_args:
            connect_args.update(ssl_args)
        kwargs.update({
            "pool_size": 10,
            "max_overflow": 20,
            "pool_recycle": 1800,
            "connect_args": connect_args,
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
