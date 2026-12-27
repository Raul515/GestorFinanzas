"""
Servicio SSOT de Validación y Resolución de Reembolsos Vinculados (Spec 020 RF-3).
Garantiza que todo reembolso (Bizum / gasto dividido):
1. Apunte únicamente a una transacción de gasto real (nunca a un ingreso ni a otro reembolso).
2. No supere jamás el importe pendiente de compensar del gasto original (Principio 5).
3. Respete la guardia anti-negativos de huchas personales y sincronice el Fondo de Emergencia si aplica.
"""

from typing import Optional, Tuple
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from backend.domain.constants import (
    is_emergency_fund_subcategory,
    is_income_category,
)
from backend.domain.models.categories import Subcategory
from backend.domain.models.transactions import Transaction
from backend.services.personal_funds_service import validate_no_negative_fund_impact


def get_reimbursed_total_for_expense(
    db: Session,
    expense_id: int,
    exclude_reimbursement_id: Optional[int] = None,
) -> float:
    """Calcula la suma acumulada de reembolsos ya vinculados a `expense_id`."""
    q = db.query(func.coalesce(func.sum(Transaction.amount), 0.0)).filter(
        Transaction.reimburses_transaction_id == expense_id
    )
    if exclude_reimbursement_id is not None:
        q = q.filter(Transaction.id != exclude_reimbursement_id)
    raw_total = q.scalar() or 0.0
    return round(max(0.0, float(raw_total)), 2)


def validate_and_resolve_reimbursement_target(
    db: Session,
    reimbursement_amount: float,
    reimburses_transaction_id: Optional[int] = None,
    reimburses_mobile_event_id: Optional[str] = None,
) -> Tuple[Optional[Transaction], Optional[str]]:
    """
    Resuelve y valida el gasto original `E` al que se vincula un reembolso `R`.
    Retorna `(target_expense, clean_mobile_event_id)`.
    Lanza `ValueError` (mapeado a HTTP 400) si alguna invariante contable falla.
    """
    clean_mob_evt = (
        reimburses_mobile_event_id.strip()
        if reimburses_mobile_event_id and reimburses_mobile_event_id.strip()
        else None
    )

    if reimburses_transaction_id is None and clean_mob_evt is None:
        return None, None

    r_amt = round(float(reimbursement_amount or 0.0), 2)
    if r_amt <= 0.0:
        raise ValueError("El importe del reembolso debe ser mayor que 0,00 €.")

    target_tx: Optional[Transaction] = None
    if reimburses_transaction_id is not None:
        target_tx = (
            db.query(Transaction)
            .options(joinedload(Transaction.subcategory).joinedload(Subcategory.category))
            .filter(Transaction.id == reimburses_transaction_id)
            .first()
        )
    if target_tx is None and clean_mob_evt is not None:
        target_tx = (
            db.query(Transaction)
            .options(joinedload(Transaction.subcategory).joinedload(Subcategory.category))
            .filter(Transaction.mobile_event_id == clean_mob_evt)
            .first()
        )

    if target_tx is None:
        ref_label = (
            f"ID {reimburses_transaction_id}"
            if reimburses_transaction_id is not None
            else f"event_id '{clean_mob_evt}'"
        )
        raise ValueError(f"El gasto original a compensar ({ref_label}) no existe.")

    if target_tx.reimburses_transaction_id is not None or target_tx.reimburses_mobile_event_id:
        raise ValueError(
            "No se puede vincular un reembolso a otra transacción que ya es un reembolso."
        )

    target_sub = target_tx.subcategory
    if target_sub is None and target_tx.subcategory_id is not None:
        target_sub = (
            db.query(Subcategory)
            .filter(Subcategory.id == target_tx.subcategory_id)
            .first()
        )
    target_cat = target_sub.category if target_sub else None
    if is_income_category(target_cat):
        raise ValueError(
            "Solo se puede vincular un reembolso a una transacción de gasto (no a un ingreso)."
        )

    if not getattr(target_tx, "is_reimbursable", False):
        raise ValueError(
            "Solo se puede vincular un reembolso a un gasto marcado como compartido (🤝 Compartido)."
        )

    expense_gross = round(float(target_tx.amount or 0.0), 2)
    already_reimbursed = get_reimbursed_total_for_expense(db, target_tx.id)
    remaining = round(max(0.0, expense_gross - already_reimbursed), 2)
    if round(already_reimbursed + r_amt, 2) > expense_gross:
        raise ValueError(
            f"El reembolso ({r_amt:.2f} €) supera el importe pendiente de compensar "
            f"del gasto original ({remaining:.2f} € disponibles sobre {expense_gross:.2f} €)."
        )

    # Guardia anti-negativos si el gasto original pertenecía a una hucha/fondo personal elegible
    if target_tx.subcategory_id is not None:
        validate_no_negative_fund_impact(
            db, {target_tx.subcategory_id: -r_amt}
        )

    resolved_mob_evt = clean_mob_evt or getattr(target_tx, "mobile_event_id", None)
    return target_tx, resolved_mob_evt


def is_target_emergency_fund_expense(db: Session, target_tx: Optional[Transaction]) -> bool:
    """Indica si el gasto original compensado corresponde al Fondo de Emergencia."""
    if target_tx is None or target_tx.subcategory_id is None:
        return False
    sub = target_tx.subcategory
    if sub is None:
        sub = db.query(Subcategory).filter(Subcategory.id == target_tx.subcategory_id).first()
    return bool(sub and is_emergency_fund_subcategory(sub))
