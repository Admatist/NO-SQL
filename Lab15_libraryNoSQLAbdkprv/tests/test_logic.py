"""Тесты чистой логики — запускаются без MongoDB."""
from datetime import datetime, timezone

from library.logic import FINE_PER_DAY, days_overdue, fine_for

UTC = timezone.utc


def test_not_overdue_before_due_date():
    assert days_overdue(datetime(2026, 1, 10, 10, tzinfo=UTC), datetime(2026, 1, 9, 23, tzinfo=UTC)) == 0


def test_overdue_by_utc_day_boundaries():
    # 5 границ суток между 1 и 6 января, как у $dateDiff(unit="day")
    assert days_overdue(datetime(2026, 1, 1, 10, tzinfo=UTC), datetime(2026, 1, 6, 9, tzinfo=UTC)) == 5


def test_returned_book_counts_until_return_date():
    due = datetime(2026, 1, 1, tzinfo=UTC)
    assert days_overdue(due, datetime(2026, 3, 1, tzinfo=UTC), returned_at=datetime(2026, 1, 4, tzinfo=UTC)) == 3


def test_fine():
    assert fine_for(4) == 4 * FINE_PER_DAY
    assert fine_for(-3) == 0
