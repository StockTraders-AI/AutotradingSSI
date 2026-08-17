# Backend/data/db_manager.py
from pathlib import Path
from contextlib import contextmanager
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

DATA_DIR = Path(__file__).resolve().parent
USERS_DB = DATA_DIR / "users.db"
TRADING_DB = DATA_DIR / "trading_data.db"

engine_users   = create_engine(f"sqlite:///{USERS_DB}",    connect_args={"check_same_thread": False})
engine_trading = create_engine(f"sqlite:///{TRADING_DB}",  connect_args={"check_same_thread": False})

SessionUsers   = sessionmaker(bind=engine_users,   autocommit=False, autoflush=False)
SessionTrading = sessionmaker(bind=engine_trading, autocommit=False, autoflush=False)

BaseUsers   = declarative_base()
BaseTrading = declarative_base()

@contextmanager
def users_session():
    s = SessionUsers()
    try:
        yield s; s.commit()
    except: s.rollback(); raise
    finally: s.close()

@contextmanager
def trading_session():
    s = SessionTrading()    
    try:
        yield s; s.commit()
    except: s.rollback(); raise
    finally: s.close()
