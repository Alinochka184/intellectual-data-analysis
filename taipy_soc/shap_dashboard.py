"""Taipy dashboard for reviewing card-level SHAP explanations."""

import pandas as pd
import taipy.gui.builder as tgb
from appearance import (
    dashboard_header,
    dashboard_navigation,
    queue_control,
    selection_chip,
)
from model import base_figure
from shap_model import (
    DEFAULT_TEAM,
    IMPORTANCE_SAMPLE_LABELS,
    TOP_FEATURE_COUNT,
    contribution_figure,
    error_contributions_figure,
    feature_evidence,
    importance_figure,
    load_shap_data,
    opposite_sign_figure,
    score_text,
    signed,
    threshold_gap,
)
from taipy.gui import navigate, notify

OUTCOME_OPTIONS = [
    ("FN", "FN · Пропуск"),
    ("FP", "FP · Ложная тревога"),
    ("TN", "TN · Верно распознанная норма"),
    ("TP", "TP · Подтверждённый инцидент"),
]
CHART_MODES = ["Водопад", "Топ-10"]
ERROR_VIEWS = [("FN", "Пропуски"), ("FP", "Ложные тревоги")]
CARD_METRICS = ["Оценка ML", "Отклонение от порога", "Решение модели", "Метка набора"]
EMPTY_METRICS = ["—"] * len(CARD_METRICS)

shap_ready = False
shap_error = ""
shap_team = DEFAULT_TEAM
shap_team_options = []
shap_outcomes = []
shap_outcomes_label = ""
shap_search = ""
shap_card_ids = []
shap_card_options = []
shap_card_summary = ""
shap_selected_row = []
shap_queue_partial = None
shap_case_table = pd.DataFrame(columns=["id", "card", "team", "outcome", "score"])
shap_detail_open = False
shap_detail_title = ""
shap_detail_fields = [("", "", False)] * TOP_FEATURE_COUNT
shap_mode = CHART_MODES[0]
shap_contribution_plot = base_figure()
shap_importance_plot = base_figure()
shap_importance_title = ""
shap_disagreement_plot = base_figure()
shap_error_plot = base_figure()
shap_error_view = "FN"
shap_kpi_values = EMPTY_METRICS
shap_kpi_labels = CARD_METRICS
shap_local_title = "Вклады признаков"


def queue_rows(cards):
    return pd.DataFrame(
        {
            "id": cards.index.to_list(),
            "card": [f"[{card}](/shap?incident={card})" for card in cards.index],
            "team": cards["team"].to_list(),
            "outcome": cards["outcome"].to_list(),
            "score": cards["score"].map(score_text).to_list(),
        }
    )


def card_values(data, card, mode):
    row = data.cards.loc[card]
    margin = threshold_gap(row["score"], data.threshold)
    return {
        "shap_local_title": "Вклады признаков",
        "shap_kpi_labels": CARD_METRICS,
        "shap_kpi_values": [
            score_text(row["score"]),
            f"{signed(margin, 4)} п. п.",
            "Инцидент" if row["y_pred"] else "Не инцидент",
            "Инцидент" if row["y_true"] else "Не инцидент",
        ],
        "shap_contribution_plot": contribution_figure(
            data, card, top_only=mode == "Топ-10"
        ),
    }


def selection_values(data, selected, mode):
    if len(selected) == 1:
        return card_values(data, selected[0], mode)
    if not selected:
        return {
            "shap_local_title": "Вклады признаков",
            "shap_kpi_labels": CARD_METRICS,
            "shap_kpi_values": EMPTY_METRICS,
        }

    counts = data.cards.loc[selected, "outcome"].value_counts()
    importance = (
        data.contributions.loc[selected].abs().mean().nlargest(5).to_frame("Выбор")
    )
    return {
        "shap_local_title": "Важность в выбранных карточках",
        "shap_kpi_labels": [label for _, label in OUTCOME_OPTIONS],
        "shap_kpi_values": [
            str(counts.get(outcome, 0)) for outcome, _ in OUTCOME_OPTIONS
        ],
        "shap_contribution_plot": importance_figure(importance),
    }


def comparison_card_ids(selected, table):
    return selected if len(selected) > 1 else table["id"]


def error_plot(data, comparison_ids, outcome):
    return error_contributions_figure(
        data.contributions.loc[comparison_ids],
        data.cards.loc[comparison_ids, "outcome"],
        outcome,
    )


def select_cards(state, data, selected, table):
    rows = table.index[table["id"].isin(selected)].to_list()
    comparison_ids = comparison_card_ids(selected, table)
    with state:
        state.shap_card_ids = selected
        state.shap_card_summary = (
            str(len(selected)) if len(selected) > 2 else ", ".join(map(str, selected))
        )
        state.shap_selected_row = rows
        state.shap_disagreement_plot = opposite_sign_figure(
            data.contributions.loc[comparison_ids],
            data.cards.loc[comparison_ids, "y_true"],
        )
        state.shap_error_plot = error_plot(data, comparison_ids, state.shap_error_view)
        for name, value in selection_values(data, selected, state.shap_mode).items():
            setattr(state, name, value)


def refresh_queue(state):
    state.shap_queue_partial.update_content(state, queue_pages[not state.shap_team])


def update_queue(state, data, team, outcomes, search, selected=None):
    team_cards = data.cards.loc[data.cards["team"].eq(team)] if team else data.cards
    importance_title = (
        f"Важность по всему сету {team}" if team else "Глобальная важность"
    )
    cards = team_cards
    if outcomes:
        cards = cards.loc[cards["outcome"].isin(outcomes)]
    if search.strip():
        cards = cards.loc[
            cards.index.astype(str).str.contains(search.strip(), regex=False)
        ]

    if selected is None:
        selected = cards.index[:1].to_list()
    else:
        selected = [card for card in selected if card in cards.index]
        if not selected and len(cards) == 1:
            selected = cards.index.to_list()
    queue = queue_rows(cards)
    with state:
        if state.shap_importance_title != importance_title:
            importance = data.importance
            if team:
                importance = (
                    data.contributions.loc[team_cards.index]
                    .abs()
                    .mean()
                    .nlargest(5)
                    .to_frame(f"Набор {team}")
                )
            state.shap_importance_plot = importance_figure(
                importance, show_values=bool(team)
            )
            state.shap_importance_title = importance_title
        state.shap_team = team
        state.shap_outcomes = outcomes
        state.shap_outcomes_label = ", ".join(outcomes)
        state.shap_search = search
        state.shap_case_table = queue
        state.shap_card_options = [(card, str(card)) for card in queue["id"]]
    select_cards(state, data, selected, queue)
    refresh_queue(state)


def initialize(state, params):
    state.shap_queue_partial = shap_queue_partial
    try:
        data = load_shap_data()
    except FileNotFoundError as error:
        state.shap_error = f"Не найден архив практики 3.7 — {error.filename}"
        return

    if not state.shap_ready:
        teams = sorted(data.cards["team"].unique())
        with state:
            state.shap_team_options = [
                (0, "Все наборы"),
                *((int(team), str(team)) for team in teams),
            ]
            state.shap_error = ""
        update_queue(state, data, DEFAULT_TEAM, [], "")
        state.shap_ready = True

    if "incident" in params:
        card = params["incident"]
        if card.isdecimal() and int(card) in data.cards.index:
            card = int(card)
            update_queue(state, data, int(data.cards.at[card, "team"]), [], "", [card])
            open_card_details(state, data, card)
        else:
            notify(state, "warning", "Карточки нет в выгрузке")


def on_filter(state, name, value):
    values = {
        "shap_team": state.shap_team,
        "shap_outcomes": state.shap_outcomes,
        "shap_search": state.shap_search,
    }
    values[name] = value
    update_queue(
        state,
        load_shap_data(),
        int(values["shap_team"]),
        list(values["shap_outcomes"]),
        values["shap_search"],
        state.shap_card_ids if name != "shap_team" else None,
    )


def reset_filters(state):
    update_queue(state, load_shap_data(), DEFAULT_TEAM, [], "")


def clear_team(state):
    update_queue(
        state,
        load_shap_data(),
        0,
        state.shap_outcomes,
        state.shap_search,
        state.shap_card_ids,
    )


def clear_outcomes(state):
    on_filter(state, "shap_outcomes", [])


def clear_cards(state):
    on_card_selection(state, "shap_card_ids", [])


def open_card_details(state, data, card):
    with state:
        state.shap_detail_title = f"Карточка инцидента № {card}"
        state.shap_detail_fields = feature_evidence(data, card)
        state.shap_detail_open = True


def close_card_details(state):
    state.shap_detail_open = False


def on_card_click(state, variable, payload):
    table = state.shap_case_table
    card = int(table.at[payload["index"], "id"])
    data = load_shap_data()
    if payload["reason"] == "button" and payload["col"] == "card":
        open_card_details(state, data, card)
    elif payload["reason"] == "click":
        was_group = len(state.shap_card_ids) > 1
        select_cards(state, data, [card], table)
        if was_group:
            refresh_queue(state)


def on_card_selection(state, name, value):
    table = state.shap_case_table
    selected = table.loc[
        table["id"].isin([int(card) for card in value]), "id"
    ].to_list()
    was_group = len(state.shap_card_ids) > 1
    select_cards(state, load_shap_data(), selected, table)
    if was_group or len(selected) > 1:
        refresh_queue(state)


def on_chart_mode(state, name, value):
    if len(state.shap_card_ids) == 1:
        state.shap_contribution_plot = contribution_figure(
            load_shap_data(), state.shap_card_ids[0], top_only=value == "Топ-10"
        )


def on_error_view(state, name, value):
    comparison_ids = comparison_card_ids(state.shap_card_ids, state.shap_case_table)
    state.shap_error_plot = error_plot(load_shap_data(), comparison_ids, value)


def show_overview(state):
    navigate(state, "overview")


def show_response(state):
    navigate(state, "response")


def selected_queue_style(state, index, row):
    if len(state.shap_card_ids) > 1 and index in state.shap_selected_row:
        return "shap-row-selected"
    return ""


def chart(figure, chart_id):
    tgb.chart(
        figure=figure,
        height="100%",
        class_name="panel-chart",
        id=chart_id,
        plot_config={"displayModeBar": False, "responsive": True, "scrollZoom": False},
    )


queue_pages = {}
for show_team in (False, True):
    queue_columns = {"card": {"title": "Номер"}}
    if show_team:
        queue_columns["team"] = {"title": "Набор"}
    queue_columns.update(
        {"outcome": {"title": "Исход"}, "score": {"title": "Оценка ML"}}
    )
    with tgb.Page() as queue_page:
        queue_control(
            "{shap_case_table}",
            selected="{shap_selected_row}",
            columns=queue_columns,
            width__card="90px" if show_team else "130px",
            width__team="54px",
            width__outcome="60px" if show_team else "95px",
            on_action=on_card_click,
            row_class_name=selected_queue_style,
            sortable=False,
            size="small",
        )
    queue_pages[show_team] = queue_page


def configure_gui(gui):
    global shap_queue_partial
    shap_queue_partial = gui.add_partial(queue_pages[False])
    with queue_panel:
        tgb.part(partial="{shap_queue_partial}", class_name="queue-region")


with tgb.Page() as page:
    with tgb.part(render="{bool(shap_error)}"):
        tgb.text("{shap_error}", class_name="color-secondary")

    with tgb.part(render="{shap_ready}", class_name="soc-shell shap-shell"):
        with tgb.part(class_name="selection-strip"):
            tgb.text("Выбрано:", class_name="color-primary")
            with tgb.part(render="{not (shap_team or shap_outcomes or shap_card_ids)}"):
                tgb.text("Все карточки")
            with selection_chip("{bool(shap_team)}", clear_team, "shap-clear-team"):
                tgb.text("Набор {shap_team}")
            for field, options, callback, summary, clear in [
                (
                    "outcomes",
                    OUTCOME_OPTIONS,
                    on_filter,
                    "shap_outcomes_label",
                    clear_outcomes,
                ),
                (
                    "card_ids",
                    "{shap_card_options}",
                    on_card_selection,
                    "shap_card_summary",
                    clear_cards,
                ),
            ]:
                with selection_chip(
                    "{bool(shap_" + field + ")}", clear, "shap-clear-" + field
                ):
                    tgb.selector(
                        "{shap_" + field + "}",
                        lov=options,
                        multiple=True,
                        dropdown=True,
                        filter=True,
                        value_by_id=True,
                        on_change=callback,
                        selection_message="{" + summary + "}",
                        width="100%",
                        height="26px",
                        class_name="selection-editor m0",
                        id="shap-selected-" + field,
                    )
            dashboard_navigation(
                ("Инциденты SOC", show_overview, None),
                ("Оценка ML", show_response, None),
            )
        with dashboard_header("Объяснения ML", "135px 190px 1fr 74px"):
            tgb.selector(
                "{shap_team}",
                lov="{shap_team_options}",
                label="Набор",
                dropdown=True,
                value_by_id=True,
                on_change=on_filter,
                width="100%",
                id="shap-team",
                class_name="m0",
            )
            tgb.selector(
                "{shap_outcomes}",
                lov=OUTCOME_OPTIONS,
                label="Исход",
                dropdown=True,
                multiple=True,
                value_by_id=True,
                filter=True,
                on_change=on_filter,
                selection_message="{shap_outcomes_label or 'Все исходы'}",
                width="100%",
                id="shap-outcomes",
                class_name="m0",
            )
            tgb.selector(
                "{shap_card_ids}",
                lov="{shap_card_options}",
                label="Карточки",
                dropdown=True,
                multiple=True,
                value_by_id=True,
                filter=True,
                on_change=on_card_selection,
                selection_message="{('Выбрано ' if len(shap_card_ids) > 2 else '') + shap_card_summary}",
                width="100%",
                id="shap-cards",
                class_name="m0",
            )
            tgb.button(
                "Сбросить", on_action=reset_filters, width="74px", class_name="m0 p0"
            )

        with tgb.layout(
            columns="4*1", gap="24px", class_name="shap-kpis align-columns-center"
        ):
            for index in range(len(CARD_METRICS)):
                with tgb.part(class_name="kpi"):
                    tgb.text(
                        "{shap_kpi_values[" + str(index) + "]}",
                        class_name="kpi-number h5 m0",
                    )
                    tgb.text(
                        "{shap_kpi_labels[" + str(index) + "]}",
                        class_name="color-primary d-block mt-half",
                    )

        with tgb.layout(
            columns="1.6 1", gap="24px", class_name="shap-upper align-columns-stretch"
        ):
            with tgb.part(class_name="panel shap-waterfall"):
                with tgb.layout(
                    columns="1fr auto",
                    gap="10px",
                    class_name="panel-header align-columns-center",
                ):
                    tgb.text(
                        "{shap_local_title}", class_name="panel-title text-weight700"
                    )
                    with tgb.part(render="{len(shap_card_ids) == 1}"):
                        tgb.toggle(
                            "{shap_mode}",
                            lov=CHART_MODES,
                            on_change=on_chart_mode,
                            class_name="period-toggle m0",
                        )
                with tgb.part(
                    render="{len(shap_card_ids) == 1}",
                    class_name="shap-legend shap-direction-legend",
                ):
                    tgb.text("Склоняет к инциденту", class_name="shap-increase-key")
                    tgb.text(
                        "Склоняет к легитимной активности",
                        class_name="shap-decrease-key",
                    )
                with tgb.part(
                    render="{bool(shap_card_ids)}", class_name="shap-plot-region"
                ):
                    chart("{shap_contribution_plot}", "shap-contributions")
                with tgb.part(
                    render="{not shap_card_ids}", class_name="shap-local-empty"
                ):
                    tgb.text("Выберите карточки")

            with (
                tgb.part(class_name="panel shap-queue") as queue_panel,
                tgb.layout(
                    columns="1fr 160px",
                    gap="10px",
                    class_name="panel-header align-columns-center",
                ),
            ):
                tgb.text("Очередь", class_name="panel-title text-weight700")
                tgb.input(
                    "{shap_search}",
                    label="Номер карточки",
                    change_delay=180,
                    on_change=on_filter,
                    width="160px",
                    class_name="m0",
                )

        with tgb.layout(
            columns="1.2 1.12 .85",
            gap="24px",
            class_name="shap-lower align-columns-stretch",
        ):
            with tgb.part(class_name="panel shap-errors"):
                with tgb.layout(
                    columns="1fr auto",
                    gap="10px",
                    class_name="panel-header align-columns-center",
                ):
                    tgb.text(
                        "Вклад в ошибочные решения",
                        class_name="panel-title text-weight700",
                    )
                    tgb.toggle(
                        "{shap_error_view}",
                        lov=ERROR_VIEWS,
                        value_by_id=True,
                        on_change=on_error_view,
                        class_name="period-toggle m0",
                        id="shap-error-view",
                    )
                chart("{shap_error_plot}", "shap-errors")

            with tgb.part(class_name="panel shap-importance"):
                tgb.text(
                    "{shap_importance_title}",
                    class_name="panel-header panel-title text-weight700",
                )
                with tgb.part(render="{not shap_team}", class_name="shap-legend"):
                    tgb.text(
                        IMPORTANCE_SAMPLE_LABELS[0], class_name="shap-practice-key"
                    )
                    tgb.text(IMPORTANCE_SAMPLE_LABELS[1], class_name="shap-test-key")
                chart("{shap_importance_plot}", "shap-importance")

            with tgb.part(class_name="panel shap-disagreements"):
                tgb.text(
                    "Признаки против метки набора",
                    class_name="panel-header panel-title text-weight700",
                )
                chart("{shap_disagreement_plot}", "shap-disagreements")

    with tgb.dialog(
        "{shap_detail_open}",
        close_label="Закрыть",
        labels="Закрыть",
        on_action=close_card_details,
        width="780px",
        class_name="incident-dialog",
    ):
        tgb.text("{shap_detail_title}", class_name="h6 text-weight700 d-block mb1")
        for index in range(TOP_FEATURE_COUNT):
            field = f"shap_detail_fields[{index}]"
            with tgb.part(
                class_name=(
                    "{'shap-detail-field shap-detail-positive' "
                    f"if {field}[2] else 'shap-detail-field'}}"
                )
            ):
                tgb.text(f"{{{field}[0]}}", class_name="text-weight700 d-block")
                tgb.text(
                    f"{{{field}[1]}}",
                    mode="raw",
                    class_name="shap-detail-value",
                )
