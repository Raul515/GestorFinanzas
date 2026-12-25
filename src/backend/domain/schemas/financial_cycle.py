"""Esquemas Pydantic v2 para la configuración del ciclo financiero personal (Spec 019)."""

import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class FinancialCycleRuleItem(BaseModel):
    """Regla persistida de vigencia del ciclo financiero."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    effective_from_month: str = Field(..., description="Primer mes financiero YYYY-MM al que aplica la regla")
    cycle_start_day: int = Field(..., ge=1, le=28, description="Día de inicio del ciclo (1..28)")
    effective_start_date: datetime.date = Field(..., description="Fecha real de inicio ISO YYYY-MM-DD")


class FinancialCycleConfigResponse(BaseModel):
    """Estado actual del ciclo financiero personal."""

    cycle_start_day: int = Field(..., ge=1, le=28)
    current_month_key: str
    current_cycle_start: datetime.date
    current_cycle_end: datetime.date
    is_cycle_end_window: bool
    is_natural_month: bool
    pending_rule: Optional[FinancialCycleRuleItem] = None
    rules: List[FinancialCycleRuleItem] = Field(default_factory=list)


class FinancialCyclePreviewResponse(BaseModel):
    """Vista previa determinista del cambio de día de inicio del mes financiero."""

    current_cycle_start_day: int
    requested_cycle_start_day: int
    scenario: Literal["NO_CHANGE", "UPCOMING", "GRACE_WINDOW", "DEFERRED_AFTER_GRACE", "DEFERRED_STRATEGY_SAFEGUARD"]
    effective_from_month: Optional[str] = None
    effective_start_date: Optional[datetime.date] = None
    effective_end_date: Optional[datetime.date] = None
    bridge_month_key: Optional[str] = None
    bridge_start_date: Optional[datetime.date] = None
    bridge_end_date: Optional[datetime.date] = None
    bridge_days_count: Optional[int] = None
    uses_grace_window: bool = False
    grace_days_elapsed: Optional[int] = None
    replaces_pending_rule: bool = False
    message: str


class FinancialCycleUpdateRequest(BaseModel):
    """Petición para actualizar el día de inicio del mes financiero personal."""

    cycle_start_day: int = Field(..., ge=1, le=28, description="Nuevo día de inicio del ciclo (1..28)")
