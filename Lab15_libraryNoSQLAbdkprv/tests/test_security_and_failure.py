"""Безопасность (read-only пользователь) и контролируемая ошибка при недоступной БД."""
import os
from time import perf_counter

import pytest
from bson import ObjectId

from library.db import get_client, get_db
from library.service import (AccessDenied, ServiceUnavailable, delete_loan, get_reader_loans,
                             issue_book)


def test_unavailable_db_gives_controlled_error_quickly():
    # Порт 1 на localhost заведомо закрыт: безопасно, ничего реального не затрагивается.
    client = get_client("mongodb://127.0.0.1:1/?directConnection=true", timeout_ms=500)
    db = client["lab15_library_test"]
    t = perf_counter()
    with pytest.raises(ServiceUnavailable):
        get_reader_loans(db, 1)
    assert perf_counter() - t < 3
    client.close()


def test_readonly_user_can_read_but_cannot_write():
    uri = os.environ.get("MONGO_URI_RO")
    if not uri:
        pytest.skip("MONGO_URI_RO не задан")
    client = get_client(uri)
    try:
        client.admin.command("ping")
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"MongoDB недоступна: {exc}")
    db = get_db(client)
    before = db.loans.count_documents({})
    if before == 0:
        pytest.skip("Сначала загрузите данные: python -m scripts.load_data")

    assert isinstance(get_reader_loans(db, 1), list)              # чтение разрешено
    with pytest.raises(AccessDenied):                              # запись запрещена
        issue_book(db, 1, 1)
    with pytest.raises(AccessDenied):
        delete_loan(db, ObjectId())                                # «нет прав» ≠ «не найдено»
    assert db.loans.count_documents({}) == before                 # данные не изменились
    client.close()
