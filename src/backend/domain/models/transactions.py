import datetime
from typing import TYPE_CHECKING, List, Optional
from sqlalchemy import Boolean, String, Float, ForeignKey, Date
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.ext.hybrid import hybrid_property
from .base import Base

if TYPE_CHECKING:
    from .categories import Subcategory
    from .guidelines import AppliedGuidelineStrategy


class Transaction(Base):
    """Modelo ORM para transacciones financieras reales (gastos, aportaciones o ingresos)."""
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    date: Mapped[datetime.date] = mapped_column(Date, index=True)
    subcategory_id: Mapped[int] = mapped_column(ForeignKey("subcategories.id"), index=True)
    amount: Mapped[float] = mapped_column(Float)
    description: Mapped[str] = mapped_column(String)
    applied_strategy_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("applied_guideline_strategies.id", ondelete="CASCADE"),
        nullable=True,
        default=None,
        index=True,
    )
    joint_contribution_uuid: Mapped[Optional[str]] = mapped_column(
        String(36),
        nullable=True,
        default=None,
        index=True,
    )
    mobile_event_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        nullable=True,
        default=None,
        index=True,
    )
    receipt_filename: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        default=None,
    )
    is_reimbursable: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )
    reimburses_transaction_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"),
        nullable=True,
        default=None,
        index=True,
    )
    reimburses_mobile_event_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        nullable=True,
        default=None,
        index=True,
    )

    subcategory: Mapped["Subcategory"] = relationship("Subcategory", back_populates="transactions")
    applied_strategy: Mapped[Optional["AppliedGuidelineStrategy"]] = relationship(
        "AppliedGuidelineStrategy", back_populates="transactions"
    )
    reimbursements: Mapped[List["Transaction"]] = relationship(
        "Transaction",
        foreign_keys=[reimburses_transaction_id],
        passive_deletes=True,
    )

    @property
    def reimbursed_amount(self) -> float:
        """Importe total reembolsado sobre este gasto (0.0 si la fila es un reembolso o ingreso)."""
        if self.reimburses_transaction_id is not None or self.reimburses_mobile_event_id:
            return 0.0
        total = sum(float(r.amount or 0.0) for r in (self.reimbursements or []))
        return round(max(0.0, total), 2)

    @property
    def net_amount(self) -> float:
        """Importe neto efectivo del movimiento tras deducir reembolsos vinculados."""
        gross = round(float(self.amount or 0.0), 2)
        if self.reimburses_transaction_id is not None or self.reimburses_mobile_event_id:
            return gross
        return round(max(0.0, gross - self.reimbursed_amount), 2)

    def __init__(self, *args, **kwargs):
        # Soporte de argumentos con nombres en español para retrocompatibilidad
        if "fecha" in kwargs and "date" not in kwargs:
            kwargs["date"] = kwargs.pop("fecha")
        if "cantidad" in kwargs and "amount" not in kwargs:
            kwargs["amount"] = kwargs.pop("cantidad")
        if "concepto" in kwargs and "description" not in kwargs:
            kwargs["description"] = kwargs.pop("concepto")
        if "subcategoria_id" in kwargs and "subcategory_id" not in kwargs:
            kwargs["subcategory_id"] = kwargs.pop("subcategoria_id")
        super().__init__(*args, **kwargs)


    @hybrid_property
    def fecha(self):
        return self.date

    @fecha.setter
    def fecha(self, value: datetime.date):
        self.date = value

    @hybrid_property
    def cantidad(self):
        return self.amount

    @cantidad.setter
    def cantidad(self, value: float):
        self.amount = value

    @hybrid_property
    def concepto(self):
        return self.description

    @concepto.setter
    def concepto(self, value: str):
        self.description = value

    @hybrid_property
    def subcategoria_id(self):
        return self.subcategory_id

    @subcategoria_id.setter
    def subcategoria_id(self, value: int):
        self.subcategory_id = value

