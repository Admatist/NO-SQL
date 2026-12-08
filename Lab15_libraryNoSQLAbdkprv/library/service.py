"""Операции библиотеки: выдача, возврат, продление, отчёты. Источник истины — MongoDB."""
from __future__ import annotations

import functools
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from pymongo import ReturnDocument
from pymongo.errors import ConnectionFailure, DuplicateKeyError, OperationFailure

from .logic import EXTENSION_DAYS, FINE_PER_DAY, LOAN_DAYS, MAX_EXTENSIONS


# ---------- Ошибки предметной области (контролируемые) ----------
class LibraryError(Exception):
    """Базовая контролируемая ошибка."""


class ServiceUnavailable(LibraryError):
    """БД недоступна (таймаут выбора сервера, обрыв соединения)."""


class AccessDenied(LibraryError):
    """У пользователя БД нет прав на операцию (это не то же самое, что NotFound)."""


class NotFound(LibraryError):
    """Запрошенного ресурса нет."""


class NoCopiesAvailable(LibraryError):
    """Свободных экземпляров книги нет."""


class AlreadyIssued(LibraryError):
    """У читателя уже есть активная выдача этой книги."""


class AlreadyReturned(LibraryError):
    """Выдача уже закрыта."""


class ExtensionNotAllowed(LibraryError):
    """Лимит продлений исчерпан."""


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def guarded(func):
    """Переводит ошибки драйвера в контролируемые ошибки приложения."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except LibraryError:
            raise
        except ConnectionFailure as exc:  # включает ServerSelectionTimeoutError
            raise ServiceUnavailable("База данных недоступна, повторите позже") from exc
        except OperationFailure as exc:
            if exc.code in (13, 18):  # Unauthorized / AuthenticationFailed
                raise AccessDenied("Недостаточно прав для выполнения операции") from exc
            raise

    return wrapper


# ---------- CRUD ----------
@guarded
def issue_book(db, book_id: int, reader_id: int, now: Optional[datetime] = None,
               days: int = LOAN_DAYS) -> dict[str, Any]:
    """CREATE: выдать книгу.

    1) атомарно резервируем экземпляр (условный $inc: available > 0);
    2) создаём запись о выдаче; уникальный частичный индекс запрещает дубль;
    3) при ошибке на шаге 2 возвращаем экземпляр (компенсация).
    Без транзакций (одиночный mongod) разрыв между шагами 1 и 2 возможен — см. ограничения.
    """
    now = now or utcnow()
    if db.readers.count_documents({"_id": reader_id}, limit=1) == 0:
        raise NotFound(f"Читатель {reader_id} не найден")

    book = db.books.find_one_and_update(
        {"_id": book_id, "available": {"$gt": 0}},
        {"$inc": {"available": -1}},
    )
    if book is None:
        if db.books.count_documents({"_id": book_id}, limit=1) == 0:
            raise NotFound(f"Книга {book_id} не найдена")
        raise NoCopiesAvailable(f"Свободных экземпляров книги {book_id} нет")

    loan = {
        "bookId": book_id,
        "readerId": reader_id,
        "issuedAt": now,
        "dueAt": now + timedelta(days=days),
        "returnedAt": None,
        "status": "active",
        "extensions": 0,
    }
    try:
        res = db.loans.insert_one(loan)
    except DuplicateKeyError:  # E11000
        db.books.update_one({"_id": book_id}, {"$inc": {"available": 1}})
        raise AlreadyIssued(f"Читатель {reader_id} уже взял книгу {book_id}")
    except Exception:
        try:
            db.books.update_one({"_id": book_id}, {"$inc": {"available": 1}})
        except Exception:
            pass  # компенсация best-effort; расхождение выявляет проверка сверки (см. README)
        raise
    loan["_id"] = res.inserted_id
    return loan


@guarded
def get_reader_loans(db, reader_id: int, status: Optional[str] = None, limit: int = 100) -> list[dict]:
    """READ (сценарий 1): выдачи читателя."""
    flt: dict[str, Any] = {"readerId": reader_id}
    if status:
        flt["status"] = status
    return list(db.loans.find(flt).sort("issuedAt", -1).limit(limit))


@guarded
def search_available_books(db, category: str, limit: int = 20) -> list[dict]:
    """READ (сценарий 3): свободные книги категории."""
    return list(
        db.books.find({"category": category, "available": {"$gt": 0}}).sort("title", 1).limit(limit)
    )


@guarded
def extend_loan(db, loan_id, days: int = EXTENSION_DAYS) -> dict[str, Any]:
    """UPDATE: продлить выдачу (не более MAX_EXTENSIONS раз), атомарно, через pipeline-update."""
    loan = db.loans.find_one_and_update(
        {"_id": loan_id, "status": "active", "extensions": {"$lt": MAX_EXTENSIONS}},
        [{"$set": {
            "dueAt": {"$dateAdd": {"startDate": "$dueAt", "unit": "day", "amount": days}},
            "extensions": {"$add": ["$extensions", 1]},
        }}],
        return_document=ReturnDocument.AFTER,
    )
    if loan is not None:
        return loan
    existing = db.loans.find_one({"_id": loan_id}, {"status": 1})
    if existing is None:
        raise NotFound(f"Выдача {loan_id} не найдена")
    if existing["status"] != "active":
        raise AlreadyReturned(f"Выдача {loan_id} уже закрыта")
    raise ExtensionNotAllowed(f"Лимит продлений ({MAX_EXTENSIONS}) исчерпан")


@guarded
def return_book(db, loan_id, now: Optional[datetime] = None) -> dict[str, Any]:
    """UPDATE: вернуть книгу. Закрытие выдачи атомарно, повторный возврат невозможен."""
    now = now or utcnow()
    loan = db.loans.find_one_and_update(
        {"_id": loan_id, "status": "active"},
        {"$set": {"status": "returned", "returnedAt": now}},
        return_document=ReturnDocument.AFTER,
    )
    if loan is None:
        if db.loans.count_documents({"_id": loan_id}, limit=1) == 0:
            raise NotFound(f"Выдача {loan_id} не найдена")
        raise AlreadyReturned(f"Выдача {loan_id} уже закрыта")
    db.books.update_one({"_id": loan["bookId"]}, {"$inc": {"available": 1}})
    return loan


@guarded
def delete_loan(db, loan_id) -> dict[str, Any]:
    """DELETE: удалить ошибочную/тестовую запись; для активной выдачи возвращает экземпляр."""
    loan = db.loans.find_one_and_delete({"_id": loan_id})
    if loan is None:
        raise NotFound(f"Выдача {loan_id} не найдена")
    if loan["status"] == "active":
        db.books.update_one({"_id": loan["bookId"]}, {"$inc": {"available": 1}})
    return loan


# ---------- Агрегация ----------
@guarded
def overdue_report(db, now: Optional[datetime] = None, limit: int = 10) -> list[dict]:
    """Сценарий 2: топ читателей по сумме штрафов за просроченные активные выдачи."""
    now = now or utcnow()
    pipeline = [
        {"$match": {"status": "active", "dueAt": {"$lt": now}}},
        {"$addFields": {
            "daysOverdue": {"$dateDiff": {"startDate": "$dueAt", "endDate": now, "unit": "day"}}
        }},
        {"$group": {
            "_id": "$readerId",
            "loans": {"$sum": 1},
            "maxDaysOverdue": {"$max": "$daysOverdue"},
            "fine": {"$sum": {"$multiply": ["$daysOverdue", FINE_PER_DAY]}},
        }},
        {"$sort": {"fine": -1, "_id": 1}},
        {"$limit": limit},
        {"$lookup": {"from": "readers", "localField": "_id", "foreignField": "_id", "as": "reader"}},
        {"$unwind": "$reader"},
        {"$project": {"_id": 0, "readerId": "$_id", "name": "$reader.name",
                      "loans": 1, "maxDaysOverdue": 1, "fine": 1}},
    ]
    return list(db.loans.aggregate(pipeline))


@guarded
def check_consistency(db) -> list[dict]:
    """Сверка счётчиков: available + активные выдачи должно равняться copies."""
    active = {r["_id"]: r["n"] for r in db.loans.aggregate(
        [{"$match": {"status": "active"}}, {"$group": {"_id": "$bookId", "n": {"$sum": 1}}}])}
    bad = []
    for b in db.books.find({}, {"copies": 1, "available": 1}):
        expected = b["copies"] - active.get(b["_id"], 0)
        if b["available"] != expected:
            bad.append({"bookId": b["_id"], "available": b["available"], "expected": expected})
    return bad
