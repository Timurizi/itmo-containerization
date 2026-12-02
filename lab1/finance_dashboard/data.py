from __future__ import annotations

import hashlib
import io
from pathlib import Path
from typing import BinaryIO, Iterable

import pandas as pd


COLUMN_ALIASES = {
    "date": (
        "Дата операции",
        "Дата",
        "Дата транзакции",
        "Operation date",
        "Transaction date",
    ),
    "payment_date": ("Дата платежа", "Payment date"),
    "amount": (
        "Сумма платежа",
        "Сумма операции",
        "Сумма",
        "Amount",
        "Transaction amount",
    ),
    "category": ("Категория", "Category"),
    "description": (
        "Описание",
        "Назначение платежа",
        "Получатель",
        "Description",
        "Merchant",
    ),
    "status": ("Статус", "Status"),
    "currency": (
        "Валюта платежа",
        "Валюта операции",
        "Валюта",
        "Currency",
    ),
    "card": ("Номер карты", "Карта", "Card"),
    "mcc": ("MCC", "МСС"),
    "cashback": ("Кэшбэк", "Cashback"),
}


def _clean_column_name(value: object) -> str:
    return str(value).replace("\ufeff", "").strip()


def _find_column(columns: Iterable[str], aliases: Iterable[str]) -> str | None:
    normalized = {_clean_column_name(column).casefold(): column for column in columns}
    for alias in aliases:
        if alias.casefold() in normalized:
            return normalized[alias.casefold()]
    return None


def _parse_money(series: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce")
    cleaned = (
        series.astype("string")
        .str.replace("\u00a0", "", regex=False)
        .str.replace(" ", "", regex=False)
        .str.replace(",", ".", regex=False)
        .str.replace(r"[^0-9.\-+]", "", regex=True)
    )
    return pd.to_numeric(cleaned, errors="coerce")


def _decode_csv(payload: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            return payload.decode(encoding)
        except UnicodeDecodeError:
            continue
    return payload.decode("utf-8", errors="replace")


def load_statement(file: str | Path | BinaryIO, filename: str | None = None) -> pd.DataFrame:
    """Read a CSV/XLSX statement without assuming one specific delimiter."""
    if isinstance(file, (str, Path)):
        path = Path(file)
        filename = filename or path.name
        payload = path.read_bytes()
    else:
        payload = file.read()
        filename = filename or getattr(file, "name", "statement.csv")

    suffix = Path(filename).suffix.casefold()
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(io.BytesIO(payload))
    if suffix not in {".csv", ".txt"}:
        raise ValueError(f"Формат {suffix or 'без расширения'} не поддерживается")

    text = _decode_csv(payload)
    # sep=None handles semicolon, comma and tab exports.
    return pd.read_csv(io.StringIO(text), sep=None, engine="python", dtype="string")


def normalize_transactions(raw: pd.DataFrame, source: str = "Выписка") -> pd.DataFrame:
    """Convert a bank export to the canonical transaction schema."""
    if raw.empty:
        raise ValueError("Выписка не содержит операций")

    frame = raw.copy()
    frame.columns = [_clean_column_name(column) for column in frame.columns]
    mapping = {
        key: _find_column(frame.columns, aliases)
        for key, aliases in COLUMN_ALIASES.items()
    }
    missing = [key for key in ("date", "amount") if not mapping[key]]
    if missing:
        known = ", ".join(frame.columns[:8])
        raise ValueError(
            "Не удалось найти обязательные колонки «Дата» и «Сумма». "
            f"Первые колонки файла: {known}"
        )

    result = pd.DataFrame(index=frame.index)
    result["date"] = pd.to_datetime(
        frame[mapping["date"]], dayfirst=True, errors="coerce"
    )
    result["amount"] = _parse_money(frame[mapping["amount"]])

    text_defaults = {
        "description": "Без описания",
        "category": "Без категории",
        "status": "OK",
        "currency": "RUB",
        "card": "",
        "mcc": "",
    }
    for key, default in text_defaults.items():
        column = mapping.get(key)
        result[key] = (
            frame[column].fillna(default).astype("string").str.strip()
            if column
            else default
        )

    cashback_col = mapping.get("cashback")
    result["cashback"] = (
        _parse_money(frame[cashback_col]).fillna(0.0) if cashback_col else 0.0
    )
    result["source"] = source
    result = result.dropna(subset=["date", "amount"]).copy()
    result["description"] = result["description"].replace("", "Без описания")
    result["category"] = result["category"].replace("", "Без категории")
    result["day_name"] = result["date"].dt.day_name()
    result["is_weekend"] = result["date"].dt.dayofweek >= 5

    fingerprint = (
        result["date"].dt.strftime("%Y-%m-%dT%H:%M:%S")
        + "|"
        + result["amount"].round(2).astype(str)
        + "|"
        + result["description"].str.casefold()
        + "|"
        + result["card"].fillna("")
    )
    result["transaction_id"] = fingerprint.map(
        lambda value: hashlib.sha1(value.encode("utf-8")).hexdigest()[:16]
    )
    return result.reset_index(drop=True)


def combine_statements(frames: list[pd.DataFrame]) -> tuple[pd.DataFrame, int]:
    if not frames:
        return pd.DataFrame(), 0
    combined = pd.concat(frames, ignore_index=True)
    before = len(combined)
    combined = combined.drop_duplicates("transaction_id", keep="first")
    return combined.sort_values("date").reset_index(drop=True), before - len(combined)
