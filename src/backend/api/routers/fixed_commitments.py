"""Router REST de Compromisos Fijos Mensuales y Asistente de Onboarding (Spec 023)."""

import logging
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.database.componentes.sqlite_db import get_db
from backend.domain.schemas.financial_cycle import FinancialCyclePreviewResponse
from backend.domain.schemas.fixed_commitments import (
    FixedCommitmentTemplateCreate,
    FixedCommitmentTemplateItem,
    FixedCommitmentTemplateUpdate,
    FixedCommitmentsTemplatesResponse,
    MonthlyFixedCommitmentAmountUpdate,
    MonthlyFixedCommitmentItem,
    MonthlyFixedCommitmentsResponse,
    OnboardingApplyRequest,
    OnboardingApplyResponse,
    OnboardingStatusResponse,
)
from backend.services import financial_cycle_service, fixed_commitment_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/fixed-commitments", tags=["fixed-commitments"])


@router.get("/status", response_model=OnboardingStatusResponse)
def get_onboarding_status(db: Session = Depends(get_db)) -> OnboardingStatusResponse:
    """Retorna el estado de onboarding y precarga completa del perfil personal."""
    return fixed_commitment_service.get_onboarding_status(db)


@router.get("/cycle-preview", response_model=FinancialCyclePreviewResponse)
def preview_onboarding_cycle_change(
    cycle_start_day: int = Query(..., ge=1, le=28),
    db: Session = Depends(get_db),
) -> FinancialCyclePreviewResponse:
    """Previsualiza el efecto de elegir `cycle_start_day` dentro del Asistente."""
    try:
        return financial_cycle_service.preview_cycle_change(db, cycle_start_day)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/onboarding", response_model=OnboardingApplyResponse)
def apply_onboarding(
    payload: OnboardingApplyRequest,
    db: Session = Depends(get_db),
) -> OnboardingApplyResponse:
    """Guarda de forma atómica el Asistente de Configuración Inicial (4 pasos)."""
    try:
        return fixed_commitment_service.apply_onboarding_setup(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/templates", response_model=FixedCommitmentsTemplatesResponse)
def list_templates(db: Session = Depends(get_db)) -> FixedCommitmentsTemplatesResponse:
    """Lista la plantilla mensual de nómina, gastos fijos y ahorros fijos con KPIs."""
    return fixed_commitment_service.list_templates(db)


@router.post(
    "/templates",
    response_model=FixedCommitmentTemplateItem,
    status_code=status.HTTP_201_CREATED,
)
def create_template(
    payload: FixedCommitmentTemplateCreate,
    db: Session = Depends(get_db),
) -> FixedCommitmentTemplateItem:
    """Crea una nueva partida fija mensual en la plantilla."""
    try:
        return fixed_commitment_service.create_template(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.put("/templates/{template_id}", response_model=FixedCommitmentTemplateItem)
def update_template(
    template_id: int,
    payload: FixedCommitmentTemplateUpdate,
    db: Session = Depends(get_db),
) -> FixedCommitmentTemplateItem:
    """Edita o pausa/reactiva una partida fija mensual de la plantilla."""
    try:
        updated = fixed_commitment_service.update_template(db, template_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Partida fija con ID {template_id} no encontrada.",
        )
    return updated


@router.delete("/templates/{template_id}", response_model=Dict[str, Any])
def delete_template(
    template_id: int,
    propagate_to_current_cycle: bool = Query(
        True,
        description="Si es True, retira también la partida del ciclo en curso (nunca altera meses pasados).",
    ),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Elimina una partida fija recurrente preservando el histórico de ciclos pasados."""
    try:
        deleted = fixed_commitment_service.delete_template(
            db,
            template_id,
            propagate_to_current_cycle=propagate_to_current_cycle,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Partida fija con ID {template_id} no encontrada.",
        )
    return {"deleted": True, "template_id": template_id}


@router.get("/monthly/{month}", response_model=MonthlyFixedCommitmentsResponse)
def list_monthly_commitments(
    month: str,
    db: Session = Depends(get_db),
) -> MonthlyFixedCommitmentsResponse:
    """Obtiene el desglose de compromisos fijos materializados en el ciclo `YYYY-MM`."""
    try:
        return fixed_commitment_service.list_monthly_commitments(db, month)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.patch("/monthly/{item_id}", response_model=MonthlyFixedCommitmentItem)
def update_monthly_commitment_amount(
    item_id: int,
    payload: MonthlyFixedCommitmentAmountUpdate,
    db: Session = Depends(get_db),
) -> MonthlyFixedCommitmentItem:
    """Ajusta únicamente el importe de un compromiso fijo materializado en un ciclo concreto."""
    try:
        updated = fixed_commitment_service.update_monthly_commitment_amount(
            db, item_id, payload.amount
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Compromiso fijo mensual con ID {item_id} no encontrado.",
        )
    return updated


@router.post("/monthly/{item_id}/reset", response_model=MonthlyFixedCommitmentItem)
def reset_monthly_commitment(
    item_id: int,
    db: Session = Depends(get_db),
) -> MonthlyFixedCommitmentItem:
    """Restablece el importe de un compromiso fijo de ciclo al valor vigente en su plantilla."""
    try:
        reset_item = fixed_commitment_service.reset_monthly_commitment_to_template(db, item_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not reset_item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Compromiso fijo mensual con ID {item_id} no encontrado.",
        )
    return reset_item
