"""Микробенчмарк «до/после индекса» для запроса отчёта о просрочках.

Запуск:  python -m scripts.benchmark
Последовательный микробенчмарк (не конкурентный нагрузочный тест).
Режимы: baseline (без индекса idx_status_due) и optimized (с индексом). Уникальные индексы не трогаем.
Протокол: прогрев соединения и запроса, 3 повтора по 200 операций в каждом режиме,
одинаковые данные и запросы. Все сырые замеры сохраняются в results/.
"""
from __future__ import annotations

import csv
import json
import platform
import sys
from datetime import timedelta
from math import ceil
from pathlib import Path
from time import perf_counter

import pymongo

from library.db import PERF_INDEX_NAME, get_client, get_db, plan_summary
from library.service import utcnow

REPEATS, OPS, WARMUP = 3, 200, 30
RESULTS = Path(__file__).resolve().parent.parent / "results"


def percentile(sorted_values: list[float], q: float):
    return sorted_values[ceil(q * len(sorted_values)) - 1] if sorted_values else None


def query_args(ref, i):
    flt = {"status": "active", "dueAt": {"$lt": ref + timedelta(days=i % 30)}}
    return flt


def run_query(coll, ref, i):
    return list(coll.find(query_args(ref, i)).sort("dueAt", 1).limit(50))


def set_mode(coll, mode: str) -> None:
    exists = PERF_INDEX_NAME in coll.index_information()
    if mode == "baseline" and exists:
        coll.drop_index(PERF_INDEX_NAME)
    if mode == "optimized" and not exists:
        coll.create_index([("status", 1), ("dueAt", 1)], name=PERF_INDEX_NAME)


def main() -> None:
    client = get_client()
    db = get_db(client)
    coll = db.loans
    client.admin.command("ping")
    n = coll.count_documents({})
    if n < 1000:
        sys.exit(f"В loans только {n} записей, нужно ≥ 1000. Запустите python -m scripts.load_data")

    RESULTS.mkdir(exist_ok=True)
    ref = utcnow()
    raw, summary, explains = [], [], {}

    for mode in ("baseline", "optimized"):
        set_mode(coll, mode)
        for i in range(WARMUP):  # прогрев
            run_query(coll, ref, i)
        explains[mode] = plan_summary(
            db, "loans", query_args(ref, 0), sort=[("dueAt", 1)], limit=50)

        for rep in range(1, REPEATS + 1):
            lat, errors = [], 0
            start = perf_counter()
            for i in range(OPS):
                t = perf_counter()
                try:
                    run_query(coll, ref, i)
                    ms = (perf_counter() - t) * 1000
                    lat.append(ms)
                    raw.append((mode, rep, i, round(ms, 4)))
                except Exception:
                    errors += 1
            elapsed = perf_counter() - start
            lat.sort()
            summary.append({
                "mode": mode, "repeat": rep,
                "p50_ms": round(percentile(lat, 0.50), 4), "p95_ms": round(percentile(lat, 0.95), 4),
                "p99_ms": round(percentile(lat, 0.99), 4),
                "ops_per_s": round(len(lat) / elapsed, 2), "errors": errors,
            })
            s = summary[-1]
            print(f"{mode:9s} #{rep}: P50/P95/P99 = {s['p50_ms']}/{s['p95_ms']}/{s['p99_ms']} мс, "
                  f"{s['ops_per_s']} оп/с, ошибок {errors}")

    with (RESULTS / "raw_latencies.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["mode", "repeat", "op", "latency_ms"])
        w.writerows(raw)
    with (RESULTS / "summary.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0]))
        w.writeheader()
        w.writerows(summary)
    (RESULTS / "explain.json").write_text(json.dumps(explains, indent=2, ensure_ascii=False), encoding="utf-8")
    (RESULTS / "env.json").write_text(json.dumps({
        "mongodb": client.server_info()["version"], "pymongo": pymongo.version,
        "python": platform.python_version(), "os": platform.platform(),
        "loans_count": n, "reference_time_utc": ref.isoformat(),
        "repeats": REPEATS, "ops_per_repeat": OPS, "warmup": WARMUP,
    }, indent=2), encoding="utf-8")

    print("\nexplain baseline :", explains["baseline"])
    print("explain optimized:", explains["optimized"])
    client.close()

    from scripts.make_plot import main as plot
    plot()


if __name__ == "__main__":
    main()
