from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from shared.settings import get_settings

Base = declarative_base()

def make_get_db(database: str):
    """Each service is its own process with its own database."""
    engine = create_engine(f"{get_settings().DB_SERVER}/{database}", pool_pre_ping=True)
    local_session = sessionmaker(bind=engine)

    def get_db():
        session = local_session()
        try:
            yield session
        finally:
            session.close()

    return engine, get_db
