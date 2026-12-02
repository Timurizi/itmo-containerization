from __future__ import annotations

import pandas as pd

from finance_dashboard.analytics import apply_review_policy, metrics
from finance_dashboard.classification import classify_transactions
from finance_dashboard.data import normalize_transactions


def make_frame(rows: list[tuple[str, str, str, str, str]]) -> pd.DataFrame:
    raw = pd.DataFrame(
        rows,
        columns=[
            "Дата операции",
            "Сумма платежа",
            "Категория",
            "Описание",
            "Статус",
        ],
    )
    return classify_transactions(normalize_transactions(raw))


def test_finam_is_savings_not_spending() -> None:
    frame = make_frame(
        [
            ("08.01.2026 12:00:00", "-10000,00", "Наличные", "Финам Банк", "OK")
        ]
    )
    row = frame.iloc[0]
    assert row["flow_type"] == "savings"
    assert row["analysis_category"] == "Накопления · ФИНАМ"
    assert bool(row["is_savings"])
    assert not bool(row["is_spending"])
    assert metrics(frame)["savings"] == 10_000


def test_weekend_person_transfer_is_probable_expense() -> None:
    # 10 January 2026 is Saturday.
    frame = make_frame(
        [("10.01.2026 18:00:00", "-1234,00", "Переводы", "Получатель А.", "OK")]
    )
    row = frame.iloc[0]
    assert bool(row["is_weekend"])
    assert bool(row["is_spending"])
    assert row["analysis_category"] == "Совместные расходы и долги"
    assert row["confidence"] == "Средняя"


def test_weekday_person_transfer_is_reviewable() -> None:
    # 12 January 2026 is Monday.
    frame = make_frame(
        [("12.01.2026 09:00:00", "-2345,00", "Переводы", "Получатель Б.", "OK")]
    )
    row = frame.iloc[0]
    assert not bool(row["is_weekend"])
    assert not bool(row["is_spending"])
    assert bool(row["needs_review"])

    conservative = apply_review_policy(frame, count_weekday_transfers=True)
    assert bool(conservative.iloc[0]["is_spending"])


def test_income_refund_internal_and_failed_are_separate() -> None:
    frame = make_frame(
        [
            ("01.07.2026 10:00:00", "100000,00", "Зарплата", "Зарплата", "OK"),
            ("02.07.2026 10:00:00", "500,00", "Такси", "Возврат", "OK"),
            (
                "03.07.2026 10:00:00",
                "-10000,00",
                "Переводы",
                "Между своими счетами",
                "OK",
            ),
            ("04.07.2026 10:00:00", "-700,00", "Фастфуд", "Кофе", "FAILED"),
        ]
    )
    assert frame["flow_type"].tolist() == [
        "income",
        "refund",
        "internal",
        "excluded",
    ]
    result = metrics(frame)
    assert result["income"] == 100_000
    assert result["gross_expenses"] == 0
    assert result["refunds"] == 500
