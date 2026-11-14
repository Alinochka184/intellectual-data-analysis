"""Load corrected SOC predictions and calculate review context and charts."""

import html
import json
import textwrap
from dataclasses import dataclass
from itertools import pairwise

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from model import (
    COLORS,
    DATA_PATH,
    FONT_SIZE,
    INK,
    SEVERITIES,
    SEVERITY_LABELS,
    axis_label,
    base_figure,
    empty_figure,
    interactive_figure,
    label_margin,
    row_layout,
    selected_dates,
    stacked_figure,
    target_label,
)

CARDS_PATH = DATA_PATH.with_name("iavd_incidents_raw3_target.parquet")
PREDICTIONS_PATH = DATA_PATH.with_name("MODEL_PREDICTIONS_target.parquet")
MODEL_THRESHOLD = 0.18
SCORE_HIGHLIGHT = 0.85
SCORE_BREAKS = np.arange(10, 100, 20) / 100
CATEGORY_LABELS = {
    "Атака на инфраструтуру": "Атака на инфраструктуру",
    "Управление УЗ": "Управление учётными записями",
}
CARD_FIELDS = {
    "incident_id": "id",
    "Критичность": "severity",
    "Пиктограмма IRP": "category",
    "Hostname Цели": "target",
    "Правило корреляции SIEM": "rules",
    "Дата создания в источнике": "created",
}
PREDICTION_FIELDS = {
    "incident_id": "id",
    "timestamp": "assessed",
    "y": "actual",
    "y_pred": "predicted",
    "true_incident_proba": "score",
}
QUEUE_VIEWS = [
    ("incident", "ML: инцидент"),
    ("non_incident", "ML: не инцидент"),
    ("all", "Все"),
    ("TP", "Подтверждённые инциденты"),
    ("FP", "Ложные тревоги ML"),
    ("FN", "Пропущенные инциденты"),
    ("TN", "Верно распознана норма"),
]


def number(value):
    return f"{value:,}".replace(",", " ")


def percentage(value, digits=1):
    text = f"{100 * value:g}" if digits is None else f"{100 * value:.{digits}f}"
    return text.replace(".", ",")


def recorded_rules(value):
    if pd.isna(value):
        return ("Не указано",)
    values = json.loads(value)
    if not isinstance(values, list) or not all(
        isinstance(item, str) for item in values
    ):
        raise ValueError("Correlation rules must be a JSON array of strings.")
    return tuple(dict.fromkeys(values)) if values else ("Не указано",)


def score_limits(score_range):
    if len(score_range) != 2 or not 0 <= score_range[0] <= score_range[1] <= 100:
        raise ValueError("The score range must have ordered endpoints within [0, 100].")
    return score_range[0] / 100, score_range[1] / 100


def classify(cards, threshold):
    if not 0 <= threshold <= 1:
        raise ValueError("The decision threshold must be within [0, 1].")
    result = cards.copy()
    result["predicted"] = result.score.ge(threshold).astype(int)
    result["outcome"] = pd.Series(pd.NA, index=result.index, dtype="string")
    for actual, predicted, outcome in [
        (1, 1, "TP"),
        (1, 0, "FN"),
        (0, 1, "FP"),
        (0, 0, "TN"),
    ]:
        result.loc[
            result.actual.eq(actual) & result.predicted.eq(predicted), "outcome"
        ] = outcome
    return result


@dataclass(frozen=True)
class ModelData:
    cards: pd.DataFrame
    snapshot: pd.Timestamp
    prediction_count: int
    unmatched_predictions: int

    def select(
        self,
        selections,
        date_range,
        exclude=(),
        *,
        score_range=(0, 100),
        threshold=MODEL_THRESHOLD,
    ):
        dates = selected_dates(date_range)
        selected = self.cards.loc[self.cards.assessed_day.between(dates[0], dates[-1])]
        fields = {
            "severities": "severity",
            "categories": "category",
        }
        for field, column in fields.items():
            if field not in exclude and selections[field]:
                selected = selected.loc[selected[column].isin(selections[field])]
        if "rules" not in exclude and selections["rules"]:
            rules = set(selections["rules"])
            selected = selected.loc[selected.rules.map(rules.intersection).astype(bool)]
        lower, upper = score_limits(score_range)
        selected = selected.loc[selected.score.between(lower, upper)]
        return classify(selected, threshold)


def load_ml_data(cards_path=CARDS_PATH, predictions_path=PREDICTIONS_PATH):
    cards = pd.read_parquet(cards_path, columns=list(CARD_FIELDS)).rename(
        columns=CARD_FIELDS
    )
    predictions = pd.read_parquet(
        predictions_path, columns=list(PREDICTION_FIELDS)
    ).rename(columns=PREDICTION_FIELDS)
    for name, frame in [("cards", cards), ("predictions", predictions)]:
        if frame.id.isna().any() or not frame.id.is_unique:
            raise ValueError(
                f"The {name} export requires unique, non-null incident IDs."
            )
    if not predictions.predicted.isin([0, 1]).all():
        raise ValueError("Model predictions must be binary.")
    if not predictions.score.between(0, 1).all():
        raise ValueError("Incident scores must be in [0, 1].")
    if not predictions.predicted.eq(
        predictions.score.ge(MODEL_THRESHOLD).astype(int)
    ).all():
        raise ValueError(
            "Recorded predictions disagree with the documented 18% threshold."
        )
    if not cards.id.isin(predictions.id).all():
        raise ValueError("Every incident card must have a model prediction.")
    if set(cards.severity) - SEVERITIES.keys():
        raise ValueError("The incident export contains an unsupported severity.")
    predictions["assessed"] = predictions.assessed.dt.tz_convert("Europe/Moscow")
    if predictions.assessed.isna().any():
        raise ValueError("Every prediction requires an assessment timestamp.")
    cards["severity"] = cards.severity.map(SEVERITIES)
    cards["priority"] = cards.severity.map(
        {level: index for index, level in enumerate(COLORS)}
    )
    cards["category"] = cards.category.fillna("Не указано").replace(CATEGORY_LABELS)
    cards["rules"] = cards.rules.map(recorded_rules)
    cards["created"] = pd.to_datetime(
        cards.created, format="mixed", utc=True
    ).dt.tz_convert("Europe/Moscow")
    merged = cards.merge(predictions, on="id", validate="one_to_one")
    merged["assessed_day"] = merged.assessed.dt.strftime("%Y-%m-%d")
    merged = classify(merged, MODEL_THRESHOLD)
    return ModelData(
        merged,
        predictions.assessed.max(),
        len(predictions),
        int((~predictions.id.isin(cards.id)).sum()),
    )


def ranked_categories(cards):
    totals = cards.groupby("category").size().rename("total")
    critical = (
        cards.loc[cards.severity.eq("Critical")]
        .groupby("category")
        .size()
        .rename("critical")
    )
    ranking = pd.concat([totals, critical], axis=1).fillna(0).reset_index()
    return ranking.sort_values(
        ["critical", "total", "category"], ascending=[False, False, True]
    ).category.tolist()


def queue_table(cards, view="incident", query=""):
    if view == "incident":
        cards = cards.loc[cards.predicted.eq(1)]
    elif view == "non_incident":
        cards = cards.loc[cards.predicted.eq(0)]
    elif view in {"TP", "FP", "FN", "TN"}:
        cards = cards.loc[cards.outcome.eq(view)]
    elif view != "all":
        raise ValueError(f"Unknown queue view: {view}")
    if query.strip():
        value = query.strip().casefold()
        cards = cards.loc[
            cards.id.astype(str).str.contains(value, regex=False)
            | cards.category.str.casefold().str.contains(value, regex=False)
        ]
    table = cards.sort_values("score", ascending=False)[
        ["id", "category", "priority", "predicted", "score", "assessed"]
    ].copy()
    table["assessed"] = table.assessed.dt.tz_localize(None)
    table["incident"] = table.id.map(
        lambda value: f"[{value}](/response?incident={value})"
    )
    return table.reset_index(drop=True)


def left_aligned_labels(figure):
    labels = figure.layout.yaxis.ticktext
    if labels is None:
        return figure
    for position, label in zip(figure.layout.yaxis.tickvals, labels):
        figure.add_annotation(
            x=0,
            xref="paper",
            xshift=-figure.layout.margin.l + 2,
            xanchor="left",
            y=position,
            text=label,
            align="left",
            showarrow=False,
            font=dict(size=FONT_SIZE),
        )
    figure.update_yaxes(showticklabels=False, automargin=False)
    return figure


def score_figure(cards, score_range, threshold):
    alerts = cards.loc[cards.predicted.eq(1)]
    if alerts.empty:
        return empty_figure()
    lower, upper = score_limits(score_range)
    lower = max(lower, threshold)
    edges = [
        lower,
        *SCORE_BREAKS[(SCORE_BREAKS > lower) & (SCORE_BREAKS < upper)],
        upper,
    ]
    intervals = {
        f"{percentage(start, None)}–{percentage(end, None)}": [
            round(100 * start, 10),
            round(100 * end, 10),
        ]
        for start, end in pairwise(edges)
    }
    labels = list(intervals)
    bands = pd.Categorical.from_codes(
        np.searchsorted(edges[1:-1], alerts.score, side="right"),
        categories=labels,
        ordered=True,
    )
    counts = pd.crosstab(bands, alerts.severity).reindex(labels, fill_value=0)
    figure = base_figure(bottom=40)
    for level in reversed(COLORS):
        if level not in counts:
            continue
        positive = counts[level].gt(0)
        labels = counts.index[positive]
        figure.add_trace(
            go.Bar(
                x=labels.tolist(),
                y=counts.loc[positive, level].tolist(),
                width=0.72,
                marker=dict(
                    color=COLORS[level],
                    line=dict(color="white", width=1),
                ),
                name=SEVERITY_LABELS[level],
                customdata=[
                    {"field": "scores", "value": label, "interval": intervals[label]}
                    for label in labels
                ],
            )
        )
    for label, total in counts.sum(axis=1).items():
        if total:
            figure.add_annotation(
                x=label,
                y=int(total),
                text=number(int(total)),
                yshift=9,
                showarrow=False,
            )
    figure.update_layout(barmode="stack", meta={"field": "scores"})
    figure.update_xaxes(
        type="category",
        categoryorder="array",
        categoryarray=counts.index.tolist(),
        tickmode="array",
        tickvals=counts.index.tolist(),
        range=[-0.5, len(counts) - 0.5],
        title=dict(text="Оценка ML, %", font=dict(size=FONT_SIZE)),
    )
    figure.update_yaxes(rangemode="tozero", nticks=4)
    figure = interactive_figure(figure)
    displayed = {}
    for trace in figure.data:
        for label, value in zip(trace.x, trace.y):
            displayed[label] = displayed.get(label, 0) + value
    for annotation in figure.layout.annotations:
        if annotation.x in displayed:
            annotation.y = displayed[annotation.x]
    figure.update_yaxes(range=[0, max(displayed.values()) * 1.14])
    return figure


def grouped_counts(cards, dimension, column, chosen=()):
    group = {"categories": "category", "rules": "rules"}[dimension]
    rows = cards.explode("rules") if dimension == "rules" else cards
    counts = pd.crosstab(rows[group], rows[column])
    ranking = (
        counts.sum(axis=1)
        .rename("total")
        .reset_index()
        .sort_values(["total", group], ascending=[False, True])[group]
    )
    ordered = list(dict.fromkeys([*chosen, *ranking]))
    if dimension == "rules":
        ordered = ordered[:5]
    return counts.reindex(ordered, fill_value=0)


def grouped_labels(values, dimension):
    if dimension == "categories":
        return [axis_label(value, 27) for value in values]
    return [
        "<br>".join(
            html.escape(line)
            for line in textwrap.wrap(
                value.replace("_", " "), 27, max_lines=2, placeholder="…"
            )
        )
        for value in values
    ]


def grouped_hover(figure, dimension):
    if dimension == "rules":
        for trace in figure.data:
            trace.hovertemplate = [
                html.escape(point["value"]) + "<br>" + template
                for point, template in zip(trace.customdata, trace.hovertemplate)
            ]
    return figure


def alert_outcome_figure(cards, dimension, chosen=()):
    reviewed = cards.loc[cards.outcome.isin(["TP", "FP"])]
    if reviewed.empty:
        return empty_figure()
    counts = grouped_counts(reviewed, dimension, "outcome", chosen).reindex(
        columns=["TP", "FP"], fill_value=0
    )
    if not counts.to_numpy().sum():
        return empty_figure()
    labels = grouped_labels(counts.index, dimension)
    positions, extent = row_layout(labels)
    figure = base_figure(left=label_margin(labels) + 16, bottom=5)
    figure.update_layout(
        barmode="stack",
        margin_r=4,
        meta={"field": dimension},
        uniformtext=dict(minsize=FONT_SIZE, mode="hide"),
    )
    for outcome, label, color in [
        ("TP", "Подтверждённые", "#868D94"),
        ("FP", "Ложные", "#D5D9DD"),
    ]:
        positive = counts[outcome].gt(0)
        if not positive.any():
            continue
        categories = counts.index[positive]
        values = counts.loc[positive, outcome]
        figure.add_trace(
            go.Bar(
                x=values.tolist(),
                y=positions[positive].tolist(),
                orientation="h",
                width=1.6,
                name=label,
                marker=dict(
                    color=color,
                    line=dict(color="white", width=1),
                    opacity=[
                        1 if not chosen or value in chosen else 0.25
                        for value in categories
                    ],
                ),
                text=[number(value) for value in values],
                textposition="inside",
                insidetextanchor="middle",
                textangle=0,
                constraintext="inside",
                textfont=dict(size=FONT_SIZE, color=INK),
                customdata=[
                    {"field": dimension, "value": value} for value in categories
                ],
            )
        )
    figure.update_yaxes(tickvals=positions.tolist(), ticktext=labels, range=[extent, 0])
    figure.update_xaxes(visible=False)
    figure = left_aligned_labels(interactive_figure(figure))
    totals = {}
    for trace in figure.data:
        for position, value in zip(trace.y, trace.x):
            totals[position] = totals.get(position, 0) + value
    figure.update_xaxes(range=[0, max(totals.values()) * 1.04])
    return grouped_hover(figure, dimension)


def ranked_rules(cards):
    counts = (
        cards.explode("rules").groupby("rules").size().rename("total").reset_index()
    )
    return counts.sort_values(
        ["total", "rules"], ascending=[False, True]
    ).rules.tolist()


def missed_figure(cards, dimension, chosen=()):
    missed = cards.loc[cards.outcome.eq("FN")]
    if missed.empty:
        return empty_figure()
    counts = grouped_counts(missed, dimension, "severity", chosen)
    figure = stacked_figure(
        counts, grouped_labels(counts.index, dimension), dimension, chosen
    )
    figure.update_layout(margin_l=figure.layout.margin.l + 16)
    for trace in figure.data:
        trace.width = 0.95
    return grouped_hover(left_aligned_labels(figure), dimension)


def confusion_counts(cards):
    counts = cards.outcome.value_counts()
    return {key: int(counts.get(key, 0)) for key in ["TP", "FN", "FP", "TN"]}


def confusion_figure(cards):
    counts = confusion_counts(cards)
    if not sum(counts.values()):
        return empty_figure()
    figure = base_figure(left=130, bottom=4)
    figure.update_layout(margin_t=28)
    light, dark = np.array([244, 246, 248]), np.array([62, 73, 87])
    outcome_labels = dict(QUEUE_VIEWS)
    for column, outcomes in enumerate([("TP", "FP"), ("FN", "TN")]):
        colors, payloads, hover = [], [], []
        for row, outcome in enumerate(outcomes):
            denominator = (
                counts["TP"] + counts["FN"] if row == 0 else counts["FP"] + counts["TN"]
            )
            fraction = counts[outcome] / denominator if denominator else 0
            rgb = np.rint(light * (1 - fraction) + dark * fraction).astype(int)
            colors.append("#" + "".join(f"{value:02x}" for value in rgb))
            payloads.append({"outcome": outcome})
            share = percentage(fraction) + "%" if denominator else "—"
            figure.add_annotation(
                x=column + 0.5,
                y=row,
                text=f"<b>{number(counts[outcome])}</b><br>{share}",
                showarrow=False,
                font=dict(size=20, color="white" if fraction >= 0.6 else INK),
            )
            hover.append(
                f"{outcome_labels[outcome]}<br>{number(counts[outcome])}<br>Доля в строке: {share}<extra></extra>"
            )
        figure.add_trace(
            go.Bar(
                x=[0.98, 0.98],
                base=column,
                y=[0, 1],
                orientation="h",
                width=0.97,
                marker=dict(color=colors, line=dict(width=0)),
                customdata=payloads,
                hovertemplate=hover,
                selected=dict(marker=dict(opacity=1)),
                unselected=dict(marker=dict(opacity=1)),
            )
        )
    figure.update_layout(barmode="overlay")
    figure.update_xaxes(
        range=[0, 2],
        side="top",
        tickvals=[0.5, 1.5],
        ticktext=["Прогноз: инцидент", "Прогноз: не инцидент"],
    )
    figure.update_yaxes(
        range=[1.5, -0.5],
        tickvals=[0, 1],
        ticktext=["Подтверждённый<br>инцидент", "Нормальное<br>поведение"],
    )
    return left_aligned_labels(figure)


def context_history(cards, incident):
    pool = cards.loc[
        cards.predicted.eq(1) & cards.actual.isin([0, 1]) & cards.id.ne(incident.id)
    ]
    rows = []
    for label, value, accepted in [
        ("Категория", incident.category, pool.category.eq(incident.category)),
        (
            "Узел",
            target_label(incident.target)
            if pd.notna(incident.target)
            else "Не указано",
            pool.target.eq(incident.target),
        ),
        *[
            ("Правило", rule, pool.rules.map(lambda values, rule=rule: rule in values))
            for rule in incident.rules
        ],
    ]:
        group = pool.loc[accepted]
        if label == "Узел" and pd.isna(incident.target):
            group = group.iloc[:0]
        rows.append(
            {
                "label": label,
                "value": value,
                "false": int(group.actual.eq(0).sum()),
                "total": len(group),
            }
        )
    return rows
