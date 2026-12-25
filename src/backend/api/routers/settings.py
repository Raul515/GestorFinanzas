"""Router REST de configuración de usuario / ciclo financiero personal (Spec 019)."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.database.componentes.sqlite_db import get_db
from backend.domain.schemas.financial_cycle import (
    FinancialCycleConfigResponse,
    FinancialCyclePreviewResponse,
    FinancialCycleUpdateRequest,
)
from backend.services.financial_cycle_service import (
    get_financial_cycle_config,
    preview_cycle_change,
    update_cycle_start_day,
)

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/financial-cycle", response_model=FinancialCycleConfigResponse)
def get_financial_cycle_endpoint(
    db: Session = Depends(get_db),
) -> FinancialCycleConfigResponse:
    """Devuelve la configuración actual e historial de vigencias del ciclo financiero personal."""
    return get_financial_cycle_config(db)


@router.get("/financial-cycle/preview", response_model=FinancialCyclePreviewResponse)
def preview_financial_cycle_endpoint(
    cycle_start_day: int = Query(..., ge=1, le=28, description="Nuevo día de inicio del ciclo (1..28)"),
    db: Session = Depends(get_db),
) -> FinancialCyclePreviewResponse:
    """Calcula en modo solo lectura el efecto exacto de cambiar el día de inicio del mes financiero."""
    try:
        return preview_cycle_change(db, cycle_start_day)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/financial-cycle", response_model=FinancialCycleConfigResponse)
def update_financial_cycle_endpoint(
    payload: FinancialCycleUpdateRequest,
    db: Session = Depends(get_db),
) -> FinancialCycleConfigResponse:
    """Actualiza el día de inicio del mes financiero personal respetando historial y ventana de gracia."""
    try:
        return update_cycle_start_day(db, payload.cycle_start_day)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
