from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from app.core.config import settings

engine = (create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_timeout=settings.database_pool_timeout_seconds,
    connect_args={"connect_timeout": settings.database_connect_timeout_seconds},
) if settings.database_url else None)
SessionLocal = (sessionmaker(bind=engine, autoflush=False, autocommit=False)
                if engine is not None else None)


class Base(DeclarativeBase):
    pass


def get_db():
    if SessionLocal is None:
        raise RuntimeError("DATABASE_URL is not configured.")
    db = SessionLocal()
    try: yield db
    finally: db.close()
