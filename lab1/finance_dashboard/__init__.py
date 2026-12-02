"""Core logic for the personal finance dashboard."""

from .classification import classify_transactions
from .data import load_statement, normalize_transactions

__all__ = ["classify_transactions", "load_statement", "normalize_transactions"]
