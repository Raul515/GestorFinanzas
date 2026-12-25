"""Modelo SQLAlchemy para vigencias del ciclo financiero personal (Spec 019)."""

import datetime
from sqlalchemy import Date, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.domain.models.base import Base


class FinancialCycleRule(Base):
    """Regla de vigencia del día de inicio del mes financiero personal (1..28)."""

    __tablename__ = "financial_cycle_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    effective_from_month: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    cycle_start_day: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    effective_start_date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc)
    )
