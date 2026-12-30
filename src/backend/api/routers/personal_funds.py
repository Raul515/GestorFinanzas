"""Router REST para la gestión de Fondos y Huchas Personales (Spec 018)."""

import logging
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.database.componentes.sqlite_db import get_db
from backend.domain.schemas.personal_funds import (
    PersonalFundActionResponse,
    PersonalFundConfigUpdate,
    PersonalFundCreateRequest,
    PersonalFundDeleteResponse,
    PersonalFundResetRequest,
    PersonalFundsOverviewResponse,
    PersonalFundSummaryItem,
    PersonalFundTransferRequest,
    PersonalFundWithdrawRequest,
)
from backend.services.personal_funds_service import (
    create_personal_fund,
    delete_fund_movement,
    delete_personal_fund,
    get_personal_funds_overview,
    reset_fund_to_zero,
    transfer_between_funds,
    update_fund_config,
    withdraw_from_fund,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/personal-funds", tags=["personal-funds"])


@router.get("/", response_model=PersonalFundsOverviewResponse)
def read_personal_funds(db: Session = Depends(get_db)) -> PersonalFundsOverviewResponse:
    """Devuelve el estado acumulado de todos los fondos/huchas personales y su historial."""
    return get_personal_funds_overview(db)


@router.post("/", response_model=PersonalFundSummaryItem)
def create_personal_fund_endpoint(
    request: PersonalFundCreateRequest,
    db: Session = Depends(get_db),
) -> PersonalFundSummaryItem:
    """Crea una nueva hucha personal en el bloque indicado (SAVINGS, WANTS o NEEDS) con meta opcional."""
    try:
        return create_personal_fund(db, request)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        logger.error("Error creando nueva hucha personal: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error interno creando la hucha: {exc}") from exc


@router.delete("/{subcategory_id}", response_model=PersonalFundDeleteResponse)
def delete_personal_fund_endpoint(
    subcategory_id: int,
    db: Session = Depends(get_db),
) -> PersonalFundDeleteResponse:
    """Elimina (o archiva si tuvo histórico y ya está a 0 €) una hucha personal creada por el usuario."""
    try:
        return delete_personal_fund(db, subcategory_id)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        logger.error("Error eliminando hucha personal %s: %s", subcategory_id, exc, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error interno eliminando la hucha: {exc}") from exc


@router.post("/{subcategory_id}/withdraw", response_model=PersonalFundActionResponse)
def withdraw_personal_fund(
    subcategory_id: int,
    request: PersonalFundWithdrawRequest,
    db: Session = Depends(get_db),
) -> PersonalFundActionResponse:
    """Registra una retirada parcial de un fondo/hucha personal."""
    try:
        return withdraw_from_fund(db, subcategory_id, request)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        logger.error("Error retirando del fondo %s: %s", subcategory_id, exc, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error interno retirando del fondo: {exc}") from exc


@router.post("/{subcategory_id}/reset", response_model=PersonalFundActionResponse)
def reset_personal_fund(
    subcategory_id: int,
    request: PersonalFundResetRequest = PersonalFundResetRequest(),
    db: Session = Depends(get_db),
) -> PersonalFundActionResponse:
    """Pone a 0,00 € una hucha/fondo personal registrando la retirada del saldo disponible."""
    try:
        return reset_fund_to_zero(db, subcategory_id, request)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        logger.error("Error poniendo a 0 € el fondo %s: %s", subcategory_id, exc, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error interno al vaciar el fondo: {exc}") from exc


@router.post("/transfer", response_model=PersonalFundActionResponse)
def transfer_personal_funds(
    request: PersonalFundTransferRequest,
    db: Session = Depends(get_db),
) -> PersonalFundActionResponse:
    """Traspasa saldo de forma atómica entre dos huchas/fondos personales."""
    try:
        return transfer_between_funds(db, request)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        logger.error("Error en traspaso entre fondos: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error interno en el traspaso: {exc}") from exc


@router.put("/{subcategory_id}/config", response_model=PersonalFundSummaryItem)
def update_personal_fund_config(
    subcategory_id: int,
    request: PersonalFundConfigUpdate,
    db: Session = Depends(get_db),
) -> PersonalFundSummaryItem:
    """Configura o elimina la meta objetivo (€) de un fondo/hucha personal."""
    try:
        return update_fund_config(db, subcategory_id, request)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        logger.error("Error actualizando meta del fondo %s: %s", subcategory_id, exc, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error interno actualizando meta: {exc}") from exc


@router.delete("/movements/{movement_id}", response_model=Dict[str, Any])
def delete_personal_fund_movement(
    movement_id: int,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Deshace una retirada, puesta a cero o traspaso (eliminando ambas patas del traspaso)."""
    try:
        deleted = delete_fund_movement(db, movement_id)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        logger.error("Error eliminando movimiento %s: %s", movement_id, exc, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error interno eliminando movimiento: {exc}") from exc

    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Movimiento de fondo no encontrado.")
    return {"deleted": True, "movement_id": movement_id}
