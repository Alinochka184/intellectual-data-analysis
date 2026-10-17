"""Run the SOC dashboard with Taipy GUI."""

import argparse
import html

import pandas as pd
import taipy.gui.builder as tgb
from model import (
    AGE_LABELS,
    COLORS,
    DATA_PATH,
    SEVERITY_LABELS,
    STATUS_LABELS,
    age_figure,
    arrivals_figure,
    cohort,
    comparison_figure,
    load_cards,
    queue_table,
    rank_types,
    selected_dates,
    target_counts,
    target_label,
    targets_figure,
    types_figure,
)
from taipy.gui import Gui, hold_control, invoke_long_callback, notify, resume_control

cards, snapshot = load_cards()
FILTER_FIELDS = ("statuses", "severities", "incident_types", "days", "ages", "targets")
FILTER_ARGUMENTS = dict(
    zip(FILTER_FIELDS, ["statuses", "severities", "kinds", "days", "ages", "targets"])
)
FILTER_OPTIONS = dict(
    zip(
        FILTER_FIELDS,
        [
            "status_options",
            "severity_options",
            "type_options",
            "date_options",
            "age_options",
            "target_options",
        ],
    )
)
statuses = ["Open"]
severities = []
incident_types = []
days = []
default_date_range = [
    (snapshot.normalize() - pd.Timedelta(days=29)).date(),
    snapshot.date(),
]
date_range = default_date_range.copy()
ages = []
targets = []
period = "30 дней"
search = ""
detail_open = False
detail_text = ""
detail_id = None
detail_label = ""
status_options = list(STATUS_LABELS.items())
severity_options = list(SEVERITY_LABELS.items())
snapshot_label = f"{snapshot:%d.%m.%Y, %H:%M} MSK"


def selected_cards(selections, date_range, exclude=()):
    arguments = {
        FILTER_ARGUMENTS[field]: values
        for field, values in selections.items()
        if field not in exclude
    }
    return cohort(cards, date_range=date_range, **arguments)


def selection_summary(values, labels):
    return (
        ", ".join(labels[value] for value in values)
        if len(values) < 3
        else f"Выбрано: {len(values)}"
    )


def selection_values(selections, ranked, date_range):
    dates = selected_dates(date_range)
    counts = target_counts(cards)
    hosts = counts.sum(axis=1).sort_values(ascending=False).index.tolist()
    choices = [
        ("statuses", "Статус", list(STATUS_LABELS.items())),
        ("severities", "Критичность", list(SEVERITY_LABELS.items())),
        (
            "incident_types",
            "Тип",
            [(value, value.replace("~~||~~", " / ")) for value in ranked],
        ),
        (
            "days",
            "Дата",
            [(value, pd.Timestamp(value).strftime("%d.%m.%Y")) for value in dates],
        ),
        ("ages", "Возраст", [(value, value) for value in AGE_LABELS]),
        ("targets", "Цель", [(value, target_label(value)) for value in hosts]),
    ]
    result = {"no_selections": not any(selections.values())}
    for field, label, options in choices:
        selected = [text for value, text in options if value in selections[field]]
        result[FILTER_OPTIONS[field]] = options
        result[f"selected_{field}_label"] = f"{label}: {', '.join(selected)}"
    return result


def view_values(selections, period, query, date_range):
    selected = selected_cards(selections, date_range)
    queue = queue_table(selected, query)
    length = int(period.split()[0])
    window = selected_dates(date_range, selections["days"], length)
    ranked = rank_types(cards, window, selections["statuses"])
    figures = {
        "arrivals_data": arrivals_figure(
            selected_cards(selections, date_range, exclude=("statuses",)),
            window,
        ),
        "comparison_data": comparison_figure(
            selected_cards(
                selections, date_range, exclude=("statuses", "incident_types")
            ),
            snapshot,
            length,
            selections["incident_types"],
        ),
        "types_data": types_figure(
            selected_cards(selections, date_range, exclude=("incident_types",)),
            selections["incident_types"],
        ),
        "age_data": age_figure(
            selected_cards(selections, date_range, exclude=("ages",)),
            selections["ages"],
        ),
        "targets_data": targets_figure(
            selected_cards(selections, date_range, exclude=("targets",)),
            selections["targets"],
        ),
    }
    return {
        **figures,
        "matching_count": f"{len(selected):,}".replace(",", " "),
        "matching_label": "Открытые инциденты"
        if selections["statuses"] == ["Open"]
        else "Выбранные инциденты",
        "urgent_count": f"{selected.severity.isin(['Critical', 'High']).sum():,}".replace(
            ",", " "
        ),
        "older_count": f"{selected.age_days.gt(3).sum():,}".replace(",", " "),
        "sla_count": f"{selected.overdue.sum():,}".replace(",", " "),
        "queue_data": queue,
        "queue_selection": [] if queue.empty else [0],
        "arrivals_title": f"Новые инциденты за {len(window)} дн.",
        "baseline_label": f"Среднее за {length - 1} дн.",
        "status_summary": selection_summary(selections["statuses"], STATUS_LABELS),
        "severity_summary": selection_summary(
            selections["severities"], SEVERITY_LABELS
        ),
        "type_summary": ", ".join(
            value.replace("~~||~~", " / ") for value in selections["incident_types"]
        )
        if len(selections["incident_types"]) < 2
        else f"Выбрано: {len(selections['incident_types'])}",
        **selection_values(selections, ranked, date_range),
        **{
            f"severity_{level}_class": f"severity-button severity-{level.lower()}"
            + (" selected-severity" if level in selections["severities"] else "")
            for level in COLORS
        },
    }


globals().update(
    view_values(
        {field: globals()[field] for field in FILTER_FIELDS},
        period,
        search,
        date_range,
    )
)


def finish_refresh(state, success, values):
    try:
        if success:
            with state:
                for field, value in values.items():
                    setattr(state, field, value)
        else:
            notify(state, "error", "Не удалось обновить данные")
    finally:
        resume_control(state)


def refresh(state, queue_only=False):
    selections = {field: getattr(state, field) for field in FILTER_FIELDS}
    if queue_only:
        with state:
            state.queue_data = queue_table(
                selected_cards(selections, state.date_range), state.search
            )
            state.queue_selection = [0] if len(state.queue_data) else []
        return
    hold_control(state, message="Обновление…")
    try:
        invoke_long_callback(
            state,
            view_values,
            (selections, state.period, state.search, list(state.date_range)),
            finish_refresh,
        )
    except Exception:
        resume_control(state)
        raise


def on_change(state, name, value):
    if name in FILTER_FIELDS or name == "period":
        refresh(state)
    elif name == "search":
        refresh(state, queue_only=True)


def on_date_range_change(state, name, value):
    selected_dates(value)
    with state:
        state.date_range = value
        state.days = []
    refresh(state)


def on_selection_action(state, control_id, payload):
    field = payload["field"]
    if field not in FILTER_FIELDS:
        raise ValueError(f"Unsupported selection field: {field}")
    values = list(getattr(state, field))
    if payload["type"] == "clear":
        values = []
    elif payload["type"] == "toggle":
        value = payload["value"]
        if value in values:
            values.remove(value)
        else:
            values.append(value)
    setattr(state, field, values)
    refresh(state)


def clear_selection(state, control_id, payload):
    on_selection_action(
        state, control_id, {"type": "clear", "field": control_id.removeprefix("clear-")}
    )


def toggle_severity(state, control_id, payload):
    on_selection_action(
        state,
        control_id,
        {
            "type": "toggle",
            "field": "severities",
            "value": control_id.removeprefix("severity-"),
        },
    )


def reset_filters(state):
    with state:
        for field in FILTER_FIELDS:
            setattr(state, field, ["Open"] if field == "statuses" else [])
        state.period = "30 дней"
        state.date_range = default_date_range.copy()
        state.search = ""
    refresh(state)


def on_queue_action(state, variable, payload):
    if payload["reason"] == "button" and payload["col"] == "incident":
        open_details(state, int(state.queue_data.loc[payload["index"], "id"]))


def severity_label(state, value, index, row, column):
    return ["Крит.", "Выс.", "Сред.", "Низк.", "Не указана"][int(value)]


def severity_style(state, value, index, row, column):
    return "urgent-severity" if value in (0, 1) else ""


def age_style(state, value, index, row, column):
    return "overdue-age" if row["overdue"] else ""


def age_text(state, value, index, row, column):
    return f"{value:.1f}".replace(".", ",")


def on_chart_selection(state, variable, value):
    chart_name = variable.removesuffix("_selection")
    figure = getattr(state, chart_name + "_data")
    points = [
        figure.data[trace].customdata[index]
        for trace, indices in enumerate(value)
        if indices
        for index in indices
    ]
    if points:
        on_selection_action(state, variable, {"type": "toggle", **points[-1]})
    elif figure.layout.meta:
        on_selection_action(
            state, variable, {"type": "clear", "field": figure.layout.meta["field"]}
        )


def close_detail(state):
    state.detail_open = False


def open_details(state, incident_id):
    match = cards.loc[cards.id.eq(incident_id)]
    if match.empty:
        state.detail_id = None
        state.detail_text = (
            "**Инцидент не найден**\n\nВ выгрузке нет инцидента с таким номером."
        )
        state.detail_open = True
        return
    row = match.iloc[0]
    details = pd.read_parquet(
        DATA_PATH,
        columns=["EntityId", "Вердикт", "Описание инцидента"],
        filters=[("EntityId", "=", incident_id)],
    ).iloc[0]
    verdict = (
        "Ложное срабатывание"
        if details["Вердикт"] == "False Positive"
        else str(details["Вердикт"])
    )
    text = (
        f"**Критичность:** {SEVERITY_LABELS[row.severity]}\n\n"
        f"**Статус:** {STATUS_LABELS[row.status]}\n\n"
        f"**Создан:** {row.created:%d.%m.%Y %H:%M} MSK\n\n"
        f"**Тип:** {html.escape(row.kind)}\n\n"
        f"**Правило в источнике:** {html.escape(row.rule)}\n\n"
        f"**Вердикт:** {html.escape(verdict)}\n\n"
    )
    if pd.notna(row.closed):
        text += f"**Закрыт:** {row.closed:%d.%m.%Y %H:%M} MSK\n\n"
    if pd.notna(row.target):
        text += f"**Узел:** `{row.target}`\n\n"
    if pd.notna(details["Описание инцидента"]):
        text += html.escape(details["Описание инцидента"]) + "\n\n"
    state.detail_id = incident_id
    state.detail_label = f"Инцидент № {incident_id}"
    state.detail_text = text
    state.detail_open = True


def on_navigate(state, page_name, params):
    if "incident" in params:
        open_details(state, int(params["incident"]))
    return page_name


CHART_NAMES = ("targets", "age", "types", "comparison", "arrivals")
for chart_name in CHART_NAMES:
    globals()[chart_name + "_selection"] = []


def chart(name):
    tgb.chart(
        figure="{" + name + "_data}",
        selected="{" + name + "_selection}",
        on_change=on_chart_selection,
        height="100%",
        class_name="panel-chart",
        id=name + "-chart",
        plot_config={
            "displayModeBar": False,
            "responsive": True,
            "scrollZoom": False,
            "displaylogo": False,
        },
    )


with tgb.Page() as page:
    with tgb.part(class_name="soc-shell"):
        with tgb.part(class_name="selection-strip"):
            tgb.text("Выбрано:", class_name="selection-caption")
            with tgb.part(render="{no_selections}"):
                tgb.text("Все инциденты")
            for field in FILTER_FIELDS:
                with tgb.part(
                    render="{bool(" + field + ")}", class_name="selection-chip"
                ):
                    tgb.selector(
                        "{" + field + "}",
                        lov="{" + FILTER_OPTIONS[field] + "}",
                        multiple=True,
                        dropdown=True,
                        filter=True,
                        value_by_id=True,
                        selection_message="{selected_" + field + "_label}",
                        class_name="selection-editor",
                        id="selected-" + field,
                    )
                    tgb.button(
                        "×",
                        on_action=clear_selection,
                        id="clear-" + field,
                        class_name="clear-selection",
                    )
        with tgb.part(class_name="page-header"):
            with tgb.part(class_name="brand"):
                tgb.text("Инциденты SOC", class_name="brand-title")
                tgb.text("{snapshot_label}", class_name="snapshot-label")
            with tgb.part(class_name="filter-row"):
                tgb.selector(
                    "{statuses}",
                    lov="{status_options}",
                    label="Статус",
                    multiple=True,
                    dropdown=True,
                    value_by_id=True,
                    selection_message="{status_summary}",
                    class_name="status-filter",
                )
                tgb.selector(
                    "{severities}",
                    lov="{severity_options}",
                    label="Критичность",
                    multiple=True,
                    dropdown=True,
                    value_by_id=True,
                    selection_message="{severity_summary}",
                    class_name="severity-filter",
                )
                tgb.selector(
                    "{incident_types}",
                    lov="{type_options}",
                    label="Тип инцидента",
                    multiple=True,
                    dropdown=True,
                    value_by_id=True,
                    selection_message="{type_summary}",
                    class_name="type-filter",
                )
                tgb.date_range(
                    "{date_range}",
                    format="dd.MM.yyyy",
                    label_start="",
                    label_end="",
                    on_change=on_date_range_change,
                    class_name="date-filter",
                )
                tgb.button(
                    "Сбросить", on_action=reset_filters, class_name="reset-button"
                )
        with tgb.part(class_name="kpi-row"):
            for number, label in [
                ("matching_count", "{matching_label}"),
                ("urgent_count", "Высокая и критическая"),
                ("older_count", "Старше 3 суток"),
                ("sla_count", "Нарушен срок взятия в работу"),
            ]:
                with tgb.part(class_name="kpi"):
                    tgb.text("{" + number + "}", class_name="kpi-number")
                    tgb.text(label, class_name="kpi-label")
        with tgb.part(class_name="top-row"):
            with tgb.part(class_name="panel queue-panel"):
                with tgb.part(class_name="panel-header"):
                    tgb.text("Очередь", class_name="panel-title")
                    tgb.input(
                        "{search}",
                        label="Номер или тип",
                        change_delay=300,
                        class_name="queue-search",
                    )
                tgb.table(
                    "{queue_data}",
                    selected="{queue_selection}",
                    columns={
                        "incident": {"index": 0, "title": "Номер"},
                        "kind": {"index": 1, "title": "Тип"},
                        "priority": {"index": 2, "title": "Уровень", "format": "%s"},
                        "age_days": {"index": 3, "title": "Суток", "format": "%s"},
                        "created": {"index": 4, "title": "Создан"},
                    },
                    auto_loading=True,
                    size="medium",
                    editable=False,
                    on_edit=False,
                    on_add=False,
                    on_delete=False,
                    height="100%",
                    date_format="dd.MM.yyyy HH:mm",
                    format_fn__priority=severity_label,
                    cell_class_name__priority=severity_style,
                    format_fn__age_days=age_text,
                    cell_class_name__age_days=age_style,
                    on_action=on_queue_action,
                    class_name="queue-control",
                )
            with tgb.part(class_name="panel targets-panel"):
                with tgb.part(class_name="panel-header"):
                    tgb.text("Повторяющиеся активные цели", class_name="panel-title")
                chart("targets")
            with tgb.part(class_name="panel age-panel"):
                with tgb.part(class_name="panel-header"):
                    tgb.text("Возраст инцидентов", class_name="panel-title")
                chart("age")
        with tgb.part(class_name="bottom-row"):
            with tgb.part(class_name="panel types-panel"):
                with tgb.part(class_name="panel-header"):
                    tgb.text("Типы инцидентов", class_name="panel-title")
                chart("types")
            with tgb.part(class_name="panel comparison-panel"):
                with tgb.part(class_name="panel-header"):
                    tgb.text(
                        "Типы инцидентов за сутки и в среднем", class_name="panel-title"
                    )
                chart("comparison")
            with tgb.part(class_name="panel arrivals-panel"):
                with tgb.part(class_name="panel-header"):
                    tgb.text("{arrivals_title}", class_name="panel-title")
                    tgb.toggle(
                        "{period}",
                        lov=["7 дней", "30 дней"],
                        class_name="period-toggle",
                    )
                chart("arrivals")
        with tgb.part(class_name="footer-row"):
            with tgb.part(class_name="comparison-key"):
                tgb.text("За 24 часа", class_name="current-key")
                tgb.text("{baseline_label}", class_name="baseline-key")
            with tgb.part(class_name="severity-key"):
                for level, label in SEVERITY_LABELS.items():
                    tgb.button(
                        label,
                        on_action=toggle_severity,
                        id="severity-" + level,
                        class_name="{severity_" + level + "_class}",
                    )
    with tgb.dialog(
        "{detail_open}",
        title="Карточка инцидента",
        labels="Закрыть",
        on_action=close_detail,
        width="780px",
        class_name="incident-dialog",
    ):
        with tgb.part(render="{detail_id is not None}"):
            tgb.text("{detail_label}", class_name="detail-card-id")
        tgb.text("{detail_text}", mode="md")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5011)
    args = parser.parse_args()
    Gui(page, css_file="styles.css").run(
        title="Инциденты SOC",
        host="127.0.0.1",
        port=args.port,
        dark_mode=False,
        time_zone="Europe/Moscow",
        use_reloader=False,
        run_browser=False,
        watermark="",
        stylekit={
            "color_primary": "#657589",
            "color_secondary": "#C71E42",
            "color_background_light": "#FFFFFF",
            "color_paper_light": "#FFFFFF",
            "root_margin": "0px",
            "font_family": "sans-serif",
        },
    )
