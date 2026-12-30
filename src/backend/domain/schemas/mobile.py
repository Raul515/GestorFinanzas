"""
Mobile Micro-App Pydantic Schemas (Spec 016).
Defines contracts for offline-first catalog, synchronization payloads,
prevention of cross-device Wi-Fi pollution (Pairing Token),
on-the-fly subcategories, and mobile monthly summary (50/30/20 & Emergency Fund).
"""

import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator, model_validator
from backend.domain.schemas.fixed_commitments import MonthlyFixedCommitmentItem
from backend.domain.schemas.guidelines import (
    MonthlyGuidelineReport,
    MonthlyTargetAdjustmentsResponse,
)


class MobileCatalogSubcategory(BaseModel):
    """Subcategory item formatted for quick touch chips on mobile."""
    id: int
    name: str
    category_id: int
    category_name: str
    category_type: str = "expense"
    is_frequent: bool = False


class MobileCycleRuleItem(BaseModel):
    """Lightweight cycle rule mirrored to mobile for offline date-range math (Spec 019)."""
    effective_from_month: str
    cycle_start_day: int
    effective_start_date: str


class MobileCatalogResponse(BaseModel):
    """Full offline catalog response containing subcategories and frequent concepts."""
    device_id: str
    last_updated_utc: str
    personal_subcategories: List[MobileCatalogSubcategory]
    frequent_concepts: List[str] = Field(default_factory=list)
    frequent_tags: List[str] = Field(default_factory=list)
    cycle_start_day: int = 1
    cycle_rules: List[MobileCycleRuleItem] = Field(default_factory=list)


class MobileTransactionPayload(BaseModel):
    """Individual transaction captured on mobile."""
    event_id: str = Field(..., description="Unique client-generated event UUID")
    scope: str = Field("PERSONAL", description="Scope: currently only PERSONAL")
    type: Optional[str] = Field("EXPENSE", description="Transaction type: EXPENSE or INCOME")
    amount: float = Field(..., gt=0, description="Transaction amount in EUR, must be > 0")
    description: str = Field(..., min_length=1, description="Concept or merchant name")
    date: datetime.date = Field(..., description="Transaction date YYYY-MM-DD")
    subcategory_id: Optional[int] = Field(None, description="Subcategory ID or <= 0 for on-the-fly")
    subcategory_name: Optional[str] = Field(None, description="Subcategory name for fallback or on-the-fly")
    created_at_utc: Optional[str] = None
    receipt_base64: Optional[str] = Field(None, description="Optional client-compressed JPEG base64 receipt image")
    receipt_filename: Optional[str] = Field(None, description="Stored receipt filename if already uploaded")
    is_reimbursable: bool = Field(False, description="Whether the expense expects partial or full reimbursement")
    reimburses_transaction_id: Optional[int] = Field(None, description="Original expense SQLite ID being reimbursed")
    reimburses_mobile_event_id: Optional[str] = Field(None, description="Original expense mobile event_id being reimbursed")
    tags: List[str] = Field(default_factory=list, description="Optional normalized #hashtags")


class MobileTransactionUpdatePayload(BaseModel):
    """Payload to update an existing synced transaction from the mobile client (Spec 021)."""
    date: Optional[datetime.date] = None
    amount: Optional[float] = Field(default=None, gt=0)
    description: Optional[str] = None
    subcategory_id: Optional[int] = None
    subcategory_name: Optional[str] = None
    type: Optional[str] = None
    is_reimbursable: Optional[bool] = None
    tags: Optional[List[str]] = None
    receipt_base64: Optional[str] = None
    remove_receipt: bool = False

    @field_validator("description")
    @classmethod
    def validate_non_empty_description(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        stripped = v.strip()
        if not stripped:
            raise ValueError("La descripción o concepto no puede estar vacía.")
        return stripped


class MobileSyncRequest(BaseModel):
    """Batch of offline transactions sent by mobile client upon reconnection."""
    device_id: str
    transactions: List[MobileTransactionPayload]


class MobileSyncResponse(BaseModel):
    """Server synchronization acknowledgment."""
    success: bool
    processed_count: int
    ignored_duplicates_count: int
    server_timestamp_utc: str


class MobileSyncStatusResponse(BaseModel):
    """Mobile sync diagnostic and pairing status."""
    server_online: bool = True
    pending_inbox_files: int = 0
    today_transactions_count: int = 0
    catalog_last_updated_utc: Optional[str] = None
    pairing_token: Optional[str] = Field(None, description="Deprecated: Always None for security (SEC-01)")
    authenticated: bool = False


class MobileAdminPairingTokenResponse(BaseModel):
    """Pairing token payload reserved exclusively for local administration (PC UI)."""
    pairing_token: str


class MobileSubcategoryCreate(BaseModel):
    """Payload to create an on-the-fly subcategory from mobile UI."""
    name: str = Field(..., min_length=1, description="Subcategory name")
    category_name: Optional[str] = Field("Deseos (30%)", description="Parent category name")
    category_id: Optional[int] = Field(None, description="Parent category ID if known")


class MobileSubcategoryResponse(BaseModel):
    """Response returned after creating or resolving a subcategory."""
    id: int
    name: str
    category_id: int
    category_name: str
    is_new: bool = True


class MobileBudgetUpdate(BaseModel):
    """Payload to update budgeted amount for a subcategory in a given month."""
    month: Optional[str] = Field(None, description="Target month in YYYY-MM format")
    subcategory_id: int = Field(..., description="Subcategory identifier")
    amount: float = Field(..., ge=0, description="New budgeted amount in EUR")

    @model_validator(mode="before")
    @classmethod
    def map_allocated_amount(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if "amount" not in data and "allocated_amount" in data:
                data["amount"] = data["allocated_amount"]
            if not data.get("month"):
                data["month"] = datetime.date.today().strftime("%Y-%m")
        return data


class MobileCategorySummary(BaseModel):
    """Monthly summary per 50/30/20 category."""
    category_id: int
    category_name: str
    budgeted_amount: float
    spent_amount: float
    remaining_amount: float
    # Alias / compatibilidad frontend móvil
    rule_percentage: float = 0.0
    spent: float = 0.0
    budget: float = 0.0
    remaining: float = 0.0
    progress_percentage: float = 0.0


class MobileEmergencyFundSummary(BaseModel):
    """Emergency fund summary status."""
    current_amount: float
    target_amount: float
    months_covered: float
    is_funded: bool


class MobileHistoricalTransactionItem(BaseModel):
    """Historical transaction record for fast mobile search."""
    id: int
    date: str
    amount: float
    description: str
    type: Optional[str] = "EXPENSE"
    subcategory_id: int
    subcategory_name: str
    category_name: str
    receipt_filename: Optional[str] = None
    receipt_url: Optional[str] = None
    mobile_event_id: Optional[str] = None
    is_reimbursable: bool = False
    reimburses_transaction_id: Optional[int] = None
    reimburses_mobile_event_id: Optional[str] = None
    reimbursed_amount: float = 0.0
    net_amount: Optional[float] = None
    tags: List[str] = Field(default_factory=list)
    applied_strategy_id: Optional[int] = None


class MobileGuidelinesBadgeSummary(BaseModel):
    """Compact SSOT guidelines & sweep status for the mobile 'Mi Mes' contextual card."""
    overall_status: str = "Cumplimiento Presupuestario Óptimo"
    status_severity: str = "info"
    is_empty_month: bool = False
    unassigned_amount: float = 0.0
    is_sweep_allowed: bool = False
    is_sweep_ready: bool = False
    has_applied_sweep: bool = False
    applied_sweep_amount: float = 0.0
    has_active_cushion: bool = False
    active_guidelines_count: int = 0
    actionable_guidelines_count: int = 0
    primary_scenario_type: Optional[str] = None
    primary_delta_amount: float = 0.0
    days_until_sweep_window: int = 0
    days_until_cycle_end: int = 0
    sweep_window_start_date: Optional[str] = None


class MobileGuidelineSubcategoryOption(BaseModel):
    """Subcategory option for mobile guidelines and sweep destination selectors."""
    id: int
    name: str
    category_id: int
    category_name: str
    block: str = "SAVINGS"
    is_emergency_fund: bool = False
    is_wants_reserve: bool = False
    is_eligible_fund: bool = False


class MobileMonthlyGuidelinesResponse(BaseModel):
    """Full SSOT monthly guidelines and sweep report payload for mobile GuidelinesModal."""
    report: MonthlyGuidelineReport
    badge: MobileGuidelinesBadgeSummary
    is_past_cycle: bool = False
    is_future_cycle: bool = False
    is_sweep_allowed: bool = False
    is_sweep_ready: bool = False
    unassigned_percentage: float = 0.0
    has_any_applied_guideline: bool = False
    days_until_sweep_window: int = 0
    days_until_cycle_end: int = 0
    sweep_window_start_date: Optional[str] = None
    next_month_key: str
    savings_subcategories: List[MobileGuidelineSubcategoryOption] = Field(default_factory=list)
    wants_subcategories: List[MobileGuidelineSubcategoryOption] = Field(default_factory=list)
    reserve_wants_subcategories: List[MobileGuidelineSubcategoryOption] = Field(default_factory=list)
    all_fund_subcategories: List[MobileGuidelineSubcategoryOption] = Field(default_factory=list)
    emergency_fund_subcategory_id: Optional[int] = None
    current_month_target_adjustments: MonthlyTargetAdjustmentsResponse
    next_month_target_adjustments: MonthlyTargetAdjustmentsResponse


class MobileMonthlySummaryResponse(BaseModel):
    """Full monthly budget summary for mobile 'Mi Mes' view."""
    month: str
    total_budgeted: float
    total_spent: float
    total_remaining: float
    total_income: float = 0.0
    remaining_budget: float = 0.0
    categories: List[MobileCategorySummary] = Field(default_factory=list)
    emergency_fund_balance: float = 0.0
    emergency_fund_target_months: int = 3
    emergency_fund_months_covered: float = 0.0
    emergency_fund: Optional[MobileEmergencyFundSummary] = None
    needs: Optional[MobileCategorySummary] = None
    wants: Optional[MobileCategorySummary] = None
    savings: Optional[MobileCategorySummary] = None
    subcategories: List[Dict[str, Any]] = Field(default_factory=list)
    transactions: List[MobileHistoricalTransactionItem] = Field(default_factory=list)
    cycle_start_day: int = 1
    cycle_start_date: Optional[str] = None
    cycle_end_date: Optional[str] = None
    fixed_commitments: List[MonthlyFixedCommitmentItem] = Field(default_factory=list)
    is_onboarding_pending: bool = False
    guidelines_badge: Optional[MobileGuidelinesBadgeSummary] = None


class MobileVersionResponse(BaseModel):
    """Information about the latest published mobile APK release."""
    version_code: int = Field(1, description="Integer build version code")
    version_name: str = Field("1.0.0", description="Semantic version string")
    apk_available: bool = Field(False, description="Whether an APK binary is ready for OTA download")
    apk_url: Optional[str] = Field(None, description="Download endpoint URL")
    apk_filename: Optional[str] = Field(None, description="Name of the APK file")
    apk_size_bytes: Optional[int] = Field(None, description="File size in bytes")
    release_notes: Optional[str] = Field(None, description="Release changelog notes")
    released_at_utc: Optional[str] = None


class MobileSearchResponse(BaseModel):
    """Response containing matched transactions for mobile search."""
    query: str
    total_found: int
    items: List[MobileHistoricalTransactionItem] = Field(default_factory=list)


class MobileReceiptUploadResponse(BaseModel):
    """Response returned upon uploading a receipt image."""
    success: bool
    event_id: str
    receipt_filename: str
    receipt_url: str


class MobilePinGenerateResponse(BaseModel):
    """Respuesta de generación de PIN temporal de vinculación."""
    pin: str = Field(..., description="PIN numérico de 6 dígitos")
    expires_in_seconds: int = Field(600, description="Tiempo de validez en segundos")
    expires_at_utc: str = Field(..., description="Timestamp ISO de expiración")


class MobilePinPairRequest(BaseModel):
    """Petición desde el móvil para canjear un PIN por el token maestro."""
    pin: str = Field(..., min_length=6, max_length=6, description="PIN numérico de 6 dígitos")
    device_name: Optional[str] = Field("Mobile Device", description="Nombre descriptivo del dispositivo")

    @field_validator("pin")
    @classmethod
    def validate_pin_format(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned.isdigit() or len(cleaned) != 6:
            raise ValueError("El PIN debe estar formado por exactamente 6 dígitos numéricos.")
        return cleaned


class MobilePinPairResponse(BaseModel):
    """Respuesta tras canjear un PIN de vinculación."""
    success: bool
    pairing_token: Optional[str] = None
    message: str


class MobilePersonalFundMovementPayload(BaseModel):
    """Offline personal fund operation payload queued on mobile."""
    event_id: str = Field(..., min_length=1, description="Unique UUID generated offline on mobile")
    action_type: Literal["WITHDRAWAL", "TRANSFER", "CONFIG"] = Field(
        ..., description="Operation kind on personal funds"
    )
    subcategory_id: int = Field(..., description="Target fund subcategory ID (or source in transfer)")
    to_subcategory_id: Optional[int] = Field(
        default=None, description="Destination fund subcategory ID (required for TRANSFER)"
    )
    amount: Optional[float] = Field(default=None, ge=0.0, description="Positive movement amount in euros")
    movement_date: Optional[str] = Field(default=None, description="ISO date string YYYY-MM-DD")
    description: Optional[str] = Field(default="", description="Optional note or description")
    target_amount: Optional[float] = Field(
        default=None, ge=0.0, description="Target goal amount in euros (for CONFIG)"
    )
    created_at_utc: Optional[str] = Field(default=None, description="UTC timestamp used for FIFO ordering")


class MobilePersonalFundsSyncRequest(BaseModel):
    """FIFO batch of offline personal fund movements sent by mobile."""
    device_id: str = Field("mobile-device", description="Source mobile device identifier")
    movements: List[MobilePersonalFundMovementPayload] = Field(default_factory=list)


class MobileFundSyncItemResult(BaseModel):
    """Per-item synchronization outcome inside a mobile personal funds FIFO batch."""
    event_id: str
    status: Literal["SYNCED", "DUPLICATE", "ERROR"]
    movement_id: Optional[int] = None
    updated_balance: Optional[float] = None
    message: str = ""
    emergency_fund_warning: Optional[str] = None


class MobilePersonalFundsSyncResponse(BaseModel):
    """Aggregated FIFO synchronization summary for mobile personal funds."""
    success: bool
    processed_count: int = 0
    duplicate_count: int = 0
    error_count: int = 0
    results: List[MobileFundSyncItemResult] = Field(default_factory=list)


