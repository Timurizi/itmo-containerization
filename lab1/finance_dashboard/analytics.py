from __future__ import annotations

import pandas as pd


def apply_review_policy(
    frame: pd.DataFrame, count_weekday_transfers: bool = False
) -> pd.DataFrame:
    result = frame.copy()
    if count_weekday_transfers:
        mask = result["flow_type"].eq("transfer_review")
        result.loc[mask, "is_spending"] = True
        result.loc[mask, "analysis_category"] = "Совместные расходы и долги"
        result.loc[mask, "rationale"] = (
            "Учтено как расход по выбранному сценарию анализа"
        )
    return result


def metrics(frame: pd.DataFrame) -> dict[str, float]:
    income = frame.loc[frame["is_income"], "amount"].sum()
    expenses = -frame.loc[frame["is_spending"], "amount"].sum()
    refunds = frame.loc[frame["flow_type"].eq("refund"), "amount"].sum()
    net_spending = max(float(expenses - refunds), 0.0)
    savings = -frame.loc[
        frame["is_savings"] & frame["amount"].lt(0), "amount"
    ].sum()
    transfer_in = frame.loc[frame["flow_type"].eq("transfer_in"), "amount"].sum()
    cashflow = frame.loc[
        ~frame["flow_type"].isin(["excluded", "internal"]), "amount"
    ].sum()
    return {
        "income": float(income),
        "gross_expenses": float(expenses),
        "refunds": float(refunds),
        "net_spending": float(net_spending),
        "savings": float(savings),
        "transfer_in": float(transfer_in),
        "cashflow": float(cashflow),
        "free_after_savings": float(income - net_spending - savings),
    }


def monthly_summary(frame: pd.DataFrame) -> pd.DataFrame:
    data = frame.copy()
    data["month"] = data["date"].dt.to_period("M").dt.to_timestamp()
    data["Доходы"] = data["amount"].where(data["is_income"], 0)
    data["Расходы"] = (-data["amount"]).where(data["is_spending"], 0)
    data["Возвраты"] = data["amount"].where(data["flow_type"].eq("refund"), 0)
    data["Накопления"] = (-data["amount"]).where(data["is_savings"], 0)
    grouped = (
        data.groupby("month")[["Доходы", "Расходы", "Возвраты", "Накопления"]]
        .sum()
        .reset_index()
    )
    grouped["Расходы"] = (grouped["Расходы"] - grouped["Возвраты"]).clip(lower=0)
    return grouped.drop(columns="Возвраты")


def category_summary(frame: pd.DataFrame) -> pd.DataFrame:
    expenses = frame.loc[frame["is_spending"]].copy()
    expenses["value"] = -expenses["amount"]
    refunds = frame.loc[frame["flow_type"].eq("refund")].copy()
    refunds["value"] = -refunds["amount"]
    combined = pd.concat([expenses, refunds], ignore_index=True)
    if combined.empty:
        return pd.DataFrame(columns=["analysis_category", "amount", "transactions"])
    result = (
        combined.groupby("analysis_category")
        .agg(amount=("value", "sum"), transactions=("transaction_id", "count"))
        .reset_index()
    )
    result["amount"] = result["amount"].clip(lower=0)
    return result.loc[result["amount"].gt(0)].sort_values("amount", ascending=False)
