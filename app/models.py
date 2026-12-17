import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Date, DateTime, Enum, ForeignKey,
    Index, Integer, Numeric, SmallInteger, String, Text, UniqueConstraint,
    func, text,
)
from sqlalchemy.dialects.postgresql import ARRAY, BYTEA, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

class Base(DeclarativeBase):
    pass

def _enum(name: str, *values: str) -> Enum:
    return Enum(*values, name=name, native_enum=True, create_type=True,
                validate_strings=True)

user_role = _enum("user_role", "patient", "admin", "medical_reviewer")
sex = _enum("sex", "male", "female", "undisclosed")
session_status = _enum("session_status", "in_progress", "completed", "abandoned")
screening_level = _enum("screening_level", "low", "medium", "high", "red_flag")
intake_status = _enum("intake_status", "taken", "skipped", "delayed")
data_source = _enum("data_source", "patient", "doctor")
review_status = _enum("review_status", "draft", "under_review", "approved", "published")
reminder_type = _enum("reminder_type", "medication", "visit", "lab")
audit_action = _enum("audit_action", "read", "create", "update", "delete", "export")

class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True,
                                          server_default=text("gen_random_uuid()"))
    email_hash: Mapped[bytes] = mapped_column(BYTEA, unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    yandex_uid: Mapped[str | None] = mapped_column(String(64), unique=True)
    yandex_login: Mapped[str | None] = mapped_column(String(128))
    admin_binding: Mapped[str | None] = mapped_column(String(128), unique=True)
    last_login: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    role: Mapped[str] = mapped_column(user_role, nullable=False, server_default="patient")
    consent_version: Mapped[str] = mapped_column(Text, nullable=False)
    consent_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 server_default=func.now(),
                                                 onupdate=func.now())

class PatientProfile(Base):
    __tablename__ = "patient_profiles"
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    year_of_birth: Mapped[int | None] = mapped_column(SmallInteger)
    sex: Mapped[str | None] = mapped_column(sex)
    diagnosis_code: Mapped[str | None] = mapped_column(String(8))
    diagnosis_confirmed_by_doctor: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 server_default=func.now(),
                                                 onupdate=func.now())
    __table_args__ = (
        CheckConstraint("year_of_birth BETWEEN 1920 AND 2025", name="ck_yob"),
    )

class ScreeningSession(Base):
    __tablename__ = "screening_sessions"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True,
                                          server_default=text("gen_random_uuid()"))
    session_token: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), unique=True,
                                                     nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(session_status, nullable=False,
                                        server_default="in_progress")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

class ScreeningAnswer(Base):
    __tablename__ = "screening_answers"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("screening_sessions.id", ondelete="CASCADE"))
    question_code: Mapped[str] = mapped_column(String(8), nullable=False)
    value: Mapped[Any] = mapped_column(JSONB, nullable=False)
    weighted_score: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 server_default=func.now())
    __table_args__ = (UniqueConstraint("session_id", "question_code",
                                       name="uq_session_question"),)

class ScreeningResult(Base):
    __tablename__ = "screening_results"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True,
                                          server_default=text("gen_random_uuid()"))
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("screening_sessions.id"), unique=True)
    block_scores: Mapped[dict[str, int]] = mapped_column(JSONB, nullable=False)
    total_score: Mapped[int] = mapped_column(Integer, nullable=False)
    red_flag_codes: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False,
                                                      server_default=text("'{}'"))
    level: Mapped[str] = mapped_column(screening_level, nullable=False)
    weights_version: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 server_default=func.now())

class SymptomEntry(Base):
    __tablename__ = "symptom_entries"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    pain_vas: Mapped[int | None] = mapped_column(SmallInteger)
    morning_stiffness_min: Mapped[int | None] = mapped_column(SmallInteger)
    swollen_joints_selfreport: Mapped[int | None] = mapped_column(SmallInteger)
    painful_joints_selfreport: Mapped[int | None] = mapped_column(SmallInteger)
    fatigue_vas: Mapped[int | None] = mapped_column(SmallInteger)
    flares: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    notes_enc: Mapped[bytes | None] = mapped_column(BYTEA)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 server_default=func.now())
    __table_args__ = (
        UniqueConstraint("user_id", "entry_date", name="uq_symptom_user_date"),
        CheckConstraint("pain_vas BETWEEN 0 AND 10", name="ck_pain_vas"),
        CheckConstraint("morning_stiffness_min BETWEEN 0 AND 1440", name="ck_stiff"),
        CheckConstraint("fatigue_vas BETWEEN 0 AND 10", name="ck_fatigue"),
        Index("ix_symptom_user_date", "user_id", "entry_date"),
    )

class Medication(Base):
    __tablename__ = "medications"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(Text, nullable=False)
    dose: Mapped[str | None] = mapped_column(Text)
    schedule: Mapped[dict] = mapped_column(JSONB, nullable=False)
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 server_default=func.now())

class MedicationIntakeLog(Base):
    __tablename__ = "medication_intake_log"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    medication_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("medications.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True),
                                              ForeignKey("users.id"))
    scheduled_date: Mapped[date] = mapped_column(Date, nullable=False)
    taken_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(intake_status, nullable=False)
    reason_skipped: Mapped[str | None] = mapped_column(Text)
    __table_args__ = (
        UniqueConstraint("medication_id", "scheduled_date", name="uq_med_date"),
        Index("ix_intake_user_date", "user_id", "scheduled_date"),
    )

class LabResult(Base):
    __tablename__ = "lab_results"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    test_code: Mapped[str] = mapped_column(Text, nullable=False)
    value: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    unit: Mapped[str | None] = mapped_column(Text)
    lab_date: Mapped[date] = mapped_column(Date, nullable=False)
    reference_range: Mapped[dict | None] = mapped_column(JSONB)
    entered_by: Mapped[str] = mapped_column(data_source, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 server_default=func.now())
    __table_args__ = (Index("ix_lab_user_date", "user_id", "lab_date"),)

class Visit(Base):
    __tablename__ = "visits"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    visit_date: Mapped[date] = mapped_column(Date, nullable=False)
    doctor_specialty: Mapped[str | None] = mapped_column(Text)
    notes_enc: Mapped[bytes | None] = mapped_column(BYTEA)
    next_visit_date: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 server_default=func.now())

class Reminder(Base):
    __tablename__ = "reminders"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(reminder_type, nullable=False)
    related_id: Mapped[int | None] = mapped_column(BigInteger)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="pending")

class ReportExport(Base):
    __tablename__ = "report_exports"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True,
                                          server_default=text("gen_random_uuid()"))
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                   server_default=func.now())
    file_ref: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    downloaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

class KnowledgeArticle(Base):
    __tablename__ = "knowledge_articles"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    disease_tag: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(review_status, nullable=False, server_default="draft")
    author_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True),
                                                       ForeignKey("users.id"))
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True),
                                                        ForeignKey("users.id"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 server_default=func.now(),
                                                 onupdate=func.now())

class AccessAudit(Base):
    __tablename__ = "access_audit"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True),
                                                           ForeignKey("users.id"))
    patient_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    action: Mapped[str] = mapped_column(audit_action, nullable=False)
    object_type: Mapped[str] = mapped_column(Text, nullable=False)
    object_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 server_default=func.now())
    __table_args__ = (Index("ix_audit_patient_created", "patient_id", "created_at"),)

class PortalSession(Base):
    __tablename__ = "portal_sessions"
    digest: Mapped[bytes] = mapped_column(BYTEA, primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class OAuthFlow(Base):
    __tablename__ = "oauth_flows"
    digest: Mapped[bytes] = mapped_column(BYTEA, primary_key=True)
    screening_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("screening_sessions.id", ondelete="CASCADE"))
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
