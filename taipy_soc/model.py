"""Incident cohorts and bar charts for the SOC dashboard."""

import html
import re
import textwrap
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go

DATA_PATH = (
    Path(__file__).resolve().parents[1] / "data/iavd_incidents_raw_target.parquet"
)
FIELDS = {
    "EntityId": "id",
    "Создан": "created",
    "Дата закрытия (факт)": "closed",
    "Дата взятия в работу": "assigned",
    "Критичность": "severity",
    "Тип инцидента": "kind",
    "Фаза реагирования": "phase",
    "Наименование": "rule",
    "Hostname Цели": "target",
    "SLA просрочен (взятие в работу)": "sla",
    "SLA по взятию в работу Атаки": "sla_limit",
}
SEVERITIES = {
    "Критическая": "Critical",
    "Высокая": "High",
    "Средняя": "Medium",
    "Низкая": "Low",
    "Отсутствует": "Unspecified",
}
SEVERITY_LABELS = {
    "Critical": "Критическая",
    "High": "Высокая",
    "Medium": "Средняя",
    "Low": "Низкая",
    "Unspecified": "Не указана",
}
STATUS_LABELS = {
    "Open": "Открытые",
    "Waiting": "Ожидают",
    "In progress": "В работе",
    "New": "Новые",
    "Remediation": "Устранение",
    "Closed": "Закрытые",
}
COLORS = {
    "Critical": "#D62828",
    "High": "#A88B8B",
    "Medium": "#8094A7",
    "Low": "#C2C9D0",
    "Unspecified": "#E0E3E7",
}
PHASES = {
    "Ожидание": "Waiting",
    "Классификация~~||~~Ожидание": "Waiting",
    "В работе": "In progress",
    "В работе~~||~~Классификация": "In progress",
    "Новый": "New",
    "Устранение": "Remediation",
}
INK = "#25313F"
CURRENT = "#607D98"
BASELINE = "#C2C9D0"
FONT_SIZE = 12
MONTHS = [
    "янв",
    "фев",
    "мар",
    "апр",
    "май",
    "июн",
    "июл",
    "авг",
    "сен",
    "окт",
    "ноя",
    "дек",
]


def load_cards(path=DATA_PATH):
    cards = pd.read_parquet(path, columns=list(FIELDS)).rename(columns=FIELDS)
    if cards.id.isna().any() or cards.id.duplicated().any():
        raise ValueError("Incident IDs must be present and unique.")
    if cards[["created", "phase", "severity"]].isna().any().any():
        raise ValueError("Creation time, phase, and severity are required.")
    cards[["kind", "rule"]] = cards[["kind", "rule"]].fillna("Не указано")
    unknown = set(cards.severity) - SEVERITIES.keys()
    if unknown:
        raise ValueError(f"Unsupported severities: {unknown}")
    closed = cards.phase.str.split("~~||~~", regex=False).map(
        lambda parts: "Закрыт" in parts
    )
    unknown = set(cards.loc[~closed, "phase"]) - PHASES.keys()
    if unknown:
        raise ValueError(f"Unsupported workflow phases: {unknown}")
    cards["status"] = cards.phase.map(PHASES)
    cards.loc[closed, "status"] = "Closed"
    cards["severity"] = cards.severity.map(SEVERITIES)
    cards["priority"] = cards.severity.map({level: i for i, level in enumerate(COLORS)})
    for field in ["created", "closed", "assigned"]:
        cards[field] = cards[field].dt.tz_convert("Europe/Moscow")
    snapshot = cards[["created", "closed", "assigned"]].max().max()
    cards["age_days"] = (snapshot - cards.created).dt.total_seconds() / 86400
    cards["overdue"] = cards.sla.eq("True")
    cards["sla_minutes"] = cards.sla_limit / 60000
    return cards, snapshot


def cohort(cards, severities=(), kinds=(), statuses=()):
    selected = cards
    if severities:
        selected = selected.loc[selected.severity.isin(severities)]
    if kinds:
        selected = selected.loc[selected.kind.isin(kinds)]
    if statuses:
        accepted = set(statuses)
        if "Open" in accepted:
            accepted.remove("Open")
            accepted.update(PHASES.values())
        selected = selected.loc[selected.status.isin(accepted)]
    return selected


def complete_days(snapshot, days):
    return pd.date_range(
        snapshot.normalize() - pd.Timedelta(days=days), periods=days, freq="D"
    )


def period_cards(cards, snapshot, days):
    dates = complete_days(snapshot, days)
    return cards.loc[
        cards.created.ge(dates[0]) & cards.created.lt(snapshot.normalize())
    ]


def rank_types(cards, snapshot, days, statuses=()):
    window = period_cards(cohort(cards, statuses=statuses), snapshot, days)
    totals = window.groupby("kind").size()
    critical = window.loc[window.severity.eq("Critical")].groupby("kind").size()
    ranking = pd.DataFrame(index=pd.Index(sorted(cards.kind.unique()), name="kind"))
    ranking["critical"] = critical.reindex(ranking.index, fill_value=0)
    ranking["total"] = totals.reindex(ranking.index, fill_value=0)
    return (
        ranking.reset_index()
        .sort_values(["critical", "total", "kind"], ascending=[False, False, True])
        .kind.tolist()
    )


def update_sort(order, field, ascending):
    current = next((item[1] for item in order if item[0] == field), None)
    remaining = [item for item in order if item[0] != field]
    return remaining if current == ascending else [(field, ascending), *remaining]


def queue_rows(cards, order, search=""):
    if search.strip():
        query = search.strip().casefold()
        match = cards.id.astype(str).str.contains(query, regex=False)
        for field in ["rule", "kind", "target"]:
            match |= (
                cards[field].str.casefold().str.contains(query, regex=False, na=False)
            )
        cards = cards.loc[match]
    if order:
        fields, ascending = zip(*order)
        cards = cards.sort_values(
            list(fields), ascending=list(ascending), kind="stable", na_position="last"
        )
    return cards


def queue_payload(cards, order, search="", offset=0, revision=0):
    selected = queue_rows(cards, order, search)
    offset = min(max(0, int(offset)), max(0, len(selected) - 1))
    short = {
        "Critical": "Крит.",
        "High": "Выс.",
        "Medium": "Сред.",
        "Low": "Низк.",
        "Unspecified": "Не указана",
    }
    rows = []
    for row in selected.iloc[offset : offset + 100].itertuples():
        rows.append(
            {
                "id": int(row.id),
                "kind": row.kind.replace("~~||~~", " / "),
                "severity": short[row.severity],
                "age": f"{row.age_days:.1f}".replace(".", ","),
                "overdue": bool(row.overdue),
                "sla": "Не указан"
                if pd.isna(row.sla_minutes)
                else f"{row.sla_minutes:g} мин".replace(".", ","),
            }
        )
    return {
        "rows": rows,
        "count": len(selected),
        "offset": offset,
        "sort": order,
        "revision": str(revision),
    }


def base_figure(left=40, bottom=34):
    figure = go.Figure()
    figure.update_layout(
        template="none",
        autosize=True,
        margin=dict(l=left, r=26, t=8, b=bottom),
        font=dict(family="sans-serif", size=FONT_SIZE, color=INK),
        paper_bgcolor="white",
        plot_bgcolor="white",
        showlegend=False,
        hoverlabel=dict(
            bgcolor="white",
            bordercolor="white",
            font=dict(size=FONT_SIZE, family="sans-serif"),
        ),
        separators=", ",
        xaxis=dict(
            showgrid=False, zeroline=False, showline=False, ticks="", fixedrange=True
        ),
        yaxis=dict(
            showgrid=False, zeroline=False, showline=False, ticks="", fixedrange=True
        ),
    )
    return figure


def empty_figure():
    figure = base_figure()
    figure.add_annotation(
        text="Нет данных по выбранным фильтрам",
        x=0.5,
        y=0.5,
        xref="paper",
        yref="paper",
        showarrow=False,
        font=dict(size=FONT_SIZE),
    )
    figure.update_xaxes(visible=False)
    figure.update_yaxes(visible=False)
    return figure


def day_ticks(dates, limit=30):
    step = max(1, int(np.ceil(len(dates) / limit)))
    shown = dates[::step]
    labels = [
        f"{day.day:02}"
        + (f"<br>{MONTHS[day.month - 1]}" if i == 0 or day.day == 1 else "")
        for i, day in enumerate(shown)
    ]
    return shown, labels


def arrivals_figure(cards, snapshot, days):
    figure = base_figure(bottom=43)
    dates = complete_days(snapshot, days)
    window = period_cards(cards, snapshot, days)
    counts = pd.crosstab(window.created.dt.floor("D"), window.severity).reindex(
        dates, fill_value=0
    )
    for level in reversed(COLORS):
        if level not in counts:
            continue
        positive = counts[level].gt(0)
        if positive.any():
            figure.add_trace(
                go.Bar(
                    x=dates[positive],
                    y=counts.loc[positive, level].tolist(),
                    width=86400000 * 0.72,
                    marker_color=COLORS[level],
                    marker_line_color="white",
                    marker_line_width=1,
                    name=SEVERITY_LABELS[level],
                    hoverinfo="none",
                )
            )
    ticks, labels = day_ticks(dates)
    figure.update_layout(barmode="stack", hovermode="closest", bargap=0.28)
    figure.update_xaxes(
        tickmode="array",
        tickvals=ticks,
        ticktext=labels,
        hoverformat="%d.%m.%Y",
        range=[dates[0] - pd.Timedelta(hours=12), dates[-1] + pd.Timedelta(hours=12)],
    )
    figure.update_yaxes(rangemode="tozero", nticks=4)
    return figure


def axis_label(value):
    label = re.sub(r"\s*\([^)]*\)", "", value).replace("~~||~~", " / ")
    return "<br>".join(
        html.escape(line) for line in textwrap.wrap(label, 26, break_long_words=False)
    )


def stacked_figure(counts, labels, left):
    if counts.empty or not counts.to_numpy().sum():
        return empty_figure()
    figure = base_figure(left=left)
    for level in reversed(COLORS):
        if level not in counts:
            continue
        positive = counts[level].gt(0)
        if positive.any():
            figure.add_trace(
                go.Bar(
                    x=counts.loc[positive, level].tolist(),
                    y=counts.index[positive].tolist(),
                    orientation="h",
                    width=0.52,
                    marker_color=COLORS[level],
                    marker_line_color="white",
                    marker_line_width=1,
                    name=SEVERITY_LABELS[level],
                    hoverinfo="none",
                )
            )
    totals = counts.sum(axis=1)
    for category, total in totals.items():
        if total:
            figure.add_annotation(
                x=int(total),
                y=category,
                text=f" {int(total):,}".replace(",", " "),
                xanchor="left",
                showarrow=False,
                font=dict(size=FONT_SIZE),
            )
    figure.update_layout(barmode="stack", hovermode="closest")
    figure.update_yaxes(
        type="category",
        categoryorder="array",
        categoryarray=counts.index.tolist(),
        autorange="reversed",
        tickmode="array",
        tickvals=counts.index.tolist(),
        ticktext=labels,
    )
    figure.update_xaxes(range=[0, totals.max() * 1.18], visible=False)
    return figure


def types_figure(cards):
    if cards.empty:
        return empty_figure()
    top = cards.kind.value_counts().head(6).index
    counts = pd.crosstab(cards.kind, cards.severity).reindex(top)
    return stacked_figure(counts, [axis_label(label) for label in top], left=178)


def age_figure(cards):
    if cards.empty:
        return empty_figure()
    labels = ["До 1 часа", "1–4 часа", "4–24 часа", "1–3 суток", "Более 3 суток"]
    age = pd.cut(
        cards.age_days * 24, [0, 1, 4, 24, 72, np.inf], labels=labels, right=False
    )
    counts = pd.crosstab(age, cards.severity).reindex(labels, fill_value=0)
    return stacked_figure(counts, labels, left=98)


def comparison_counts(cards, snapshot, days):
    start = snapshot - pd.Timedelta(days=days)
    cutoff = snapshot - pd.Timedelta(days=1)
    recent = cards.loc[cards.created.gt(cutoff) & cards.created.le(snapshot)]
    previous = cards.loc[cards.created.gt(start) & cards.created.le(cutoff)]
    counts = pd.concat(
        [
            recent.kind.value_counts().rename("current"),
            previous.kind.value_counts().div(days - 1).rename("baseline"),
        ],
        axis=1,
    ).fillna(0)
    counts["increase"] = counts.current - counts.baseline
    return counts.sort_values("increase", ascending=False).head(6)


def comparison_figure(cards, snapshot, days):
    counts = comparison_counts(cards, snapshot, days)
    if counts.empty:
        return empty_figure()
    figure = base_figure(left=176)
    for field, label, color in [
        ("current", "За 24 часа", CURRENT),
        ("baseline", f"Среднее за {days - 1} дн.", BASELINE),
    ]:
        positive = counts[field].gt(0)
        if positive.any():
            figure.add_trace(
                go.Bar(
                    x=counts.loc[positive, field].tolist(),
                    y=counts.index[positive].tolist(),
                    orientation="h",
                    marker_color=color,
                    name=label,
                    hoverinfo="none",
                    offsetgroup=field,
                    width=0.3,
                )
            )
    figure.update_layout(barmode="group", hovermode="closest")
    figure.update_yaxes(
        type="category",
        categoryorder="array",
        categoryarray=counts.index.tolist(),
        autorange="reversed",
        tickmode="array",
        tickvals=counts.index.tolist(),
        ticktext=[axis_label(value) for value in counts.index],
    )
    figure.update_xaxes(rangemode="tozero", nticks=4)
    return figure
