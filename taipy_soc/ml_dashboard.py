"""Taipy page for SOC prediction review."""

import pandas as pd
import taipy.gui.builder as tgb
from datasets import load_dashboard
from ml_model import (
    MODEL_THRESHOLD,
    QUEUE_VIEWS,
    SCORE_HIGHLIGHT,
    alert_outcome_figure,
    classify,
    confusion_figure,
    context_history,
    missed_figure,
    number,
    percentage,
    queue_table,
    ranked_categories,
    ranked_rules,
    score_figure,
    score_limits,
)
from model import COLORS, SEVERITY_LABELS, empty_figure, selected_dates
from taipy.gui import (
    hold_control,
    invoke_long_callback,
    navigate,
    notify,
    resume_control,
)

ML_FIELDS = ("severities", "categories", "rules")
ML_LABELS = {
    "severities": "Критичность",
    "categories": "Категория",
    "rules": "Правило",
}
ML_CHARTS = ("matrix", "scores", "outcomes", "missed")
ML_DIMENSIONS = [("categories", "Категории"), ("rules", "Правила")]
ml_ready = False
ml_active = False
ml_applying = False
ml_refresh_version = 0
ml_queue_partial = None
ml_date_range = [None, None]
ml_filter_dates = [None, None]
ml_range_label = ml_snapshot = ""
ml_outcomes_dimension = "categories"
ml_outcomes_legend_columns = "0px auto auto"
ml_missed_dimension = "rules"
ml_queue_view = "all"
ml_search = ""
ml_score_range = [0, 100]
ml_threshold = 100 * MODEL_THRESHOLD
ml_score_range_label = "Оценка ML: 0–100%"
ml_threshold_label = "Порог ML: 18%"
ml_queue_selection = []
ml_queue = pd.DataFrame(
    {
        "id": pd.Series(dtype="int64"),
        "category": pd.Series(dtype="str"),
        "priority": pd.Series(dtype="int64"),
        "predicted": pd.Series(dtype="int64"),
        "score": pd.Series(dtype="float64"),
        "assessed": pd.Series(dtype="datetime64[ns]"),
        "incident": pd.Series(dtype="str"),
    }
)
ml_cards_count = ml_alerts_count = ml_urgent_count = ml_false_count = ""
ml_false_label = ""
ml_detail_open = False
ml_detail_title = "Карточка инцидента"
ml_detail_score = ml_detail_score_class = ""
ml_detail_severity = ml_detail_created = ml_detail_prediction = ml_detail_verdict = ""
ml_detail_severity_class = ""
ml_detail_context = pd.DataFrame(
    {
        "field": pd.Series(dtype="str"),
        "value": pd.Series(dtype="str"),
        "rate": pd.Series(dtype="str"),
    }
)
for field in ML_FIELDS:
    globals()["ml_" + field] = []
    globals()["ml_" + field + "_options"] = []
    globals()["ml_" + field + "_summary"] = ""
    globals()["ml_" + field + "_selection_label"] = ""
for name in ML_CHARTS:
    globals()["ml_" + name + "_figure"] = empty_figure()
    globals()["ml_" + name + "_selection"] = []
for level in COLORS:
    globals()["ml_severity_" + level + "_class"] = (
        "severity-button m0 p0 severity-" + level.lower()
    )


def default_dates(data):
    return [
        (data.snapshot.normalize() - pd.Timedelta(days=29)).to_pydatetime(),
        data.snapshot.normalize().to_pydatetime(),
    ]


def ml_selections(state):
    return {field: list(getattr(state, "ml_" + field)) for field in ML_FIELDS}


def filter_options(data, selections, dates, score_range, threshold):
    result = {}
    for field in ML_FIELDS:
        if field == "severities":
            options = list(SEVERITY_LABELS.items())
        else:
            context = data.select(
                selections,
                dates,
                exclude=(field,),
                score_range=score_range,
                threshold=threshold,
            )
            rank = ranked_categories if field == "categories" else ranked_rules
            ranked = rank(context)
            all_values = rank(data.cards)
            options = [
                (value, value) for value in dict.fromkeys([*ranked, *all_values])
            ]
        labels = dict(options)
        values = selections[field]
        summary = (
            ", ".join(labels[value] for value in values)
            if len(values) < 2
            else f"Выбрано: {len(values)}"
        )
        result["ml_" + field + "_options"] = options
        result["ml_" + field + "_summary"] = summary
        result["ml_" + field + "_selection_label"] = (
            ML_LABELS[field] + ": " + ", ".join(labels[value] for value in values)
        )
    return result


def grouped_chart_values(data, selections, dates, dimensions, score_range, threshold):
    values = {}
    for name, dimension in dimensions.items():
        figure = {"outcomes": alert_outcome_figure, "missed": missed_figure}[name]
        chart = figure(
            data.select(
                selections,
                dates,
                exclude=(dimension,),
                score_range=score_range,
                threshold=threshold,
            ),
            dimension,
            selections[dimension],
        )
        values["ml_" + name + "_figure"] = chart
        values["ml_" + name + "_selection"] = []
        if name == "outcomes":
            values["ml_outcomes_legend_columns"] = (
                f"{chart.layout.margin.l - 12}px auto auto"
            )
    return values


def ml_view_values(selections, dates, view, query, dimensions, score_range, threshold):
    data = load_dashboard("response")
    selected = data.select(
        selections, dates, score_range=score_range, threshold=threshold
    )
    alerts = selected.loc[selected.predicted.eq(1)]
    reviewed = alerts.loc[alerts.actual.isin([0, 1])]
    return {
        "ml_ready": True,
        "ml_threshold_label": f"Порог ML: {percentage(threshold, None)}%",
        "ml_score_range_label": f"Оценка ML: {percentage(score_range[0] / 100, None)}–{percentage(score_range[1] / 100, None)}%",
        "ml_snapshot": f"{data.snapshot:%d.%m.%Y, %H:%M} MSK",
        "ml_range_label": f"Дата оценки ML: {pd.Timestamp(dates[0]):%d.%m.%Y} — {pd.Timestamp(dates[1]):%d.%m.%Y}",
        "ml_cards_count": number(len(selected)),
        "ml_alerts_count": number(len(alerts)),
        "ml_urgent_count": number(
            int(alerts.severity.isin(["Critical", "High"]).sum())
        ),
        "ml_false_count": number(int(reviewed.actual.eq(0).sum())),
        "ml_false_label": f"Ложные тревоги из {number(len(reviewed))} проверенных",
        "ml_queue": queue_table(selected, view, query),
        "ml_queue_selection": [],
        "ml_matrix_figure": confusion_figure(selected),
        "ml_scores_figure": score_figure(selected, score_range, threshold),
        "ml_scores_selection": [],
        **grouped_chart_values(
            data, selections, dates, dimensions, score_range, threshold
        ),
        **filter_options(data, selections, dates, score_range, threshold),
        **{
            "ml_severity_" + level + "_class": "severity-button m0 p0 severity-"
            + level.lower()
            + (" text-underline" if level in selections["severities"] else "")
            for level in COLORS
        },
    }


def assign_values(state, values):
    state.ml_applying = True
    try:
        with state:
            for name, value in values.items():
                setattr(state, name, value)
        if "ml_queue" in values:
            ml_queue_partial.update_content(state, queue_content)
    finally:
        state.ml_applying = False


def finish_ml_refresh(state, success, version, values):
    if not state.ml_active or version != state.ml_refresh_version:
        return
    try:
        if success:
            assign_values(state, values)
        else:
            notify(state, "error", "Не удалось обновить данные")
    finally:
        resume_control(state)


def refresh_ml(state, queue_only=False):
    selections = ml_selections(state)
    if queue_only:
        data = load_dashboard("response")
        assign_values(
            state,
            {
                "ml_queue": queue_table(
                    data.select(
                        selections,
                        state.ml_filter_dates,
                        score_range=state.ml_score_range,
                        threshold=state.ml_threshold / 100,
                    ),
                    state.ml_queue_view,
                    state.ml_search,
                ),
                "ml_queue_selection": [],
            },
        )
        return
    state.ml_refresh_version += 1
    hold_control(state, message="Обновление…")
    try:
        invoke_long_callback(
            state,
            ml_view_values,
            (
                selections,
                list(state.ml_filter_dates),
                state.ml_queue_view,
                state.ml_search,
                {
                    "outcomes": state.ml_outcomes_dimension,
                    "missed": state.ml_missed_dimension,
                },
                list(state.ml_score_range),
                state.ml_threshold / 100,
            ),
            finish_ml_refresh,
            (state.ml_refresh_version,),
        )
    except Exception:
        resume_control(state)
        raise


def on_ml_change(state, name, value):
    if not state.ml_ready or not state.ml_active or state.ml_applying:
        return
    if name in {"ml_queue_view", "ml_search"}:
        refresh_ml(state, queue_only=True)
    elif name in {"ml_" + field for field in ML_FIELDS}:
        refresh_ml(state)


def on_ml_dimension(state, name, value):
    if not state.ml_ready or not state.ml_active or state.ml_applying:
        return
    chart = name.removeprefix("ml_").removesuffix("_dimension")
    assign_values(
        state,
        grouped_chart_values(
            load_dashboard("response"),
            ml_selections(state),
            state.ml_filter_dates,
            {chart: value},
            list(state.ml_score_range),
            state.ml_threshold / 100,
        ),
    )


def on_ml_score_change(state, name, value):
    if not state.ml_ready or not state.ml_active or state.ml_applying:
        return
    if name == "ml_score_range":
        score_limits(value)
    elif not 0 <= value <= 100:
        raise ValueError("The decision threshold must be within [0, 100].")
    refresh_ml(state)


def clear_ml_score_range(state):
    set_ml_filters(state, {"ml_score_range": [0, 100]})


def set_ml_filters(state, values):
    assign_values(state, values)
    refresh_ml(state)


def on_ml_dates(state, name, value):
    if state.ml_applying:
        return
    if state.ml_ready and len(value) == 2 and not any(pd.isna(date) for date in value):
        selected_dates(value)
        set_ml_filters(state, {"ml_filter_dates": list(value)})


def clear_ml_dates(state):
    data = load_dashboard("response")
    dates = [
        data.cards.assessed.min().normalize().to_pydatetime(),
        data.snapshot.normalize().to_pydatetime(),
    ]
    set_ml_filters(state, {"ml_filter_dates": dates, "ml_date_range": dates})


def reset_ml_filters(state):
    dates = default_dates(load_dashboard("response"))
    set_ml_filters(
        state,
        {
            **{"ml_" + field: [] for field in ML_FIELDS},
            "ml_date_range": dates,
            "ml_filter_dates": dates,
            "ml_queue_view": "all",
            "ml_search": "",
            "ml_score_range": [0, 100],
            "ml_threshold": 100 * MODEL_THRESHOLD,
        },
    )


def clear_ml_selection(state, control_id, payload):
    set_ml_filters(state, {"ml_" + control_id.removeprefix("ml-clear-"): []})


def toggle_ml_severity(state, control_id, payload):
    value = control_id.removeprefix("ml-severity-")
    values = list(state.ml_severities)
    values.remove(value) if value in values else values.append(value)
    set_ml_filters(state, {"ml_severities": values})


def on_ml_chart(state, variable, value):
    if not state.ml_ready or state.ml_applying:
        return
    name = variable.removeprefix("ml_").removesuffix("_selection")
    figure = getattr(state, "ml_" + name + "_figure")
    points = [
        figure.data[trace].customdata[index]
        for trace, indices in enumerate(value)
        if indices
        for index in indices
    ]
    if name == "matrix":
        if points:
            assign_values(state, {"ml_queue_view": points[-1]["outcome"]})
            refresh_ml(state, queue_only=True)
        return
    if name == "scores":
        interval = list(points[-1]["interval"]) if points else [0, 100]
        if interval == list(state.ml_score_range):
            interval = [0, 100]
        set_ml_filters(state, {"ml_score_range": interval})
        return
    field = figure.layout.meta["field"] if figure.layout.meta else None
    if points:
        point = points[-1]
        field = point["field"]
        values = list(getattr(state, "ml_" + field))
        values.remove(point["value"]) if point["value"] in values else values.append(
            point["value"]
        )
        set_ml_filters(state, {"ml_" + field: values})
    elif field is not None:
        set_ml_filters(state, {"ml_" + field: []})


def ml_severity_text(state, value, index, row, column):
    return "" if pd.isna(value) else list(SEVERITY_LABELS.values())[int(value)]


def ml_severity_style(state, value, index, row, column):
    return "color-secondary" if value in (0, 1) else ""


def ml_prediction_text(state, value, index, row, column):
    if pd.isna(value):
        return ""
    return "Инцидент" if value == 1 else "Не инцидент"


def ml_score_text(state, value, index, row, column):
    return "" if pd.isna(value) else percentage(value, 2)


def ml_score_style(state, value, index, row, column):
    return "color-secondary" if pd.notna(value) and value >= SCORE_HIGHLIGHT else ""


def open_ml_details(state, incident_id):
    data = load_dashboard("response")
    match = data.cards.loc[data.cards.id.eq(incident_id)]
    if match.empty:
        notify(state, "error", "Инцидент не найден в выгрузке")
        return
    row = classify(match, state.ml_threshold / 100).iloc[0]
    selected = data.select(
        ml_selections(state),
        state.ml_filter_dates,
        score_range=state.ml_score_range,
        threshold=state.ml_threshold / 100,
    )
    context = []
    for item in context_history(selected, row):
        rate = (
            f"FP: {percentage(item['false'] / item['total'])}% ({item['false']} / {item['total']})"
            if item["total"]
            else "Нет проверенных тревог"
        )
        context.append([item["label"], item["value"], rate])
    verdicts = {
        0: "Нормальное поведение",
        1: "Подтверждённый инцидент",
        -1: "Исключён из оценки качества",
        -2: "Исключён из оценки качества",
    }
    assign_values(
        state,
        {
            "ml_detail_title": f"Инцидент № {incident_id}",
            "ml_detail_score": f"Оценка ML: {percentage(row.score, 2)}%",
            "ml_detail_score_class": "h5 m0 color-secondary"
            if row.score >= SCORE_HIGHLIGHT
            else "h5 m0",
            "ml_detail_severity": SEVERITY_LABELS[row.severity],
            "ml_detail_severity_class": "color-secondary"
            if row.severity in ("Critical", "High")
            else "",
            "ml_detail_created": f"{row.created:%d.%m.%Y %H:%M} MSK"
            if pd.notna(row.created)
            else "Не указано",
            "ml_detail_prediction": "Инцидент" if row.predicted == 1 else "Не инцидент",
            "ml_detail_verdict": "Не размечен"
            if pd.isna(row.actual)
            else verdicts[row.actual],
            "ml_detail_context": pd.DataFrame(
                context, columns=["field", "value", "rate"]
            ),
            "ml_detail_open": True,
        },
    )


def on_ml_queue(state, variable, payload):
    if payload["reason"] == "button" and payload["col"] == "incident":
        open_ml_details(state, int(state.ml_queue.loc[payload["index"], "id"]))


def context_cell_style(state, value, index, row, column):
    return "color-primary" if column == "field" else "text-right"


def close_ml_details(state):
    state.ml_detail_open = False


def initialize(state, params):
    state.ml_queue_partial = ml_queue_partial
    if not state.ml_active or not state.ml_ready:
        hold_control(state, message="Обновление…")
        try:
            data = load_dashboard("response")
            dates = default_dates(data)
            selections = {field: [] for field in ML_FIELDS}
            assign_values(
                state,
                {
                    "ml_active": True,
                    "ml_date_range": dates,
                    "ml_filter_dates": dates,
                    "ml_queue_view": "all",
                    "ml_search": "",
                    "ml_score_range": [0, 100],
                    "ml_threshold": 100 * MODEL_THRESHOLD,
                    "ml_detail_open": False,
                    **{"ml_" + field: [] for field in ML_FIELDS},
                    "ml_outcomes_dimension": "categories",
                    "ml_missed_dimension": "rules",
                    **ml_view_values(
                        selections,
                        dates,
                        "all",
                        "",
                        {"outcomes": "categories", "missed": "rules"},
                        [0, 100],
                        MODEL_THRESHOLD,
                    ),
                },
            )
        finally:
            resume_control(state)
    if "incident" in params:
        open_ml_details(state, int(params["incident"]))


def deactivate(state):
    state.ml_active = False
    state.ml_refresh_version += 1


def show_overview(state):
    navigate(state, "overview")


def ml_chart(name):
    tgb.chart(
        figure="{ml_" + name + "_figure}",
        selected="{ml_" + name + "_selection}",
        on_change=on_ml_chart,
        height="100%",
        class_name="panel-chart",
        id="ml-" + name + "-chart",
        plot_config={
            "displayModeBar": False,
            "responsive": True,
            "scrollZoom": False,
            "displaylogo": False,
        },
    )


with tgb.Page() as queue_content:
    tgb.table(
        "{ml_queue}",
        selected="{ml_queue_selection}",
        columns={
            "incident": {"index": 0, "title": "Номер"},
            "category": {"index": 1, "title": "Категория"},
            "priority": {"index": 2, "title": "Уровень", "format": "%s"},
            "predicted": {
                "index": 3,
                "title": "Прогноз ML",
                "format": "%s",
            },
            "score": {"index": 4, "title": "ML, %", "format": "%s"},
            "assessed": {"index": 5, "title": "Оценено, MSK"},
        },
        auto_loading=True,
        size="medium",
        editable=False,
        on_edit=False,
        on_add=False,
        on_delete=False,
        height="100%",
        date_format="dd.MM.yyyy HH:mm",
        width__incident="72px",
        width__priority="84px",
        width__predicted="112px",
        width__score="68px",
        width__assessed="126px",
        format_fn__priority=ml_severity_text,
        cell_class_name__priority=ml_severity_style,
        format_fn__predicted=ml_prediction_text,
        format_fn__score=ml_score_text,
        cell_class_name__score=ml_score_style,
        on_action=on_ml_queue,
        class_name="queue-control rows-similar m0",
    )


def configure_gui(gui):
    global ml_queue_partial
    ml_queue_partial = gui.add_partial(queue_content)
    with ml_queue_panel:
        tgb.part(partial="{ml_queue_partial}", class_name="queue-region")


with tgb.Page() as page:
    with tgb.part(render="{ml_ready}", class_name="soc-shell ml-shell"):
        with tgb.part(class_name="selection-strip"):
            tgb.text("Выбрано:", class_name="color-primary")
            tgb.text("{ml_range_label}", class_name="ml-range-summary")
            tgb.button(
                "×",
                on_action=clear_ml_dates,
                width="16px",
                class_name="m0 p0 color-primary",
            )
            with tgb.part(
                render="{ml_score_range != [0, 100]}", class_name="selection-chip"
            ):
                tgb.text("{ml_score_range_label}")
                tgb.button(
                    "×",
                    on_action=clear_ml_score_range,
                    width="16px",
                    class_name="m0 p0 color-primary",
                )
            for field in ML_FIELDS:
                with tgb.part(
                    render="{bool(ml_" + field + ")}", class_name="selection-chip"
                ):
                    tgb.selector(
                        "{ml_" + field + "}",
                        lov="{ml_" + field + "_options}",
                        multiple=True,
                        dropdown=True,
                        filter=True,
                        value_by_id=True,
                        on_change=on_ml_change,
                        selection_message="{ml_" + field + "_selection_label}",
                        width="100%",
                        height="26px",
                        class_name="selection-editor m0",
                    )
                    tgb.button(
                        "×",
                        id="ml-clear-" + field,
                        on_action=clear_ml_selection,
                        width="16px",
                        class_name="m0 p0 color-primary",
                    )
            tgb.button(
                "Первый дашборд",
                on_action=show_overview,
                class_name="dashboard-link m0 p0 color-primary",
            )
        with tgb.layout(
            columns="240px 1fr",
            gap="32px",
            class_name="page-header align-columns-center",
        ):
            with tgb.part(class_name="brand"):
                tgb.text("Инциденты SOC и ML", class_name="brand-title h5 m0")
                tgb.text("{ml_snapshot}", class_name="color-primary")
            with tgb.layout(
                columns="190px 1fr 210px 260px 74px",
                gap="10px",
                class_name="align-columns-center",
            ):
                for field, label in [
                    ("severities", "Критичность"),
                    ("categories", "Категория"),
                ]:
                    tgb.selector(
                        "{ml_" + field + "}",
                        lov="{ml_" + field + "_options}",
                        label=label,
                        multiple=True,
                        dropdown=True,
                        filter=True,
                        value_by_id=True,
                        selection_message="{ml_" + field + "_summary}",
                        on_change=on_ml_change,
                        width="100%",
                        class_name="m0",
                    )
                with tgb.part(class_name="ml-score-control"):
                    tgb.text("Оценка ML, %", class_name="color-primary")
                    with tgb.layout(
                        columns="14px 1fr 24px",
                        gap="7px",
                        class_name="ml-score-axis align-columns-center",
                    ):
                        tgb.text("0")
                        with tgb.part(class_name="ml-score-track"):
                            tgb.slider(
                                "{ml_score_range}",
                                min=0,
                                max=100,
                                step=0.1,
                                continuous=False,
                                on_change=on_ml_score_change,
                                width="100%",
                                id="ml-score-range",
                                class_name="ml-score-range m0",
                            )
                            tgb.slider(
                                "{ml_threshold}",
                                min=0,
                                max=100,
                                step=0.1,
                                continuous=False,
                                on_change=on_ml_score_change,
                                width="100%",
                                id="ml-score-threshold",
                                class_name="ml-score-threshold m0",
                            )
                        tgb.text("100")
                with tgb.part():
                    tgb.text("Дата оценки ML", class_name="color-primary")
                    tgb.date_range(
                        "{ml_date_range}",
                        format="dd.MM.yyyy",
                        label_start="",
                        label_end="",
                        on_change=on_ml_dates,
                        width="260px",
                        class_name="m0",
                    )
                tgb.button(
                    "Сбросить",
                    on_action=reset_ml_filters,
                    width="74px",
                    class_name="m0 p0",
                )
        with tgb.layout(columns="4*1", gap="24px", class_name="align-columns-center"):
            for variable, label in [
                ("ml_cards_count", "Инциденты с оценкой ML"),
                ("ml_alerts_count", "ML считает инцидентом"),
                ("ml_urgent_count", "Из них высокой и критической важности"),
                ("ml_false_count", "{ml_false_label}"),
            ]:
                with tgb.part(class_name="kpi"):
                    tgb.text("{" + variable + "}", class_name="kpi-number h3 m0")
                    tgb.text(label, class_name="color-primary d-block mt-half")
        with tgb.layout(
            columns="1.2 1", gap="24px", class_name="align-columns-stretch"
        ):
            with (
                tgb.part(class_name="panel queue-panel") as ml_queue_panel,
                tgb.layout(
                    columns="1fr 220px 160px",
                    gap="10px",
                    class_name="panel-header align-columns-center",
                ),
            ):
                tgb.text("Очередь", class_name="panel-title text-weight700")
                tgb.selector(
                    "{ml_queue_view}",
                    lov=QUEUE_VIEWS,
                    dropdown=True,
                    value_by_id=True,
                    on_change=on_ml_change,
                    width="220px",
                    class_name="m0",
                )
                tgb.input(
                    "{ml_search}",
                    label="Номер или категория",
                    width="160px",
                    change_delay=300,
                    on_change=on_ml_change,
                    class_name="m0",
                )
            with tgb.part(class_name="panel ml-matrix-panel"):
                with tgb.layout(
                    columns="1fr auto",
                    gap="10px",
                    class_name="panel-header align-columns-center",
                ):
                    tgb.text(
                        "Прогноз ML и вердикт аналитика",
                        class_name="panel-title text-weight700",
                    )
                    tgb.text("{ml_threshold_label}", class_name="color-primary")
                ml_chart("matrix")
        with tgb.layout(
            columns="1.12 1.08 .98", gap="24px", class_name="align-columns-stretch"
        ):
            for name, title in [
                ("scores", "Оценки ML и критичность"),
                ("outcomes", "Подтверждённые и ложные тревоги"),
                ("missed", "Пропуски ML"),
            ]:
                with tgb.part(class_name="panel"):
                    with tgb.layout(
                        columns="1" if name == "scores" else "1fr auto",
                        gap="10px",
                        class_name="panel-header align-columns-center",
                    ):
                        tgb.text(title, class_name="panel-title text-weight700")
                        if name != "scores":
                            tgb.toggle(
                                "{ml_" + name + "_dimension}",
                                lov=ML_DIMENSIONS,
                                value_by_id=True,
                                on_change=on_ml_dimension,
                                class_name="period-toggle m0",
                                id="ml-" + name + "-dimension",
                            )
                    ml_chart(name)
        with tgb.layout(
            columns="1.12 1.08 .98", gap="24px", class_name="align-columns-center"
        ):
            with tgb.part():
                pass
            with tgb.layout(columns="{ml_outcomes_legend_columns}", gap="12px"):
                with tgb.part():
                    pass
                tgb.text("Подтверждённые", class_name="ml-true-key")
                tgb.text("Ложные", class_name="ml-false-key")
            with tgb.layout(
                columns="auto auto auto auto auto",
                gap="10px",
                class_name="align-columns-center",
            ):
                for level, label in SEVERITY_LABELS.items():
                    tgb.button(
                        label,
                        on_action=toggle_ml_severity,
                        id="ml-severity-" + level,
                        class_name="{ml_severity_" + level + "_class}",
                    )
    with tgb.dialog(
        "{ml_detail_open}",
        close_label="Закрыть",
        labels="Закрыть",
        on_action=close_ml_details,
        width="960px",
        class_name="incident-dialog ml-incident-dialog",
    ):
        with tgb.layout(
            columns="1 1",
            gap="20px",
            class_name="mb1 align-columns-center",
        ):
            tgb.text("{ml_detail_title}", class_name="h5 m0")
            with tgb.part(class_name="text-right"):
                tgb.text("{ml_detail_score}", class_name="{ml_detail_score_class}")
        with tgb.layout(columns="145px 1fr", gap="12px 18px", class_name="mb1"):
            for label, variable in [
                ("Критичность", "ml_detail_severity"),
                ("Создан", "ml_detail_created"),
                ("Прогноз ML", "ml_detail_prediction"),
                ("Вердикт аналитика", "ml_detail_verdict"),
            ]:
                tgb.text(label, class_name="color-primary")
                tgb.text(
                    "{" + variable + "}",
                    class_name="{ml_detail_severity_class}"
                    if variable == "ml_detail_severity"
                    else "",
                )
        tgb.table(
            "{ml_detail_context}",
            columns={
                "field": {"title": "", "index": 0},
                "value": {"title": "", "index": 1},
                "rate": {"title": "", "index": 2},
            },
            show_all=True,
            sortable=False,
            cell_class_name__field=context_cell_style,
            cell_class_name__rate=context_cell_style,
            width__field="145px",
            width__rate="220px",
            size="small",
            editable=False,
            on_edit=False,
            on_add=False,
            on_delete=False,
            class_name="ml-context-table rows-similar m0",
        )
        tgb.text(
            "FP: ложные / проверенные тревоги ML за выбранный период. Этот инцидент исключён из расчёта.",
            class_name="color-primary d-block mt1",
        )
