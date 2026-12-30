"""
Router REST para el Companion Móvil Quick-Capture (Spec 016).
Expone endpoints fuertemente tipados bajo /api/mobile para catálogo,
sincronización de transacciones e informes de estado.
"""

import ipaddress
import logging
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.database.componentes.sqlite_db import get_db
from backend.domain.schemas.mobile import (
    MobileAdminPairingTokenResponse,
    MobileBudgetUpdate,
    MobileCatalogResponse,
    MobileMonthlyGuidelinesResponse,
    MobileMonthlySummaryResponse,
    MobilePersonalFundsSyncRequest,
    MobilePersonalFundsSyncResponse,
    MobilePinGenerateResponse,
    MobilePinPairRequest,
    MobilePinPairResponse,
    MobileSubcategoryCreate,
    MobileSubcategoryResponse,
    MobileSyncRequest,
    MobileSyncResponse,
    MobileSyncStatusResponse,
    MobileTransactionUpdatePayload,
    MobileVersionResponse,
    MobileHistoricalTransactionItem,
    MobileSearchResponse,
    MobileReceiptUploadResponse,
)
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
from backend.domain.schemas.guidelines import (
    CompensateDeficitRequest,
    CompensateDeficitResponse,
    StrategyApplyRequest,
    StrategyApplyResponse,
    StrategyRevertRequest,
    StrategyRevertResponse,
    SweepRequest,
    SweepResponse,
)
from backend.domain.schemas.personal_funds import (
    PersonalFundConfigUpdate,
    PersonalFundCreateRequest,
    PersonalFundDeleteResponse,
    PersonalFundsOverviewResponse,
    PersonalFundSummaryItem,
)
from backend.domain.schemas.transactions import TransactionReimbursableUpdate
from backend.services import (
    financial_cycle_service,
    fixed_commitment_service,
    guidelines_application_service,
    personal_funds_service,
)
from backend.services.mobile import guidelines_mobile_service
from backend.services.mobile_sync_service import MobileSyncService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/mobile", tags=["mobile"])


def get_sync_service() -> MobileSyncService:
    return MobileSyncService()


def verify_mobile_token(
    x_mobile_pairing_token: Optional[str] = Header(None, alias="X-Mobile-Pairing-Token"),
    token: Optional[str] = Query(None),
    service: MobileSyncService = Depends(get_sync_service),
) -> str:
    """Verifica que la petición contenga el token secreto de emparejamiento maestro."""
    provided_token = x_mobile_pairing_token or token
    if not service.validate_pairing_token(provided_token):
        logger.warning("Intento de acceso móvil no autorizado o con token no coincidente")
        raise HTTPException(
            status_code=403,
            detail="Token de emparejamiento móvil no válido o ausente (Dispositivo no vinculado)",
        )
    return provided_token or ""


@router.get("/catalog", response_model=MobileCatalogResponse)
def get_catalog(
    db: Session = Depends(get_db),
    service: MobileSyncService = Depends(get_sync_service),
    _auth: str = Depends(verify_mobile_token),
) -> MobileCatalogResponse:
    """Retorna el catálogo completo con categorías, subcategorías frecuentes y sugerencias para el móvil."""
    return service.get_mobile_catalog(db)


@router.post("/sync", response_model=MobileSyncResponse)
def sync_transactions(
    request: MobileSyncRequest,
    db: Session = Depends(get_db),
    service: MobileSyncService = Depends(get_sync_service),
    _auth: str = Depends(verify_mobile_token),
) -> MobileSyncResponse:
    """Ingesta de forma atómica e idempotente un lote de transacciones personales enviadas desde el móvil."""
    try:
        return service.process_mobile_sync(db, request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/transactions/{identifier}", response_model=MobileHistoricalTransactionItem)
def update_mobile_transaction(
    identifier: str,
    payload: MobileTransactionUpdatePayload,
    db: Session = Depends(get_db),
    service: MobileSyncService = Depends(get_sync_service),
    _auth: str = Depends(verify_mobile_token),
) -> MobileHistoricalTransactionItem:
    """Edita una transacción existente por ID o mobile_event_id aplicando guardias SSOT (Spec 021)."""
    try:
        updated = service.update_mobile_transaction(db, identifier, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(
            status_code=404,
            detail=f"No se encontró la transacción con identificador '{identifier}'.",
        )
    return updated


@router.patch("/transactions/{identifier}/reimbursable", response_model=MobileHistoricalTransactionItem)
def update_mobile_transaction_reimbursable(
    identifier: str,
    payload: TransactionReimbursableUpdate,
    db: Session = Depends(get_db),
    service: MobileSyncService = Depends(get_sync_service),
    _auth: str = Depends(verify_mobile_token),
) -> MobileHistoricalTransactionItem:
    """Marca o desmarca una transacción de gasto existente como compartida (🤝 Compartido) desde el móvil."""
    try:
        updated = service.set_mobile_transaction_reimbursable(db, identifier, payload.is_reimbursable)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(
            status_code=404,
            detail=f"No se encontró la transacción con identificador '{identifier}'.",
        )
    return updated


@router.delete("/transactions/{identifier}", response_model=Dict[str, Any])
@router.delete("/transaction/{identifier}", response_model=Dict[str, Any])
def delete_transaction(
    identifier: str,
    db: Session = Depends(get_db),
    service: MobileSyncService = Depends(get_sync_service),
    _auth: str = Depends(verify_mobile_token),
) -> Dict[str, Any]:
    """Elimina de forma segura una transacción móvil identificada por ID numérico o mobile_event_id."""
    try:
        deleted_id = service.delete_mobile_transaction(db, identifier)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not deleted_id:
        raise HTTPException(
            status_code=404,
            detail=f"No se encontró la transacción con identificador '{identifier}' para eliminar.",
        )
    return {"success": True, "deleted_id": deleted_id, "identifier": identifier}


@router.get("/transactions/search", response_model=MobileSearchResponse)
def search_transactions(
    q: str = Query(..., min_length=1, description="Texto a buscar en conceptos o subcategorías"),
    limit: int = Query(50, ge=1, le=200, description="Máximo número de resultados"),
    db: Session = Depends(get_db),
    service: MobileSyncService = Depends(get_sync_service),
    _auth: str = Depends(verify_mobile_token),
) -> MobileSearchResponse:
    """Buscador instantáneo de transacciones históricas en SQLite para el teléfono."""
    return service.search_transactions(db, query_text=q, limit=limit)


@router.get("/transactions/history-cache", response_model=List[MobileHistoricalTransactionItem])
def get_history_cache(
    months: int = Query(12, ge=1, le=60, description="Meses hacia atrás a sincronizar"),
    db: Session = Depends(get_db),
    service: MobileSyncService = Depends(get_sync_service),
    _auth: str = Depends(verify_mobile_token),
) -> List[MobileHistoricalTransactionItem]:
    """Retorna un paquete compacto de transacciones de los últimos N meses para la caché offline del móvil."""
    return service.get_historical_cache(db, months=months)




@router.post("/subcategory", response_model=MobileSubcategoryResponse)
def create_subcategory(
    payload: MobileSubcategoryCreate,
    db: Session = Depends(get_db),
    service: MobileSyncService = Depends(get_sync_service),
    _auth: str = Depends(verify_mobile_token),
) -> MobileSubcategoryResponse:
    """Crea una nueva subcategoría sobre la marcha desde el cliente móvil."""
    subcat, is_new = service.create_or_get_subcategory(
        db, payload.name, payload.category_name, payload.category_id
    )
    cat_name = (subcat.category.name if subcat.category else payload.category_name) or "Deseos (30%)"
    return MobileSubcategoryResponse(
        id=subcat.id,
        name=subcat.name,
        category_id=subcat.category_id,
        category_name=cat_name,
        is_new=is_new,
    )


@router.get("/summary", response_model=MobileMonthlySummaryResponse)
def get_monthly_summary(
    month: Optional[str] = Query(None, description="Mes en formato YYYY-MM"),
    db: Session = Depends(get_db),
    service: MobileSyncService = Depends(get_sync_service),
    _auth: str = Depends(verify_mobile_token),
) -> MobileMonthlySummaryResponse:
    """Retorna el resumen presupuestario 50/30/20 y fondo de emergencia del mes para 'Mi Mes'."""
    return service.get_mobile_monthly_summary(db, month)


@router.post("/budget", response_model=Dict[str, Any])
def update_budget(
    payload: MobileBudgetUpdate,
    db: Session = Depends(get_db),
    service: MobileSyncService = Depends(get_sync_service),
    _auth: str = Depends(verify_mobile_token),
) -> Dict[str, Any]:
    """Ajusta la asignación presupuestaria de una subcategoría para un mes determinado."""
    success = service.update_mobile_budget(db, payload)
    return {"success": success}


@router.get("/status", response_model=MobileSyncStatusResponse)
def get_status(
    db: Session = Depends(get_db),
    x_mobile_pairing_token: Optional[str] = Header(None, alias="X-Mobile-Pairing-Token"),
    token: Optional[str] = Query(None),
    service: MobileSyncService = Depends(get_sync_service),
) -> MobileSyncStatusResponse:
    """
    Verifica la conectividad y métricas de sincronización para clientes móviles.
    Indica si la sesión o cabecera actual está autenticada sin filtrar el token maestro (SEC-01).
    """
    provided_token = x_mobile_pairing_token or token
    is_authenticated = bool(provided_token and service.validate_pairing_token(provided_token))
    return service.get_sync_status(db, authenticated=is_authenticated)


_PROXY_FORWARDING_HEADERS = (
    "x-forwarded-for",
    "forwarded",
    "x-real-ip",
    "tailscale-user-login",
    "tailscale-user-name",
)


def _verify_admin_network_access(request: Request, endpoint_name: str) -> None:
    """Verifica que la petición administrativa provenga de loopback o red interna directa sin proxy (SEC-01)."""
    # Si la petición trae cabeceras de proxy inverso (ej. Tailscale Serve, Caddy, Nginx),
    # proviene de un cliente externo reenviado y debe ser rechazada aunque el socket llegue por 127.0.0.1 o bridge Docker.
    try:
        req_headers = request.headers
    except (KeyError, AttributeError):
        req_headers = {}
    for hdr in _PROXY_FORWARDING_HEADERS:
        if str(req_headers.get(hdr, "")).strip():
            logger.warning(
                "Acceso administrativo denegado en %s por cabecera de proxy (%s)",
                endpoint_name,
                hdr,
            )
            raise HTTPException(
                status_code=403,
                detail="Acceso denegado. Los endpoints administrativos no están permitidos a través de proxy o túnel.",
            )

    client_ip = request.client.host if request.client else "unknown"
    is_allowed = client_ip in ("127.0.0.1", "::1", "localhost", "testclient")
    if not is_allowed:
        try:
            ip_obj = ipaddress.ip_address(client_ip)
            # Permitir loopback y subred bridge interna de Docker (172.16.0.0/12)
            # Excluyendo explícitamente la subred universal de Hotspot de iPhone (172.20.10.0/24)
            is_docker_internal = (
                ip_obj in ipaddress.ip_network("172.16.0.0/12")
                and ip_obj not in ipaddress.ip_network("172.20.10.0/24")
            )
            if ip_obj.is_loopback or is_docker_internal:
                is_allowed = True
        except ValueError:
            pass

    if not is_allowed:
        logger.warning("Intento de acceso denegado a %s desde IP no autorizada: %s", endpoint_name, client_ip)
        raise HTTPException(
            status_code=403,
            detail="Acceso denegado. Este endpoint está reservado exclusivamente al host local o red interna.",
        )


@router.get("/admin/pairing-token", response_model=MobileAdminPairingTokenResponse)
def get_admin_pairing_token(
    request: Request,
    service: MobileSyncService = Depends(get_sync_service),
) -> MobileAdminPairingTokenResponse:
    """
    Retorna el pairing token maestro exclusivamente para la administración local (Streamlit en el PC).
    Rechaza peticiones originadas desde direcciones IP externas / no loopback (SEC-01).
    """
    _verify_admin_network_access(request, "/api/mobile/admin/pairing-token")
    return MobileAdminPairingTokenResponse(pairing_token=service.get_or_create_pairing_token())


@router.post("/admin/generate-pin", response_model=MobilePinGenerateResponse)
def generate_admin_pairing_pin(
    request: Request,
    ttl_seconds: int = Query(600, ge=60, le=3600),
    service: MobileSyncService = Depends(get_sync_service),
) -> MobilePinGenerateResponse:
    """
    Genera un código PIN de 6 dígitos temporal para vincular un dispositivo móvil sin cámara (SEC-01).
    Solo accesible desde loopback o red local interna de administración.
    """
    _verify_admin_network_access(request, "/api/mobile/admin/generate-pin")
    pin_data = service.generate_pairing_pin(ttl_seconds=ttl_seconds)
    return MobilePinGenerateResponse(**pin_data)


@router.post("/pair-pin", response_model=MobilePinPairResponse)
def pair_device_with_pin(
    payload: MobilePinPairRequest,
    service: MobileSyncService = Depends(get_sync_service),
) -> MobilePinPairResponse:
    """
    Canjea un PIN temporal de 6 dígitos por el token maestro de emparejamiento.
    Accesible desde cualquier cliente en la red Wi-Fi; protegido contra fuerza bruta.
    """
    success, token, message = service.pair_with_pin(payload.pin)
    if not success:
        raise HTTPException(status_code=400, detail=message)
    return MobilePinPairResponse(
        success=True,
        pairing_token=token,
        message=message,
    )


@router.post("/process-folder", response_model=Dict[str, Any])
def process_folder(
    db: Session = Depends(get_db),
    service: MobileSyncService = Depends(get_sync_service),
    _auth: str = Depends(verify_mobile_token),
) -> Dict[str, Any]:
    """Procesa manualmente deltas JSON pendientes en la carpeta sync/mobile/inbox/ (Protegido SEC-05)."""
    processed = service.process_mobile_inbox_folder(db)
    return {"success": True, "processed_count": processed}


@router.get("/version", response_model=MobileVersionResponse)
def get_version(
    service: MobileSyncService = Depends(get_sync_service),
) -> MobileVersionResponse:
    """Retorna la versión publicada más reciente del APK para auto-actualizaciones in-app (OTA)."""
    return service.get_mobile_version_info()


@router.get("/download-apk")
def download_apk(
    service: MobileSyncService = Depends(get_sync_service),
):
    """Descarga directa del binario APK de Android para instalación o actualización."""
    apk_path = service.get_latest_apk_path()
    if not apk_path or not apk_path.exists():
        raise HTTPException(
            status_code=404,
            detail="No se encontró ningún binario APK disponible para descarga. Compílalo o deposítalo en sync/mobile/apk/.",
        )
    return FileResponse(
        path=str(apk_path),
        media_type="application/vnd.android.package-archive",
        filename=apk_path.name,
    )


@router.post("/upload-apk", response_model=MobileVersionResponse)
async def upload_apk(
    apk_file: UploadFile = File(...),
    version_code: int = Form(...),
    version_name: str = Form(...),
    release_notes: str = Form(""),
    service: MobileSyncService = Depends(get_sync_service),
    _auth: str = Depends(verify_mobile_token),
) -> MobileVersionResponse:
    """Permite publicar una nueva release de la APK de Android desde el panel de control."""
    content = await apk_file.read()
    if not content:
        raise HTTPException(status_code=400, detail="El archivo APK subido está vacío.")
    filename = apk_file.filename or "app-release.apk"
    return service.publish_apk_release(
        apk_bytes=content,
        filename=filename,
        version_code=version_code,
        version_name=version_name,
        release_notes=release_notes,
    )


@router.post("/receipts", response_model=MobileReceiptUploadResponse)
async def upload_mobile_receipt(
    event_id: str = Form(...),
    receipt_file: UploadFile = File(...),
    token: str = Depends(verify_mobile_token),
    service: MobileSyncService = Depends(get_sync_service),
) -> MobileReceiptUploadResponse:
    """Permite subir una imagen de comprobante o ticket vinculada a un gasto móvil."""
    if not receipt_file.content_type or not receipt_file.content_type.startswith("image/"):
        raise HTTPException(
            status_code=400,
            detail="Tipo de archivo no permitido. Solo se aceptan imágenes (JPEG, PNG, WebP).",
        )

    content = await receipt_file.read()
    if not content:
        raise HTTPException(status_code=400, detail="El archivo de imagen está vacío.")

    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="La imagen no puede exceder los 5 MB de tamaño.")

    saved_fn = service.save_receipt_file(event_id=event_id, file_bytes=content)
    if not saved_fn:
        raise HTTPException(status_code=500, detail="Error al guardar la imagen en disco.")

    return MobileReceiptUploadResponse(
        success=True,
        event_id=event_id,
        receipt_filename=saved_fn,
        receipt_url=f"/api/mobile/receipts/{saved_fn}",
    )


@router.get("/receipts/{filename}")
def get_mobile_receipt(
    filename: str,
    token: str = Depends(verify_mobile_token),
    service: MobileSyncService = Depends(get_sync_service),
):
    """Sirve una imagen de comprobante de ticket almacenada en disco."""
    receipt_path = service.get_receipt_path(filename)
    if not receipt_path:
        raise HTTPException(status_code=404, detail="Comprobante no encontrado.")

    # Deducir media type
    suffix = receipt_path.suffix.lower()
    media_type = "image/jpeg"
    if suffix == ".png":
        media_type = "image/png"
    elif suffix == ".webp":
        media_type = "image/webp"

    return FileResponse(path=str(receipt_path), media_type=media_type)


@router.get("/personal-funds", response_model=PersonalFundsOverviewResponse)
def get_mobile_personal_funds(
    db: Session = Depends(get_db),
    service: MobileSyncService = Depends(get_sync_service),
    _auth: str = Depends(verify_mobile_token),
) -> PersonalFundsOverviewResponse:
    """Retorna el estado SSOT de fondos y huchas personales para el cliente móvil."""
    return service.get_mobile_personal_funds_overview(db)


@router.post("/personal-funds", response_model=PersonalFundSummaryItem)
def create_mobile_personal_fund_endpoint(
    payload: PersonalFundCreateRequest,
    db: Session = Depends(get_db),
    _auth: str = Depends(verify_mobile_token),
) -> PersonalFundSummaryItem:
    """Crea una nueva hucha personal desde el móvil en el bloque elegido (`SAVINGS`, `WANTS`, `NEEDS`)."""
    try:
        return personal_funds_service.create_personal_fund(db, payload)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/personal-funds/{subcategory_id}", response_model=PersonalFundDeleteResponse)
def delete_mobile_personal_fund_endpoint(
    subcategory_id: int,
    db: Session = Depends(get_db),
    _auth: str = Depends(verify_mobile_token),
) -> PersonalFundDeleteResponse:
    """Elimina o archiva de forma segura una hucha personal creada por el usuario desde el móvil."""
    try:
        return personal_funds_service.delete_personal_fund(db, subcategory_id)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/personal-funds/sync", response_model=MobilePersonalFundsSyncResponse)
def sync_mobile_personal_funds(
    request: MobilePersonalFundsSyncRequest,
    db: Session = Depends(get_db),
    service: MobileSyncService = Depends(get_sync_service),
    _auth: str = Depends(verify_mobile_token),
) -> MobilePersonalFundsSyncResponse:
    """Sincroniza en orden FIFO movimientos offline de fondos y huchas personales."""
    return service.process_mobile_fund_sync(db, request)


@router.put("/personal-funds/{subcategory_id}/config", response_model=PersonalFundSummaryItem)
def update_mobile_personal_fund_config(
    subcategory_id: int,
    request: PersonalFundConfigUpdate,
    db: Session = Depends(get_db),
    service: MobileSyncService = Depends(get_sync_service),
    _auth: str = Depends(verify_mobile_token),
) -> PersonalFundSummaryItem:
    """Actualiza la meta objetivo (€) de una hucha personal desde el móvil."""
    try:
        return service.update_mobile_fund_config(db, subcategory_id, request)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/personal-funds/movements/{identifier}", response_model=Dict[str, Any])
def delete_mobile_personal_fund_movement(
    identifier: str,
    db: Session = Depends(get_db),
    service: MobileSyncService = Depends(get_sync_service),
    _auth: str = Depends(verify_mobile_token),
) -> Dict[str, Any]:
    """Elimina un movimiento de fondo personal por ID numérico o mobile_event_id."""
    try:
        deleted_id = service.delete_mobile_fund_movement(db, identifier)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not deleted_id:
        raise HTTPException(
            status_code=404,
            detail=f"No se encontró el movimiento de hucha con identificador '{identifier}'.",
        )
    return {"success": True, "deleted_id": deleted_id, "identifier": identifier}


# ---------------------------------------------------------------------------
# Compromisos Fijos Mensuales y Asistente de Onboarding (Spec 023)
# ---------------------------------------------------------------------------


@router.get("/fixed-commitments/status", response_model=OnboardingStatusResponse)
def get_mobile_onboarding_status(
    db: Session = Depends(get_db),
    _auth: str = Depends(verify_mobile_token),
) -> OnboardingStatusResponse:
    """Retorna el estado de onboarding y precarga completa para el cliente móvil."""
    return fixed_commitment_service.get_onboarding_status(db)


@router.get("/fixed-commitments/cycle-preview", response_model=FinancialCyclePreviewResponse)
def preview_mobile_cycle_change(
    cycle_start_day: int = Query(..., ge=1, le=28),
    db: Session = Depends(get_db),
    _auth: str = Depends(verify_mobile_token),
) -> FinancialCyclePreviewResponse:
    """Previsualiza en el móvil el efecto de cambiar el día de inicio del ciclo financiero."""
    try:
        return financial_cycle_service.preview_cycle_change(db, cycle_start_day)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/fixed-commitments/onboarding", response_model=OnboardingApplyResponse)
def apply_mobile_onboarding(
    payload: OnboardingApplyRequest,
    db: Session = Depends(get_db),
    _auth: str = Depends(verify_mobile_token),
) -> OnboardingApplyResponse:
    """Aplica de forma atómica los 4 pasos del Asistente Inicial desde el cliente móvil."""
    try:
        return fixed_commitment_service.apply_onboarding_setup(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/fixed-commitments/templates", response_model=FixedCommitmentsTemplatesResponse)
def list_mobile_fixed_templates(
    db: Session = Depends(get_db),
    _auth: str = Depends(verify_mobile_token),
) -> FixedCommitmentsTemplatesResponse:
    """Lista la plantilla mensual de nómina y gastos fijos para el cliente móvil."""
    return fixed_commitment_service.list_templates(db)


@router.post("/fixed-commitments/templates", response_model=FixedCommitmentTemplateItem)
def create_mobile_fixed_template(
    payload: FixedCommitmentTemplateCreate,
    db: Session = Depends(get_db),
    _auth: str = Depends(verify_mobile_token),
) -> FixedCommitmentTemplateItem:
    """Crea una nueva partida fija recurrente desde el cliente móvil."""
    try:
        return fixed_commitment_service.create_template(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/fixed-commitments/templates/{template_id}", response_model=FixedCommitmentTemplateItem)
def update_mobile_fixed_template(
    template_id: int,
    payload: FixedCommitmentTemplateUpdate,
    db: Session = Depends(get_db),
    _auth: str = Depends(verify_mobile_token),
) -> FixedCommitmentTemplateItem:
    """Edita o pausa/reactiva una partida fija recurrente desde el cliente móvil."""
    try:
        updated = fixed_commitment_service.update_template(db, template_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(
            status_code=404,
            detail=f"Partida fija con ID {template_id} no encontrada.",
        )
    return updated


@router.delete("/fixed-commitments/templates/{template_id}", response_model=Dict[str, Any])
def delete_mobile_fixed_template(
    template_id: int,
    propagate_to_current_cycle: bool = Query(True),
    db: Session = Depends(get_db),
    _auth: str = Depends(verify_mobile_token),
) -> Dict[str, Any]:
    """Elimina una partida fija recurrente desde el cliente móvil."""
    try:
        deleted = fixed_commitment_service.delete_template(
            db,
            template_id,
            propagate_to_current_cycle=propagate_to_current_cycle,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail=f"Partida fija con ID {template_id} no encontrada.",
        )
    return {"deleted": True, "template_id": template_id}


@router.get("/fixed-commitments/monthly/{month}", response_model=MonthlyFixedCommitmentsResponse)
def list_mobile_monthly_fixed_commitments(
    month: str,
    db: Session = Depends(get_db),
    _auth: str = Depends(verify_mobile_token),
) -> MonthlyFixedCommitmentsResponse:
    """Obtiene los compromisos fijos materializados del ciclo `YYYY-MM` en el móvil."""
    try:
        return fixed_commitment_service.list_monthly_commitments(db, month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/fixed-commitments/monthly/{item_id}", response_model=MonthlyFixedCommitmentItem)
def update_mobile_monthly_fixed_commitment(
    item_id: int,
    payload: MonthlyFixedCommitmentAmountUpdate,
    db: Session = Depends(get_db),
    _auth: str = Depends(verify_mobile_token),
) -> MonthlyFixedCommitmentItem:
    """Ajusta el importe de un compromiso fijo materializado en el ciclo desde el móvil."""
    try:
        updated = fixed_commitment_service.update_monthly_commitment_amount(
            db, item_id, payload.amount
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(
            status_code=404,
            detail=f"Compromiso fijo mensual con ID {item_id} no encontrado.",
        )
    return updated


@router.post("/fixed-commitments/monthly/{item_id}/reset", response_model=MonthlyFixedCommitmentItem)
def reset_mobile_monthly_fixed_commitment(
    item_id: int,
    db: Session = Depends(get_db),
    _auth: str = Depends(verify_mobile_token),
) -> MonthlyFixedCommitmentItem:
    """Restablece un compromiso fijo de ciclo al valor de su plantilla desde el móvil."""
    try:
        reset_item = fixed_commitment_service.reset_monthly_commitment_to_template(db, item_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not reset_item:
        raise HTTPException(
            status_code=404,
            detail=f"Compromiso fijo mensual con ID {item_id} no encontrado.",
        )
    return reset_item


# ==============================================================================
# PAUTAS DETERMINISTAS Y BARRIDO DE CIERRE DE CICLO EN MÓVIL (SPEC 024)
# ==============================================================================


@router.get("/guidelines", response_model=MobileMonthlyGuidelinesResponse)
def get_mobile_monthly_guidelines_endpoint(
    month: Optional[str] = Query(None, description="Ciclo objetivo YYYY-MM (por defecto ciclo actual)"),
    db: Session = Depends(get_db),
    _auth: str = Depends(verify_mobile_token),
) -> MobileMonthlyGuidelinesResponse:
    """Evalúa en servidor (SSOT) el informe completo de pautas y ventana de barrido para el móvil."""
    try:
        return guidelines_mobile_service.get_mobile_monthly_guidelines(db, month_key=month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Error evaluando pautas móviles para mes %s: %s", month, exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Error interno evaluando las pautas del ciclo.") from exc


@router.post("/guidelines/sweep", response_model=SweepResponse)
def execute_mobile_sweep_endpoint(
    payload: SweepRequest,
    db: Session = Depends(get_db),
    _auth: str = Depends(verify_mobile_token),
) -> SweepResponse:
    """Ejecuta el barrido de cierre de ciclo desde el móvil (validando ventana estricta y liquidez)."""
    try:
        return guidelines_mobile_service.execute_mobile_sweep(db, payload)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        logger.error("Error ejecutando barrido móvil en %s: %s", payload.month_key, exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Error interno ejecutando el barrido de cierre.") from exc


@router.post("/guidelines/apply-strategy", response_model=StrategyApplyResponse)
def apply_mobile_guideline_strategy_endpoint(
    payload: StrategyApplyRequest,
    db: Session = Depends(get_db),
    _auth: str = Depends(verify_mobile_token),
) -> StrategyApplyResponse:
    """Aplica atómicamente una estrategia de excedente o ingreso extraordinario desde el móvil."""
    try:
        return guidelines_application_service.apply_guideline_strategy(db, payload)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        logger.error("Error aplicando estrategia móvil %s en %s: %s", payload.strategy_type, payload.month_key, exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Error interno aplicando la estrategia.") from exc


@router.post("/guidelines/revert-strategy", response_model=StrategyRevertResponse)
def revert_mobile_guideline_strategy_endpoint(
    payload: StrategyRevertRequest,
    db: Session = Depends(get_db),
    _auth: str = Depends(verify_mobile_token),
) -> StrategyRevertResponse:
    """Revierte atómicamente una estrategia o barrido aplicado desde el móvil."""
    try:
        return guidelines_application_service.revert_guideline_strategy(db, payload)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        logger.error("Error revirtiendo estrategia móvil %s en %s: %s", payload.scenario_type, payload.month_key, exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Error interno revirtiendo la pauta o barrido.") from exc


@router.post("/guidelines/compensate-deficit", response_model=CompensateDeficitResponse)
def compensate_mobile_guideline_deficit_endpoint(
    payload: CompensateDeficitRequest,
    db: Session = Depends(get_db),
    _auth: str = Depends(verify_mobile_token),
) -> CompensateDeficitResponse:
    """Ejecuta acciones de compensación o contención de déficit desde el móvil."""
    try:
        return guidelines_application_service.compensate_guideline_deficit(db, payload)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        logger.error("Error ejecutando compensación móvil %s en %s: %s", payload.action_type, payload.month_key, exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Error interno aplicando la compensación.") from exc


@router.delete("/guidelines/target-adjustments/{adjustment_id}", response_model=Dict[str, Any])
def delete_mobile_target_adjustment_endpoint(
    adjustment_id: int,
    db: Session = Depends(get_db),
    _auth: str = Depends(verify_mobile_token),
) -> Dict[str, Any]:
    """Anula un ajuste compensatorio programado sobre el tope del 30 % desde el móvil."""
    deleted = guidelines_application_service.delete_monthly_target_adjustment(db, adjustment_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Ajuste compensatorio no encontrado.")
    return {"deleted": True, "id": adjustment_id}
