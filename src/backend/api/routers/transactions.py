from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
from backend.domain.schemas import transactions as schemas
from backend.database.componentes.sqlite_db import get_db
from backend.database.componentes.sqlite_crud import SQLiteRepository
from backend.database.interfaz.db_interface import ITransactionRepository
from backend.services.transaction_service import delete_personal_transaction

router = APIRouter(prefix="/transactions", tags=["transactions"])


def get_repo(db: Session = Depends(get_db)) -> ITransactionRepository:
    return SQLiteRepository(db)


@router.get("/", response_model=List[schemas.Transaction])
def read_transactions(month: Optional[str] = None, repo: ITransactionRepository = Depends(get_repo)):
    """Obtiene el listado de transacciones, filtrando opcionalmente por mes (YYYY-MM)."""
    return repo.get_transactions(month)


@router.post("/", response_model=schemas.Transaction)
def create_transaction(transaction: schemas.TransactionCreate, repo: ITransactionRepository = Depends(get_repo)):
    """Registra una nueva transacción (o reembolso vinculado) y sincroniza automáticamente el fondo de emergencia."""
    try:
        return repo.create_transaction(transaction)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.put("/{transaction_id}", response_model=schemas.Transaction)
def update_transaction(
    transaction_id: int,
    payload: schemas.TransactionUpdate,
    repo: ITransactionRepository = Depends(get_repo),
):
    """Edita una transacción existente aplicando validaciones contables SSOT (Spec 021)."""
    try:
        updated = repo.update_transaction(transaction_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found",
        )
    return updated


@router.patch("/{transaction_id}/reimbursable", response_model=schemas.Transaction)
def update_transaction_reimbursable(
    transaction_id: int,
    payload: schemas.TransactionReimbursableUpdate,
    repo: ITransactionRepository = Depends(get_repo),
):
    """Activa o desactiva la marca de gasto compartido (🤝 Compartido) sobre un gasto existente."""
    try:
        updated = repo.set_transaction_reimbursable(transaction_id, payload.is_reimbursable)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found",
        )
    return updated


@router.delete("/{transaction_id}", response_model=Dict[str, Any])
def delete_transaction(transaction_id: int, repo: ITransactionRepository = Depends(get_repo)) -> Dict[str, Any]:
    """
    Elimina físicamente una transacción contable por su identificador y revierte
    automáticamente su impacto en el fondo de emergencia si correspondía a dicha subcategoría.
    """
    try:
        deleted = delete_personal_transaction(repo, transaction_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found",
        )
    return {"status": "deleted", "transaction_id": transaction_id}

