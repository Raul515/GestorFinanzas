"""Utilidades compartidas de navegación temporal en el frontend PC (Streamlit)."""

from typing import Any, MutableMapping, Optional, Tuple

MIN_NAV_YEAR = 2000
MAX_NAV_YEAR = 2100
SIDEBAR_YEAR_SELECTOR_KEY = "sidebar_year_selector"
PENDING_SIDEBAR_YEAR_KEY = "_pending_sidebar_year"


def shift_month_and_year(
    year: int,
    month_idx: int,
    delta: int,
    *,
    min_year: int = MIN_NAV_YEAR,
    max_year: int = MAX_NAV_YEAR,
) -> Tuple[int, int]:
    """Desplaza (year, month_idx [0..11]) en `delta` meses, propagando saltos de año.

    Acota el resultado dentro de `[min_year-01 .. max_year-12]` para mantenerse
    siempre alineado con los límites del selector de año del panel lateral.
    """
    normalized_idx = month_idx % 12
    total_months = year * 12 + normalized_idx + delta
    new_year, new_idx = divmod(total_months, 12)

    if new_year < min_year:
        return min_year, 0
    if new_year > max_year:
        return max_year, 11
    return new_year, new_idx


def apply_pending_sidebar_year(
    session_state: MutableMapping[Any, Any],
    *,
    min_year: int = MIN_NAV_YEAR,
    max_year: int = MAX_NAV_YEAR,
) -> Optional[int]:
    """Consume un cambio de año pendiente antes de instanciar el selector lateral.

    Streamlit prohíbe modificar `session_state[key]` después de instanciar un widget;
    por ello las vistas depositan `_pending_sidebar_year` antes de `st.rerun()` y
    `app.py` llama a esta función antes de crear `st.sidebar.number_input`.
    """
    raw_pending = session_state.pop(PENDING_SIDEBAR_YEAR_KEY, None)
    if raw_pending is None or isinstance(raw_pending, bool):
        return None
    try:
        parsed_year = int(raw_pending)
    except (TypeError, ValueError):
        return None

    clamped = min(max_year, max(min_year, parsed_year))
    session_state[SIDEBAR_YEAR_SELECTOR_KEY] = clamped
    return clamped
