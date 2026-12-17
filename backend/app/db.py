from sqlmodel import SQLModel, create_engine, Session
from .config import settings

engine = create_engine(f"sqlite:///{settings.db_path}", connect_args={"check_same_thread": False})

def init_db():
    from .models import tables  # noqa: F401  (registers tables)
    SQLModel.metadata.create_all(engine)

def get_session():
    with Session(engine) as s:
        yield s
