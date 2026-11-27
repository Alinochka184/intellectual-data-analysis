"""Incident cohorts and bar charts for the SOC dashboard."""

import html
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
    "Critical": "#C71E42",
    "High": "#CC98A6",
    "Medium": "#657589",
    "Low": "#BAC5D0",
    "Unspecified": "#E2E7EC",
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
CURRENT = "#454545"
BASELINE = "#AAA6A2"
AGE_LABELS = ["До 1 часа", "1–4 часа", "4–24 часа", "1–3 суток", "Более 3 суток"]
AGE_BOUNDS = [0, 1, 4, 24, 72, np.inf]
FONT_SIZE = 12
MIN_BAR_FRACTION = 0.02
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
    cards["created_day"] = cards.created.dt.strftime("%Y-%m-%d")
    cards["age_bucket"] = pd.cut(
        cards.age_days * 24, AGE_BOUNDS, labels=AGE_LABELS, right=False
    )
    cards["overdue"] = cards.sla.eq("True")
    return cards, snapshot


def cohort(
    cards,
    severities=(),
    kinds=(),
    statuses=(),
    days=(),
    ages=(),
    targets=(),
    date_range=(),
):
    selected = cards
    if date_range:
        start, end = (pd.Timestamp(value).strftime("%Y-%m-%d") for value in date_range)
        if start > end:
            raise ValueError("The start date must not follow the end date.")
        selected = selected.loc[selected.created_day.between(start, end)]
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
    if days:
        selected = selected.loc[selected.created_day.isin(days)]
    if ages:
        selected = selected.loc[selected.age_bucket.isin(ages)]
    if targets:
        accepted_targets = set(targets)
        match = selected.target.str.split("~~||~~", regex=False).map(
            lambda values: (
                isinstance(values, list) and bool(accepted_targets.intersection(values))
            )
        )
        selected = selected.loc[match]
    return selected


def selected_dates(date_range, days=(), limit=None):
    start, end = (pd.Timestamp(value).date() for value in date_range)
    if start > end:
        raise ValueError("The start date must not follow the end date.")
    dates = pd.date_range(start, end).strftime("%Y-%m-%d").tolist()
    if days:
        accepted = set(days)
        dates = [value for value in dates if value in accepted]
    return dates[-limit:] if limit else dates


def rank_types(cards, dates, statuses=()):
    window = cohort(cards, statuses=statuses)
    window = window.loc[window.created_day.isin(dates)]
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


def queue_table(cards, search=""):
    if search.strip():
        query = search.strip().casefold()
        match = cards.id.astype(str).str.contains(query, regex=False)
        match |= (
            cards.kind.str.replace("~~||~~", " / ", regex=False)
            .str.casefold()
            .str.contains(query, regex=False)
        )
        cards = cards.loc[match]
    table = cards[["id", "kind", "priority", "age_days", "created", "overdue"]].copy()
    table["incident"] = table.id.map(lambda value: f"[{value}](/?incident={value})")
    table["kind"] = table.kind.str.replace("~~||~~", " / ", regex=False)
    table["created"] = table.created.dt.tz_localize(None)
    return table.reset_index(drop=True)


def minimum_bar_lengths(figure):
    if not figure.data:
        return figure
    horizontal = figure.data[0].orientation == "h"
    value_axis, category_axis = ("x", "y") if horizontal else ("y", "x")
    stacked = figure.layout.barmode == "stack"
    totals = {}
    for trace in figure.data:
        for category, value in zip(trace[category_axis], trace[value_axis]):
            previous = totals.get(category, 0)
            totals[category] = previous + value if stacked else max(previous, value)
    minimum = max(totals.values()) * MIN_BAR_FRACTION
    displayed_totals = {}
    for trace in figure.data:
        trace[value_axis] = [
            max(value, minimum) if value > 0 else value for value in trace[value_axis]
        ]
        if stacked and horizontal:
            for category, value in zip(trace[category_axis], trace[value_axis]):
                displayed_totals[category] = displayed_totals.get(category, 0) + value
    if stacked and horizontal:
        for annotation in figure.layout.annotations:
            annotation.x = displayed_totals[annotation.y]
        figure.update_xaxes(range=[0, max(displayed_totals.values()) * 1.17])
    return figure


def interactive_figure(figure):
    groups = {}
    for trace in figure.data:
        values = trace.x if trace.orientation == "h" else trace.y
        for point, value in zip(trace.customdata, values):
            point["count"] = value
            key = (point["field"], point["value"])
            count = (
                (f"{value:,.2f}" if value < 1 else f"{value:,.1f}")
                .rstrip("0")
                .rstrip(".")
            )
            count = count.replace(",", " ").replace(".", ",")
            groups.setdefault(key, []).append(
                f'<span style="color:{trace.marker.color}">■</span> '
                f"{html.escape(trace.name)}: {count}"
            )
    for trace in figure.data:
        templates = []
        for point in trace.customdata:
            key = (point["field"], point["value"])
            rows = groups[key]
            if figure.layout.barmode == "stack":
                rows = list(reversed(rows))
            title = (
                pd.Timestamp(point["value"]).strftime("%d.%m.%Y") + "<br>"
                if point["field"] == "days"
                else ""
            )
            templates.append(title + "<br>".join(rows) + "<extra></extra>")
        trace.hovertemplate = templates
        trace.selected = dict(marker=dict(opacity=1))
        trace.unselected = dict(marker=dict(opacity=1))
    return minimum_bar_lengths(figure)


def base_figure(left=40, bottom=24):
    figure = go.Figure()
    figure.update_layout(
        template="none",
        autosize=True,
        margin=dict(l=left, r=28, t=6, b=bottom),
        font=dict(family="sans-serif", size=FONT_SIZE, color=INK),
        paper_bgcolor="white",
        plot_bgcolor="white",
        showlegend=False,
        hovermode="closest",
        hoverlabel=dict(
            align="left",
            bgcolor="white",
            bordercolor="#D9DFE6",
            font=dict(family="sans-serif", size=FONT_SIZE, color=INK),
        ),
        clickmode="event+select",
        dragmode=False,
        separators=", ",
        xaxis=dict(
            showgrid=False,
            zeroline=False,
            showline=False,
            showspikes=False,
            ticks="",
            fixedrange=True,
        ),
        yaxis=dict(
            showgrid=False,
            zeroline=False,
            showline=False,
            showspikes=False,
            ticks="",
            fixedrange=True,
        ),
    )
    return figure


def empty_figure(message="Нет данных по выбранным фильтрам"):
    figure = base_figure()
    figure.add_annotation(
        text=message,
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


def arrivals_figure(cards, dates):
    if not dates:
        return empty_figure()
    figure = base_figure(bottom=40)
    window = cards.loc[cards.created_day.isin(dates)]
    counts = (
        window.groupby(["created_day", "severity"])
        .size()
        .unstack(fill_value=0)
        .reindex(dates, fill_value=0)
    )
    for level in reversed(COLORS):
        if level not in counts:
            continue
        positive = counts[level].gt(0)
        values = counts.index[positive]
        if len(values):
            figure.add_trace(
                go.Bar(
                    x=values,
                    y=counts.loc[positive, level].tolist(),
                    width=0.72,
                    marker=dict(
                        color=COLORS[level],
                        line=dict(color="white", width=1),
                    ),
                    name=SEVERITY_LABELS[level],
                    hoverinfo="none",
                    customdata=[{"field": "days", "value": date} for date in values],
                )
            )
    calendar = pd.to_datetime(dates)
    labels = calendar.strftime("%d").tolist()
    for index, date in enumerate(calendar):
        if index == 0 or date.to_period("M") != calendar[index - 1].to_period("M"):
            month = MONTHS[date.month - 1]
            if calendar[0].year != calendar[-1].year:
                month += f" {date.year}"
            figure.add_annotation(
                name="calendar-month",
                text=month,
                x=dates[index],
                xref="x",
                y=0,
                yref="paper",
                yshift=-22,
                yanchor="top",
                showarrow=False,
                font=dict(size=FONT_SIZE),
            )
    figure.update_layout(
        barmode="stack",
        bargap=0.28,
        meta={
            "field": "days",
            "axis": "x",
            "values": dates,
        },
    )
    figure.update_xaxes(
        tickmode="auto",
        labelalias=dict(zip(dates, labels)),
        tickangle=0,
        type="category",
        categoryorder="array",
        categoryarray=dates,
        tickvals=dates,
        ticktext=labels,
        range=[-0.5, len(dates) - 0.5],
    )
    figure.update_yaxes(rangemode="tozero", nticks=4)
    return interactive_figure(figure)


def axis_label(value, width=32):
    label = value.replace("~~||~~", " / ")
    return "<br>".join(
        html.escape(line)
        for line in textwrap.wrap(
            label, width, break_long_words=True, break_on_hyphens=False
        )
    )


def row_layout(labels):
    heights = np.array([1.0 + label.count("<br>") * 0.9 for label in labels]) + 0.65
    return np.cumsum(heights) - heights / 2, heights.sum()


def label_margin(labels):
    longest = max(
        len(html.unescape(line)) for label in labels for line in label.split("<br>")
    )
    return int(longest * FONT_SIZE * 0.57 + 12)


def set_row_axis(figure, labels, positions, extent, dimension, values):
    figure.update_yaxes(
        tickmode="array",
        tickvals=positions.tolist(),
        ticktext=labels,
        range=[extent, 0],
        automargin=True,
    )
    figure.update_layout(meta={"field": dimension, "axis": "y", "values": list(values)})


def stacked_figure(counts, labels, dimension, chosen=()):
    if counts.empty or not counts.to_numpy().sum():
        return empty_figure()
    positions, extent = row_layout(labels)
    figure = base_figure(left=label_margin(labels), bottom=5)
    for level in reversed(COLORS):
        if level not in counts:
            continue
        positive = counts[level].gt(0)
        categories = counts.index[positive]
        if len(categories):
            figure.add_trace(
                go.Bar(
                    x=counts.loc[positive, level].tolist(),
                    y=positions[positive].tolist(),
                    orientation="h",
                    width=0.7,
                    marker=dict(
                        color=COLORS[level],
                        line=dict(color="white", width=1),
                        opacity=[
                            1 if not chosen or category in chosen else 0.25
                            for category in categories
                        ],
                    ),
                    name=SEVERITY_LABELS[level],
                    hoverinfo="none",
                    customdata=[
                        {"field": dimension, "value": category}
                        for category in categories
                    ],
                )
            )
    totals = counts.sum(axis=1)
    for position, total in zip(positions, totals):
        if total:
            figure.add_annotation(
                x=int(total),
                y=position,
                text=f" {int(total):,}".replace(",", " "),
                xanchor="left",
                showarrow=False,
                font=dict(size=FONT_SIZE),
            )
    figure.update_layout(barmode="stack")
    set_row_axis(figure, labels, positions, extent, dimension, counts.index)
    figure.update_xaxes(range=[0, totals.max() * 1.17], visible=False)
    return interactive_figure(figure)


def types_figure(cards, chosen=()):
    if cards.empty:
        return empty_figure()
    top = list(dict.fromkeys([*chosen, *cards.kind.value_counts().index]))[:6]
    counts = pd.crosstab(cards.kind, cards.severity).reindex(top, fill_value=0)
    return stacked_figure(
        counts, [axis_label(label) for label in top], "incident_types", chosen
    )


def age_figure(cards, chosen=()):
    if cards.empty:
        return empty_figure()
    counts = pd.crosstab(cards.age_bucket, cards.severity).reindex(
        AGE_LABELS, fill_value=0
    )
    return stacked_figure(counts, AGE_LABELS, "ages", chosen)


def target_counts(cards):
    active = (
        cards.loc[cards.status.ne("Closed"), ["id", "target", "severity"]]
        .dropna(subset=["target"])
        .copy()
    )
    active["target"] = active.target.str.split("~~||~~", regex=False)
    active = active.explode("target").drop_duplicates(["id", "target"])
    active = active.loc[active.target.ne("")]
    return pd.crosstab(active.target, active.severity)


def target_label(value):
    return " / ".join(part for part in value.split("\\") if part)


def targets_figure(cards, chosen=()):
    counts = target_counts(cards)
    if counts.empty:
        return empty_figure()
    recurring = counts.loc[counts.sum(axis=1).gt(1)]
    ranked = recurring.sum(axis=1).sort_values(ascending=False).index
    top = list(dict.fromkeys([*chosen, *ranked]))[:5]
    counts = counts.reindex(top, fill_value=0)
    labels = [
        "<br>".join(axis_label(part, 22) for part in value.split("\\") if part)
        for value in top
    ]
    return stacked_figure(counts, labels, "targets", chosen)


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


def comparison_figure(cards, snapshot, days, chosen=()):
    counts = comparison_counts(cards, snapshot, days)
    if counts.empty:
        return empty_figure()
    labels = [axis_label(value) for value in counts.index]
    positions, extent = row_layout(labels)
    figure = base_figure(left=label_margin(labels))
    for field, label, color, shift in [
        ("current", "За 24 часа", CURRENT, -0.30),
        ("baseline", f"Среднее за {days - 1} дн.", BASELINE, 0.30),
    ]:
        positive = counts[field].gt(0)
        categories = counts.index[positive]
        if len(categories):
            figure.add_trace(
                go.Bar(
                    x=counts.loc[positive, field].tolist(),
                    y=positions[positive].tolist(),
                    orientation="h",
                    width=0.5,
                    offset=shift - 0.25,
                    marker=dict(
                        color=color,
                        opacity=[
                            1 if not chosen or category in chosen else 0.25
                            for category in categories
                        ],
                    ),
                    name=label,
                    hoverinfo="none",
                    customdata=[
                        {"field": "incident_types", "value": category}
                        for category in categories
                    ],
                )
            )
    figure.update_layout(barmode="overlay")
    set_row_axis(figure, labels, positions, extent, "incident_types", counts.index)
    figure.update_xaxes(rangemode="tozero", nticks=4)
    return interactive_figure(figure)
