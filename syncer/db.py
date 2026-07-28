from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

Base = declarative_base()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Contact(Base):
    __tablename__ = "contacts"
    crm_id = Column(String, primary_key=True)
    email = Column(String)
    first_name = Column(String)
    last_name = Column(String)
    company_id = Column(String)
    crm_modified_at = Column(DateTime(timezone=True))
    is_deleted = Column(Boolean, default=False, nullable=False)
    deleted_at = Column(DateTime(timezone=True))
    synced_at = Column(DateTime(timezone=True), default=_utcnow)


class Company(Base):
    __tablename__ = "companies"
    crm_id = Column(String, primary_key=True)
    name = Column(String)
    domain = Column(String)
    industry = Column(String)
    crm_modified_at = Column(DateTime(timezone=True))
    is_deleted = Column(Boolean, default=False, nullable=False)
    deleted_at = Column(DateTime(timezone=True))
    synced_at = Column(DateTime(timezone=True), default=_utcnow)


class Deal(Base):
    __tablename__ = "deals"
    crm_id = Column(String, primary_key=True)
    deal_name = Column(String)
    amount = Column(Float)
    stage = Column(String)
    contact_id = Column(String)
    company_id = Column(String)
    crm_modified_at = Column(DateTime(timezone=True))
    is_deleted = Column(Boolean, default=False, nullable=False)
    deleted_at = Column(DateTime(timezone=True))
    synced_at = Column(DateTime(timezone=True), default=_utcnow)


class SyncState(Base):
    __tablename__ = "sync_state"
    object_type = Column(String, primary_key=True)
    last_synced_at = Column(DateTime(timezone=True))
    last_sync_run_id = Column(Integer)


class SyncRun(Base):
    __tablename__ = "sync_runs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    object_type = Column(String, nullable=False)
    started_at = Column(DateTime(timezone=True))
    finished_at = Column(DateTime(timezone=True))
    status = Column(String)
    records_fetched = Column(Integer, default=0)
    records_upserted = Column(Integer, default=0)
    records_soft_deleted = Column(Integer, default=0)
    records_flagged = Column(Integer, default=0)


class ChangeLog(Base):
    __tablename__ = "change_log"
    id = Column(Integer, primary_key=True, autoincrement=True)
    object_type = Column(String, nullable=False)
    record_id = Column(String, nullable=False)
    action = Column(String, nullable=False)  # "upsert" | "soft_delete"
    sync_run_id = Column(Integer, ForeignKey("sync_runs.id"))
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class ReviewQueueEntry(Base):
    __tablename__ = "review_queue"
    id = Column(Integer, primary_key=True, autoincrement=True)
    object_type = Column(String, nullable=False)
    crm_id = Column(String, nullable=False)
    raw_payload = Column(Text)
    missing_fields = Column(Text)
    sync_run_id = Column(Integer, ForeignKey("sync_runs.id"))
    status = Column(String, default="open", nullable=False)  # "open" | "resolved"
    created_at = Column(DateTime(timezone=True), default=_utcnow)
    resolved_at = Column(DateTime(timezone=True))


def make_engine(database_url: str):
    return create_engine(database_url, future=True)


def make_session_factory(engine):
    return sessionmaker(bind=engine, future=True)


def init_db(engine) -> None:
    Base.metadata.create_all(engine)
