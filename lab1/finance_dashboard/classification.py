from __future__ import annotations

import pandas as pd


INCOME_CATEGORIES = {
    "зарплата",
    "проценты",
    "бонусы",
    "кэшбэк",
    "дивиденды",
}
TRANSFER_CATEGORIES = {"переводы", "перевод", "денежные переводы"}
INTERNAL_MARKERS = (
    "между своими счетами",
    "закрытия накопительного счета",
    "с собственного счета",
)
FINAM_MARKERS = ("финам банк", "finam bank", "финам")

CATEGORY_RENAMES = {
    "Фастфуд": "Кафе и рестораны",
    "Рестораны": "Кафе и рестораны",
    "Супермаркеты": "Продукты",
    "Каршеринг": "Транспорт",
    "Такси": "Транспорт",
    "Местный транспорт": "Транспорт",
    "Самокаты": "Транспорт",
    "Заправки": "Транспорт",
    "Платные дороги": "Транспорт",
    "Ж/д билеты": "Путешествия",
    "Авиабилеты": "Путешествия",
    "Аптеки": "Здоровье",
    "Медицина": "Здоровье",
    "Мобильная связь": "Связь и сервисы",
    "Связь": "Связь и сервисы",
    "Сервис": "Связь и сервисы",
    "Одежда и обувь": "Покупки",
    "Маркетплейсы": "Покупки",
    "Гаджеты и техника": "Покупки",
    "Различные товары": "Покупки",
    "Ремонт и мебель": "Дом",
    "ЖКХ": "Дом",
    "Тренировки": "Спорт и красота",
    "Красота": "Спорт и красота",
    "Развлечения": "Досуг",
    "Кино": "Досуг",
    "Цифровые товары": "Досуг",
    "Образование": "Образование",
    "Цветы": "Подарки",
    "Наличные": "Наличные",
    "Финансы": "Финансовые сервисы",
}


def _contains_any(text: str, markers: tuple[str, ...]) -> bool:
    folded = text.casefold()
    return any(marker in folded for marker in markers)


def classify_transactions(transactions: pd.DataFrame) -> pd.DataFrame:
    """Add explainable cash-flow labels to normalized transactions."""
    result = transactions.copy()
    result["flow_type"] = "expense"
    result["analysis_category"] = result["category"].map(CATEGORY_RENAMES).fillna(
        result["category"]
    )
    result["confidence"] = "Высокая"
    result["rationale"] = "Покупка: использована категория банка"
    result["is_spending"] = result["amount"] < 0
    result["is_income"] = False
    result["is_savings"] = False
    result["needs_review"] = False

    for index, row in result.iterrows():
        amount = float(row["amount"])
        category = str(row["category"]).strip()
        category_folded = category.casefold()
        description = str(row["description"]).strip()
        status = str(row["status"]).strip().casefold()

        if status not in {"ok", "completed", "успешно", "исполнен", "проведен"}:
            result.loc[index, [
                "flow_type",
                "analysis_category",
                "confidence",
                "rationale",
                "is_spending",
            ]] = [
                "excluded",
                "Неуспешные операции",
                "Высокая",
                "Операция не исполнена и исключена из расчётов",
                False,
            ]
            continue

        if _contains_any(description, FINAM_MARKERS):
            result.loc[index, [
                "flow_type",
                "analysis_category",
                "confidence",
                "rationale",
                "is_spending",
                "is_savings",
            ]] = [
                "savings",
                "Накопления · ФИНАМ",
                "Высокая",
                "Перевод в ФИНАМ БАНК считается пополнением накоплений",
                False,
                amount < 0,
            ]
            continue

        if _contains_any(description, INTERNAL_MARKERS):
            result.loc[index, [
                "flow_type",
                "analysis_category",
                "confidence",
                "rationale",
                "is_spending",
            ]] = [
                "internal",
                "Между своими счетами",
                "Высокая",
                "Внутренний перевод не является доходом или расходом",
                False,
            ]
            continue

        if amount > 0:
            if category_folded in INCOME_CATEGORIES:
                result.loc[index, [
                    "flow_type",
                    "analysis_category",
                    "rationale",
                    "is_spending",
                    "is_income",
                ]] = [
                    "income",
                    "Доход · " + category,
                    "Поступление отнесено банком к доходной категории",
                    False,
                    True,
                ]
            elif category_folded in TRANSFER_CATEGORIES:
                result.loc[index, [
                    "flow_type",
                    "analysis_category",
                    "rationale",
                    "is_spending",
                ]] = [
                    "transfer_in",
                    "Входящие переводы",
                    "Входящий перевод показан в денежном потоке, но не как заработок",
                    False,
                ]
            else:
                result.loc[index, [
                    "flow_type",
                    "rationale",
                    "is_spending",
                ]] = [
                    "refund",
                    "Положительная операция в расходной категории считается возвратом",
                    False,
                ]
            continue

        if category_folded in TRANSFER_CATEGORIES:
            if bool(row["is_weekend"]):
                result.loc[index, [
                    "flow_type",
                    "analysis_category",
                    "confidence",
                    "rationale",
                    "is_spending",
                ]] = [
                    "expense",
                    "Совместные расходы и долги",
                    "Средняя",
                    "Перевод человеку в выходной: вероятна оплата общего счёта",
                    True,
                ]
            else:
                result.loc[index, [
                    "flow_type",
                    "analysis_category",
                    "confidence",
                    "rationale",
                    "is_spending",
                    "needs_review",
                ]] = [
                    "transfer_review",
                    "Переводы · требуют проверки",
                    "Низкая",
                    "Перевод человеку в будний день: назначение неоднозначно",
                    False,
                    True,
                ]

    return result
