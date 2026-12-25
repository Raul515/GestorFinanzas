"""Utilidades transversales de fechas y ciclos financieros en UTC/ISO (Spec 017 / Spec 019)."""

import calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Optional, Sequence, Tuple


@dataclass(frozen=True)
class CycleRuleSpec:
    """Representación pura inmutable de una vigencia de ciclo financiero."""

    effective_from_month: str
    cycle_start_day: int
    effective_start_date: Optional[date] = None


def month_date_range(month_str: str) -> Tuple[date, date]:
    """Devuelve (primer_dia, ultimo_dia) para un mes natural en formato YYYY-MM."""
    year, month = map(int, month_str.split("-"))
    _, last_day = calendar.monthrange(year, month)
    return date(year, month, 1), date(year, month, last_day)


def get_next_month_key(month_str: str) -> str:
    """Devuelve la clave YYYY-MM del mes inmediatamente posterior."""
    year, month = map(int, month_str.split("-"))
    if month == 12:
        return f"{year + 1}-01"
    return f"{year}-{month + 1:02d}"


def get_prev_month_key(month_str: str) -> str:
    """Devuelve la clave YYYY-MM del mes inmediatamente anterior."""
    year, month = map(int, month_str.split("-"))
    if month == 1:
        return f"{year - 1}-12"
    return f"{year}-{month - 1:02d}"


def nominal_cycle_start_date(month_str: str, cycle_start_day: int) -> date:
    """
    Calcula la fecha de inicio nominal para `month_str` (YYYY-MM) bajo la regla de mayoría de días:
    - Si `cycle_start_day <= 15`: empieza en el mismo mes (`YYYY-MM-DD`).
    - Si `cycle_start_day >= 16`: empieza en el mes natural anterior (`prev(YYYY-MM)-DD`).
    """
    day = max(1, min(28, int(cycle_start_day)))
    start_month_key = month_str if day <= 15 else get_prev_month_key(month_str)
    year, month = map(int, start_month_key.split("-"))
    return date(year, month, day)


def nominal_cycle_key_for_start(start_date: date, cycle_start_day: int) -> str:
    """Dado un inicio nominal `start_date`, retorna la clave YYYY-MM del periodo que financia."""
    day = max(1, min(28, int(cycle_start_day)))
    start_ym = f"{start_date.year}-{start_date.month:02d}"
    return start_ym if day <= 15 else get_next_month_key(start_ym)


def _normalize_rules(rules: Optional[Sequence[CycleRuleSpec]]) -> Tuple[CycleRuleSpec, ...]:
    if not rules:
        return ()
    return tuple(sorted(rules, key=lambda r: r.effective_from_month))


def _resolve_cycle_start_from_rules(
    month_str: str,
    sorted_rules: Tuple[CycleRuleSpec, ...],
) -> date:
    active_rule: Optional[CycleRuleSpec] = None
    for rule in sorted_rules:
        if rule.effective_from_month <= month_str:
            active_rule = rule
        else:
            break
    if active_rule is None:
        year, month = map(int, month_str.split("-"))
        return date(year, month, 1)
    if (
        active_rule.effective_from_month == month_str
        and active_rule.effective_start_date is not None
    ):
        return active_rule.effective_start_date
    return nominal_cycle_start_date(month_str, active_rule.cycle_start_day)


def get_active_day_for_month(
    month_str: str,
    rules: Optional[Sequence[CycleRuleSpec]] = None,
) -> int:
    """Devuelve el `cycle_start_day` vigente para la clave `month_str`."""
    sorted_rules = _normalize_rules(rules)
    active_day = 1
    for rule in sorted_rules:
        if rule.effective_from_month <= month_str:
            active_day = max(1, min(28, int(rule.cycle_start_day)))
        else:
            break
    return active_day


def cycle_date_range(
    month_str: str,
    rules: Optional[Sequence[CycleRuleSpec]] = None,
) -> Tuple[date, date]:
    """
    Devuelve `(start_date, end_date)` del ciclo financiero `month_str` (YYYY-MM).
    Invariante universal: `end(M) = start(M + 1) - 1 día` (sin huecos ni solapes).
    """
    sorted_rules = _normalize_rules(rules)
    if not sorted_rules:
        return month_date_range(month_str)
    start_d = _resolve_cycle_start_from_rules(month_str, sorted_rules)
    next_start_d = _resolve_cycle_start_from_rules(get_next_month_key(month_str), sorted_rules)
    end_d = next_start_d - timedelta(days=1)
    if end_d < start_d:
        return start_d, start_d
    return start_d, end_d


def resolve_cycle_key(
    target_date: date,
    rules: Optional[Sequence[CycleRuleSpec]] = None,
) -> str:
    """
    Devuelve la única clave de ciclo `YYYY-MM` tal que `start(M) <= target_date <= end(M)`.
    """
    sorted_rules = _normalize_rules(rules)
    if not sorted_rules:
        return target_date.strftime("%Y-%m")

    # Candidatos acotados alrededor del mes natural de `target_date`
    base_ym = target_date.strftime("%Y-%m")
    candidate = get_prev_month_key(get_prev_month_key(base_ym))
    for _ in range(6):
        s_d, e_d = cycle_date_range(candidate, sorted_rules)
        if s_d <= target_date <= e_d:
            return candidate
        candidate = get_next_month_key(candidate)

    # Fallback determinista por si un mes puente excepcional abarca más días
    candidate = get_prev_month_key(candidate)
    while candidate > "1970-01":
        s_d, e_d = cycle_date_range(candidate, sorted_rules)
        if s_d <= target_date <= e_d:
            return candidate
        if s_d < target_date:
            break
        candidate = get_prev_month_key(candidate)
    return base_ym


def is_cycle_end_window(
    target_date: date,
    month_key: str,
    rules: Optional[Sequence[CycleRuleSpec]] = None,
    window_days: int = 5,
) -> bool:
    """
    Indica si la ventana de barrido (`MONTH_END_SWEEP`) está abierta para `month_key` en `target_date`.
    - Abierta para cualquier ciclo pasado (`month_key < current_cycle_key`).
    - Abierta en el ciclo actual cuando faltan `<= window_days` días para su cierre (defecto: 5 días).
    """
    current_key = resolve_cycle_key(target_date, rules)
    if month_key < current_key:
        return True
    if month_key > current_key:
        return False
    _, end_d = cycle_date_range(month_key, rules)
    days_remaining = (end_d - target_date).days
    return 0 <= days_remaining <= window_days


def is_natural_month_range(month_str: str, start_date: date, end_date: date) -> bool:
    """Indica si `(start_date, end_date)` coincide exactamente con el mes natural `month_str`."""
    nat_start, nat_end = month_date_range(month_str)
    return start_date == nat_start and end_date == nat_end


def parse_utc_iso(value: str) -> datetime:
    """Parsea un timestamp ISO-8601 (con o sin sufijo 'Z') normalizado a UTC."""
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_utc_iso(dt: Optional[datetime] = None) -> str:
    """Formatea un datetime en ISO-8601 UTC con sufijo 'Z'."""
    target = dt or datetime.now(timezone.utc)
    if target.tzinfo is None:
        target = target.replace(tzinfo=timezone.utc)
    else:
        target = target.astimezone(timezone.utc)
    return target.isoformat().replace("+00:00", "Z")
