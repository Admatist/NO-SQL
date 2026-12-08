"""Чистая бизнес-логика без обращения к БД (тестируется без MongoDB)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

LOAN_DAYS = 14        # срок выдачи
EXTENSION_DAYS = 7    # на сколько дней продлевается выдача
MAX_EXTENSIONS = 2    # максимум продлений одной выдачи
FINE_PER_DAY = 50     # штраф за день просрочки (условная единица, параметр модели)


def _utc_date(value: datetime):
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).date()


def days_overdue(due_at: datetime, now: datetime, returned_at: Optional[datetime] = None) -> int:
    """Число дней просрочки по границам суток UTC.

    Совпадает с семантикой {$dateDiff: {unit: "day"}} в агрегации MongoDB.
    Если книга возвращена, считаем до даты возврата.
    """
    end = returned_at or now
    return max((_utc_date(end) - _utc_date(due_at)).days, 0)


def fine_for(days: int) -> int:
    return max(days, 0) * FINE_PER_DAY
