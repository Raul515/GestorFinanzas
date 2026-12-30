from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class GuidelineSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ALERT = "alert"


class MonthlyScenarioType(str, Enum):
    NEEDS_SURPLUS = "NEEDS_SURPLUS"
    NEEDS_DEFICIT = "NEEDS_DEFICIT"
    WANTS_DEFICIT = "WANTS_DEFICIT"
    INCOME_SHORTFALL = "INCOME_SHORTFALL"
    EXTRAORDINARY_INCOME = "EXTRAORDINARY_INCOME"
    HIGH_UNASSIGNED = "HIGH_UNASSIGNED"
    OPTIMAL = "OPTIMAL"


class AnnualScenarioType(str, Enum):
    ANNUAL_SAVINGS_DEFICIT = "ANNUAL_SAVINGS_DEFICIT"
    LIFESTYLE_CREEP = "LIFESTYLE_CREEP"
    FIXED_COST_RIGIDITY = "FIXED_COST_RIGIDITY"
    IDLE_CASH = "IDLE_CASH"
    ANNUAL_BALANCED = "ANNUAL_BALANCED"


class GuidelineActionStrategy(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str = Field(description="Nombre descriptivo de la estrategia")
    badge: str = Field(description="Etiqueta rápida (ej. Opción Principal, Propósito, Híbrido)")
    allocation_amount: float = Field(default=0.0, ge=0.0, description="Monto en euros asignado en esta estrategia")
    description: str = Field(description="Explicación detallada de la estrategia")
    breakdown_items: List[str] = Field(default_factory=list, description="Pasos o fases desglosadas")


class CompensationStep(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    priority: int = Field(description="Orden de prelación (1, 2, 3...)")
    source_block: str = Field(description="Bloque de donde se absorbe el dinero")
    amount: float = Field(ge=0.0, description="Importe a absorber en euros")
    action_text: str = Field(description="Pauta operativa a ejecutar")
    can_touch_emergency_fund: bool = Field(default=False, description="Indica si se autoriza recurrir al Fondo de Emergencia")


class SynopticTableRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    scenario_name: str = Field(description="Nombre del desvío o situación detectada")
    funding_source: str = Field(description="De dónde se saca o a dónde va el dinero")
    touch_emergency_fund: str = Field(description="Regla tajante sobre el Fondo de Emergencia")
    budget_action: str = Field(description="Acción concreta recomendada")


class EligibleBudgetSubcategory(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    subcategory_id: int
    name: str
    available_budget: float = Field(default=0.0, ge=0.0)


class MonthlyGuidelineItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    scenario_type: MonthlyScenarioType
    severity: GuidelineSeverity
    title: str
    summary_headline: str
    delta_amount: float
    delta_percentage: float
    strategies: List[GuidelineActionStrategy] = Field(default_factory=list)
    compensation_hierarchy: List[CompensationStep] = Field(default_factory=list)
    synoptic_row: Optional[SynopticTableRow] = None
    emergency_fund_rule: str
    key_recommendation: str
    available_allocation_amount: Optional[float] = Field(
        default=None,
        ge=0.0,
        description="Importe realmente operable acotado a la liquidez libre sin asignar del mes",
    )
    absorbed_amount: float = Field(
        default=0.0,
        ge=0.0,
        description="Parte del excedente ya absorbida por sobregastos en otros bloques o asignaciones previas",
    )
    wants_excess_amount: float = Field(
        default=0.0,
        ge=0.0,
        description="Importe en que el bloque de Deseos ya excede su cota del 30%",
    )
    eligible_compensation_subcategories: Optional[List[EligibleBudgetSubcategory]] = Field(
        default=None,
        description="Subcategorías con presupuesto suficiente (>= exceso) elegibles para recorte compensatorio",
    )


class MonthlyGuidelineReport(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    month_key: str
    month_name: str
    overall_status: str
    status_severity: GuidelineSeverity
    guidelines: List[MonthlyGuidelineItem] = Field(default_factory=list)
    synoptic_table: List[SynopticTableRow] = Field(default_factory=list)
    real_income: float
    real_needs: float
    real_wants: float
    real_savings: float
    unassigned_amount: float
    savings_rate: float
    emergency_fund_coverage_months: float
    emergency_fund_target_months: float
    is_emergency_fund_completed: bool
    applied_strategy: Optional[Dict[str, Any]] = None
    applied_strategies: Optional[Dict[str, Any]] = None
    is_empty_month: bool = False
    wants_target_adjustment: float = 0.0
    effective_target_wants: float = 0.0
    cycle_start_day: int = 1
    cycle_start_date: Optional[str] = None
    cycle_end_date: Optional[str] = None
    is_cycle_end_window: Optional[bool] = None


class AnnualGuidelineItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    scenario_type: AnnualScenarioType
    severity: GuidelineSeverity
    title: str
    description: str
    metric_value_text: str
    action_plan: str


class AnnualGuidelineReport(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    overall_health: str
    status_severity: GuidelineSeverity
    average_savings_rate: float
    guidelines: List[AnnualGuidelineItem] = Field(default_factory=list)
    summary_text: str


# ==========================================================
# Esquemas para Ejecución Atómica de Estrategias (Fase 3)
# ==========================================================

class AllocationItem(BaseModel):
    subcategory_id: int = Field(..., description="ID de la subcategoría contable destino")
    amount: float = Field(..., ge=0.0, description="Importe exacto en euros a asignar")
    percentage: Optional[float] = Field(None, ge=0.0, le=100.0, description="Porcentaje asignado si aplica")


class StrategyApplyRequest(BaseModel):
    month_key: str = Field(..., description="Identificador del mes en formato YYYY-MM")
    strategy_type: str = Field(
        ..., description="Tipo de estrategia ('FIRE', 'SINKING_FUND', 'HYBRID_80_20', 'EXTRAORDINARY_INCOME')"
    )
    is_partial: bool = Field(
        False, description="True si se aplica con el 50% de colchón interno en Necesidades Básicas"
    )
    savings_allocations: List[AllocationItem] = Field(
        default_factory=list, description="Particiones destinadas a Ahorro/Inversión/Fondo"
    )
    wants_allocations: List[AllocationItem] = Field(
        default_factory=list, description="Particiones destinadas a asignación real en subcategorías de Deseos"
    )


class StrategyApplyResponse(BaseModel):
    success: bool
    message: str
    month_key: str
    transactions_created: int = 0
    budgets_updated: int = 0
    emergency_fund_updated: bool = False
    new_emergency_fund_balance: Optional[float] = None


class SweepRequest(BaseModel):
    month_key: str = Field(..., description="Identificador del mes en formato YYYY-MM")
    amount: float = Field(..., gt=0.0, description="Importe a barrer hacia el ahorro en euros")
    target_subcategory_id: Optional[int] = Field(
        None, description="ID de la subcategoría de Ahorro destino (Fondo o Inversión), obligatorio en DEFAULT_SAVINGS"
    )
    mode: str = Field(
        "DEFAULT_SAVINGS",
        description=(
            "Modo de barrido: 'DEFAULT_SAVINGS' (100% a una hucha), "
            "'INHERIT_STRATEGY' (proporcional según estrategia del mes) o "
            "'CUSTOM_SPLIT' (reparto libre % multi-hucha)"
        ),
    )
    allocations: Optional[List[AllocationItem]] = Field(
        None, description="Reparto libre multi-hucha (Ahorro, Deseos o Necesidades) en modo CUSTOM_SPLIT"
    )
    savings_allocations: Optional[List[AllocationItem]] = Field(
        None, description="Asignaciones específicas a Ahorro si se envían desde frontend"
    )
    wants_allocations: Optional[List[AllocationItem]] = Field(
        None, description="Asignaciones específicas a Deseos si se envían desde frontend"
    )


class SweepResponse(BaseModel):
    success: bool
    message: str
    amount_swept: float
    mode_applied: str = "DEFAULT_SAVINGS"
    transactions_created: int = 1
    emergency_fund_updated: bool = False
    new_emergency_fund_balance: Optional[float] = None


class DeficitActionType(str, Enum):
    WANTS_COMPENSATION_NEXT_MONTH = "WANTS_COMPENSATION_NEXT_MONTH"
    WANTS_TARGET_COMPENSATION_NEXT_MONTH = "WANTS_TARGET_COMPENSATION_NEXT_MONTH"
    NEEDS_ABSORPTION_CURRENT_WANTS = "NEEDS_ABSORPTION_CURRENT_WANTS"
    FREEZE_WANTS = "FREEZE_WANTS"


class CompensateDeficitRequest(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    month_key: str = Field(..., description="Identificador del mes en formato YYYY-MM")
    action_type: DeficitActionType = Field(..., description="Tipo de acción de compensación o contención")
    amount: float = Field(default=0.0, ge=0.0, description="Importe a compensar o amortiguar")
    target_subcategory_id: Optional[int] = Field(default=None, description="Subcategoría objetivo para el ajuste")
    target_subcategory_ids: Optional[List[int]] = Field(default=None, description="Lista de subcategorías para acciones colectivas (ej. congelar deseos)")


class CompensateDeficitResponse(BaseModel):
    success: bool
    message: str
    target_month: str
    budgets_updated: int = 0
    new_budget_amount: Optional[float] = None
    target_adjusted: bool = False
    target_adjustment_amount: Optional[float] = None
    adjustment_id: Optional[int] = None


class MonthlyTargetAdjustmentItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    month: str
    block: str
    amount: float
    source_month: Optional[str] = None
    description: Optional[str] = None


class MonthlyTargetAdjustmentsResponse(BaseModel):
    month: str
    wants_adjustment: float = 0.0
    items: List[MonthlyTargetAdjustmentItem] = Field(default_factory=list)


class StrategyRevertRequest(BaseModel):
    month_key: str = Field(..., description="Identificador del mes en formato YYYY-MM")
    scenario_type: str = Field(
        default="NEEDS_SURPLUS",
        description="Escenario de pauta a revertir ('NEEDS_SURPLUS', 'EXTRAORDINARY_INCOME' o 'MONTH_END_SWEEP')",
    )


class StrategyRevertResponse(BaseModel):
    success: bool
    message: str
    month_key: str
    transactions_reverted: int = 0
    emergency_fund_reverted: float = 0.0


