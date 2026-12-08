"""Сценарий отказа: недоступность БД и время восстановления.

Только на ЛОКАЛЬНОМ учебном стенде. Порядок:
  1) python -m scripts.failure_check          (запустить, оставить работать)
  2) в другом терминале: docker compose stop mongo      -> приложение отвечает ServiceUnavailable
  3) через 10–20 с:      docker compose start mongo     -> фиксируется время восстановления
Скрипт сам БД не останавливает.
"""
from __future__ import annotations

import argparse
import time

from library.db import get_client, get_db
from library.service import ServiceUnavailable, get_reader_loans


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-seconds", type=int, default=180)
    ap.add_argument("--interval", type=float, default=1.0)
    args = ap.parse_args()

    db = get_db(get_client(timeout_ms=1000))
    down_since = None
    t0 = time.time()
    print("Опрос запущен. Остановите и затем запустите mongo в другом терминале...")
    while time.time() - t0 < args.max_seconds:
        t = time.time()
        try:
            get_reader_loans(db, 1, limit=1)
            if down_since is not None:
                print(f"[{time.strftime('%H:%M:%S')}] ВОССТАНОВЛЕНО. Простой: {t - down_since:.1f} с")
                return
            print(f"[{time.strftime('%H:%M:%S')}] OK")
        except ServiceUnavailable as exc:
            if down_since is None:
                down_since = t
            print(f"[{time.strftime('%H:%M:%S')}] ServiceUnavailable (контролируемая ошибка): {exc}")
        time.sleep(args.interval)
    print("Время ожидания вышло.", "БД так и не вернулась." if down_since else "Отказ не наблюдался.")


if __name__ == "__main__":
    main()
