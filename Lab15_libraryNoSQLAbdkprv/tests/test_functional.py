"""Функциональные тесты (нужна MongoDB, см. README). Сопоставление «ожидаемо / фактически» — в отчёте."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from bson import ObjectId

from library.service import (AlreadyIssued, AlreadyReturned, ExtensionNotAllowed, NoCopiesAvailable,
                             NotFound, check_consistency, delete_loan, extend_loan, get_reader_loans,
                             issue_book, overdue_report, return_book)
from tests.conftest import NOW


def test_create_loan(db):
    loan = issue_book(db, 1, 1, now=NOW)
    assert loan["status"] == "active"
    assert db.books.find_one({"_id": 1})["available"] == 0
    assert db.loans.count_documents({"readerId": 1, "bookId": 1}) == 1


def test_duplicate_active_loan_rejected_and_counter_restored(db):
    issue_book(db, 2, 1, now=NOW)
    with pytest.raises(AlreadyIssued):          # E11000 внутри, наружу — контролируемая ошибка
        issue_book(db, 2, 1, now=NOW)
    assert db.books.find_one({"_id": 2})["available"] == 1   # компенсация сработала
    assert check_consistency(db) == []


def test_no_copies_left(db):
    issue_book(db, 1, 1, now=NOW)
    with pytest.raises(NoCopiesAvailable):
        issue_book(db, 1, 2, now=NOW)


def test_missing_resources_are_not_found(db):
    with pytest.raises(NotFound):
        issue_book(db, 999, 1)
    with pytest.raises(NotFound):
        issue_book(db, 1, 999)
    with pytest.raises(NotFound):
        return_book(db, ObjectId())


def test_read_and_extend(db):
    loan = issue_book(db, 2, 3, now=NOW)
    assert [x["_id"] for x in get_reader_loans(db, 3)] == [loan["_id"]]
    first = extend_loan(db, loan["_id"])
    assert first["dueAt"] == loan["dueAt"] + timedelta(days=7) and first["extensions"] == 1
    assert extend_loan(db, loan["_id"])["extensions"] == 2
    with pytest.raises(ExtensionNotAllowed):
        extend_loan(db, loan["_id"])


def test_return_updates_status_and_counter_once(db):
    loan = issue_book(db, 1, 4, now=NOW)
    done = return_book(db, loan["_id"], now=NOW + timedelta(days=3))
    assert done["status"] == "returned" and done["returnedAt"] == NOW + timedelta(days=3)
    assert db.books.find_one({"_id": 1})["available"] == 1
    with pytest.raises(AlreadyReturned):
        return_book(db, loan["_id"])
    assert db.books.find_one({"_id": 1})["available"] == 1   # счётчик не увеличился повторно
    # после возврата читатель может взять эту книгу снова (индекс частичный)
    issue_book(db, 1, 4, now=NOW)


def test_delete_removes_record_and_restores_copy(db):
    loan = issue_book(db, 1, 5, now=NOW)
    delete_loan(db, loan["_id"])
    assert db.loans.count_documents({"_id": loan["_id"]}) == 0
    assert db.books.find_one({"_id": 1})["available"] == 1
    with pytest.raises(NotFound):
        delete_loan(db, loan["_id"])


def test_overdue_aggregation(db):
    def loan(reader, book, due_delta, status="active"):
        return {"bookId": book, "readerId": reader, "issuedAt": NOW - timedelta(days=30),
                "dueAt": NOW + due_delta, "returnedAt": None if status == "active" else NOW,
                "status": status, "extensions": 0}

    db.loans.insert_many([
        loan(1, 1, timedelta(days=-5)),             # 5 дней
        loan(1, 2, timedelta(days=-2)),             # 2 дня
        loan(2, 2, timedelta(days=-1)),             # 1 день
        loan(3, 1, timedelta(days=+3)),             # не просрочена
        loan(4, 1, timedelta(days=-9), "returned"), # возвращена — не учитывается
    ])
    report = overdue_report(db, now=NOW)
    assert [r["readerId"] for r in report] == [1, 2]
    assert report[0]["loans"] == 2 and report[0]["maxDaysOverdue"] == 5 and report[0]["fine"] == 7 * 50
    assert report[1]["fine"] == 50 and report[0]["name"] == "Reader 01"


def test_only_one_of_parallel_requests_gets_last_copy(db):
    def attempt(reader):
        try:
            issue_book(db, 1, reader, now=NOW)
            return True
        except NoCopiesAvailable:
            return False

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(attempt, range(1, 11)))
    assert results.count(True) == 1
    assert db.books.find_one({"_id": 1})["available"] == 0
    assert db.loans.count_documents({"bookId": 1, "status": "active"}) == 1
    assert check_consistency(db) == []
