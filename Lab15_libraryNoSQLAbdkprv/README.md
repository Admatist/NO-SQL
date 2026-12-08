# Лабораторная №15 — NoSQL-подсистема «Библиотека» (вариант 2, MongoDB)

Учебный прототип: выдачи и возвраты книг, контроль просрочек, агрегация штрафов.
Студент: Талгатов Нурбол, группа ИС 24/22. Дисциплина «Проектирование и применение NoSQL-технологий».

> Используйте только локальный учебный стенд. Пароли и токены не публикуются; данные синтетические.

## Что внутри

| Путь | Назначение |
|---|---|
| `library/service.py` | операции: выдача, возврат, продление, удаление, чтение, агрегация просрочек, сверка счётчиков |
| `library/db.py` | подключение (таймаут 3 с), индексы, `plan_summary` (explain) |
| `library/logic.py` | чистая логика (срок, штраф, дни просрочки) |
| `scripts/load_data.py` | синтетические данные (по умолчанию 300 книг, 500 читателей, 5000 выдач) |
| `scripts/demo.py` | демонстрация CRUD + 3 сценария доступа |
| `scripts/benchmark.py` | замеры «до/после индекса», график P95 |
| `scripts/failure_check.py` | сценарий отказа и время восстановления |
| `tests/` | функциональные тесты, права доступа, ошибка при недоступной БД |
| `docs/ADR.md`, `docs/architecture.png`, `docs/data_model.png` | архитектура, модель, решения |
| `docs/DEFENSE.md` | ответы на контрольные вопросы и сценарий защиты |
| `results/` | сырые замеры и графики (заполняются после запуска бенчмарка) |

## Быстрый запуск

Нужны Docker и Python 3.10+.

```bash
cp .env.example .env            # задайте свои пароли; пароли в URI должны совпадать
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

docker compose up -d            # MongoDB 7.0 на 127.0.0.1:27017, пользователи app_lab и ro_lab
set -a; source .env; set +a     # экспорт MONGO_URI, MONGO_URI_RO и др.

python -m scripts.load_data     # синтетические данные
python -m scripts.demo          # демонстрация CRUD и сценариев
python -m pytest -v -rs         # тесты (без MONGO_URI интеграционные пропускаются)
python -m scripts.benchmark     # замеры → results/
```

Версии ПО фиксируются автоматически: `results/env.json` (MongoDB, pymongo, Python, ОС, объём данных).
Пользователи создаются только при первом старте пустого тома; чтобы пересоздать стенд: `docker compose down -v`.

## Сценарии доступа (Access Patterns)

1. **Выдачи читателя** — `get_reader_loans`: фильтр `readerId` (+`status`), сортировка по `issuedAt`.
2. **Отчёт о просрочках** — `overdue_report`: `$match` → `$addFields($dateDiff)` → `$group` → `$sort` → `$limit` → `$lookup`.
3. **Свободные книги категории** — `search_available_books`: индекс `{category, available}`.

CRUD: `issue_book` (create), `get_reader_loans` (read), `extend_loan` / `return_book` (update), `delete_loan` (delete).

## Тестирование и отказ

- `python -m pytest -v -rs` — функциональные тесты, параллельная выдача последней копии, права read-only, ошибка при недоступной БД.
- Только логика без БД: `python -m pytest tests/test_logic.py`.
- Отказ: `python -m scripts.failure_check`, затем в другом терминале `docker compose stop mongo`, через 10–20 с `docker compose start mongo`.
  Скрипт покажет контролируемые ошибки `ServiceUnavailable` и время простоя.

## Ограничения прототипа

- Одиночный `mongod` без реплики: нет транзакций и репликации. Выдача = условный `$inc` + вставка + компенсация;
  при падении процесса между шагами счётчик может разойтись — `check_consistency` находит такие случаи.
- Бенчмарк последовательный (один клиент); конкурентный сценарий — по методике лабораторной №12.
- Штраф (50 за день) и срок (14 дней, 2 продления) — параметры модели в `library/logic.py`.
- Аутентификация без TLS допустима только на localhost.
