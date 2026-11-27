"""Load the course explanations and prepare SHAP figures."""

import html
import json
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd
from model import base_figure, empty_figure
from scipy.special import expit, logit

MATERIALS = Path(__file__).resolve().parents[2] / "ИАиВД_Материалы_1" / "3.7_Пр_XAI"
MODEL = "lgbm_gate1__v001"
DEFAULT_TEAM = 1
TOP_FEATURE_COUNT = 10
IMPORTANCE_SAMPLE_LABELS = ("Практика · 320", "Тест · 3 173")
INCREASE = "#c71e42"
DECREASE = "#228455"
OUTCOMES = {(1, True): "TP", (1, False): "FN", (0, True): "FP", (0, False): "TN"}


@dataclass(frozen=True)
class ShapData:
    cards: pd.DataFrame
    raw: pd.DataFrame
    contributions: pd.DataFrame
    catalog: pd.DataFrame
    importance: pd.DataFrame
    threshold: float


def read_csv(archive, path):
    with archive.open(f"IAVD_3.7_ML_team/{path}") as file:
        return pd.read_csv(file, sep=";", encoding="utf-8-sig")


def read_bi_table(archive, table):
    path = f"IAVD_3.7_BI_team/data/5/Parquet/Gen/{table}.parquet"
    return pd.read_parquet(BytesIO(archive.read(path)))


@lru_cache(maxsize=1)
def load_shap_data(materials=MATERIALS):
    with ZipFile(materials / "IAVD_3.7_ML_team.zip") as archive:
        practice = read_csv(archive, "course_pack/cards_practice.csv")
        exported_shap = read_csv(archive, "course_pack/shap_cards.csv").set_index(
            "EntityId"
        )
        controls = read_csv(archive, f"models/{MODEL}/control_cards.csv").set_index(
            "EntityId"
        )
        raw_path = "IAVD_3.7_ML_team/course_pack/cards_raw.parquet"
        raw = pd.read_parquet(BytesIO(archive.read(raw_path)))
        with archive.open(f"IAVD_3.7_ML_team/models/{MODEL}/run.json") as file:
            run = json.load(file)

    with ZipFile(materials / "IAVD_3.7_BI_team.zip") as archive:
        model = read_bi_table(archive, "dim_models").set_index("model").loc[MODEL]
        scores = read_bi_table(archive, "fact_score").query("model == @MODEL")
        scores = scores.astype({"entity_id": int}).set_index("entity_id")
        catalog = read_bi_table(archive, "dim_features").set_index("source_column")
        importance = read_bi_table(archive, "fact_importance").query("model == @MODEL")

    if model["run_id"] != run["run_id"]:
        raise ValueError("The SHAP and score exports come from different runs.")

    cards = practice.sort_values(["team", "rank_in_team"])
    cards = cards.set_index("EntityId").join(
        scores[["score", "y_pred"]], validate="one_to_one"
    )
    raw = raw.astype({"EntityId": int}).set_index("EntityId").loc[cards.index]
    contributions = exported_shap[catalog.index]
    cards["base"] = exported_shap.loc[cards.index, "base"]
    cards["log_odds"] = cards["base"] + contributions.loc[cards.index].sum(axis=1)
    reconstructed_score = expit(cards["log_odds"])

    threshold = run["metrics"]["tau"]
    decisions = cards["score"].ge(threshold)
    outcomes = [OUTCOMES[pair] for pair in zip(cards["y_true"], decisions, strict=True)]
    groups = cards.groupby(["team", "outcome"]).size()
    if (
        len(groups) != 40 * len(OUTCOMES)
        or not groups.eq(2).all()
        or not np.array_equal(outcomes, cards["outcome"])
        or not np.array_equal(decisions, cards["y_pred"])
        or contributions.shape != (320, 73)
    ):
        raise ValueError(
            "Unexpected set size, outcomes, or feature count in the course exports."
        )

    control_scores = scores.loc[controls.index, "score"]
    if not (
        (cards["log_odds"] - logit(cards["score"])).abs().le(5e-7).all()
        and (reconstructed_score - cards["score"]).abs().le(5e-7).all()
        and (reconstructed_score - cards["proba"]).abs().le(1e-6).all()
        and len(controls) == 5
        and (controls["expected_proba"] - control_scores).abs().le(4e-7).all()
    ):
        raise ValueError("The SHAP or control scores exceed the course tolerances.")
    test_importance = importance.query("sample == 'test'").set_index("source_column")
    comparison = pd.DataFrame(
        {
            IMPORTANCE_SAMPLE_LABELS[0]: contributions.abs().mean(),
            IMPORTANCE_SAMPLE_LABELS[1]: test_importance["mean_abs_shap"],
        }
    )
    top = (
        comparison.iloc[:, 0]
        .nlargest(5)
        .index.union(comparison.iloc[:, 1].nlargest(5).index, sort=False)
    )
    return ShapData(
        cards,
        raw,
        contributions.loc[cards.index],
        catalog,
        comparison.loc[top],
        threshold,
    )


def signed(value, digits=3):
    return f"{value:+.{digits}f}".replace("-", "−").replace(".", ",")


def probability(value, digits=4):
    return f"{100 * value:.{digits}f} %".replace(".", ",")


def score_text(value):
    return probability(value, 6 if value < 0.0001 else 4)


def threshold_gap(score, threshold):
    return 100 * (score - threshold)


def feature_labels(names, width=28):
    return [
        html.escape(name if len(name) <= width else name[: width - 1].rstrip() + "…")
        for name in names
    ]


def top_contributions(data, card):
    return (
        data.contributions.loc[card]
        .sort_values(key=abs, ascending=False)
        .head(TOP_FEATURE_COUNT)
    )


def contribution_figure(data, card, top_only=False):
    row = data.cards.loc[card]
    top = top_contributions(data, card)
    figure = base_figure(left=6, bottom=33)
    figure.update_layout(clickmode="event")
    if top_only:
        steps = top
        starts = np.zeros(len(steps))
        positions = list(range(len(steps)))
        labels = feature_labels(steps.index)
        axis_title = "Вклад в логарифм шансов"
        bounds = np.r_[0, top.to_numpy()]
    else:
        tail = data.contributions.loc[card].drop(top.index).sum()
        steps = pd.concat([top, pd.Series({"Остальные 63 признака": tail})])
        starts = row["base"] + steps.cumsum().shift(fill_value=0).to_numpy()
        positions = list(range(1, len(steps) + 1))
        end_position = len(steps) + 1
        labels = ["База", *feature_labels(steps.index), "Итог модели"]
        axis_title = "Логарифм шансов инцидента"
        boundaries = [*starts, row["log_odds"]]
        connector_x = [x for x in boundaries for _ in range(3)]
        connector_y = [
            y
            for position in range(len(boundaries))
            for y in (position + 0.26, position + 0.74, None)
        ]
        figure.add_scatter(
            x=connector_x,
            y=connector_y,
            mode="lines",
            line={"color": "#bac5d0", "width": 1},
            hoverinfo="skip",
        )
        figure.add_scatter(
            x=[row["base"], row["log_odds"]],
            y=[0, end_position],
            mode="markers+text",
            marker={"color": "#25313f", "size": 7},
            text=[signed(row["base"]), signed(row["log_odds"])],
            textposition="middle right",
            cliponaxis=False,
            hoverinfo="skip",
        )
        threshold = float(logit(data.threshold))
        figure.add_vline(
            x=threshold,
            line_width=1,
            line_dash="dot",
            line_color="#657589",
            annotation_text=f"Порог {probability(data.threshold, 4)}",
            annotation_position="top left",
            annotation_font_color="#42576d",
        )
        bounds = np.r_[boundaries, threshold]

    values = steps.to_numpy()
    figure.add_bar(
        x=values.tolist(),
        y=positions,
        base=starts.tolist(),
        orientation="h",
        width=0.58,
        marker_color=[INCREASE if value > 0 else DECREASE for value in values],
        text=[signed(value) for value in values],
        customdata=[html.escape(name) for name in steps.index],
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{customdata}<br>%{text} · логарифм шансов<extra></extra>",
    )
    figure.update_yaxes(
        autorange="reversed",
        tickmode="array",
        tickvals=list(range(len(labels))),
        ticktext=labels,
        automargin=True,
        tickfont={"size": 11},
    )
    padding = np.ptp(bounds) * 0.12
    figure.update_xaxes(
        title_text=axis_title,
        range=[bounds.min() - padding, bounds.max() + padding],
        showgrid=True,
        gridcolor="#eff1f3",
        zeroline=top_only,
        zerolinecolor="#bac5d0",
        nticks=6,
    )
    return figure


def importance_figure(importance, *, show_values=False):
    figure = base_figure(left=6, bottom=33)
    positions = list(range(len(importance)))
    colors = ["#868d94", "#d5d9dd"][: len(importance.columns)]
    for name, color in zip(importance, colors, strict=True):
        figure.add_bar(
            x=importance[name].tolist(),
            y=positions,
            name=name,
            orientation="h",
            marker_color=color,
            customdata=[html.escape(feature) for feature in importance.index],
            hovertemplate="%{customdata}<br>%{fullData.name} · %{x:.3f}<extra></extra>",
        )
    figure.update_layout(
        barmode="group",
        bargap=0.35,
        clickmode="event",
        margin={"t": 8},
    )
    if show_values:
        figure.update_traces(
            texttemplate="%{x:.3f}", textposition="outside", cliponaxis=False
        )
        figure.update_layout(margin={"r": 42})
    figure.update_yaxes(
        autorange="reversed",
        tickmode="array",
        tickvals=positions,
        ticktext=feature_labels(importance.index, width=23),
        automargin=True,
    )
    figure.update_xaxes(
        title_text="Средний |SHAP| в логарифме шансов", rangemode="tozero"
    )
    return figure


def error_contributions_figure(contributions, outcomes, outcome):
    directions = {"FN": -1, "FP": 1}
    errors = outcomes.loc[outcomes.isin(directions)]
    if outcome not in errors.values:
        return empty_figure("Нет пропусков" if outcome == "FN" else "Нет ложных тревог")

    magnitudes = (
        contributions.loc[errors.index]
        .mul(errors.map(directions), axis="index")
        .clip(lower=0)
        .groupby(errors)
        .mean()
    )
    ranked = magnitudes.loc[outcome].nlargest(5)
    ranked = ranked.loc[ranked.gt(0)]
    if ranked.empty:
        return empty_figure("Нет вкладов в сторону ошибки")

    positions = list(range(len(ranked)))
    figure = base_figure(left=6, bottom=32)
    figure.update_layout(clickmode="event", margin={"r": 18})
    figure.add_bar(
        x=ranked.to_list(),
        y=positions,
        width=0.58,
        orientation="h",
        marker_color="#868d94",
        text=[f"{value:.2f}".replace(".", ",") for value in ranked],
        textposition="outside",
        cliponaxis=False,
        customdata=[html.escape(feature) for feature in ranked.index],
        hovertemplate="%{customdata}<br>Средняя сила вклада · %{text}<extra></extra>",
    )
    figure.update_yaxes(
        autorange="reversed",
        tickvals=positions,
        ticktext=feature_labels(ranked.index, width=23),
        automargin=True,
    )
    figure.update_xaxes(
        title_text="Средняя сила вклада SHAP",
        range=[0, magnitudes.to_numpy().max() * 1.2],
        nticks=5,
    )
    return figure


def opposite_sign_figure(contributions, labels):
    if labels.empty:
        return empty_figure("Нет карточек")

    expected_sign = labels.mul(2).sub(1)
    counts = contributions.mul(expected_sign, axis="index").lt(0).sum()
    ranked = counts.loc[counts.gt(0)].nlargest(5)
    if ranked.empty:
        return empty_figure("Нет вкладов против метки")

    positions = list(range(len(ranked)))
    figure = base_figure(left=6, bottom=32)
    figure.update_layout(clickmode="event", margin={"r": 46})
    figure.add_bar(
        x=ranked.div(len(labels)).to_list(),
        y=positions,
        width=0.58,
        orientation="h",
        marker_color="#868d94",
        texttemplate="%{x:.1%}",
        textposition="outside",
        cliponaxis=False,
        customdata=[(html.escape(name), count) for name, count in ranked.items()],
        hovertemplate=(
            f"%{{customdata[0]}}<br>Против метки · %{{customdata[1]}} из {len(labels)}"
            " карточек<extra></extra>"
        ),
    )
    figure.update_yaxes(
        autorange="reversed",
        tickvals=positions,
        ticktext=feature_labels(ranked.index, width=22),
        tickfont={"size": 11},
        automargin=True,
    )
    figure.update_xaxes(
        title_text="Доля карточек", range=[0, 1], tickformat=".0%", nticks=4
    )
    return figure


def source_value(value):
    if pd.isna(value) or not str(value).strip():
        return "Не заполнено"
    return str(value)


def feature_evidence(data, card):
    raw = data.raw.loc[card]
    top = top_contributions(data, card)
    created = pd.to_datetime(raw["Создан"], utc=True)
    times = {
        "create_lag_s": ("Время последнего события", "ч", 3600),
        "event_age_days": ("Время первого события", "сут.", 86400),
    }
    rows = []
    for feature, impact in top.items():
        entry = data.catalog.loc[feature]
        name = feature if entry.kind == "card" else f"{feature} (Расчётный)"
        if entry.kind == "card":
            evidence = source_value(raw[entry.card_field])
        elif feature in times:
            field, unit, divisor = times[feature]
            event = pd.Timestamp(raw[field])
            elapsed = (created - event).total_seconds() / divisor
            duration = f"{elapsed:.3g}".replace(".", ",")
            evidence = (
                f"{duration} {unit} до создания"
                if pd.notna(elapsed)
                else "Время события не заполнено"
            )
        elif feature.startswith(("len_", "freq_")):
            field = feature.split("_", 1)[1]
            evidence = source_value(raw[field])
        else:
            evidence = "Не заполнено"
        rows.append((f"{name} · {signed(impact)}", evidence, bool(impact > 0)))
    return rows
