from pydantic import BaseModel, ConfigDict
from datetime import date
from typing import Optional


class TransactionBase(BaseModel):
    """Esquema base para transacciones financieras."""
    date: date
    subcategory_id: int
    amount: float
    description: Optional[str] = None
    applied_strategy_id: Optional[int] = None
    mobile_event_id: Optional[str] = None
    is_reimbursable: bool = False
    reimburses_transaction_id: Optional[int] = None
    reimburses_mobile_event_id: Optional[str] = None


class TransactionCreate(TransactionBase):
    """Esquema para creación de una nueva transacción contable."""
    pass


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

