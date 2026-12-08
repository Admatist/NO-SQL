"""Подключение к MongoDB, индексы и вспомогательный explain."""
from __future__ import annotations

import os
from typing import Any, Iterable, Optional

from pymongo import ASCENDING, MongoClient

PERF_INDEX_NAME = "idx_status_due"


def get_client(uri: Optional[str] = None, timeout_ms: int = 3000) -> MongoClient:
    """Клиент с коротким таймаутом выбора сервера (быстрый отказ при недоступной БД)."""
    uri = uri or os.environ["MONGO_URI"]
    return MongoClient(
        uri,
        serverSelectionTimeoutMS=timeout_ms,
        connectTimeoutMS=timeout_ms,
        tz_aware=True,
    )


def get_db(client: MongoClient, name: Optional[str] = None):
    return client[name or os.environ.get("MONGO_DB", "lab15_library")]


def ensure_indexes(db, perf_index: bool = True) -> None:
    """Создаёт индексы. Уникальные индексы — часть модели корректности, их не удаляем."""
    # Один читатель не может иметь две АКТИВНЫЕ выдачи одной и той же книги.
    db.loans.create_index(
        [("readerId", ASCENDING), ("bookId", ASCENDING)],
        unique=True,
        partialFilterExpression={"status": "active"},
        name="uniq_active_loan",
    )
    # Уникальный e-mail читателя.
    db.readers.create_index([("email", ASCENDING)], unique=True, name="uniq_reader_email")
    # Сценарий «поиск доступных книг по категории».
    db.books.create_index(
        [("category", ASCENDING), ("available", ASCENDING)], name="idx_category_available"
    )
    # Оптимизация для отчёта о просрочках (в бенчмарке сравнивается «до/после»).
    if perf_index:
        db.loans.create_index(
            [("status", ASCENDING), ("dueAt", ASCENDING)], name=PERF_INDEX_NAME
        )


def _walk_stages(plan: dict) -> Iterable[str]:
    if "queryPlan" in plan:  # MongoDB 7: слот-ориентированный исполнитель
        plan = plan["queryPlan"]
    if "stage" in plan:
        yield plan["stage"]
    if "inputStage" in plan:
        yield from _walk_stages(plan["inputStage"])
    for child in plan.get("inputStages", []):
        yield from _walk_stages(child)


def plan_summary(db, collection: str, flt: dict, sort: Optional[list] = None, limit: int = 0) -> dict[str, Any]:
    """Краткий итог explain('executionStats') для find-запроса."""
    cmd: dict[str, Any] = {"find": collection, "filter": flt}
    if sort:
        cmd["sort"] = {k: v for k, v in sort}
    if limit:
        cmd["limit"] = limit
    res = db.command({"explain": cmd, "verbosity": "executionStats"})
    stats = res["executionStats"]
    return {
        "stages": list(_walk_stages(res["queryPlanner"]["winningPlan"])),
        "nReturned": stats["nReturned"],
        "totalKeysExamined": stats["totalKeysExamined"],
        "totalDocsExamined": stats["totalDocsExamined"],
        "executionTimeMillis": stats["executionTimeMillis"],
    }
