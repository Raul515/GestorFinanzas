import datetime
import json
from typing import TYPE_CHECKING, List, Optional
from sqlalchemy import Boolean, String, Text, Float, ForeignKey, Date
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
    tags_raw: Mapped[Optional[str]] = mapped_column(
        "tags",
        Text,
        nullable=True,
        default=None,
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

    @property
    def tags(self) -> List[str]:
        """Retorna la lista de etiquetas normalizadas (#hashtags) asociadas al movimiento."""
        if not self.tags_raw:
            return []
        try:
            parsed = json.loads(self.tags_raw)
            if isinstance(parsed, list):
                return [t for t in parsed if isinstance(t, str) and t.strip()]
        except Exception:
            pass
        return []

    @tags.setter
    def tags(self, value: Optional[List[str]]) -> None:
        if not value:
            self.tags_raw = None
            return
        cleaned = [t.strip() for t in value if t.strip()]
        self.tags_raw = json.dumps(cleaned, ensure_ascii=False) if cleaned else None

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
        initial_tags = kwargs.pop("tags", None)
        super().__init__(*args, **kwargs)
        if initial_tags is not None:
            self.tags = initial_tags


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

