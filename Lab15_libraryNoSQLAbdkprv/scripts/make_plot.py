"""График P95 по режимам из results/summary.csv.  Запуск: python -m scripts.make_plot"""
from __future__ import annotations

import csv
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RESULTS = Path(__file__).resolve().parent.parent / "results"
LABELS = {"baseline": "До (без индекса)", "optimized": "После (индекс status+dueAt)"}


def main() -> None:
    path = RESULTS / "summary.csv"
    if not path.exists():
        sys.exit("Нет results/summary.csv — сначала запустите python -m scripts.benchmark")
    p95: dict[str, list[float]] = defaultdict(list)
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            p95[row["mode"]].append(float(row["p95_ms"]))

    modes = [m for m in ("baseline", "optimized") if m in p95]
    fig, ax = plt.subplots(figsize=(6, 4))
    means = [statistics.mean(p95[m]) for m in modes]
    ax.bar(range(len(modes)), means, color=["#9aa5b1", "#2f6fb0"][: len(modes)], width=0.5)
    for i, m in enumerate(modes):
        ax.scatter([i] * len(p95[m]), p95[m], color="black", zorder=3, s=18)
        ax.text(i, means[i], f"{means[i]:.2f}", ha="center", va="bottom")
    ax.set_xticks(range(len(modes)), [LABELS[m] for m in modes])
    ax.set_ylabel("P95, мс (среднее по повторам, точки — отдельные повторы)")
    ax.set_title("Отчёт о просрочках: P95 по режимам")
    fig.tight_layout()
    out = RESULTS / "p95.png"
    fig.savefig(out, dpi=150)
    print("график сохранён:", out)


if __name__ == "__main__":
    main()
