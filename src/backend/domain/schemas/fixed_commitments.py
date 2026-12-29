"""Esquemas Pydantic v2 para Compromisos Fijos Mensuales y Onboarding Guiado (Spec 023)."""

from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _validate_clean_name(value: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValueError("El nombre de la partida fija no puede estar vacío.")
    return cleaned[:120]


def _validate_optional_charge_day(value: Optional[int]) -> Optional[int]:
    if value is None:
        return None
    day = value
    if day < 1 or day > 28:
        raise ValueError("El día habitual del recibo debe estar entre 1 y 28.")
    return day


class FixedCommitmentTemplateBase(BaseModel):
    """Campos comunes de una plantilla recurrente mensual."""

    name: str = Field(..., min_length=1, max_length=120)
    subcategory_id: int = Field(..., gt=0)
    amount: float = Field(..., ge=0.0)
    charge_day: Optional[int] = Field(default=None, ge=1, le=28)
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def check_name(cls, v: str) -> str:
        return _validate_clean_name(v)

    @field_validator("charge_day")
    @classmethod
    def check_charge_day(cls, v: Optional[int]) -> Optional[int]:
        return _validate_optional_charge_day(v)


class FixedCommitmentTemplateCreate(FixedCommitmentTemplateBase):
    """Payload para crear una nueva partida fija recurrente mensual."""

    propagate_to_current_cycle: bool = True


class FixedCommitmentTemplateUpdate(BaseModel):
    """Payload para actualizar o pausar una partida fija recurrente."""

    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    subcategory_id: Optional[int] = Field(default=None, gt=0)
    amount: Optional[float] = Field(default=None, ge=0.0)
    charge_day: Optional[int] = Field(default=None, ge=1, le=28)
    clear_charge_day: bool = False
    is_active: Optional[bool] = None
    propagate_to_current_cycle: bool = True

    @field_validator("name")
    @classmethod
    def check_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _validate_clean_name(v)

    @field_validator("charge_day")
    @classmethod
    def check_charge_day(cls, v: Optional[int]) -> Optional[int]:
        return _validate_optional_charge_day(v)


class FixedCommitmentTemplateItem(BaseModel):
    """Plantilla fija enriquecida con metadatos de categoría y bloque 50/30/20."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    subcategory_id: int
    subcategory_name: str
    category_id: int
    category_name: str
    block: str  # "INCOME" | "NEEDS" | "WANTS" | "SAVINGS"
    amount: float
    charge_day: Optional[int] = None
    is_active: bool = True


class MonthlyFixedCommitmentItem(BaseModel):
    """Compromiso fijo materializado dentro de un ciclo concreto (YYYY-MM)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    month: str
    template_id: Optional[int] = None
    name: str
    subcategory_id: int
    subcategory_name: str
    category_id: int
    category_name: str
    block: str  # "INCOME" | "NEEDS" | "WANTS" | "SAVINGS"
    amount: float
    charge_day: Optional[int] = None
    due_date: Optional[str] = None  # Fecha ISO YYYY-MM-DD dentro del ciclo si charge_day aplica
    template_amount: Optional[float] = None
    is_modified_from_template: bool = False


class MonthlyFixedCommitmentAmountUpdate(BaseModel):
    """Payload para editar únicamente el importe de un compromiso fijo materializado en un ciclo."""

    amount: float = Field(..., ge=0.0)


class MonthlyFixedCommitmentsResponse(BaseModel):
    """Respuesta completa de los fijos materializados de un ciclo concreto."""

    month: str
    cycle_start_date: str
    cycle_end_date: str
    is_future_uninitialized: bool = False
    total_income: float = 0.0
    total_needs: float = 0.0
    total_wants: float = 0.0
    total_savings: float = 0.0
    free_variable_margin: float = 0.0
    items: List[MonthlyFixedCommitmentItem] = Field(default_factory=list)


class FixedCommitmentsTemplatesResponse(BaseModel):
    """Respuesta agregada de la plantilla mensual con totales KPI."""

    current_month_key: str
    total_income: float = 0.0
    total_needs: float = 0.0
    total_wants: float = 0.0
    total_savings: float = 0.0
    free_variable_margin: float = 0.0
    active_count: int = 0
    paused_count: int = 0
    items: List[FixedCommitmentTemplateItem] = Field(default_factory=list)


class OnboardingCommitmentInput(BaseModel):
    """Entrada individual (ilimitada) dentro del Asistente de Configuración Inicial."""

    id: Optional[int] = Field(default=None, gt=0)
    name: str = Field(..., min_length=1, max_length=120)
    subcategory_id: int = Field(..., gt=0)
    amount: float = Field(..., ge=0.0)
    charge_day: Optional[int] = Field(default=None, ge=1, le=28)
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def check_name(cls, v: str) -> str:
        return _validate_clean_name(v)

    @field_validator("charge_day")
    @classmethod
    def check_charge_day(cls, v: Optional[int]) -> Optional[int]:
        return _validate_optional_charge_day(v)


class OnboardingStatusResponse(BaseModel):
    """Estado de onboarding y precarga completa para usuarios nuevos o existentes."""

    is_onboarding_pending: bool
    has_existing_data: bool
    cycle_start_day: int = 1
    current_month_key: str
    current_cycle_start: str
    current_cycle_end: str
    emergency_fund_balance: float = 0.0
    emergency_fund_target_months: int = 3
    emergency_fund_monthly_needs: float = 0.0
    templates: List[FixedCommitmentTemplateItem] = Field(default_factory=list)


class OnboardingApplyRequest(BaseModel):
    """Payload atómico del Asistente de Configuración Inicial de 4 pasos."""

    cycle_start_day: int = Field(..., ge=1, le=28)
    items: List[OnboardingCommitmentInput] = Field(default_factory=list)
    emergency_fund_balance: float = Field(default=0.0, ge=0.0)
    emergency_fund_target_months: int = Field(default=3, ge=3, le=24)
    apply_to_current_cycle: bool = True


class OnboardingApplyResponse(BaseModel):
    """Resultado de la aplicación atómica del Asistente de Configuración Inicial."""

    success: bool = True
    message: str
    cycle_message: Optional[str] = None
    applied_to_current_cycle: bool = True
    status: OnboardingStatusResponse
