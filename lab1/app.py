from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from finance_dashboard.analytics import (
    apply_review_policy,
    category_summary,
    metrics,
    monthly_summary,
)
from finance_dashboard.classification import classify_transactions
from finance_dashboard.data import combine_statements, load_statement, normalize_transactions
from finance_dashboard.demo import make_demo_transactions


APP_DIR = Path(__file__).resolve().parent
LOCAL_CONFIG = Path(
    os.environ.get("FINANCE_DASHBOARD_CONFIG", APP_DIR / ".finance_dashboard.json")
)
RUSSIAN_MONTHS = {
    1: "янв",
    2: "фев",
    3: "мар",
    4: "апр",
    5: "май",
    6: "июн",
    7: "июл",
    8: "авг",
    9: "сен",
    10: "окт",
    11: "ноя",
    12: "дек",
}


def rub(value: float, signed: bool = False) -> str:
    prefix = "+" if signed and value > 0 else ""
    return f"{prefix}{value:,.0f} ₽".replace(",", " ")


def percent(value: float) -> str:
    return f"{value:.1f}%".replace(".", ",")


def load_local_config() -> dict:
    if not LOCAL_CONFIG.exists():
        return {}
    try:
        return json.loads(LOCAL_CONFIG.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


@st.cache_data(show_spinner=False)
def prepare_file(payload: bytes, filename: str) -> pd.DataFrame:
    from io import BytesIO

    raw = load_statement(BytesIO(payload), filename)
    return normalize_transactions(raw, source=filename)


@st.cache_data(show_spinner=False)
def prepare_path(path: str) -> pd.DataFrame:
    raw = load_statement(path)
    return normalize_transactions(raw, source=Path(path).name)


@st.cache_data(show_spinner=False)
def prepare_demo() -> pd.DataFrame:
    return make_demo_transactions()


def apply_editor_decisions(frame: pd.DataFrame, edited: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    if edited.empty:
        return result
    spending = edited.set_index("transaction_id")["Учитывать как расход"]
    categories = edited.set_index("transaction_id")["Категория анализа"]
    mask = result["transaction_id"].isin(spending.index)
    result.loc[mask, "is_spending"] = (
        result.loc[mask, "transaction_id"].map(spending).fillna(False).astype(bool)
    )
    result.loc[mask, "analysis_category"] = (
        result.loc[mask, "transaction_id"].map(categories).fillna(
            "Совместные расходы и долги"
        )
    )
    result.loc[mask & result["is_spending"], "flow_type"] = "expense"
    result.loc[mask & result["is_spending"], "rationale"] = (
        "Решение подтверждено вручную в дашборде"
    )
    return result


def style_chart(figure: go.Figure, height: int = 350) -> go.Figure:
    figure.update_layout(
        height=height,
        margin=dict(l=8, r=8, t=35, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, Arial, sans-serif", color="#28323C"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        hoverlabel=dict(bgcolor="white"),
    )
    figure.update_xaxes(showgrid=False)
    figure.update_yaxes(gridcolor="#E9EDF0", zeroline=False)
    return figure


st.set_page_config(
    page_title="Мои деньги",
    page_icon="◉",
    layout="wide",
    initial_sidebar_state="expanded",
)
st.markdown(
    """
    <style>
      :root { --ink:#16202A; --muted:#66717D; --green:#0E7C66; --paper:#F5F7F6; }
      .stApp { background: var(--paper); }
      [data-testid="stSidebar"] { background:#17222B; }
      [data-testid="stSidebar"] * { color:#F7FAF8; }
      [data-testid="stMetric"] {
        background:white; border:1px solid #E4E9E6; border-radius:16px;
        padding:18px 20px; box-shadow:0 3px 14px rgba(16,36,30,.04);
      }
      [data-testid="stMetricLabel"] { color:#647078; }
      [data-testid="stMetricValue"] { color:#17222B; }
      div[data-testid="stPlotlyChart"] {
        background:white; border:1px solid #E4E9E6; border-radius:16px;
        padding:8px;
      }
      .hero {
        padding:12px 0 16px 0; display:flex; justify-content:space-between;
        align-items:flex-end; gap:24px;
      }
      .hero h1 { font-size:2.25rem; color:#14212A; margin:0; letter-spacing:-.04em; }
      .hero p { color:#68747C; margin:.35rem 0 0; }
      .pill {
        display:inline-block; background:#DFF2EC; color:#0E6E5B;
        padding:6px 11px; border-radius:999px; font-size:.83rem; font-weight:600;
      }
      .insight {
        background:white; border:1px solid #E4E9E6; border-left:4px solid #E5A43B;
        border-radius:14px; padding:15px 17px; margin-bottom:10px; color:#29353D;
      }
      .insight strong { color:#17222B; }
      .small-note { color:#6D7880; font-size:.88rem; }
      h2, h3 { color:#17222B; letter-spacing:-.02em; }
    </style>
    """,
    unsafe_allow_html=True,
)


with st.sidebar:
    st.title("◉ Мои деньги")
    st.caption("Личный финансовый обзор")
    uploaded = st.file_uploader(
        "Загрузить выписки",
        type=["csv", "xlsx", "xls"],
        accept_multiple_files=True,
        help="Можно выбрать несколько файлов: точные дубликаты будут удалены.",
    )
    config = load_local_config()
    local_path = config.get("statement_path", "")
    source_note = ""
    frames: list[pd.DataFrame] = []

    try:
        if uploaded:
            for item in uploaded:
                frames.append(prepare_file(item.getvalue(), item.name))
            source_note = f"Загружено файлов: {len(uploaded)}"
        elif local_path and Path(local_path).is_file():
            frames.append(prepare_path(local_path))
            source_note = f"Локальная выписка: {Path(local_path).name}"
        else:
            frames.append(prepare_demo())
            source_note = "Демонстрационные данные"
    except Exception as exc:
        st.error(f"Не удалось прочитать выписку: {exc}")
        st.stop()

    transactions, duplicates = combine_statements(frames)
    classified = classify_transactions(transactions)
    st.success(source_note)
    if duplicates:
        st.caption(f"Удалено дубликатов: {duplicates}")

    min_date = classified["date"].min().date()
    max_date = classified["date"].max().date()
    st.divider()
    st.subheader("Период")
    selected_period = st.date_input(
        "Диапазон",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
        label_visibility="collapsed",
    )
    if isinstance(selected_period, tuple) and len(selected_period) == 2:
        date_from, date_to = selected_period
    else:
        date_from, date_to = min_date, max_date

    st.subheader("Сценарий переводов")
    count_weekdays = st.toggle(
        "Считать переводы людям в будни расходами",
        value=False,
        help=(
            "Переводы в выходные уже считаются вероятной оплатой общего счёта. "
            "Этот переключатель показывает более консервативный сценарий расходов."
        ),
    )
    st.caption(
        "ФИНАМ всегда относится к накоплениям. Переводы между своими счетами исключаются."
    )


period_mask = classified["date"].dt.date.between(date_from, date_to)
view = classified.loc[period_mask].copy()
view = apply_review_policy(view, count_weekdays)

review = view.loc[view["needs_review"]].copy()
if not count_weekdays and not review.empty:
    with st.sidebar.expander(f"Проверить переводы · {len(review)}"):
        st.caption("Отметьте только те переводы, которые действительно были тратами.")
        review_editor = review[
            ["transaction_id", "date", "description", "amount"]
        ].copy()
        review_editor["date"] = review_editor["date"].dt.date
        review_editor["amount"] = -review_editor["amount"]
        review_editor["Учитывать как расход"] = False
        review_editor["Категория анализа"] = "Совместные расходы и долги"
        edited = st.data_editor(
            review_editor,
            hide_index=True,
            width="stretch",
            disabled=["transaction_id", "date", "description", "amount"],
            column_config={
                "transaction_id": None,
                "date": st.column_config.DateColumn("Дата", format="DD.MM.YYYY"),
                "description": st.column_config.TextColumn("Кому"),
                "amount": st.column_config.NumberColumn("Сумма", format="%.0f ₽"),
                "Учитывать как расход": st.column_config.CheckboxColumn("Расход"),
                "Категория анализа": st.column_config.SelectboxColumn(
                    "Категория",
                    options=[
                        "Совместные расходы и долги",
                        "Подарки",
                        "Жильё",
                        "Путешествия",
                        "Другое",
                    ],
                ),
            },
            key="transfer_review_editor",
        )
        view = apply_editor_decisions(view, edited)


stats = metrics(view)
period_text = (
    f"{date_from.strftime('%d.%m.%Y')} — {date_to.strftime('%d.%m.%Y')}"
)
st.markdown(
    f"""
    <div class="hero">
      <div><h1>Финансовая картина</h1>
      <p>{period_text} · {len(view):,} операций</p></div>
      <span class="pill">{source_note}</span>
    </div>
    """.replace(",", " "),
    unsafe_allow_html=True,
)

metric_cols = st.columns(4)
metric_cols[0].metric("Доходы", rub(stats["income"]))
metric_cols[1].metric(
    "Чистые траты",
    rub(stats["net_spending"]),
    help=f"Расходы {rub(stats['gross_expenses'])} минус возвраты {rub(stats['refunds'])}",
)
metric_cols[2].metric("В накопления", rub(stats["savings"]), help="Переводы в ФИНАМ БАНК")
savings_rate = stats["savings"] / stats["income"] * 100 if stats["income"] else 0
metric_cols[3].metric(
    "Доходы − траты − накопления",
    rub(stats["free_after_savings"]),
    delta=f"Норма сбережений {percent(savings_rate)}",
    delta_color="normal" if stats["free_after_savings"] >= 0 else "inverse",
    help=(
        "Это аналитический остаток, а не баланс карты: входящие переводы и "
        "деньги, накопленные до начала периода, сюда не входят."
    ),
)

overview_tab, insights_tab, transactions_tab, method_tab = st.tabs(
    ["Обзор", "Наблюдения", "Операции", "Как считаем"]
)

with overview_tab:
    monthly = monthly_summary(view)
    left, right = st.columns([1.55, 1])
    with left:
        st.subheader("Деньги по месяцам")
        long_monthly = monthly.melt(
            id_vars="month", var_name="Поток", value_name="Сумма"
        )
        long_monthly["Месяц"] = long_monthly["month"].map(
            lambda value: f"{RUSSIAN_MONTHS[value.month]} {value.year}"
        )
        monthly_chart = px.bar(
            long_monthly,
            x="Месяц",
            y="Сумма",
            color="Поток",
            barmode="group",
            color_discrete_map={
                "Доходы": "#1C8C72",
                "Расходы": "#E26455",
                "Накопления": "#E5A43B",
            },
            labels={"Сумма": "₽"},
        )
        monthly_chart.update_traces(
            hovertemplate="%{x}<br>%{fullData.name}: %{y:,.0f} ₽<extra></extra>"
        )
        st.plotly_chart(style_chart(monthly_chart), width="stretch")

    with right:
        st.subheader("Структура трат")
        categories = category_summary(view)
        if categories.empty:
            st.info("За выбранный период нет расходов.")
        else:
            donut = px.pie(
                categories,
                values="amount",
                names="analysis_category",
                hole=0.62,
                color_discrete_sequence=[
                    "#0E7C66",
                    "#E5A43B",
                    "#E26455",
                    "#5B7FA3",
                    "#8B6CA8",
                    "#6D9B76",
                    "#C77C55",
                ],
            )
            donut.update_traces(
                textinfo="percent",
                hovertemplate="%{label}<br>%{value:,.0f} ₽ · %{percent}<extra></extra>",
            )
            donut.add_annotation(
                text=f"<b>{rub(stats['net_spending'])}</b><br><span>всего</span>",
                showarrow=False,
                font=dict(size=15, color="#17222B"),
            )
            st.plotly_chart(style_chart(donut), width="stretch")

    st.subheader("На что уходит больше всего")
    if not categories.empty:
        top_categories = categories.head(8).sort_values("amount")
        category_chart = px.bar(
            top_categories,
            x="amount",
            y="analysis_category",
            orientation="h",
            color="amount",
            color_continuous_scale=["#A8D8CC", "#0E7C66"],
            labels={"amount": "Сумма, ₽", "analysis_category": ""},
        )
        category_chart.update_layout(coloraxis_showscale=False)
        category_chart.update_traces(
            hovertemplate="%{y}<br>%{x:,.0f} ₽<extra></extra>"
        )
        st.plotly_chart(style_chart(category_chart, 390), width="stretch")

with insights_tab:
    st.subheader("Что видно в данных")
    categories = category_summary(view)
    month_count = max(view["date"].dt.to_period("M").nunique(), 1)
    average_month = stats["net_spending"] / month_count
    expense_rows = view.loc[view["is_spending"]].copy()
    expense_rows["spend"] = -expense_rows["amount"]
    weekend_spend = expense_rows.loc[expense_rows["is_weekend"], "spend"].sum()
    weekend_share = (
        weekend_spend / expense_rows["spend"].sum() * 100
        if expense_rows["spend"].sum()
        else 0
    )
    if not categories.empty:
        leader = categories.iloc[0]
        leader_share = (
            leader["amount"] / stats["net_spending"] * 100
            if stats["net_spending"]
            else 0
        )
        st.markdown(
            f'<div class="insight"><strong>Главная статья — '
            f'{leader["analysis_category"]}.</strong> {rub(leader["amount"])} '
            f'или {percent(leader_share)} чистых трат.</div>',
            unsafe_allow_html=True,
        )
    st.markdown(
        f'<div class="insight"><strong>Средний темп трат — '
        f'{rub(average_month)} в месяц.</strong> Расчёт по {month_count} '
        f'календарным месяцам выбранного периода.</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<div class="insight"><strong>На выходные приходится '
        f'{percent(weekend_share)} расходов.</strong> Здесь уже учтены переводы '
        f'людям в выходные как вероятные совместные траты.</div>',
        unsafe_allow_html=True,
    )
    pending_transfers = view.loc[
        view["flow_type"].eq("transfer_review") & view["amount"].lt(0)
    ]
    pending_amount = -pending_transfers["amount"].sum()
    if pending_amount:
        upper_spending = stats["net_spending"] + pending_amount
        st.markdown(
            f'<div class="insight"><strong>Неопределённость по переводам — '
            f'{rub(pending_amount)}.</strong> Базовая оценка трат — '
            f'{rub(stats["net_spending"])}, а если все {len(pending_transfers)} '
            f'будничных переводов были возвратами долга — '
            f'{rub(upper_spending)}. Их можно проверить в боковой панели.</div>',
            unsafe_allow_html=True,
        )
    if stats["income"]:
        st.markdown(
            f'<div class="insight"><strong>В накопления направлено '
            f'{percent(savings_rate)} дохода.</strong> Это {rub(stats["savings"])} '
            f'переводов в ФИНАМ, отделённых от обычных расходов.</div>',
            unsafe_allow_html=True,
        )
    if stats["free_after_savings"] < 0:
        st.markdown(
            f'<div class="insight"><strong>Накопления и траты выше доходов '
            f'периода на {rub(abs(stats["free_after_savings"]))}.</strong> '
            f'Это не обязательно дефицит: расчёт зарплаты не включает '
            f'{rub(stats["transfer_in"])} входящих переводов и начальный '
            f'остаток на счетах.</div>',
            unsafe_allow_html=True,
        )

    st.subheader("Крупнейшие отдельные траты")
    largest = expense_rows.nlargest(10, "spend")[
        ["date", "description", "analysis_category", "spend", "rationale"]
    ].copy()
    largest.columns = ["Дата", "Описание", "Категория", "Сумма", "Почему учтено"]
    st.dataframe(
        largest,
        hide_index=True,
        width="stretch",
        column_config={
            "Дата": st.column_config.DatetimeColumn(format="DD.MM.YYYY"),
            "Сумма": st.column_config.NumberColumn(format="%.0f ₽"),
        },
    )

    st.subheader("Повторяющиеся получатели")
    recurring = (
        expense_rows.groupby(["description", "analysis_category"])
        .agg(Операций=("transaction_id", "count"), Сумма=("spend", "sum"))
        .reset_index()
        .query("Операций >= 3")
        .sort_values("Сумма", ascending=False)
        .head(12)
    )
    recurring.columns = ["Получатель", "Категория", "Операций", "Сумма"]
    if recurring.empty:
        st.caption("Недостаточно повторов в выбранном периоде.")
    else:
        st.dataframe(
            recurring,
            hide_index=True,
            width="stretch",
            column_config={
                "Сумма": st.column_config.NumberColumn(format="%.0f ₽"),
            },
        )

with transactions_tab:
    st.subheader("Все операции с объяснением")
    category_options = sorted(view["analysis_category"].dropna().unique())
    selected_categories = st.multiselect(
        "Категории", category_options, placeholder="Все категории"
    )
    table = view.copy()
    if selected_categories:
        table = table.loc[table["analysis_category"].isin(selected_categories)]
    search = st.text_input("Поиск по описанию", placeholder="Например, Перекрёсток")
    if search:
        table = table.loc[
            table["description"].str.contains(search, case=False, na=False)
        ]
    flow_labels = {
        "income": "Доход",
        "expense": "Расход",
        "savings": "Накопления",
        "refund": "Возврат",
        "transfer_in": "Входящий перевод",
        "transfer_review": "Проверить перевод",
        "internal": "Внутренний перевод",
        "excluded": "Исключено",
    }
    table["Тип"] = table["flow_type"].map(flow_labels).fillna(table["flow_type"])
    display = table[
        [
            "date",
            "description",
            "amount",
            "analysis_category",
            "Тип",
            "confidence",
            "rationale",
        ]
    ].sort_values("date", ascending=False)
    display.columns = [
        "Дата",
        "Описание",
        "Сумма",
        "Категория анализа",
        "Тип",
        "Уверенность",
        "Объяснение",
    ]
    st.dataframe(
        display,
        hide_index=True,
        width="stretch",
        height=520,
        column_config={
            "Дата": st.column_config.DatetimeColumn(format="DD.MM.YYYY HH:mm"),
            "Сумма": st.column_config.NumberColumn(format="%.2f ₽"),
        },
    )
    export = display.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")
    st.download_button(
        "Скачать классифицированные операции",
        data=export,
        file_name="classified_operations.csv",
        mime="text/csv",
    )

with method_tab:
    st.subheader("Прозрачные правила")
    st.markdown(
        """
        1. **ФИНАМ БАНК → накопления.** Эти переводы не считаются потреблением.
        2. **Переводы людям в субботу и воскресенье → вероятные расходы.**
           Им присваивается категория «Совместные расходы и долги» и средняя
           уверенность.
        3. **Переводы людям в будни → на проверку.** По умолчанию они не
           увеличивают траты. Их можно включить одним переключателем или отметить
           по отдельности.
        4. **Между своими счетами → исключено.** Это движение денег, а не новый
           доход или расход.
        5. **Зарплата, проценты и бонусы → доход.** Входящие переводы от людей
           показаны отдельно, чтобы не завышать заработок.
        6. **Положительная операция в расходной категории → возврат.** Возвраты
           уменьшают чистые траты соответствующей категории.
        7. **Неуспешные операции → исключено.**
        """
    )
    st.info(
        "Правила эвристические: банк не знает назначения личного перевода. "
        "Поэтому спорные операции сохраняют объяснение и доступны для проверки."
    )
