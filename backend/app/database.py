"""Database engine/session. Creates the MySQL database automatically if it does not exist."""
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import DATABASE_URL


class Base(DeclarativeBase):
    pass


def _ensure_mysql_database(url_str: str) -> None:
    url = make_url(url_str)
    if not url.drivername.startswith("mysql") or not url.database:
        return
    import pymysql  # connect to the server without selecting a database
    conn = pymysql.connect(host=url.host or "localhost", port=int(url.port or 3306), user=url.username or "root",
                           password=url.password or "", charset="utf8mb4")
    try:
        with conn.cursor() as cur:
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{url.database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        conn.commit()
    finally:
        conn.close()


_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_recycle=3600, connect_args=_connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def init_db() -> None:
    from . import models  # noqa: F401  (registers tables)
    _ensure_mysql_database(DATABASE_URL)
    Base.metadata.create_all(engine)
    _migrate()


def _migrate() -> None:
    """Adds columns introduced in later versions to tables that already exist (create_all only creates new tables)."""
    cols = {c["name"] for c in inspect(engine).get_columns("cases")}
    if "owner_id" not in cols:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE cases ADD COLUMN owner_id INTEGER NULL"))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
