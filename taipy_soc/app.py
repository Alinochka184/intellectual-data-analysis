"""Run the SOC dashboard with Taipy GUI."""

import argparse
import html
import json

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
    complete_days,
    load_cards,
    queue_payload,
    rank_types,
    target_counts,
    target_label,
    targets_figure,
    types_figure,
    update_sort,
)
from taipy.gui import Gui, hold_control, invoke_long_callback, notify, resume_control
from widgets import SocWidgets

Gui.add_library(SocWidgets())

cards, snapshot = load_cards()
FILTER_FIELDS = ("statuses", "severities", "incident_types", "days", "ages", "targets")
FILTER_ARGUMENTS = dict(
    zip(FILTER_FIELDS, ["statuses", "severities", "kinds", "days", "ages", "targets"])
)
statuses = ["Open"]
severities = []
incident_types = []
days = []
ages = []
targets = []
period = "30 дней"
queue_sort = []
search = ""
queue_offset = 0
detail_open = False
detail_title = ""
detail_text = ""
detail_link = json.dumps({"id": 0})
status_options = list(STATUS_LABELS.items())
severity_options = list(SEVERITY_LABELS.items())
snapshot_label = f"{snapshot:%d.%m.%Y, %H:%M} MSK"


def selected_cards(selections, exclude=()):
    arguments = {
        FILTER_ARGUMENTS[field]: values
        for field, values in selections.items()
        if field not in exclude
    }
    return cohort(cards, **arguments)


def selection_summary(values, labels):
    return (
        ", ".join(labels[value] for value in values)
        if len(values) < 3
        else f"Выбрано: {len(values)}"
    )


def selection_groups(selections, ranked, window):
    dates = sorted(set(window.strftime("%Y-%m-%d")) | set(selections["days"]))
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
    return {
        "groups": [
            {
                "field": field,
                "label": label,
                "values": selections[field],
                "options": [{"value": value, "label": text} for value, text in options],
            }
            for field, label, options in choices
        ]
    }


def make_queue(selections, order, query, offset):
    revision = repr((selections, order, query))
    return queue_payload(selected_cards(selections), order, query, offset, revision)


def view_values(selections, period, order, query, offset):
    selected = selected_cards(selections)
    length = int(period.split()[0])
    ranked = rank_types(cards, snapshot, length, selections["statuses"])
    window = complete_days(snapshot, length)
    queue = make_queue(selections, order, query, offset)
    figures = {
        "arrivals_data": arrivals_figure(
            selected_cards(selections, exclude=("statuses", "days")),
            snapshot,
            length,
            selections["days"],
        ),
        "comparison_data": comparison_figure(
            selected_cards(selections, exclude=("statuses", "incident_types")),
            snapshot,
            length,
            selections["incident_types"],
        ),
        "types_data": types_figure(
            selected_cards(selections, exclude=("incident_types",)),
            selections["incident_types"],
        ),
        "age_data": age_figure(
            selected_cards(selections, exclude=("ages",)), selections["ages"]
        ),
        "targets_data": targets_figure(
            selected_cards(selections, exclude=("targets",)), selections["targets"]
        ),
    }
    return {
        **{field: figure.to_json() for field, figure in figures.items()},
        "matching_count": f"{len(selected):,}".replace(",", " "),
        "matching_label": "Открытые инциденты"
        if selections["statuses"] == ["Open"]
        else "Выбранные инциденты",
        "urgent_count": f"{selected.severity.isin(['Critical', 'High']).sum():,}".replace(
            ",", " "
        ),
        "older_count": f"{selected.age_days.gt(3).sum():,}".replace(",", " "),
        "sla_count": f"{selected.overdue.sum():,}".replace(",", " "),
        "queue_data": json.dumps(queue, ensure_ascii=False),
        "queue_offset": queue["offset"],
        "arrivals_title": f"Новые инциденты за {length} дней",
        "baseline_label": f"Среднее за {length - 1} дн.",
        "type_options": [(value, value.replace("~~||~~", " / ")) for value in ranked],
        "status_summary": selection_summary(selections["statuses"], STATUS_LABELS),
        "severity_summary": selection_summary(
            selections["severities"], SEVERITY_LABELS
        ),
        "type_summary": ", ".join(selections["incident_types"])
        if len(selections["incident_types"]) < 2
        else f"Выбрано: {len(selections['incident_types'])}",
        "selections_data": json.dumps(
            selection_groups(selections, ranked, window), ensure_ascii=False
        ),
        "legend_data": json.dumps(
            {
                "items": [
                    {"value": value, "label": label, "color": COLORS[value]}
                    for value, label in SEVERITY_LABELS.items()
                ],
                "selected": selections["severities"],
            },
            ensure_ascii=False,
        ),
    }


globals().update(
    view_values(
        {field: globals()[field] for field in FILTER_FIELDS},
        period,
        queue_sort,
        search,
        queue_offset,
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


def refresh(state, queue_only=False, reset_queue=True):
    selections = {field: getattr(state, field) for field in FILTER_FIELDS}
    offset = 0 if reset_queue else state.queue_offset
    if queue_only:
        queue = make_queue(selections, state.queue_sort, state.search, offset)
        with state:
            state.queue_data = json.dumps(queue, ensure_ascii=False)
            state.queue_offset = queue["offset"]
        return
    hold_control(state, message="Обновление…")
    try:
        invoke_long_callback(
            state,
            view_values,
            (selections, state.period, state.queue_sort, state.search, offset),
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


def reset_filters(state):
    with state:
        for field in FILTER_FIELDS:
            setattr(state, field, ["Open"] if field == "statuses" else [])
        state.period = "30 дней"
        state.queue_sort = []
        state.search = ""
    refresh(state)


def on_queue_action(state, control_id, payload):
    if payload["type"] == "incident":
        open_details(state, int(payload["incident"]))
    elif payload["type"] == "sort":
        state.queue_sort = update_sort(
            state.queue_sort, payload["field"], payload["ascending"]
        )
        refresh(state, queue_only=True)
    elif payload["type"] == "window":
        state.queue_offset = payload["offset"]
        refresh(state, queue_only=True, reset_queue=False)


def close_detail(state):
    state.detail_open = False


def open_details(state, incident_id):
    match = cards.loc[cards.id.eq(incident_id)]
    if match.empty:
        state.detail_title = "Инцидент не найден"
        state.detail_text = "В выгрузке нет инцидента с таким номером."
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
    state.detail_title = f"Инцидент № {incident_id}"
    state.detail_link = json.dumps({"id": incident_id})
    state.detail_text = text
    state.detail_open = True


def on_navigate(state, page_name, params):
    if "incident" in params:
        open_details(state, int(params["incident"]))
    return page_name


def chart(value, chart_id):
    tgb.soc_widgets.chart(value, on_action=on_selection_action, id=chart_id)


with tgb.Page() as page:
    with tgb.part(class_name="soc-shell"):
        tgb.soc_widgets.selections("{selections_data}", on_action=on_selection_action)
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
                tgb.soc_widgets.queue("{queue_data}", on_action=on_queue_action)
            with tgb.part(class_name="panel targets-panel"):
                with tgb.part(class_name="panel-header"):
                    tgb.text("Повторяющиеся активные цели", class_name="panel-title")
                chart("{targets_data}", "targets-chart")
            with tgb.part(class_name="panel age-panel"):
                with tgb.part(class_name="panel-header"):
                    tgb.text("Возраст инцидентов", class_name="panel-title")
                chart("{age_data}", "age-chart")
        with tgb.part(class_name="bottom-row"):
            with tgb.part(class_name="panel types-panel"):
                with tgb.part(class_name="panel-header"):
                    tgb.text("Типы инцидентов", class_name="panel-title")
                chart("{types_data}", "types-chart")
            with tgb.part(class_name="panel comparison-panel"):
                with tgb.part(class_name="panel-header"):
                    tgb.text(
                        "Типы инцидентов за сутки и в среднем", class_name="panel-title"
                    )
                chart("{comparison_data}", "comparison-chart")
            with tgb.part(class_name="panel arrivals-panel"):
                with tgb.part(class_name="panel-header"):
                    tgb.text("{arrivals_title}", class_name="panel-title")
                    tgb.toggle(
                        "{period}",
                        lov=["7 дней", "30 дней"],
                        class_name="period-toggle",
                    )
                chart("{arrivals_data}", "arrivals-chart")
        with tgb.part(class_name="footer-row"):
            with tgb.part(class_name="comparison-key"):
                tgb.text("За 24 часа", class_name="current-key")
                tgb.text("{baseline_label}", class_name="baseline-key")
            tgb.soc_widgets.legend("{legend_data}", on_action=on_selection_action)
    with tgb.dialog(
        "{detail_open}",
        title="Карточка инцидента",
        labels="Закрыть",
        on_action=close_detail,
        width="780px",
        class_name="incident-dialog",
    ):
        tgb.soc_widgets.incident_link("{detail_link}", on_action=on_queue_action)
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
