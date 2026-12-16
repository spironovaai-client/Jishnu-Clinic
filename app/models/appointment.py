from datetime import date, datetime
from enum import Enum

from sqlalchemy import Boolean, Date, DateTime, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base, utcnow

class Status(str, Enum):
    pending = "pending"
    confirmed = "confirmed"
    completed = "completed"
    cancelled = "cancelled"

class Appointment(Base):
    __tablename__ = "appointments"
    __table_args__ = (Index("ix_appointment_scope_created", "is_demo", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(24), unique=True)
    dedupe_key: Mapped[str] = mapped_column(String(64), unique=True)
    full_name: Mapped[str] = mapped_column(String(100))
    phone: Mapped[str] = mapped_column(String(13))
    email: Mapped[str | None] = mapped_column(String(254))
    service: Mapped[str] = mapped_column(String(40))
    preferred_date: Mapped[date] = mapped_column(Date)
    preferred_session: Mapped[str] = mapped_column(String(12))
    consented_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    status: Mapped[str] = mapped_column(String(12), default=Status.pending.value)
    is_demo: Mapped[bool] = mapped_column(Boolean)
