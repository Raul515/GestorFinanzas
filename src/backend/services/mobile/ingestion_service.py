"""Ingesta idempotente, catálogo móvil, tombstones y procesamiento de buzones en disco."""

from collections import Counter
from datetime import date, datetime, timedelta, timezone
import json
import logging
from pathlib import Path
from typing import Callable, Optional, Set, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from backend.domain.constants import (
    classify_category_block,
    is_emergency_fund_subcategory,
    is_income_category as is_income_cat_canonical,
)
from backend.domain.models.categories import Category, Subcategory
from backend.domain.models.transactions import Transaction
from backend.domain.schemas.mobile import (
    MobileCatalogResponse,
    MobileCatalogSubcategory,
    MobileCycleRuleItem,
    MobilePersonalFundsSyncRequest,
    MobilePersonalFundsSyncResponse,
    MobileSyncRequest,
    MobileSyncResponse,
    MobileSyncStatusResponse,
    MobileTransactionPayload,
    MobileTransactionUpdatePayload,
)
from backend.domain.schemas.transactions import TransactionUpdate
from backend.services.financial_cycle_service import (
    get_active_cycle_start_day,
    get_cycle_rules_orm,
)
from backend.services.reimbursement_service import (
    is_target_emergency_fund_expense,
    validate_and_resolve_reimbursement_target,
)
from backend.services.safety_guard import apply_ef_budget_delta
from backend.services.transaction_service import extract_hashtags_from_description
from backend.services.sync_storage import (
    archive_processed_file,
    get_or_create_device_id,
    is_sync_event_file,
    quarantine_error_file,
)
from backend.utils.files import atomic_write_json

logger = logging.getLogger(__name__)


def get_deleted_event_ids(deleted_events_file: Path) -> Set[str]:
    """Retorna el conjunto de UUIDs de eventos móviles eliminados (tombstones)."""
    if not deleted_events_file.exists():
        return set()
    try:
        with open(deleted_events_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            return set(data) if isinstance(data, list) else set()
    except Exception as exc:
        logger.warning("Error leyendo deleted_event_ids.json: %s", exc)
        return set()


def record_deleted_event_id(deleted_events_file: Path, event_id: str) -> None:
    """Registra un UUID de evento móvil en el archivo persistente de eliminados (tombstones)."""
    if not event_id or not event_id.strip():
        return
    cleaned = event_id.strip()
    deleted_set = get_deleted_event_ids(deleted_events_file)
    if cleaned in deleted_set:
        return
    deleted_set.add(cleaned)
    try:
        atomic_write_json(deleted_events_file, sorted(list(deleted_set)))
        logger.info("UUID móvil registrado como eliminado (tombstone): %s", cleaned)
    except Exception as exc:
        logger.error("Error registrando tombstone en deleted_event_ids.json: %s", exc)


def create_or_get_subcategory(
    db: Session,
    name: str,
    category_name: Optional[str] = None,
    category_id: Optional[int] = None,
    on_created_export: Optional[Callable[[Session], Path]] = None,
) -> Tuple[Subcategory, bool]:
    """Crea de forma idempotente una nueva subcategoría o retorna la existente."""
    clean_name = name.strip()
    existing = (
        db.query(Subcategory)
        .filter(
            func.lower(Subcategory.name) == clean_name.lower(),
            Subcategory.is_archived.is_(False),
        )
        .first()
    )
    if existing:
        return existing, False

    target_cat = None
    if category_id:
        target_cat = db.query(Category).filter(Category.id == category_id).first()

    if not target_cat and category_name:
        all_cats = db.query(Category).all()
        block = classify_category_block(category_name)
        if block is not None:
            target_cat = next((c for c in all_cats if classify_category_block(c) == block), None)
        if not target_cat:
            c_name_lower = category_name.strip().lower()
            target_cat = (
                db.query(Category)
                .filter(func.lower(Category.name).like(f"%{c_name_lower}%"))
                .first()
            )

    if not target_cat:
        target_cat = db.query(Category).filter(func.lower(Category.name).like("%deseo%")).first()
        if not target_cat:
            target_cat = db.query(Category).first()

    if not target_cat:
        raise ValueError("No se puede crear subcategoría porque no existen categorías en la base de datos")

    new_subcat = Subcategory(name=clean_name, category_id=target_cat.id)
    db.add(new_subcat)
    db.commit()
    db.refresh(new_subcat)
    logger.info("Subcategoría creada al vuelo desde el móvil: '%s' (Categoría: %s)", clean_name, target_cat.name)

    if on_created_export:
        try:
            on_created_export(db)
        except Exception:
            pass

    return new_subcat, True


def get_mobile_catalog(db: Session, local_device_id: Optional[str] = None) -> MobileCatalogResponse:
    """Genera el catálogo de categorías, subcategorías y conceptos frecuentes para móvil."""
    device_id = local_device_id or get_or_create_device_id()
    now_utc = datetime.now(timezone.utc).isoformat()

    subcats = (
        db.query(Subcategory)
        .options(joinedload(Subcategory.category))
        .join(Category)
        .filter(Subcategory.is_archived.is_(False))
        .order_by(Category.id, Subcategory.name)
        .all()
    )

    cutoff_date = date.today() - timedelta(days=90)
    top_subcat_rows = (
        db.query(Transaction.subcategory_id, func.count(Transaction.id).label("freq"))
        .filter(Transaction.date >= cutoff_date, Transaction.subcategory_id.isnot(None))
        .group_by(Transaction.subcategory_id)
        .order_by(func.count(Transaction.id).desc())
        .limit(6)
        .all()
    )
    top_subcat_ids = {row[0] for row in top_subcat_rows if row[0] is not None}

    if not top_subcat_ids:
        common_keywords = {
            "café", "cafe", "supermercado", "comida", "restaurante",
            "gasolina", "farmacia", "ocio", "bizum", "nómina", "nomina",
        }
        for s in subcats:
            if any(kw in s.name.lower() for kw in common_keywords) and len(top_subcat_ids) < 6:
                top_subcat_ids.add(s.id)

    personal_subcategories = []
    for s in subcats:
        cat_name = s.category.name if s.category else "General"
        cat_type = "income" if is_income_cat_canonical(s.category) else "expense"
        personal_subcategories.append(
            MobileCatalogSubcategory(
                id=s.id,
                name=s.name,
                category_id=s.category_id,
                category_name=cat_name,
                category_type=cat_type,
                is_frequent=(s.id in top_subcat_ids),
            )
        )

    personal_subcategories.sort(key=lambda s: (not s.is_frequent, s.category_id, s.name.lower()))

    top_concept_rows = (
        db.query(func.trim(Transaction.description).label("concept"), func.count(Transaction.id).label("freq"))
        .filter(
            Transaction.date >= cutoff_date,
            Transaction.description.isnot(None),
            func.trim(Transaction.description) != "",
            ~func.trim(Transaction.description).ilike("[Pauta%"),
            ~func.trim(Transaction.description).ilike("Reembolso Bizum -%"),
        )
        .group_by(func.trim(Transaction.description))
        .order_by(func.count(Transaction.id).desc())
        .limit(15)
        .all()
    )
    frequent_concepts = [row[0] for row in top_concept_rows if row[0]]

    # Etiquetas más frecuentes en los últimos 12 meses (Spec 021 RF-3)
    tag_cutoff = date.today() - timedelta(days=365)
    tagged_txs = (
        db.query(Transaction)
        .filter(
            Transaction.date >= tag_cutoff,
            Transaction.tags_raw.isnot(None),
        )
        .all()
    )
    tag_counter: Counter[str] = Counter()
    for t_row in tagged_txs:
        for tg in t_row.tags:
            tag_counter[tg] += 1
    frequent_tags = [tg for tg, _ in tag_counter.most_common(20)]

    return MobileCatalogResponse(
        device_id=device_id,
        last_updated_utc=now_utc,
        personal_subcategories=personal_subcategories,
        frequent_concepts=frequent_concepts,
        frequent_tags=frequent_tags,
        cycle_start_day=get_active_cycle_start_day(db),
        cycle_rules=[
            MobileCycleRuleItem(
                effective_from_month=r.effective_from_month,
                cycle_start_day=r.cycle_start_day,
                effective_start_date=r.effective_start_date.isoformat(),
            )
            for r in get_cycle_rules_orm(db)
        ],
    )


def process_mobile_sync(
    db: Session,
    request: MobileSyncRequest,
    deleted_events_file: Path,
    save_receipt_cb: Callable[[str, str], Optional[str]],
    on_created_export: Optional[Callable[[Session], Path]] = None,
) -> MobileSyncResponse:
    """Procesa de forma atómica e idempotente un lote de transacciones móviles personales."""
    now_utc = datetime.now(timezone.utc).isoformat()
    if not request.transactions:
        return MobileSyncResponse(
            success=True,
            processed_count=0,
            ignored_duplicates_count=0,
            server_timestamp_utc=now_utc,
        )

    processed_count = 0
    ignored_duplicates_count = 0
    deleted_ids = get_deleted_event_ids(deleted_events_file)

    all_subcats = db.query(Subcategory).options(joinedload(Subcategory.category)).all()
    subcat_by_id = {s.id: s for s in all_subcats}
    subcat_by_name = {s.name.strip().lower(): s for s in all_subcats}

    # Ordenar de forma estable para procesar gastos originales antes que reembolsos del mismo lote offline
    ordered_items = sorted(
        request.transactions,
        key=lambda it: 1
        if (
            getattr(it, "reimburses_transaction_id", None) is not None
            or bool((getattr(it, "reimburses_mobile_event_id", None) or "").strip())
        )
        else 0,
    )

    try:
        for item in ordered_items:
            if item.event_id and item.event_id in deleted_ids:
                logger.info("Ignorando transacción móvil %s porque fue eliminada previamente (tombstone)", item.event_id)
                ignored_duplicates_count += 1
                continue

            if item.event_id:
                existing = (
                    db.query(Transaction)
                    .filter(Transaction.mobile_event_id == item.event_id)
                    .first()
                )
                if existing:
                    ignored_duplicates_count += 1
                    continue

            candidate_subcat_id = item.subcategory_id
            if candidate_subcat_id not in subcat_by_id and item.subcategory_name:
                matched = subcat_by_name.get(item.subcategory_name.strip().lower())
                if matched:
                    candidate_subcat_id = matched.id

            clean_desc = item.description.strip()
            exact_match = (
                db.query(Transaction)
                .filter(
                    Transaction.date == item.date,
                    Transaction.subcategory_id == candidate_subcat_id,
                    func.abs(Transaction.amount - item.amount) < 0.001,
                    Transaction.description == clean_desc,
                )
                .first()
            )
            if exact_match and exact_match.mobile_event_id == item.event_id:
                ignored_duplicates_count += 1
                continue

            eff_subcat = subcat_by_id.get(candidate_subcat_id) if candidate_subcat_id is not None else None
            if not eff_subcat and item.subcategory_name:
                eff_subcat = subcat_by_name.get(item.subcategory_name.strip().lower())

            if not eff_subcat and item.subcategory_name:
                is_income = (getattr(item, "type", None) or "").upper() == "INCOME"
                fallback_cat = "Ingresos Netos" if is_income else "Deseos (30%)"
                eff_subcat, _ = create_or_get_subcategory(
                    db,
                    item.subcategory_name,
                    category_name=fallback_cat,
                    on_created_export=on_created_export,
                )
                subcat_by_id[eff_subcat.id] = eff_subcat
                subcat_by_name[eff_subcat.name.strip().lower()] = eff_subcat

            if not eff_subcat:
                eff_subcat = all_subcats[0] if all_subcats else None
                if not eff_subcat:
                    logger.error("No existen subcategorías en la base de datos para asignar el gasto móvil")
                    continue

            saved_receipt_filename = None
            if getattr(item, "receipt_base64", None):
                saved_receipt_filename = save_receipt_cb(item.event_id, item.receipt_base64)
            elif getattr(item, "receipt_filename", None):
                saved_receipt_filename = item.receipt_filename

            amt_rounded = round(float(item.amount), 2)
            target_expense, clean_reimb_mob_evt = validate_and_resolve_reimbursement_target(
                db,
                reimbursement_amount=amt_rounded,
                reimburses_transaction_id=getattr(item, "reimburses_transaction_id", None),
                reimburses_mobile_event_id=getattr(item, "reimburses_mobile_event_id", None),
            )

            is_reimbursable_flag = getattr(item, "is_reimbursable", False)
            if target_expense is not None or is_income_cat_canonical(eff_subcat.category):
                is_reimbursable_flag = False

            clean_desc, normalized_tags = extract_hashtags_from_description(
                clean_desc,
                getattr(item, "tags", None),
            )
            if not clean_desc:
                clean_desc = eff_subcat.name

            new_tx = Transaction(
                date=item.date,
                subcategory_id=eff_subcat.id,
                amount=amt_rounded,
                description=clean_desc,
                mobile_event_id=item.event_id,
                receipt_filename=saved_receipt_filename,
                is_reimbursable=is_reimbursable_flag,
                reimburses_transaction_id=target_expense.id if target_expense is not None else None,
                reimburses_mobile_event_id=clean_reimb_mob_evt if target_expense is not None else None,
                tags=normalized_tags,
            )
            db.add(new_tx)
            db.flush()

            if target_expense is not None:
                if is_target_emergency_fund_expense(db, target_expense):
                    apply_ef_budget_delta(db, -amt_rounded)
            elif is_emergency_fund_subcategory(eff_subcat):
                apply_ef_budget_delta(db, amt_rounded)

            processed_count += 1

        db.commit()
        logger.info(
            "Sincronización móvil completada con éxito: %d procesados, %d duplicados ignorados",
            processed_count,
            ignored_duplicates_count,
        )
    except Exception as exc:
        db.rollback()
        logger.error("Error crítico durante la ingesta de transacciones móviles: %s", exc)
        raise

    return MobileSyncResponse(
        success=True,
        processed_count=processed_count,
        ignored_duplicates_count=ignored_duplicates_count,
        server_timestamp_utc=now_utc,
    )


def process_mobile_inbox_folder(
    db: Session,
    inbox_dir: Path,
    processed_dir: Path,
    error_dir: Path,
    sync_cb: Callable[[Session, MobileSyncRequest], MobileSyncResponse],
    fund_sync_cb: Optional[Callable[[Session, MobilePersonalFundsSyncRequest], MobilePersonalFundsSyncResponse]] = None,
) -> int:
    """Escanea sync/mobile/inbox/ para procesar archivos delta JSON depositados en disco."""
    total_processed = 0
    if not inbox_dir.exists():
        return 0

    for file_path in sorted(inbox_dir.iterdir()):
        if not is_sync_event_file(file_path, require_json=True):
            continue

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                raw_data = json.load(f)

            if isinstance(raw_data, dict):
                if "transactions" in raw_data or "fund_movements" in raw_data:
                    if raw_data.get("transactions"):
                        sync_req = MobileSyncRequest.model_validate(raw_data)
                        res = sync_cb(db, sync_req)
                        total_processed += res.processed_count
                    if raw_data.get("fund_movements") and fund_sync_cb is not None:
                        fund_req = MobilePersonalFundsSyncRequest(
                            device_id=str(raw_data.get("device_id") or "syncthing-file"),
                            movements=raw_data["fund_movements"],
                        )
                        fund_res = fund_sync_cb(db, fund_req)
                        total_processed += fund_res.processed_count
                else:
                    tx_payload = MobileTransactionPayload.model_validate(raw_data)
                    sync_req = MobileSyncRequest(device_id="syncthing-file", transactions=[tx_payload])
                    res = sync_cb(db, sync_req)
                    total_processed += res.processed_count
            elif isinstance(raw_data, list):
                txs = [MobileTransactionPayload.model_validate(item) for item in raw_data]
                sync_req = MobileSyncRequest(device_id="syncthing-file", transactions=txs)
                res = sync_cb(db, sync_req)
                total_processed += res.processed_count
            else:
                raise ValueError(f"Formato JSON desconocido en {file_path.name}")

            archive_processed_file(file_path, processed_dir)
            logger.info("Fichero móvil delta procesado y archivado: %s", file_path.name)
        except Exception as exc:
            logger.error("Error procesando fichero delta móvil %s: %s", file_path.name, exc)
            quarantine_error_file(file_path, error_dir)

    return total_processed


def export_catalog_file(db: Session, catalog_dir: Path, local_device_id: Optional[str] = None) -> Path:
    """Genera y deposita de forma atómica el archivo mobile_catalog.json en sync/mobile/catalog/."""
    catalog = get_mobile_catalog(db, local_device_id=local_device_id)
    final_path = catalog_dir / "mobile_catalog.json"
    atomic_write_json(final_path, catalog.model_dump())
    logger.info("Catálogo móvil exportado atómicamente a: %s", final_path.name)
    return final_path


def get_sync_status(db: Session, inbox_dir: Path, authenticated: bool = False) -> MobileSyncStatusResponse:
    """Obtiene el estado de salud y métricas de sincronización móvil sin filtrar el token secreto."""
    today = date.today()
    today_count = (
        db.query(func.count(Transaction.id))
        .filter(Transaction.date == today)
        .scalar()
        or 0
    )

    pending_files = 0
    if inbox_dir.exists():
        pending_files = len([
            f for f in inbox_dir.iterdir()
            if is_sync_event_file(f, require_json=True)
        ])

    return MobileSyncStatusResponse(
        server_online=True,
        server_time_utc=datetime.now(timezone.utc).isoformat(),
        today_transactions_count=int(today_count),
        pending_inbox_files=pending_files,
        pairing_token=None,
        authenticated=authenticated,
    )


def delete_mobile_transaction(
    db: Session,
    identifier: str,
    deleted_events_file: Path,
    delete_receipt_cb: Callable[[Optional[str]], bool],
) -> Optional[int]:
    """Elimina una transacción identificada por ID o mobile_event_id y limpia su comprobante."""
    clean_id = identifier.strip()
    tx = None
    if clean_id.isdigit():
        tx = db.query(Transaction).filter(Transaction.id == int(clean_id)).first()

    if not tx:
        tx = db.query(Transaction).filter(Transaction.mobile_event_id == clean_id).first()

    if not tx:
        logger.warning("No se encontró transacción para eliminar con identificador: %s", clean_id)
        return None

    tx_id = tx.id
    tx_mob_id = getattr(tx, "mobile_event_id", None)
    receipt_to_delete = getattr(tx, "receipt_filename", None)
    from backend.database.componentes.sqlite_crud import SQLiteRepository

    repo = SQLiteRepository(db)
    success = repo.delete_transaction(tx_id)
    if success:
        if tx_mob_id:
            record_deleted_event_id(deleted_events_file, tx_mob_id)
        if receipt_to_delete:
            delete_receipt_cb(receipt_to_delete)
        logger.info("Transacción móvil eliminada con éxito (ID: %s, event_id: %s)", tx_id, tx_mob_id)
        return tx_id
    return None


def set_mobile_transaction_reimbursable(
    db: Session,
    identifier: str,
    is_reimbursable: bool,
) -> Optional[Transaction]:
    """Activa o desactiva la marca de gasto compartido de una transacción por ID numérico o mobile_event_id."""
    clean_id = (identifier or "").strip()
    if not clean_id:
        return None
    tx = None
    if clean_id.isdigit():
        tx = db.query(Transaction).filter(Transaction.id == int(clean_id)).first()
    if not tx:
        tx = db.query(Transaction).filter(Transaction.mobile_event_id == clean_id).first()
    if not tx:
        return None

    from backend.database.componentes.sqlite_crud import SQLiteRepository

    repo = SQLiteRepository(db)
    return repo.set_transaction_reimbursable(tx.id, is_reimbursable)


def update_mobile_transaction(
    db: Session,
    identifier: str,
    payload: MobileTransactionUpdatePayload,
    save_receipt_cb: Callable[[str, str], Optional[str]],
    delete_receipt_cb: Callable[[Optional[str]], bool],
    on_created_export: Optional[Callable[[Session], Path]] = None,
) -> Optional[Transaction]:
    """Edita una transacción existente por ID numérico o mobile_event_id reutilizando el motor SSOT."""
    clean_id = (identifier or "").strip()
    if not clean_id:
        return None
    tx = None
    if clean_id.isdigit():
        tx = db.query(Transaction).filter(Transaction.id == int(clean_id)).first()
    if not tx:
        tx = db.query(Transaction).filter(Transaction.mobile_event_id == clean_id).first()
    if not tx:
        return None

    resolved_subcat_id = payload.subcategory_id
    if resolved_subcat_id is not None and resolved_subcat_id <= 0 and payload.subcategory_name:
        is_inc = (payload.type or "").upper() == "INCOME"
        fallback_cat = "Ingresos Netos" if is_inc else "Deseos (30%)"
        eff_sub, _ = create_or_get_subcategory(
            db,
            payload.subcategory_name,
            category_name=fallback_cat,
            on_created_export=on_created_export,
        )
        resolved_subcat_id = eff_sub.id
    elif resolved_subcat_id is None and payload.subcategory_name:
        matched = (
            db.query(Subcategory)
            .filter(func.lower(Subcategory.name) == payload.subcategory_name.strip().lower())
            .first()
        )
        if matched:
            resolved_subcat_id = matched.id

    update_fields: dict = {}
    if payload.date is not None:
        update_fields["date"] = payload.date
    if payload.amount is not None:
        update_fields["amount"] = payload.amount
    if payload.description is not None:
        update_fields["description"] = payload.description
    if resolved_subcat_id is not None:
        update_fields["subcategory_id"] = resolved_subcat_id
    if payload.is_reimbursable is not None:
        update_fields["is_reimbursable"] = payload.is_reimbursable
    if payload.tags is not None:
        update_fields["tags"] = payload.tags

    from backend.database.componentes.sqlite_crud import SQLiteRepository

    repo = SQLiteRepository(db)
    old_receipt = tx.receipt_filename
    updated = repo.update_transaction(tx.id, TransactionUpdate(**update_fields))
    if not updated:
        return None

    # Gestión opcional del ticket fotográfico tras pasar todas las guardias contables
    receipt_changed = False
    if payload.remove_receipt and old_receipt:
        delete_receipt_cb(old_receipt)
        updated.receipt_filename = None
        receipt_changed = True
    elif payload.receipt_base64:
        evt_key = updated.mobile_event_id or f"tx-{updated.id}"
        saved_fn = save_receipt_cb(evt_key, payload.receipt_base64)
        if saved_fn:
            if old_receipt and old_receipt != saved_fn:
                delete_receipt_cb(old_receipt)
            updated.receipt_filename = saved_fn
            receipt_changed = True

    if receipt_changed:
        db.commit()
        db.refresh(updated)

    return updated
