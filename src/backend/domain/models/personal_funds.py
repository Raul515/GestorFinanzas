import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Date, DateTime, Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

if TYPE_CHECKING:
    from .categories import Subcategory


class PersonalFundMovement(Base):
    """Registro independiente de retiradas, puestas a 0 € y traspasos en fondos/huchas personales."""

    __tablename__ = "personal_fund_movements"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    subcategory_id: Mapped[int] = mapped_column(ForeignKey("subcategories.id"), index=True)
    movement_type: Mapped[str] = mapped_column(
        String, index=True
    )  # WITHDRAWAL | RESET | TRANSFER_OUT | TRANSFER_IN
    amount: Mapped[float] = mapped_column(Float)
    movement_date: Mapped[datetime.date] = mapped_column(Date, index=True)
    description: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    transfer_group_id: Mapped[Optional[str]] = mapped_column(String, nullable=True, index=True)
    mobile_event_id: Mapped[Optional[str]] = mapped_column(String, nullable=True, index=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc)
    )

    subcategory: Mapped["Subcategory"] = relationship("Subcategory")


class PersonalFundConfig(Base):
    """Configuración opcional de meta objetivo (€) por fondo o hucha personal."""

    __tablename__ = "personal_fund_configs"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    subcategory_id: Mapped[int] = mapped_column(ForeignKey("subcategories.id"), unique=True, index=True)
    target_amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
        onupdate=lambda: datetime.datetime.now(datetime.timezone.utc),
    )

    subcategory: Mapped["Subcategory"] = relationship("Subcategory")
