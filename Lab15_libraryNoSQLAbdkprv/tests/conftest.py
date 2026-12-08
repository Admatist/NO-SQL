import os
from datetime import datetime, timezone

import pytest

NOW = datetime(2026, 6, 15, 12, 0, tzinfo=timezone.utc)


@pytest.fixture()
def db():
    """Чистая тестовая БД (имя должно начинаться с lab15). Нужен MONGO_URI."""
    uri = os.environ.get("MONGO_URI")
    if not uri:
        pytest.skip("MONGO_URI не задан: интеграционные тесты пропущены")
    from library.db import ensure_indexes, get_client

    client = get_client(uri, timeout_ms=3000)
    try:
        client.admin.command("ping")
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"MongoDB недоступна: {exc}")

    name = os.environ.get("MONGO_TEST_DB", "lab15_library_test")
    assert name.startswith("lab15"), "Тесты разрешены только в БД lab15*"
    d = client[name]
    for c in ("books", "readers", "loans"):
        d.drop_collection(c)
    ensure_indexes(d)
    d.books.insert_many([
        {"_id": 1, "title": "One copy", "author": "A", "category": "Databases", "copies": 1, "available": 1},
        {"_id": 2, "title": "Two copies", "author": "B", "category": "Databases", "copies": 2, "available": 2},
    ])
    d.readers.insert_many([
        {"_id": i, "name": f"Reader {i:02d}", "email": f"r{i}@example.test"} for i in range(1, 11)
    ])
    yield d
    for c in ("books", "readers", "loans"):
        d.drop_collection(c)
    client.close()
