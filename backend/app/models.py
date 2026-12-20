"""MySQL tables: cases, documents, chunks, audit_log."""
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

LongText = Text().with_variant(mysql.LONGTEXT(), "mysql")


def now_utc() -> datetime:
    # MySQL DATETIME has second precision by default; we drop microseconds everywhere
    # so that values hashed into the audit chain are identical after a round trip.
    return datetime.utcnow().replace(microsecond=0)


class Case(Base):
    __tablename__ = "cases"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_number: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str] = mapped_column(String(100), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)
    owner_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)  # user who owns the case

    documents: Mapped[list["Document"]] = relationship(back_populates="case", cascade="all, delete-orphan")


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    doc_type: Mapped[str] = mapped_column(String(50))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    storage_path: Mapped[str] = mapped_column(String(500))
    uploaded_by: Mapped[str] = mapped_column(String(100), default="system")
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)
    num_chunks: Mapped[int] = mapped_column(Integer, default=0)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_verify_ok: Mapped[int | None] = mapped_column(Integer, nullable=True)

    case: Mapped[Case] = relationship(back_populates="documents")
    chunks: Mapped[list["Chunk"]] = relationship(back_populates="document", cascade="all, delete-orphan")


class Chunk(Base):
    __tablename__ = "chunks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    case_id: Mapped[int] = mapped_column(Integer, index=True)
    chunk_index: Mapped[int] = mapped_column(Integer)
    locator: Mapped[str] = mapped_column(String(120))  # e.g. "row 12", "page 2, para 3", "lines 5-9"
    text: Mapped[str] = mapped_column(LongText)

    document: Mapped[Document] = relationship(back_populates="chunks")


class AuditLog(Base):
    """Append-only, hash-chained log. Each entry stores the hash of the previous entry,
    so editing or deleting any row (e.g. in MySQL Workbench) breaks the chain."""
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    actor: Mapped[str] = mapped_column(String(100))
    action: Mapped[str] = mapped_column(String(50))
    details: Mapped[str] = mapped_column(LongText)  # canonical JSON
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)
    prev_hash: Mapped[str] = mapped_column(String(64))
    entry_hash: Mapped[str] = mapped_column(String(64), unique=True)


class ChunkFlag(Base):
    """Prompt-injection shield: text inside evidence that tries to give instructions to the AI."""
    __tablename__ = "chunk_flags"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chunk_id: Mapped[int] = mapped_column(Integer, index=True)
    document_id: Mapped[int] = mapped_column(Integer, index=True)
    case_id: Mapped[int] = mapped_column(Integer, index=True)
    severity: Mapped[str] = mapped_column(String(10))  # high | medium
    reasons: Mapped[str] = mapped_column(Text)  # JSON list
    snippet: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)


class DocScan(Base):
    """Marks a document as already scanned by the shield (so old evidence is scanned once at startup)."""
    __tablename__ = "doc_scans"
    document_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    case_id: Mapped[int] = mapped_column(Integer, index=True)
    flagged_chunks: Mapped[int] = mapped_column(Integer, default=0)
    scanned_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)


class Contradiction(Base):
    """A conflict between a statement and other evidence, found automatically and quote-verified."""
    __tablename__ = "contradictions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[int] = mapped_column(Integer, index=True)
    claim_chunk_id: Mapped[int] = mapped_column(Integer)
    claim_file: Mapped[str] = mapped_column(String(255))
    claim_locator: Mapped[str] = mapped_column(String(120))
    claim_quote: Mapped[str] = mapped_column(Text)
    evidence_chunk_id: Mapped[int] = mapped_column(Integer)
    evidence_file: Mapped[str] = mapped_column(String(255))
    evidence_locator: Mapped[str] = mapped_column(String(120))
    evidence_quote: Mapped[str] = mapped_column(Text)
    explanation: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(10))  # high | medium | low
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    first_name: Mapped[str] = mapped_column(String(80))
    last_name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))  # pbkdf2_sha256$iterations$salt$hash
    country: Mapped[str] = mapped_column(String(80))
    state: Mapped[str] = mapped_column(String(80))
    city: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AuthSession(Base):
    """Login sessions. Only a SHA-256 of the token is stored, so a database leak does not expose live tokens."""
    __tablename__ = "auth_sessions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked: Mapped[int] = mapped_column(Integer, default=0)


class ReportRecord(Base):
    """Every PDF report issued: its verification code and SHA-256, so anyone can check a report is genuine."""
    __tablename__ = "report_registry"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    case_id: Mapped[int] = mapped_column(Integer, index=True)
    case_number: Mapped[str] = mapped_column(String(64))
    case_title: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    size_bytes: Mapped[int] = mapped_column(Integer)
    generated_by: Mapped[str] = mapped_column(String(100))
    masked: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)
