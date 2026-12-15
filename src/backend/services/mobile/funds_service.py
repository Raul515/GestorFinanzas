"""Servicio móvil para consulta y sincronización FIFO idempotente de Fondos y Huchas Personales."""

import datetime
import logging
from typing import Optional

from sqlalchemy.orm import Session

from backend.domain.models import personal_funds as pf_models
from backend.domain.schemas.mobile import (
    MobileFundSyncItemResult,
    MobilePersonalFundMovementPayload,
    MobilePersonalFundsSyncRequest,
    MobilePersonalFundsSyncResponse,
)
from backend.domain.schemas.personal_funds import (
    PersonalFundConfigUpdate,
    PersonalFundsOverviewResponse,
    PersonalFundSummaryItem,
    PersonalFundTransferRequest,
    PersonalFundWithdrawRequest,
)
from backend.services.personal_funds_service import (
    delete_fund_movement_by_identifier,
    get_personal_funds_overview,
    transfer_between_funds,
    update_fund_config,
    withdraw_from_fund,
)

logger = logging.getLogger(__name__)


def _parse_iso_date(raw_date: Optional[str]) -> Optional[datetime.date]:
    """Parsea una fecha ISO YYYY-MM-DD de forma estricta."""
    if not raw_date or not raw_date.strip():
        return None
    try:
        return datetime.date.fromisoformat(raw_date.strip())
    except ValueError as exc:
        raise ValueError(f"Formato de fecha inválido '{raw_date}'. Usa YYYY-MM-DD.") from exc


def get_mobile_personal_funds_overview(
    db: Session,
    target_date: Optional[datetime.date] = None,
) -> PersonalFundsOverviewResponse:
    """Retorna el estado SSOT de huchas personales para el cliente móvil."""
    return get_personal_funds_overview(db, target_date=target_date)


def _process_single_fund_item(
    db: Session,
    item: MobilePersonalFundMovementPayload,
) -> MobileFundSyncItemResult:
    """Procesa un único movimiento de hucha en orden FIFO con control de idempotencia."""
    clean_evt = item.event_id.strip()
    if item.action_type in ("WITHDRAWAL", "TRANSFER"):
        existing = (
            db.query(pf_models.PersonalFundMovement)
            .filter(pf_models.PersonalFundMovement.mobile_event_id == clean_evt)
            .first()
        )
        if existing:
            return MobileFundSyncItemResult(
                event_id=clean_evt,
                status="DUPLICATE",
                movement_id=existing.id,
                message="Evento ya sincronizado previamente.",
            )

    mov_date = _parse_iso_date(item.movement_date)
    if item.action_type == "WITHDRAWAL":
        amt = float(item.amount or 0.0)
        if amt <= 0.0:
            raise ValueError("El importe a retirar debe ser mayor a 0,00 €.")
        res = withdraw_from_fund(
            db,
            item.subcategory_id,
            PersonalFundWithdrawRequest(
                amount=amt,
                movement_date=mov_date,
                description=item.description or "",
            ),
            mobile_event_id=clean_evt,
        )
        return MobileFundSyncItemResult(
            event_id=clean_evt,
            status="SYNCED",
            movement_id=res.movement_id,
            updated_balance=res.updated_balance,
            message=res.message,
            emergency_fund_warning=res.emergency_fund_warning,
        )

    if item.action_type == "TRANSFER":
        if item.to_subcategory_id is None:
            raise ValueError("La hucha destino es obligatoria para un traspaso.")
        amt = float(item.amount or 0.0)
        if amt <= 0.0:
            raise ValueError("El importe del traspaso debe ser mayor a 0,00 €.")
        res = transfer_between_funds(
            db,
            PersonalFundTransferRequest(
                from_subcategory_id=item.subcategory_id,
                to_subcategory_id=item.to_subcategory_id,
                amount=amt,
                movement_date=mov_date,
                description=item.description or "",
            ),
            mobile_event_id=clean_evt,
        )
        return MobileFundSyncItemResult(
            event_id=clean_evt,
            status="SYNCED",
            movement_id=res.movement_id,
            updated_balance=res.updated_balance,
            message=res.message,
            emergency_fund_warning=res.emergency_fund_warning,
        )

    summary = update_fund_config(
        db,
        item.subcategory_id,
        PersonalFundConfigUpdate(target_amount=item.target_amount),
    )
    return MobileFundSyncItemResult(
        event_id=clean_evt,
        status="SYNCED",
        updated_balance=summary.available_balance,
        message=f"Meta actualizada para '{summary.subcategory_name}'.",
    )


def process_mobile_fund_sync(
    db: Session,
    request: MobilePersonalFundsSyncRequest,
) -> MobilePersonalFundsSyncResponse:
    """Procesa en orden FIFO un lote de movimientos de huchas personales con resiliencia por ítem."""
    ordered = [
        item
        for _, item in sorted(
            enumerate(request.movements),
            key=lambda pair: (pair[1].created_at_utc or "", pair[0]),
        )
    ]

    results: list[MobileFundSyncItemResult] = []
    processed_count = 0
    duplicate_count = 0
    error_count = 0

    for item in ordered:
        try:
            outcome = _process_single_fund_item(db, item)
            if outcome.status == "DUPLICATE":
                duplicate_count += 1
            else:
                processed_count += 1
            results.append(outcome)
        except ValueError as exc:
            db.rollback()
            error_count += 1
            logger.warning("Error validando evento móvil de hucha %s: %s", item.event_id, exc)
            results.append(
                MobileFundSyncItemResult(
                    event_id=item.event_id,
                    status="ERROR",
                    message=str(exc),
                )
            )
        except Exception as exc:
            db.rollback()
            error_count += 1
            logger.error("Error inesperado en evento móvil de hucha %s: %s", item.event_id, exc, exc_info=True)
            results.append(
                MobileFundSyncItemResult(
                    event_id=item.event_id,
                    status="ERROR",
                    message=f"Error interno sincronizando evento: {exc}",
                )
            )

    return MobilePersonalFundsSyncResponse(
        success=error_count == 0,
        processed_count=processed_count,
        duplicate_count=duplicate_count,
        error_count=error_count,
        results=results,
    )


def update_mobile_fund_config(
    db: Session,
    subcategory_id: int,
    request: PersonalFundConfigUpdate,
) -> PersonalFundSummaryItem:
    """Actualiza la meta objetivo de una hucha personal desde el móvil."""
    return update_fund_config(db, subcategory_id, request)


def delete_mobile_fund_movement(
    db: Session,
    identifier: str,
) -> Optional[int]:
    """Elimina un movimiento de fondo por ID numérico o mobile_event_id."""
    return delete_fund_movement_by_identifier(db, identifier)
