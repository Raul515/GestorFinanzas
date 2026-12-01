from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from typing import List
from backend.domain.schemas import budgets as schemas
from backend.database.componentes.sqlite_db import get_db
from backend.database.componentes.sqlite_crud import SQLiteRepository
from backend.database.interfaz.db_interface import IBudgetRepository

router = APIRouter(prefix="/budgets", tags=["budgets"])


def get_repo(db: Session = Depends(get_db)) -> IBudgetRepository:
    return SQLiteRepository(db)


@router.get("/{month}", response_model=List[schemas.MonthlyBudget])
def read_budgets(month: str, repo: IBudgetRepository = Depends(get_repo)):
    """Obtiene los presupuestos reales del mes especificado o la plantilla BASE."""
    return repo.get_budgets(month)


@router.post("/", response_model=schemas.MonthlyBudget)
def create_budget(budget: schemas.MonthlyBudgetCreate, repo: IBudgetRepository = Depends(get_repo)):
    """Crea o actualiza una asignación presupuestaria individual."""
    try:
        return repo.create_budget(budget)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/bulk", response_model=List[schemas.MonthlyBudget])
def create_budgets_bulk(
    budgets: List[schemas.MonthlyBudgetCreate],
    mark_custom_full: bool = Query(
        False,
        description="Si es True, marca el mes o meses guardados como presupuesto personalizado completo (CUSTOM_FULL)",
    ),
    propagate_base_diff_to_current: bool = Query(
        False,
        description="Si es True, propaga las partidas modificadas de BASE al presupuesto del mes en curso",
    ),
    repo: IBudgetRepository = Depends(get_repo),
):
    """Guarda o actualiza un lote masivo de presupuestos mensuales."""
    try:
        return repo.save_budgets_bulk(
            budgets,
            mark_custom_full=mark_custom_full,
            propagate_base_diff_to_current=propagate_base_diff_to_current,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

