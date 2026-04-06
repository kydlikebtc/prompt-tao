# The MIT License (MIT)
# Copyright © 2024 PromptPort

"""
Database layer for PromptPort backend services.

Uses SQLite by default (for development/testing).
Set DATABASE_URL env var to a PostgreSQL DSN for production:
    DATABASE_URL=postgresql+psycopg2://user:pass@host:5432/promptport

Tables:
  - prompts          : registered Prompt assets (Miners)
  - oracle_scores    : computed Oracle scores per epoch
  - call_events      : raw usage events from the PromptPort platform
"""

import os
import time
import uuid
from contextlib import contextmanager
from typing import Dict, Generator, List, Optional

from sqlalchemy import (
    Boolean,
    Column,
    Float,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./promptport.db")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {},
    echo=False,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


# ── ORM Models ────────────────────────────────────────────────────────────────

class PromptRecord(Base):
    __tablename__ = "prompts"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    creator_id = Column(String(128), nullable=False, index=True)
    prompt_name = Column(String(256), nullable=False)
    # Encrypted prompt text (AES-256-GCM encrypted, base64-encoded)
    prompt_text_encrypted = Column(Text, nullable=False)
    # Encryption key ID (references a key stored in the key vault)
    encryption_key_id = Column(String(64), nullable=True)
    input_schema_json = Column(Text, default="{}")
    output_schema_json = Column(Text, default="{}")
    model = Column(String(64), default="gpt-4o-mini")
    tags_json = Column(Text, default="[]")
    miner_hotkey = Column(String(128), nullable=False, index=True)
    miner_uid = Column(Integer, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(Integer, default=lambda: int(time.time()))
    updated_at = Column(Integer, default=lambda: int(time.time()))
    # Aggregated stats (updated periodically from call_events)
    call_count = Column(Integer, default=0)
    retained_users = Column(Integer, default=0)
    avg_user_rating = Column(Float, default=0.0)
    paid_conversions = Column(Integer, default=0)


class OracleScoreRecord(Base):
    __tablename__ = "oracle_scores"

    id = Column(Integer, primary_key=True, autoincrement=True)
    epoch = Column(Integer, nullable=False, index=True)
    miner_hotkey = Column(String(128), nullable=False, index=True)
    miner_uid = Column(Integer, nullable=True)
    call_volume_score = Column(Float, default=0.0)
    retention_score = Column(Float, default=0.0)
    user_rating_score = Column(Float, default=0.0)
    conversion_score = Column(Float, default=0.0)
    oracle_score = Column(Float, default=0.0)
    computed_at = Column(Integer, default=lambda: int(time.time()))


class CallEventRecord(Base):
    __tablename__ = "call_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    prompt_id = Column(String(36), nullable=False, index=True)
    miner_hotkey = Column(String(128), nullable=False, index=True)
    user_id = Column(String(128), nullable=True)
    session_id = Column(String(128), nullable=True)
    is_paid = Column(Boolean, default=False)
    user_rating = Column(Float, nullable=True)
    # 1 = user came back within 24h, 0 = did not
    is_retained = Column(Boolean, nullable=True)
    called_at = Column(Integer, default=lambda: int(time.time()))


# ── DB Helpers ────────────────────────────────────────────────────────────────

def create_tables():
    """Create all tables (idempotent)."""
    Base.metadata.create_all(bind=engine)


@contextmanager
def get_db() -> Generator[Session, None, None]:
    """FastAPI-compatible DB session context manager."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_db_dependency():
    """FastAPI dependency injection helper."""
    with get_db() as db:
        yield db
