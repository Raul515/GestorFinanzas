import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class TransactionBase(BaseModel):
    """Esquema base para transacciones financieras."""
    date: datetime.date
    subcategory_id: int
    amount: float
    description: Optional[str] = None
    applied_strategy_id: Optional[int] = None
    mobile_event_id: Optional[str] = None
    is_reimbursable: bool = False
    reimburses_transaction_id: Optional[int] = None
    reimburses_mobile_event_id: Optional[str] = None
    tags: List[str] = Field(default_factory=list)


class TransactionCreate(TransactionBase):
    """Esquema para creación de una nueva transacción contable."""
    pass


class TransactionUpdate(BaseModel):
    """Esquema para edición parcial o completa de una transacción personal existente (Spec 021)."""
    date: Optional[datetime.date] = None
    subcategory_id: Optional[int] = None
    amount: Optional[float] = Field(default=None, gt=0)
    description: Optional[str] = None
    is_reimbursable: Optional[bool] = None
    tags: Optional[List[str]] = None


class TransactionReimbursableUpdate(BaseModel):
    """Esquema para marcar o desmarcar un gasto existente como compartido (🤝 Compartido)."""
    is_reimbursable: bool


class Transaction(TransactionBase):
    """Esquema de respuesta para transacción persistida."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    receipt_filename: Optional[str] = None
    reimbursed_amount: float = 0.0
    net_amount: Optional[float] = None

