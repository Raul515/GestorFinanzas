"""
Repositorio de Dominio Personal (SQLite):
Categorías, subcategorías, transacciones, presupuestos mensuales y fondo de emergencia.
"""

import calendar
import datetime
import logging
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from backend.domain.constants import (
    is_default_personal_subcategory,
    is_emergency_fund_subcategory,
    is_income_category,
)
from backend.domain.models import (
    budgets as pres_model,
    categories as cat_model,
    emergency_fund as fund_model,
    fixed_commitments as fc_model,
    guidelines as guideline_models,
    joint as joint_model,
    personal_funds as pf_model,
    transactions as trans_model,
)
from backend.domain.schemas import (
    categories as cat_schema,
    transactions as trans_schema,
)
from backend.services.guidelines_application_service import restore_sweep_cushion_if_needed
from backend.services.personal_funds_service import validate_no_negative_fund_impact
from backend.services.reimbursement_service import (
    get_reimbursed_total_for_expense,
    is_target_emergency_fund_expense,
    validate_and_resolve_reimbursement_target,
)
from backend.services.transaction_service import extract_hashtags_from_description
from backend.services.safety_guard import (
    apply_ef_budget_delta,
    get_effective_monthly_budgets,
)
from backend.services.financial_cycle_service import (
    get_financial_cycle_range_for_month,
    resolve_current_cycle_key,
)

logger = logging.getLogger(__name__)


class PersonalFinanceMixin:
    """Mixin de persistencia SQLite para el perfil financiero personal."""

    db: Session

    # 1. Categorías y Subcategorías
    def get_categories(self) -> List[cat_model.Category]:
        """Obtiene todas las categorías contables con sus relaciones cargadas."""
        return self.db.query(cat_model.Category).all()

    def create_category(self, category: cat_schema.CategoryCreate) -> cat_model.Category:
        """Persiste una nueva categoría contable."""
        data = category.model_dump()
        db_item = cat_model.Category(name=data.get("name"), type=data.get("type"))
        self.db.add(db_item)
        self.db.commit()
        self.db.refresh(db_item)
        return db_item

    def get_subcategories(self, category_id: Optional[int] = None) -> List[cat_model.Subcategory]:
        """Obtiene subcategorías, filtrando opcionalmente por identificador de categoría."""
        query = self.db.query(cat_model.Subcategory)
        if category_id:
            query = query.filter(cat_model.Subcategory.category_id == category_id)
        return query.all()

    def create_subcategory(self, subcategory: cat_schema.SubcategoryCreate) -> cat_model.Subcategory:
        """Persiste una nueva subcategoría contable verificando unicidad por nombre."""
        data = subcategory.model_dump()
        raw_name = data.get("name", "")
        cleaned_name = raw_name.strip() if raw_name else ""
        if not cleaned_name:
            raise ValueError("El nombre de la subcategoría no puede estar vacío.")

        cat_id = data.get("category_id")
        existing = (
            self.db.query(cat_model.Subcategory)
            .filter(
                cat_model.Subcategory.category_id == cat_id,
                cat_model.Subcategory.is_archived.is_(False),
                func.lower(cat_model.Subcategory.name) == cleaned_name.lower(),
            )
            .first()
        )
        if existing:
            raise ValueError(f"Ya existe una subcategoría con el nombre '{cleaned_name}' en esta categoría.")

        db_item = cat_model.Subcategory(name=cleaned_name, category_id=cat_id)
        self.db.add(db_item)
        self.db.commit()
        self.db.refresh(db_item)
        return db_item

    def update_subcategory(self, subcategory_id: int, name: str) -> Optional[cat_model.Subcategory]:
        """Actualiza el nombre de una subcategoría contable personal."""
        db_item = self.db.query(cat_model.Subcategory).filter(cat_model.Subcategory.id == subcategory_id).first()
        if not db_item:
            return None
        cleaned_name = name.strip()
        if not cleaned_name:
            raise ValueError("El nombre de la subcategoría no puede estar vacío.")
        if is_default_personal_subcategory(db_item.name):
            raise ValueError(f"No se puede modificar el nombre de la subcategoría base del sistema '{db_item.name}'.")
        db_item.name = cleaned_name
        self.db.commit()
        self.db.refresh(db_item)
        return db_item

    def check_subcategory_usage(self, subcategory_id: int) -> Dict[str, Any]:
        """Comprueba el número de transacciones, presupuestos y movimientos de hucha que dependen de una subcategoría."""
        tx_count = self.db.query(trans_model.Transaction).filter(
            trans_model.Transaction.subcategory_id == subcategory_id
        ).count()
        budgets_count = self.db.query(pres_model.MonthlyBudget).filter(
            pres_model.MonthlyBudget.subcategory_id == subcategory_id
        ).count()
        fund_movements_count = self.db.query(pf_model.PersonalFundMovement).filter(
            pf_model.PersonalFundMovement.subcategory_id == subcategory_id
        ).count()
        fixed_templates_count = self.db.query(fc_model.FixedCommitmentTemplate).filter(
            fc_model.FixedCommitmentTemplate.subcategory_id == subcategory_id
        ).count()
        fixed_monthly_count = self.db.query(fc_model.MonthlyFixedCommitment).filter(
            fc_model.MonthlyFixedCommitment.subcategory_id == subcategory_id
        ).count()
        fixed_commitments_count = fixed_templates_count + fixed_monthly_count
        subcat = self.db.query(cat_model.Subcategory).filter(cat_model.Subcategory.id == subcategory_id).first()
        is_base = is_default_personal_subcategory(subcat.name) if subcat else False
        return {
            "subcategory_id": subcategory_id,
            "transactions_count": tx_count,
            "budgets_count": budgets_count,
            "fund_movements_count": fund_movements_count,
            "fixed_commitments_count": fixed_commitments_count,
            "is_base": is_base,
            "can_delete": (
                tx_count == 0
                and fund_movements_count == 0
                and fixed_commitments_count == 0
                and not is_base
            ),
        }

    def delete_subcategory(self, subcategory_id: int) -> bool:
        """Elimina una subcategoría si no tiene transacciones, movimientos ni partidas fijas asociadas."""
        db_item = self.db.query(cat_model.Subcategory).filter(cat_model.Subcategory.id == subcategory_id).first()
        if not db_item:
            return False
        if is_default_personal_subcategory(db_item.name):
            raise ValueError(f"No se puede eliminar la subcategoría base del sistema '{db_item.name}'.")
        usage = self.check_subcategory_usage(subcategory_id)
        if not usage["can_delete"]:
            raise ValueError(
                f"No se puede eliminar la subcategoría '{db_item.name}': "
                f"tiene {usage['transactions_count']} transacciones, "
                f"{usage['fund_movements_count']} movimientos de hucha y "
                f"{usage['fixed_commitments_count']} partidas fijas vinculadas."
            )
        self.db.query(pres_model.MonthlyBudget).filter(
            pres_model.MonthlyBudget.subcategory_id == subcategory_id
        ).delete()
        self.db.query(pf_model.PersonalFundConfig).filter(
            pf_model.PersonalFundConfig.subcategory_id == subcategory_id
        ).delete()
        self.db.delete(db_item)
        self.db.commit()
        return True

    # 2. Transacciones
    def get_transactions(self, month: Optional[str] = None) -> List[trans_model.Transaction]:
        """Obtiene las transacciones registradas, filtrando opcionalmente por ciclo financiero (YYYY-MM)."""
        query = self.db.query(trans_model.Transaction).options(
            selectinload(trans_model.Transaction.reimbursements)
        )
        if month and month != "BASE" and "-" in month:
            try:
                start_d, end_d = get_financial_cycle_range_for_month(self.db, month)
                query = query.filter(
                    trans_model.Transaction.date >= start_d,
                    trans_model.Transaction.date <= end_d,
                )
            except ValueError as exc:
                logger.warning("Formato de mes no interpretable en get_transactions ('%s'): %s", month, exc)
        return query.all()

    def create_transaction(self, transaction: trans_schema.TransactionCreate) -> trans_model.Transaction:
        """Persiste una nueva transacción contable (o reembolso vinculado) y sincroniza el fondo de emergencia."""
        data = transaction.model_dump()
        amount_val = round(float(data.get("amount") or 0.0), 2)
        raw_reimb_tx_id = data.get("reimburses_transaction_id")
        raw_reimb_mob_evt = data.get("reimburses_mobile_event_id")

        target_expense, clean_reimb_mob_evt = validate_and_resolve_reimbursement_target(
            self.db,
            reimbursement_amount=amount_val,
            reimburses_transaction_id=raw_reimb_tx_id,
            reimburses_mobile_event_id=raw_reimb_mob_evt,
        )

        subcat = (
            self.db.query(cat_model.Subcategory)
            .filter(cat_model.Subcategory.id == data.get("subcategory_id"))
            .first()
        )
        is_reimbursable_flag = bool(data.get("is_reimbursable", False))
        if target_expense is not None or (subcat and is_income_category(subcat.category)):
            is_reimbursable_flag = False

        clean_desc, normalized_tags = extract_hashtags_from_description(
            data.get("description") or "",
            data.get("tags"),
        )

        db_item = trans_model.Transaction(
            date=data.get("date"),
            subcategory_id=data.get("subcategory_id"),
            amount=amount_val,
            description=clean_desc,
            applied_strategy_id=data.get("applied_strategy_id"),
            mobile_event_id=data.get("mobile_event_id"),
            is_reimbursable=is_reimbursable_flag,
            reimburses_transaction_id=target_expense.id if target_expense is not None else None,
            reimburses_mobile_event_id=clean_reimb_mob_evt if target_expense is not None else None,
            tags=normalized_tags,
        )
        self.db.add(db_item)
        self.db.commit()
        self.db.refresh(db_item)

        if target_expense is not None:
            if is_target_emergency_fund_expense(self.db, target_expense):
                self.adjust_emergency_fund_balance(-db_item.amount)  # type: ignore[attr-defined]
        elif subcat and is_emergency_fund_subcategory(subcat):
            self.adjust_emergency_fund_balance(db_item.amount)  # type: ignore[attr-defined]

        return db_item

    def delete_transaction_with_context(self, transaction_id: int) -> Tuple[bool, Dict[str, Any]]:
        """
        Elimina físicamente una transacción (y sus cascadas en BD: aportación conjunta o estrategia)
        sin acoplarse a disco/sync, retornando metadatos para que la capa de aplicación emita eventos.
        """
        context: Dict[str, Any] = {
            "joint_del_info": None,
            "receipt_filenames": [],
            "mobile_event_ids": [],
        }
        try:
            db_item = (
                self.db.query(trans_model.Transaction)
                .filter(trans_model.Transaction.id == transaction_id)
                .first()
            )
            if not db_item:
                logger.info("Intento de eliminar transacción inexistente con ID %s", transaction_id)
                return False, context

            j_contrib = None
            if getattr(db_item, "joint_contribution_uuid", None):
                j_contrib = (
                    self.db.query(joint_model.JointMonthlyContribution)
                    .filter(joint_model.JointMonthlyContribution.uuid == db_item.joint_contribution_uuid)
                    .first()
                )
            elif "cuenta conjunta" in getattr(db_item, "description", "").lower():
                j_contrib = (
                    self.db.query(joint_model.JointMonthlyContribution)
                    .filter(joint_model.JointMonthlyContribution.personal_transaction_id == db_item.id)
                    .first()
                )

            if j_contrib:
                logger.info(
                    "Eliminación en cascada de aportación conjunta %s por eliminación de transacción personal %s",
                    j_contrib.id,
                    transaction_id,
                )
                context["joint_del_info"] = self.delete_joint_contribution(j_contrib.id)  # type: ignore[attr-defined]
                return True, context

            receipt_fn = getattr(db_item, "receipt_filename", None)
            if receipt_fn:
                context["receipt_filenames"].append(receipt_fn)

            strat_id = getattr(db_item, "applied_strategy_id", None)
            if strat_id:
                applied_entry = (
                    self.db.query(guideline_models.AppliedGuidelineStrategy)
                    .filter(guideline_models.AppliedGuidelineStrategy.id == strat_id)
                    .first()
                )
                siblings = (
                    self.db.query(trans_model.Transaction)
                    .filter(trans_model.Transaction.applied_strategy_id == strat_id)
                    .all()
                )
                sib_deltas: Dict[int, float] = {}
                for sib in siblings:
                    sib_deltas[sib.subcategory_id] = round(
                        sib_deltas.get(sib.subcategory_id, 0.0) - float(sib.amount or 0.0), 2
                    )
                validate_no_negative_fund_impact(self.db, sib_deltas)
                for sib in siblings:
                    sib_receipt = getattr(sib, "receipt_filename", None)
                    if sib_receipt and sib_receipt not in context["receipt_filenames"]:
                        context["receipt_filenames"].append(sib_receipt)
                    sib_mob_evt = getattr(sib, "mobile_event_id", None)
                    if sib_mob_evt:
                        context["mobile_event_ids"].append(sib_mob_evt)
                    sub = (
                        self.db.query(cat_model.Subcategory)
                        .filter(cat_model.Subcategory.id == sib.subcategory_id)
                        .first()
                    )
                    if sub and is_emergency_fund_subcategory(sub):
                        self.adjust_emergency_fund_balance(-sib.amount)
                    self.db.delete(sib)

                if applied_entry:
                    restore_sweep_cushion_if_needed(self.db, applied_entry)
                    self.db.delete(applied_entry)
                self.db.commit()
                logger.info(
                    "Estrategia %s y %d transacciones vinculadas eliminadas en cascada por eliminación de transacción %s",
                    strat_id,
                    len(siblings),
                    transaction_id,
                )
                return True, context

            mob_evt = getattr(db_item, "mobile_event_id", None)
            if mob_evt:
                context["mobile_event_ids"].append(mob_evt)

            # Caso A: La fila eliminada es un reembolso vinculado -> restaura el gasto neto original
            if db_item.reimburses_transaction_id is not None:
                parent_tx = (
                    self.db.query(trans_model.Transaction)
                    .filter(trans_model.Transaction.id == db_item.reimburses_transaction_id)
                    .first()
                )
                if is_target_emergency_fund_expense(self.db, parent_tx):
                    self.adjust_emergency_fund_balance(round(float(db_item.amount or 0.0), 2))  # type: ignore[attr-defined]
                self.db.delete(db_item)
                self.db.commit()
                logger.info("Reembolso vinculado con ID %s eliminado exitosamente", transaction_id)
                return True, context

            # Caso B: Transacción ordinaria o gasto original — bloqueo estricto si tiene reembolsos vinculados (Spec 020 Fase 4)
            linked_reimbs = (
                self.db.query(trans_model.Transaction)
                .filter(trans_model.Transaction.reimburses_transaction_id == db_item.id)
                .all()
            )
            if linked_reimbs:
                reimb_sum = round(sum(float(r.amount or 0.0) for r in linked_reimbs), 2)
                raise ValueError(
                    f"No se puede eliminar este gasto porque tiene {len(linked_reimbs)} reembolso(s) "
                    f"vinculado(s) ({reimb_sum:,.2f} €). Elimina primero los reembolsos asociados para "
                    "no distorsionar tus Ingresos Netos."
                )

            net_impact = round(float(db_item.net_amount), 2)
            if net_impact > 0.0:
                validate_no_negative_fund_impact(
                    self.db, {db_item.subcategory_id: -net_impact}
                )

            subcat = (
                self.db.query(cat_model.Subcategory)
                .filter(cat_model.Subcategory.id == db_item.subcategory_id)
                .first()
            )
            if subcat and is_emergency_fund_subcategory(subcat) and net_impact > 0.0:
                logger.info(
                    "Revirtiendo saldo de fondo de emergencia: deduciendo %.2f por eliminación de transacción %s",
                    net_impact,
                    db_item.id,
                )
                self.adjust_emergency_fund_balance(-net_impact)  # type: ignore[attr-defined]

            self.db.delete(db_item)
            self.db.commit()
            logger.info("Transacción con ID %s eliminada exitosamente", transaction_id)
            return True, context
        except Exception as exc:
            self.db.rollback()
            logger.error("Error al eliminar la transacción con ID %s: %s", transaction_id, exc)
            raise

    def set_transaction_reimbursable(
        self,
        transaction_id: int,
        is_reimbursable: bool,
    ) -> Optional[trans_model.Transaction]:
        """Marca o desmarca una transacción de gasto existente como compartida (🤝 Compartido)."""
        db_item = (
            self.db.query(trans_model.Transaction)
            .options(selectinload(trans_model.Transaction.reimbursements))
            .filter(trans_model.Transaction.id == transaction_id)
            .first()
        )
        if not db_item:
            return None

        if db_item.reimburses_transaction_id is not None or db_item.reimburses_mobile_event_id:
            raise ValueError("No se puede marcar un reembolso vinculado como gasto compartido.")

        subcat = (
            self.db.query(cat_model.Subcategory)
            .filter(cat_model.Subcategory.id == db_item.subcategory_id)
            .first()
        )
        if subcat and is_income_category(subcat.category):
            raise ValueError("Solo los gastos pueden marcarse como compartidos.")

        if not is_reimbursable and db_item.reimbursed_amount > 0.0:
            raise ValueError(
                "No puedes desmarcar este gasto como compartido porque ya tiene reembolsos vinculados. "
                "Elimina primero los reembolsos asociados."
            )

        db_item.is_reimbursable = is_reimbursable
        self.db.commit()
        self.db.refresh(db_item)
        return db_item

    def update_transaction(
        self,
        transaction_id: int,
        payload: trans_schema.TransactionUpdate,
    ) -> Optional[trans_model.Transaction]:
        """
        Actualiza de forma atómica una transacción existente (Spec 021 RF-1 / RF-3)
        respetando las guardias SSOT: bloqueo de pautas/conjunta, integridad de reembolsos
        Bizum (Spec 020), guardia anti-negativos en huchas (Spec 018) y sincronización
        diferencial exacta del Fondo de Emergencia.
        """
        db_item = (
            self.db.query(trans_model.Transaction)
            .options(selectinload(trans_model.Transaction.reimbursements))
            .filter(trans_model.Transaction.id == transaction_id)
            .first()
        )
        if not db_item:
            return None

        if getattr(db_item, "applied_strategy_id", None) is not None:
            raise ValueError(
                "No se puede editar una transacción generada automáticamente por una Pauta o Barrido. "
                "Deshaz primero la pauta aplicada."
            )
        if getattr(db_item, "joint_contribution_uuid", None):
            raise ValueError(
                "No se puede editar una transacción vinculada a la Cuenta Conjunta. "
                "Modifícala desde la pestaña Cuenta Conjunta."
            )

        new_date = payload.date if payload.date is not None else db_item.date
        new_subcat_id = (
            payload.subcategory_id if payload.subcategory_id is not None else db_item.subcategory_id
        )
        new_amount = (
            round(float(payload.amount), 2)
            if payload.amount is not None
            else round(float(db_item.amount or 0.0), 2)
        )
        if new_amount <= 0.0:
            raise ValueError("El importe de la transacción debe ser mayor que 0,00 €.")

        old_subcat = (
            self.db.query(cat_model.Subcategory)
            .filter(cat_model.Subcategory.id == db_item.subcategory_id)
            .first()
        )
        new_subcat = (
            old_subcat
            if new_subcat_id == db_item.subcategory_id
            else self.db.query(cat_model.Subcategory)
            .filter(cat_model.Subcategory.id == new_subcat_id)
            .first()
        )
        if not new_subcat:
            raise ValueError(f"La subcategoría con ID {new_subcat_id} no existe.")

        raw_desc = payload.description if payload.description is not None else (db_item.description or "")
        base_tags = payload.tags if payload.tags is not None else list(db_item.tags or [])
        clean_desc, normalized_tags = extract_hashtags_from_description(raw_desc, base_tags)

        old_amount = round(float(db_item.amount or 0.0), 2)
        old_subcat_id = db_item.subcategory_id
        ef_delta = 0.0
        new_is_reimbursable = (
            payload.is_reimbursable
            if payload.is_reimbursable is not None
            else db_item.is_reimbursable
        )

        # Caso A: La transacción editada es un reembolso vinculado a un gasto padre
        if db_item.reimburses_transaction_id is not None:
            if not is_income_category(new_subcat.category):
                raise ValueError(
                    "Un reembolso vinculado debe permanecer en una subcategoría de Ingresos Netos."
                )
            new_is_reimbursable = False
            parent_tx = (
                self.db.query(trans_model.Transaction)
                .filter(trans_model.Transaction.id == db_item.reimburses_transaction_id)
                .first()
            )
            if parent_tx is not None:
                other_reimbs = get_reimbursed_total_for_expense(
                    self.db,
                    parent_tx.id,
                    exclude_reimbursement_id=db_item.id,
                )
                parent_gross = round(float(parent_tx.amount or 0.0), 2)
                if round(other_reimbs + new_amount, 2) > parent_gross:
                    remaining = round(max(0.0, parent_gross - other_reimbs), 2)
                    raise ValueError(
                        f"El importe del reembolso ({new_amount:.2f} €) supera el máximo disponible "
                        f"del gasto original ({remaining:.2f} € sobre {parent_gross:.2f} €)."
                    )
                amount_diff = round(new_amount - old_amount, 2)
                if amount_diff > 0.0 and parent_tx.subcategory_id is not None:
                    validate_no_negative_fund_impact(
                        self.db,
                        {parent_tx.subcategory_id: -amount_diff},
                    )
                if abs(amount_diff) > 0.0 and is_target_emergency_fund_expense(self.db, parent_tx):
                    ef_delta = round(-amount_diff, 2)
        else:
            # Caso B: Transacción ordinaria o gasto compartido
            reimbursed = round(float(db_item.reimbursed_amount or 0.0), 2)
            old_is_income = bool(old_subcat and is_income_category(old_subcat.category))
            new_is_income = is_income_category(new_subcat.category)

            if reimbursed > 0.0:
                if new_is_income:
                    raise ValueError(
                        "No puedes cambiar a Ingresos un gasto que ya tiene reembolsos vinculados."
                    )
                if new_amount < reimbursed:
                    raise ValueError(
                        f"El importe del gasto ({new_amount:.2f} €) no puede ser inferior a los "
                        f"reembolsos ya vinculados ({reimbursed:.2f} €)."
                    )
                if not new_is_reimbursable:
                    raise ValueError(
                        "No puedes desmarcar este gasto como compartido porque ya tiene reembolsos "
                        "vinculados. Elimina primero los reembolsos asociados."
                    )

            if new_is_income:
                new_is_reimbursable = False

            old_net = round(max(0.0, old_amount - reimbursed), 2)
            new_net = round(max(0.0, new_amount - reimbursed), 2)

            fund_deltas: Dict[int, float] = {}
            if not old_is_income and old_subcat_id is not None and old_net > 0.0:
                fund_deltas[old_subcat_id] = round(fund_deltas.get(old_subcat_id, 0.0) - old_net, 2)
            if not new_is_income and new_subcat_id is not None and new_net > 0.0:
                fund_deltas[new_subcat_id] = round(fund_deltas.get(new_subcat_id, 0.0) + new_net, 2)
            if any(delta < 0.0 for delta in fund_deltas.values()):
                validate_no_negative_fund_impact(self.db, fund_deltas)

            old_is_ef = bool(old_subcat and is_emergency_fund_subcategory(old_subcat))
            new_is_ef = is_emergency_fund_subcategory(new_subcat)
            if old_is_ef:
                ef_delta = round(ef_delta - old_net, 2)
            if new_is_ef:
                ef_delta = round(ef_delta + new_net, 2)

        db_item.date = new_date
        db_item.subcategory_id = new_subcat_id
        db_item.amount = new_amount
        db_item.description = clean_desc
        db_item.is_reimbursable = new_is_reimbursable
        db_item.tags = normalized_tags

        self.db.commit()
        self.db.refresh(db_item)

        if abs(ef_delta) > 0.0:
            self.adjust_emergency_fund_balance(ef_delta)  # type: ignore[attr-defined]

        return db_item

    def delete_transaction(self, transaction_id: int) -> bool:
        """Elimina físicamente una transacción contable por su identificador."""
        deleted, _ = self.delete_transaction_with_context(transaction_id)
        return deleted

    # 3. Presupuestos Mensuales
    def get_budgets(self, month: str) -> List[pres_model.MonthlyBudget]:
        """Obtiene los presupuestos efectivos fusionando por subcategoría sobre la plantilla 'BASE'."""
        return get_effective_monthly_budgets(self.db, month)

    def create_budget(
        self,
        budget: Any,
        target_date: Optional[datetime.date] = None,
    ) -> pres_model.MonthlyBudget:
        """Crea o actualiza una asignación presupuestaria individual sincronizando el Fondo de Emergencia si aplica."""
        data = budget.model_dump()
        month_val = str(data.get("month", ""))
        sub_id = int(data.get("subcategory_id", 0))
        amt_val = round(float(data.get("amount", 0.0) or 0.0), 2)
        current_ym = resolve_current_cycle_key(self.db, target_date)

        db_item = (
            self.db.query(pres_model.MonthlyBudget)
            .filter(
                pres_model.MonthlyBudget.month == month_val,
                pres_model.MonthlyBudget.subcategory_id == sub_id,
            )
            .first()
        )
        old_amt = round(float(db_item.amount or 0.0), 2) if db_item else 0.0
        if month_val != "BASE" and month_val <= current_ym:
            delta_check = round(amt_val - old_amt, 2)
            if delta_check < 0.0:
                validate_no_negative_fund_impact(self.db, {sub_id: delta_check})
        if db_item:
            db_item.amount = amt_val
        else:
            db_item = pres_model.MonthlyBudget(month=month_val, subcategory_id=sub_id, amount=amt_val)
            self.db.add(db_item)

        self.db.flush()
        if month_val != "BASE" and month_val <= current_ym:
            subcat = self.db.query(cat_model.Subcategory).filter(cat_model.Subcategory.id == sub_id).first()
            if subcat and is_emergency_fund_subcategory(subcat):
                delta = round(amt_val - old_amt, 2)
                if abs(delta) > 0.0:
                    apply_ef_budget_delta(self.db, delta, target_mes=current_ym)

        self.db.commit()
        self.db.refresh(db_item)
        return db_item

    def save_budgets_bulk(
        self,
        budgets: List[Any],
        mark_custom_full: bool = False,
        propagate_base_diff_to_current: bool = False,
        target_date: Optional[datetime.date] = None,
    ) -> List[pres_model.MonthlyBudget]:
        """
        Guarda o actualiza un lote masivo de presupuestos en una transacción atómica,
        soportando marcado de mes personalizado (CUSTOM_FULL), propagación incremental (diff)
        de BASE al mes actual y sincronización del Fondo de Emergencia en meses <= actual.
        """
        if not budgets:
            return []

        current_ym = resolve_current_cycle_key(self.db, target_date)
        months_set = set()
        parsed_items = []
        for p in budgets:
            if isinstance(p, dict):
                m_val = str(p.get("month") or p.get("mes", ""))
                s_val = int(p.get("subcategory_id") or p.get("subcategoria_id", 0))
                raw_amt = p.get("amount") if p.get("amount") is not None else p.get("cantidad", 0.0)
                a_val = round(float(raw_amt or 0.0), 2)
            else:
                m_val = str(p.month)
                s_val = int(p.subcategory_id)
                a_val = round(float(p.amount or 0.0), 2)
            months_set.add(m_val)
            parsed_items.append((m_val, s_val, a_val))

        months_to_load = set(months_set)
        if propagate_base_diff_to_current and "BASE" in months_set:
            months_to_load.add(current_ym)

        existing_items = (
            self.db.query(pres_model.MonthlyBudget)
            .filter(pres_model.MonthlyBudget.month.in_(months_to_load))
            .all()
        )
        existing_map = {(b.month, b.subcategory_id): b for b in existing_items}
        old_amount_map = {
            (b.month, b.subcategory_id): round(float(b.amount or 0.0), 2)
            for b in existing_items
        }

        propagated_items: List[Tuple[str, int, float]] = []
        if propagate_base_diff_to_current and "BASE" in months_set:
            for m_val, s_val, a_val in parsed_items:
                if m_val != "BASE":
                    continue
                if ("BASE", s_val) in old_amount_map:
                    has_changed = round(a_val, 2) != old_amount_map[("BASE", s_val)]
                else:
                    has_changed = round(a_val, 2) > 0.0
                if has_changed:
                    propagated_items.append((current_ym, s_val, a_val))

        # Guardia anti-negativos antes de mutar presupuestos <= mes actual
        proposed_deltas_by_sub: Dict[int, float] = {}
        planned_map: Dict[Tuple[str, int], float] = {}
        for m_val, s_val, a_val in parsed_items + propagated_items:
            planned_map[(m_val, s_val)] = a_val
        for (m_val, s_val), new_amt in planned_map.items():
            if m_val != "BASE" and m_val <= current_ym:
                old_amt = old_amount_map.get((m_val, s_val), 0.0)
                d_val = round(new_amt - old_amt, 2)
                if d_val != 0.0:
                    proposed_deltas_by_sub[s_val] = round(proposed_deltas_by_sub.get(s_val, 0.0) + d_val, 2)
        validate_no_negative_fund_impact(self.db, proposed_deltas_by_sub)

        result = []
        final_amount_map: Dict[Tuple[str, int], float] = {}
        for m_val, s_val, a_val in parsed_items:
            db_item = existing_map.get((m_val, s_val))
            if db_item:
                db_item.amount = a_val
            else:
                db_item = pres_model.MonthlyBudget(month=m_val, subcategory_id=s_val, amount=a_val)
                self.db.add(db_item)
                existing_map[(m_val, s_val)] = db_item
            final_amount_map[(m_val, s_val)] = a_val
            result.append(db_item)

        for m_val, s_val, a_val in propagated_items:
            if (m_val, s_val) in final_amount_map:
                continue
            db_item = existing_map.get((m_val, s_val))
            if db_item:
                db_item.amount = a_val
            else:
                db_item = pres_model.MonthlyBudget(month=m_val, subcategory_id=s_val, amount=a_val)
                self.db.add(db_item)
                existing_map[(m_val, s_val)] = db_item
            final_amount_map[(m_val, s_val)] = a_val

        if propagated_items:
            init_curr = (
                self.db.query(pres_model.BudgetMonthInitialization)
                .filter(pres_model.BudgetMonthInitialization.month == current_ym)
                .first()
            )
            if init_curr is None:
                self.db.add(
                    pres_model.BudgetMonthInitialization(
                        month=current_ym,
                        source="BASE_DAY1",
                        ef_budget_synced=True,
                    )
                )

        if mark_custom_full:
            concrete_months = sorted({m for m in months_set if m != "BASE"})
            now_utc = datetime.datetime.now(datetime.timezone.utc)
            for m_str in concrete_months:
                init_rec = (
                    self.db.query(pres_model.BudgetMonthInitialization)
                    .filter(pres_model.BudgetMonthInitialization.month == m_str)
                    .first()
                )
                is_active_or_past = m_str <= current_ym
                if init_rec:
                    init_rec.source = "CUSTOM_FULL"
                    init_rec.initialized_at = now_utc
                    init_rec.ef_budget_synced = is_active_or_past
                else:
                    self.db.add(
                        pres_model.BudgetMonthInitialization(
                            month=m_str,
                            source="CUSTOM_FULL",
                            ef_budget_synced=is_active_or_past,
                        )
                    )

        self.db.flush()

        # Sincronizar Fondo de Emergencia ante cambios de presupuesto en meses <= mes en curso
        ef_subcat_ids = {
            s.id
            for s in self.db.query(cat_model.Subcategory).all()
            if is_emergency_fund_subcategory(s)
        }
        ef_delta = 0.0
        for (m_val, s_val), new_amt in final_amount_map.items():
            if m_val != "BASE" and m_val <= current_ym and s_val in ef_subcat_ids:
                old_amt = old_amount_map.get((m_val, s_val), 0.0)
                ef_delta = round(ef_delta + (new_amt - old_amt), 2)

        if abs(ef_delta) > 0.0:
            apply_ef_budget_delta(self.db, ef_delta, target_mes=current_ym)

        self.db.commit()
        for item in result:
            self.db.refresh(item)
        return result

    # 4. Fondo de Emergencia
    def get_or_create_emergency_fund(self) -> fund_model.EmergencyFund:
        """Obtiene la entidad única del fondo de emergencia o la inicializa con valores constitucionales por defecto (3 meses)."""
        fund = self.db.query(fund_model.EmergencyFund).first()
        if not fund:
            fund = fund_model.EmergencyFund(
                current_balance=0.0,
                target_months=3,
                target_amount=0.0,
                is_completed=False,
            )
            self.db.add(fund)
            self.db.commit()
            self.db.refresh(fund)
        return fund

    def update_emergency_fund(
        self,
        target_months: Optional[int] = None,
        current_balance: Optional[float] = None,
    ) -> fund_model.EmergencyFund:
        """Actualiza los parámetros configurables del fondo de emergencia (mínimo 3 meses)."""
        fund = self.get_or_create_emergency_fund()
        if target_months is not None:
            if target_months < 3:
                raise ValueError("El número de meses de cobertura no puede ser inferior a 3 (regla constitucional).")
            fund.target_months = target_months
        if current_balance is not None:
            fund.current_balance = round(max(0.0, float(current_balance)), 2)
        self.db.commit()
        self.db.refresh(fund)
        return fund

    def adjust_emergency_fund_balance(self, delta: float) -> fund_model.EmergencyFund:
        """Ajusta el saldo acumulado del fondo de emergencia garantizando no-negatividad y redondeo a 2 decimales."""
        fund = self.get_or_create_emergency_fund()
        fund.current_balance = round(max(0.0, float(fund.current_balance or 0.0) + float(delta)), 2)
        self.db.commit()
        self.db.refresh(fund)
        return fund
