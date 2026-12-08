"""Загрузка синтетических данных (никаких реальных персональных данных).

Запуск:  python -m scripts.load_data --books 300 --readers 500 --loans 5000
Скрипт ПЕРЕСОЗДАЁТ коллекции books/readers/loans и работает только с БД, имя которой начинается с «lab15».
"""
from __future__ import annotations

import argparse
import random
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone

from library.db import ensure_indexes, get_client, get_db
from library.logic import LOAN_DAYS

CATEGORIES = ["Databases", "Programming", "Mathematics", "Networks",
              "Fiction", "History", "Physics", "Economics"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--books", type=int, default=300)
    ap.add_argument("--readers", type=int, default=500)
    ap.add_argument("--loans", type=int, default=5000)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    client = get_client()
    db = get_db(client)
    if not db.name.startswith("lab15"):
        sys.exit(f"Отказ: имя БД '{db.name}' не начинается с 'lab15' (защита от порчи чужих данных)")

    rng = random.Random(args.seed)
    now = datetime.now(timezone.utc).replace(microsecond=0)

    for name in ("books", "readers", "loans"):
        db.drop_collection(name)
    ensure_indexes(db)

    copies = {i: rng.randint(1, 5) for i in range(1, args.books + 1)}
    active_per_book: Counter = Counter()
    active_pairs: set = set()
    loans = []
    for _ in range(args.loans):
        book = rng.randint(1, args.books)
        reader = rng.randint(1, args.readers)
        can_be_active = (book, reader) not in active_pairs and active_per_book[book] < copies[book]
        if rng.random() < 0.30 and can_be_active:
            issued = (now - timedelta(days=rng.uniform(0, 45))).replace(microsecond=0)
            status, returned = "active", None
            active_pairs.add((book, reader))
            active_per_book[book] += 1
        else:
            issued = (now - timedelta(days=rng.uniform(15, 150))).replace(microsecond=0)
            returned = min(issued + timedelta(days=rng.uniform(1, 25)), now).replace(microsecond=0)
            status = "returned"
        loans.append({
            "bookId": book, "readerId": reader, "issuedAt": issued,
            "dueAt": issued + timedelta(days=LOAN_DAYS),
            "returnedAt": returned, "status": status, "extensions": 0,
        })

    books = [{
        "_id": i, "title": f"Synthetic Book {i:04d}", "author": f"Author {rng.randint(1, 80):02d}",
        "category": rng.choice(CATEGORIES), "copies": c, "available": c - active_per_book[i],
    } for i, c in copies.items()]
    readers = [{
        "_id": i, "name": f"Reader {i:04d}", "email": f"reader{i:04d}@example.test",
        "registeredAt": now - timedelta(days=rng.randint(200, 900)),
    } for i in range(1, args.readers + 1)]

    db.books.insert_many(books)
    db.readers.insert_many(readers)
    db.loans.insert_many(loans, ordered=False)

    active = db.loans.count_documents({"status": "active"})
    overdue = db.loans.count_documents({"status": "active", "dueAt": {"$lt": now}})
    print(f"БД: {db.name} | MongoDB {client.server_info()['version']}")
    print(f"books={db.books.count_documents({})} readers={db.readers.count_documents({})} "
          f"loans={db.loans.count_documents({})} (active={active}, просрочено={overdue})")


if __name__ == "__main__":
    main()
