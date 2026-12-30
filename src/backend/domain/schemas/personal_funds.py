import datetime
from enum import Enum
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from backend.domain.schemas.emergency_fund import SafetyStatusResponse


class PersonalFundMovementType(str, Enum):
    WITHDRAWAL = "WITHDRAWAL"
    RESET = "RESET"
    TRANSFER_OUT = "TRANSFER_OUT"
    TRANSFER_IN = "TRANSFER_IN"


class PersonalFundLedgerEventType(str, Enum):
    ADJUSTMENT = "ADJUSTMENT"
    BUDGET = "BUDGET"
    CONTRIBUTION = "CONTRIBUTION"
    WITHDRAWAL = "WITHDRAWAL"
    RESET = "RESET"
    TRANSFER_IN = "TRANSFER_IN"
    TRANSFER_OUT = "TRANSFER_OUT"


class PersonalFundLedgerEvent(BaseModel):
    event_key: str
    subcategory_id: int
    event_type: PersonalFundLedgerEventType
    event_date: datetime.date
    signed_amount: float
    amount: float
    description: str
    source_id: Optional[int] = None
    mobile_event_id: Optional[str] = None
    is_strategy_managed: bool = False
    tags: List[str] = Field(default_factory=list)


class PersonalFundWithdrawRequest(BaseModel):
    amount: float = Field(..., gt=0.0, description="Importe positivo a retirar del fondo/hucha en euros")
    movement_date: Optional[datetime.date] = Field(default=None, description="Fecha ISO del movimiento (YYYY-MM-DD)")
    description: Optional[str] = Field(default="", description="Motivo o concepto de la retirada")


class PersonalFundResetRequest(BaseModel):
    movement_date: Optional[datetime.date] = Field(default=None, description="Fecha ISO de la puesta a cero (YYYY-MM-DD)")
    description: Optional[str] = Field(default="", description="Motivo opcional de la puesta a 0 €")


class PersonalFundTransferRequest(BaseModel):
    from_subcategory_id: int = Field(..., description="ID de la hucha/fondo origen")
    to_subcategory_id: int = Field(..., description="ID de la hucha/fondo destino")
    amount: float = Field(..., gt=0.0, description="Importe a traspasar en euros")
    movement_date: Optional[datetime.date] = Field(default=None, description="Fecha ISO del traspaso")
    description: Optional[str] = Field(default="", description="Descripción opcional del traspaso")


class PersonalFundConfigUpdate(BaseModel):
    target_amount: Optional[float] = Field(
        default=None, ge=0.0, description="Meta objetivo opcional (€). Enviar None o 0 para desactivar."
    )


class PersonalFundCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="Nombre de la nueva hucha personal")
    block: Literal["SAVINGS", "WANTS", "NEEDS"] = Field(
        "SAVINGS", description="Bloque contable 50/30/20 al que pertenece la hucha"
    )
    target_amount: Optional[float] = Field(
        default=None, ge=0.0, description="Meta objetivo inicial opcional en euros"
    )


class PersonalFundMovementItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subcategory_id: int
    subcategory_name: str
    category_block: str
    movement_type: PersonalFundMovementType
    amount: float
    movement_date: datetime.date
    description: Optional[str] = None
    transfer_group_id: Optional[str] = None
    mobile_event_id: Optional[str] = None
    created_at: datetime.datetime


class PersonalFundSummaryItem(BaseModel):
    subcategory_id: int
    subcategory_name: str
    category_id: int
    category_name: str
    category_block: str
    is_emergency_fund: bool = False
    is_default_fund: bool = False
    budget_contributed: float = 0.0
    tx_contributed: float = 0.0
    manual_adjustment: float = 0.0
    transfers_in: float = 0.0
    withdrawn_total: float = 0.0
    transfers_out: float = 0.0
    available_balance: float = 0.0
    target_amount: Optional[float] = None
    progress_percentage: Optional[float] = None


class PersonalFundsOverviewResponse(BaseModel):
    total_available: float = 0.0
    total_savings_funds: float = 0.0
    total_wants_reserves: float = 0.0
    total_needs_reserves: float = 0.0
    total_withdrawn: float = 0.0
    funds: List[PersonalFundSummaryItem] = Field(default_factory=list)
    movements: List[PersonalFundMovementItem] = Field(default_factory=list)
    ledger_events: List[PersonalFundLedgerEvent] = Field(default_factory=list)
    app_start_date: Optional[datetime.date] = None
    emergency_fund_status: Optional[SafetyStatusResponse] = None


class PersonalFundActionResponse(BaseModel):
    success: bool = True
    message: str
    movement_id: Optional[int] = None
    updated_balance: float = 0.0
    emergency_fund_warning: Optional[str] = None


class PersonalFundDeleteResponse(BaseModel):
    success: bool = True
    subcategory_id: int
    deleted_mode: Literal["PHYSICAL", "ARCHIVED"]
    message: str
