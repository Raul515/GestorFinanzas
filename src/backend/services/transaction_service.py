"""
Servicio de Aplicación para Transacciones Personales (Spec 017).
Orquesta la eliminación de transacciones personales desacoplando la persistencia
SQLite de los efectos secundarios en disco/sincronización (MobileSyncService / JointSyncService).
"""

import json
import logging
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple, Union

from backend.domain.schemas import joint as joint_schema

logger = logging.getLogger(__name__)

_TAG_ALLOWED_CHARS_RE = re.compile(r"[^a-z0-9áéíóúüñ_-]+")
_MULTI_DASH_RE = re.compile(r"-{2,}")
_INLINE_HASHTAG_RE = re.compile(r"(?<!\S)#([0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ_-]+)")
_MAX_TAGS_PER_TX = 8
_MAX_TAG_LENGTH = 32


def normalize_tags(raw_tags: Optional[Union[str, Iterable[str]]]) -> List[str]:
    """
    Normaliza una colección o cadena de etiquetas (#hashtags) de forma determinista (Spec 021 RF-3):
    minúsculas, prefijo '#', espacios -> '-', máx. 32 chars por etiqueta, sin duplicados y máx. 8 etiquetas.
    """
    if raw_tags is None:
        return []

    tokens: List[str] = []
    if isinstance(raw_tags, str):
        raw_str = raw_tags.strip()
        if not raw_str:
            return []
        if raw_str.startswith("["):
            try:
                parsed = json.loads(raw_str)
                if isinstance(parsed, list):
                    tokens = [str(item) for item in parsed]
                else:
                    tokens = re.split(r"[,\s;]+", raw_str)
            except Exception:
                tokens = re.split(r"[,\s;]+", raw_str)
        else:
            tokens = re.split(r"[,;]+", raw_str)
    else:
        for item in raw_tags:
            if item is None:
                continue
            s_item = str(item).strip()
            if "," in s_item or ";" in s_item:
                tokens.extend(re.split(r"[,;]+", s_item))
            else:
                tokens.append(s_item)

    result: List[str] = []
    seen = set()
    for raw_tok in tokens:
        candidate = raw_tok.strip().lower()
        if not candidate:
            continue
        candidate = candidate.lstrip("#").strip()
        candidate = re.sub(r"\s+", "-", candidate)
        candidate = _TAG_ALLOWED_CHARS_RE.sub("", candidate)
        candidate = _MULTI_DASH_RE.sub("-", candidate).strip("-_")
        if not candidate:
            continue
        candidate = candidate[: _MAX_TAG_LENGTH - 1].rstrip("-_")
        if not candidate:
            continue
        normalized = f"#{candidate}"
        if normalized not in seen:
            seen.add(normalized)
            result.append(normalized)
            if len(result) >= _MAX_TAGS_PER_TX:
                break
    return result


def extract_hashtags_from_description(
    description: Optional[str],
    explicit_tags: Optional[Union[str, Iterable[str]]] = None,
) -> Tuple[str, List[str]]:
    """
    Extrae hashtags embebidos en el concepto (ej. 'Cena Trattoria #viaje-roma') combinándolos
    con las etiquetas explícitas y devolviendo (concepto_limpio, lista_etiquetas_normalizadas).
    """
    raw_desc = str(description or "").strip()
    inline_found = _INLINE_HASHTAG_RE.findall(raw_desc) if raw_desc else []

    combined_inputs: List[str] = []
    if explicit_tags is not None:
        combined_inputs.extend(normalize_tags(explicit_tags))
    combined_inputs.extend(inline_found)
    final_tags = normalize_tags(combined_inputs)

    if not inline_found:
        return raw_desc, final_tags

    cleaned_desc = _INLINE_HASHTAG_RE.sub("", raw_desc)
    cleaned_desc = re.sub(r"\s{2,}", " ", cleaned_desc).strip(" -–—·,;")
    if not cleaned_desc:
        cleaned_desc = raw_desc
    return cleaned_desc, final_tags


def delete_personal_transaction(repo: Any, transaction_id: int) -> bool:
    """
    Elimina una transacción personal en base de datos y propaga los efectos secundarios:
    - Deltas Syncthing si estaba vinculada a una aportación conjunta.
    - Borrado físico de comprobantes y registro de tombstones móviles si aplica.
    """
    if hasattr(repo, "delete_transaction_with_context"):
        deleted, context = repo.delete_transaction_with_context(transaction_id)
    else:
        deleted = bool(repo.delete_transaction(transaction_id))
        context = {}

    if not deleted:
        return False

    del_info: Dict[str, Any] = context.get("joint_del_info") or {}
    if del_info and del_info.get("uuid"):
        try:
            from backend.services.joint_sync_service import JointSyncService

            sync_svc = JointSyncService()
            sync_svc.emit_event(
                entity_type=joint_schema.SyncEntityType.CONTRIBUTION,
                action=joint_schema.SyncAction.DELETE,
                payload={
                    "uuid": del_info["uuid"],
                    "month": del_info["month"],
                    "contributor_profile": del_info["contributor_profile"],
                },
                origin_device_id=sync_svc.local_device_id,
            )
            for f_data in (del_info.get("reverted_funds") or {}).values():
                sync_svc.emit_event(
                    entity_type=joint_schema.SyncEntityType.SINKING_FUND,
                    action=joint_schema.SyncAction.UPSERT,
                    payload=f_data,
                    origin_device_id=sync_svc.local_device_id,
                )
        except Exception as sync_exc:
            logger.warning("No se pudo emitir tombstone conjunto tras eliminar transacción %s: %s", transaction_id, sync_exc)

    receipt_filenames = context.get("receipt_filenames") or []
    mobile_event_ids = context.get("mobile_event_ids") or []
    if receipt_filenames or mobile_event_ids:
        try:
            from backend.services.mobile_sync_service import MobileSyncService

            mob_svc = MobileSyncService()
            for r_fn in receipt_filenames:
                mob_svc.delete_receipt_file(r_fn)
            for evt_id in mobile_event_ids:
                mob_svc.record_deleted_event_id(evt_id)
        except Exception as mob_exc:
            logger.warning("No se pudo limpiar sincronización móvil tras eliminar transacción %s: %s", transaction_id, mob_exc)

    return True
