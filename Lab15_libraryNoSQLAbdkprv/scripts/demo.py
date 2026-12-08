"""Демонстрация: 4 операции CRUD + 3 сценария доступа + explain.

Запуск:  python -m scripts.demo
Использует служебные записи с id 999001 (удаляются в конце) и не трогает остальные данные.
"""
from __future__ import annotations

from library.db import get_client, get_db, plan_summary
from library.service import (AlreadyIssued, delete_loan, extend_loan, get_reader_loans,
                             issue_book, overdue_report, return_book,
                             search_available_books, utcnow, check_consistency)

DEMO_BOOK, DEMO_READER = 999001, 999001


def step(title: str) -> None:
    print(f"\n=== {title} ===")


def main() -> None:
    client = get_client()
    db = get_db(client)
    print(f"Сервер MongoDB {client.server_info()['version']}, БД {db.name}, "
          f"loans={db.loans.estimated_document_count()}")

    db.books.insert_one({"_id": DEMO_BOOK, "title": "Demo Book", "author": "Demo",
                         "category": "Databases", "copies": 1, "available": 1})
    db.readers.insert_one({"_id": DEMO_READER, "name": "Demo Reader",
                           "email": "demo999001@example.test"})
    try:
        step("CREATE: выдача книги")
        loan = issue_book(db, DEMO_BOOK, DEMO_READER)
        print("создана выдача", loan["_id"], "до", loan["dueAt"].date(), "| статус", loan["status"])

        step("Повторная выдача той же пары (ожидается отказ по уникальному индексу, E11000)")
        try:
            issue_book(db, DEMO_BOOK, DEMO_READER)
        except Exception as exc:  # демонстрация: покажем тип контролируемой ошибки
            print(type(exc).__name__, "-", exc)

        step("READ (сценарий 1): активные выдачи читателя")
        for item in get_reader_loans(db, DEMO_READER, status="active"):
            print(item["_id"], item["bookId"], item["status"], item["dueAt"].date())

        step("UPDATE: продление выдачи")
        loan = extend_loan(db, loan["_id"])
        print("новый срок", loan["dueAt"].date(), "| продлений:", loan["extensions"])

        step("UPDATE: возврат книги")
        loan = return_book(db, loan["_id"])
        print("статус", loan["status"], "| возвращена", loan["returnedAt"])

        step("Сценарий 3: свободные книги категории Databases (первые 3)")
        for b in search_available_books(db, "Databases", limit=3):
            print(b["_id"], b["title"], "доступно:", b["available"])

        step("Сценарий 2 (агрегация): топ-10 читателей по штрафам за просрочку")
        for row in overdue_report(db):
            print(row)

        step("DELETE: удаление тестовой выдачи")
        delete_loan(db, loan["_id"])
        print("осталось выдач демо-читателя:", len(get_reader_loans(db, DEMO_READER)))

        step("explain: запрос отчёта о просрочках")
        print(plan_summary(db, "loans", {"status": "active", "dueAt": {"$lt": utcnow()}},
                           sort=[("dueAt", 1)], limit=50))

        step("Сверка счётчиков available (ожидается пустой список)")
        print(check_consistency(db))
    finally:
        db.loans.delete_many({"readerId": DEMO_READER})
        db.books.delete_one({"_id": DEMO_BOOK})
        db.readers.delete_one({"_id": DEMO_READER})
        client.close()


if __name__ == "__main__":
    main()
