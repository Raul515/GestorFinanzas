"""Modelos ORM para Compromisos Fijos Mensuales (Spec 023 - Paquete A7)."""

import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

if TYPE_CHECKING:
    from .categories import Subcategory


class FixedCommitmentTemplate(Base):
    """Plantilla recurrente mensual de nómina, gastos o ahorros fijos con nombre propio."""

    __tablename__ = "fixed_commitment_templates"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    subcategory_id: Mapped[int] = mapped_column(
        ForeignKey("subcategories.id"),
        nullable=False,
        index=True,
    )
    amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    charge_day: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
        onupdate=lambda: datetime.datetime.now(datetime.timezone.utc),
    )

    subcategory: Mapped["Subcategory"] = relationship("Subcategory")


class MonthlyFixedCommitment(Base):
    """Instancia materializada de un compromiso fijo mensual dentro de un ciclo concreto (YYYY-MM)."""

    __tablename__ = "monthly_fixed_commitments"
    __table_args__ = (
        Index("idx_monthly_fixed_month_subcat", "month", "subcategory_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    month: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    template_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("fixed_commitment_templates.id", ondelete="SET NULL"),
        nullable=True,
        default=None,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    subcategory_id: Mapped[int] = mapped_column(
        ForeignKey("subcategories.id"),
        nullable=False,
        index=True,
    )
    amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    charge_day: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None)
    is_modified_from_template: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    subcategory: Mapped["Subcategory"] = relationship("Subcategory")
    template: Mapped[Optional["FixedCommitmentTemplate"]] = relationship(
        "FixedCommitmentTemplate",
        passive_deletes=True,
    )
