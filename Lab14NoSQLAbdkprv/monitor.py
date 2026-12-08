import csv
import os
import random
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

import matplotlib.pyplot as plt
from pymongo import MongoClient


def percentile(sorted_values: list[float], q: float) -> float | None:
    if not sorted_values:
        return None
    idx = min(len(sorted_values) - 1, max(0, int((len(sorted_values) - 1) * q + 0.5)))
    return round(sorted_values[idx], 3)


def run_experiment(
    records_count: int = 500,
    reads_count: int = 200,
    warmup_count: int = 20,
    seed: int = 14,
) -> dict:
    uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    client = MongoClient(uri, serverSelectionTimeoutMS=3000)
    client.admin.command("ping")

    db = client["lab14_monitoring"]
    coll = db["books"]

    # Удаляем только учебные записи текущего лабораторного стенда
    coll.delete_many({"source": "lab14_library"})

    books_docs = [
        {
            "source": "lab14_library",
            "book_id": f"BK-{i:04d}",
            "title": f"Учебное издание №{i}",
            "category": "databases" if i % 2 == 0 else "algorithms",
            "available": True,
        }
        for i in range(records_count)
    ]
    coll.insert_many(books_docs)

    rng = random.Random(seed)
    query_ids = [f"BK-{rng.randrange(records_count):04d}" for _ in range(reads_count)]

    # Прогрев (warmup) — не записываем в итоговый CSV
    for _ in range(warmup_count):
        warm_id = f"BK-{rng.randrange(records_count):04d}"
        try:
            coll.find_one({"source": "lab14_library", "book_id": warm_id})
        except Exception:
            pass

    rows = []
    start_batch = time.perf_counter()

    for book_id in query_ids:
        started = time.perf_counter()
        success = 1
        try:
            doc = coll.find_one({"source": "lab14_library", "book_id": book_id})
            if doc is None:
                success = 0
        except Exception:
            success = 0
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        rows.append(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "book_id": book_id,
                "latency_ms": round(elapsed_ms, 3),
                "success": success,
            }
        )

    total_duration_sec = max(time.perf_counter() - start_batch, 1e-9)
    client.close()

    with open("metrics.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["timestamp", "book_id", "latency_ms", "success"]
        )
        writer.writeheader()
        writer.writerows(rows)

    ok_latencies = sorted(r["latency_ms"] for r in rows if r["success"] == 1)
    errors_count = sum(1 for r in rows if r["success"] != 1)
    total_requests = len(rows)

    p50 = percentile(ok_latencies, 0.50)
    p95 = percentile(ok_latencies, 0.95)
    p99 = percentile(ok_latencies, 0.99)
    avg_ms = round(statistics.mean(ok_latencies), 3) if ok_latencies else None
    error_rate_pct = round((errors_count / total_requests) * 100.0, 2) if total_requests else 0.0
    throughput_rps = round(total_requests / total_duration_sec, 2)

    Path("charts").mkdir(exist_ok=True)

    # 1. Задержка по номеру запроса
    plt.figure(figsize=(8, 4))
    plt.plot(range(1, len(ok_latencies) + 1), ok_latencies)
    plt.xlabel("Номер успешного запроса")
    plt.ylabel("Latency, мс")
    plt.title("Электронная библиотека: задержка поиска по book_id")
    plt.tight_layout()
    plt.savefig("charts/latency.png", dpi=160)
    plt.close()

    # 2. Гистограмма распределения задержек
    plt.figure(figsize=(8, 4))
    plt.hist(ok_latencies, bins=15)
    plt.xlabel("Latency, мс")
    plt.ylabel("Число запросов")
    plt.title("Распределение задержек (book_id)")
    plt.tight_layout()
    plt.savefig("charts/histogram.png", dpi=160)
    plt.close()

    # 3. Успешные запросы и ошибки
    plt.figure(figsize=(6, 4))
    plt.bar(["Успех", "Ошибка"], [total_requests - errors_count, errors_count])
    plt.ylabel("Число запросов")
    plt.title("Результат чтений по book_id")
    plt.tight_layout()
    plt.savefig("charts/results.png", dpi=160)
    plt.close()

    return {
        "requests": total_requests,
        "errors": errors_count,
        "error_rate_pct": error_rate_pct,
        "avg_ms": avg_ms,
        "p50_ms": p50,
        "p95_ms": p95,
        "p99_ms": p99,
        "duration_sec": round(total_duration_sec, 3),
        "throughput_rps": throughput_rps,
    }


if __name__ == "__main__":
    for run_idx in range(1, 4):
        summary = run_experiment(records_count=500, reads_count=200, seed=100 + run_idx)
        print(f"Run {run_idx}: {summary}")