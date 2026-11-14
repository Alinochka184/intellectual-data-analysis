"""Run the SOC dashboard with Taipy GUI."""

import argparse
import html
from pathlib import Path

import ml_dashboard
import pandas as pd
import taipy.gui.builder as tgb
from appearance import STYLEKIT, THEME
from datasets import load_dashboard
from flask import Flask, redirect, request, send_from_directory
from model import (
    AGE_LABELS,
    COLORS,
    SEVERITY_LABELS,
    STATUS_LABELS,
    age_figure,
    arrivals_figure,
    comparison_figure,
    empty_figure,
    queue_table,
    rank_types,
    selected_dates,
    target_counts,
    target_label,
    targets_figure,
    types_figure,
)
from taipy.gui import (
    Gui,
    hold_control,
    invoke_long_callback,
    navigate,
    notify,
    resume_control,
)

dashboard = ""
ready = False
applying_filters = False
refresh_version = 0
queue_partial = None
FILTER_FIELDS = ("statuses", "severities", "incident_types", "days", "ages", "targets")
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
date_range = [None, None]
filter_date_range = [None, None]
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
snapshot_label = ""
matching_count = urgent_count = older_count = sla_count = ""
matching_label = "Открытые инциденты"
arrivals_title = "Новые инциденты за 30 дн."
baseline_label = "Среднее за 29 дн."
status_summary = "Открытые"
severity_summary = type_summary = ""
no_selections = False
queue_data = pd.DataFrame(
    {
        "id": pd.Series(dtype="int64"),
        "kind": pd.Series(dtype="str"),
        "priority": pd.Series(dtype="int64"),
        "age_days": pd.Series(dtype="float64"),
        "created": pd.Series(dtype="datetime64[ns]"),
        "overdue": pd.Series(dtype="bool"),
        "incident": pd.Series(dtype="str"),
    }
)
queue_selection = []
for field in FILTER_FIELDS:
    globals()[FILTER_OPTIONS[field]] = []
    globals()[f"selected_{field}_label"] = ""
for level in COLORS:
    globals()[f"severity_{level}_class"] = (
        f"severity-button m0 p0 severity-{level.lower()}"
    )


def initial_date_range(data):
    return [
        (data.snapshot.normalize() - pd.Timedelta(days=29)).to_pydatetime(),
        data.snapshot.normalize().to_pydatetime(),
    ]


def selection_summary(values, labels):
    return (
        ", ".join(labels[value] for value in values)
        if len(values) < 3
        else f"Выбрано: {len(values)}"
    )


def selection_values(data, selections, ranked, date_range):
    dates = selected_dates(date_range)
    counts = target_counts(data.cards)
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


def queue_values(selected, query):
    queue = queue_table(selected, query)
    return {"queue_data": queue, "queue_selection": [] if queue.empty else [0]}


def view_values(selections, period, query, date_range):
    data = load_dashboard("overview")
    selected = data.select(selections, date_range)
    length = int(period.split()[0])
    window = selected_dates(date_range, selections["days"], length)
    ranked = rank_types(data.cards, window, selections["statuses"])
    figures = {
        "arrivals_data": arrivals_figure(
            data.select(selections, date_range, exclude=("statuses",)),
            window,
        ),
        "comparison_data": comparison_figure(
            data.select(selections, date_range, exclude=("statuses", "incident_types")),
            data.snapshot,
            length,
            selections["incident_types"],
        ),
        "types_data": types_figure(
            data.select(selections, date_range, exclude=("incident_types",)),
            selections["incident_types"],
        ),
        "age_data": age_figure(
            data.select(selections, date_range, exclude=("ages",)),
            selections["ages"],
        ),
        "targets_data": targets_figure(
            data.select(selections, date_range, exclude=("targets",)),
            selections["targets"],
        ),
    }
    return {
        **figures,
        **queue_values(selected, query),
        "ready": True,
        "snapshot_label": f"{data.snapshot:%d.%m.%Y, %H:%M} MSK",
        "matching_count": f"{len(selected):,}".replace(",", " "),
        "matching_label": "Открытые инциденты"
        if selections["statuses"] == ["Open"]
        else "Выбранные инциденты",
        "urgent_count": f"{selected.severity.isin(['Critical', 'High']).sum():,}".replace(
            ",", " "
        ),
        "older_count": f"{selected.age_days.gt(3).sum():,}".replace(",", " "),
        "sla_count": f"{selected.overdue.sum():,}".replace(",", " "),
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
        **selection_values(data, selections, ranked, date_range),
        **{
            f"severity_{level}_class": f"severity-button m0 p0 severity-{level.lower()}"
            + (" text-underline" if level in selections["severities"] else "")
            for level in COLORS
        },
    }


def finish_refresh(state, success, version, values):
    if version != state.refresh_version:
        return
    try:
        if success:
            with state:
                for field, value in values.items():
                    setattr(state, field, value)
            queue_partial.update_content(state, queue_content)
        else:
            notify(state, "error", "Не удалось обновить данные")
    finally:
        resume_control(state)


def refresh(state, queue_only=False):
    selections = {field: getattr(state, field) for field in FILTER_FIELDS}
    if queue_only:
        with state:
            data = load_dashboard(state.dashboard)
            values = queue_values(
                data.select(selections, state.filter_date_range),
                state.search,
            )
            for field, value in values.items():
                setattr(state, field, value)
        queue_partial.update_content(state, queue_content)
        return
    state.refresh_version += 1
    hold_control(state, message="Обновление…")
    try:
        invoke_long_callback(
            state,
            view_values,
            (
                selections,
                state.period,
                state.search,
                list(state.filter_date_range),
            ),
            finish_refresh,
            (state.refresh_version,),
        )
    except Exception:
        resume_control(state)
        raise


def on_change(state, name, value):
    if not state.ready or state.applying_filters:
        return
    if name in FILTER_FIELDS or name == "period":
        refresh(state)
    elif name == "search":
        refresh(state, queue_only=True)


def apply_filters(state, **values):
    state.applying_filters = True
    try:
        with state:
            for field, value in values.items():
                setattr(state, field, value)
    finally:
        state.applying_filters = False
    refresh(state)


def on_date_range_change(state, name, value):
    if not state.ready or len(value) != 2 or any(pd.isna(date) for date in value):
        return
    selected_dates(value)
    apply_filters(state, filter_date_range=list(value), days=[])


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
    apply_filters(state, **{field: values})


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
    dates = initial_date_range(load_dashboard(state.dashboard))
    apply_filters(
        state,
        **{field: ["Open"] if field == "statuses" else [] for field in FILTER_FIELDS},
        date_range=dates,
        filter_date_range=list(dates),
        period="30 дней",
        search="",
    )


def on_queue_action(state, variable, payload):
    if payload["reason"] == "button" and payload["col"] == "incident":
        open_details(state, int(state.queue_data.loc[payload["index"], "id"]))


def severity_label(state, value, index, row, column):
    if pd.isna(value):
        return ""
    return ["Крит.", "Выс.", "Сред.", "Низк.", "Не указана"][int(value)]


def severity_style(state, value, index, row, column):
    return "color-secondary" if value in (0, 1) else ""


def age_style(state, value, index, row, column):
    return "color-secondary" if row["overdue"] else ""


def age_text(state, value, index, row, column):
    if pd.isna(value):
        return ""
    return f"{value:.1f}".replace(".", ",")


def on_chart_selection(state, variable, value):
    if not state.ready:
        return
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
    data = load_dashboard(state.dashboard)
    match = data.cards.loc[data.cards.id.eq(incident_id)]
    if match.empty:
        state.detail_id = None
        state.detail_text = (
            "**Инцидент не найден**\n\nВ выгрузке нет инцидента с таким номером."
        )
        state.detail_open = True
        return
    row = match.iloc[0]
    details = pd.read_parquet(
        data.path,
        columns=["EntityId", "Вердикт", "Описание инцидента"],
        filters=[("EntityId", "=", incident_id)],
    ).iloc[0]
    verdict = (
        "Ложное срабатывание"
        if details["Вердикт"] == "False Positive"
        else "Не указан"
        if pd.isna(details["Вердикт"])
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
    state.queue_partial = queue_partial
    if page_name == "response":
        state.refresh_version += 1
        state.dashboard = "response"
        ml_dashboard.initialize(state, params)
        return page_name
    if page_name == "overview":
        ml_dashboard.deactivate(state)
    if page_name not in ("overview", "response"):
        return page_name
    if state.dashboard != page_name or not state.ready:
        hold_control(state, message="Обновление…")
        try:
            state.ready = False
            state.refresh_version += 1
            dates = initial_date_range(load_dashboard(page_name))
            selections = {
                field: ["Open"] if field == "statuses" else []
                for field in FILTER_FIELDS
            }
            values = view_values(selections, "30 дней", "", dates)
            state.date_range = dates
            with state:
                state.dashboard = page_name
                for field, value in selections.items():
                    setattr(state, field, value)
                state.period = "30 дней"
                state.search = ""
                state.detail_open = False
                state.detail_id = None
                state.detail_text = ""
                state.filter_date_range = list(dates)
                for field, value in values.items():
                    setattr(state, field, value)
        finally:
            resume_control(state)
    if "incident" in params:
        open_details(state, int(params["incident"]))
    return page_name


def switch_dashboard(state, control_id, payload):
    navigate(state, control_id)


CHART_NAMES = ("targets", "age", "types", "comparison", "arrivals")
for chart_name in CHART_NAMES:
    globals()[chart_name + "_selection"] = []
    globals()[chart_name + "_data"] = empty_figure()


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


with tgb.Page() as queue_content:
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
        width__incident="72px",
        width__priority="84px",
        width__age_days="58px",
        width__created="122px",
        format_fn__priority=severity_label,
        cell_class_name__priority=severity_style,
        format_fn__age_days=age_text,
        cell_class_name__age_days=age_style,
        on_action=on_queue_action,
        class_name="queue-control rows-similar m0",
    )


with tgb.Page() as page:
    with tgb.part(render="{ready}", class_name="soc-shell"):
        with tgb.part(class_name="selection-strip"):
            tgb.text("Выбрано:", class_name="color-primary")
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
                        width="100%",
                        height="26px",
                        class_name="selection-editor m0",
                        id="selected-" + field,
                    )
                    tgb.button(
                        "×",
                        on_action=clear_selection,
                        id="clear-" + field,
                        width="16px",
                        class_name="m0 p0 color-primary",
                    )
            tgb.button(
                "Новый дашборд",
                on_action=switch_dashboard,
                id="response",
                class_name="dashboard-link m0 p0 color-primary",
            )
        with tgb.layout(
            columns="208px 1fr",
            gap="26px",
            class_name="page-header align-columns-center",
        ):
            with tgb.part(class_name="brand"):
                tgb.text("Инциденты SOC", class_name="brand-title h5 m0")
                tgb.text("{snapshot_label}", class_name="color-primary")
            with tgb.layout(
                columns="135px 190px 1fr 280px 74px",
                gap="14px",
                class_name="align-columns-center",
            ):
                tgb.selector(
                    "{statuses}",
                    lov="{status_options}",
                    label="Статус",
                    multiple=True,
                    dropdown=True,
                    value_by_id=True,
                    selection_message="{status_summary}",
                    width="100%",
                    class_name="m0",
                )
                tgb.selector(
                    "{severities}",
                    lov="{severity_options}",
                    label="Критичность",
                    multiple=True,
                    dropdown=True,
                    value_by_id=True,
                    selection_message="{severity_summary}",
                    width="100%",
                    class_name="m0",
                )
                tgb.selector(
                    "{incident_types}",
                    lov="{type_options}",
                    label="Тип инцидента",
                    multiple=True,
                    dropdown=True,
                    value_by_id=True,
                    selection_message="{type_summary}",
                    width="100%",
                    class_name="m0",
                )
                tgb.date_range(
                    "{date_range}",
                    format="dd.MM.yyyy",
                    label_start="",
                    label_end="",
                    on_change=on_date_range_change,
                    width="280px",
                    class_name="m0",
                )
                tgb.button(
                    "Сбросить",
                    on_action=reset_filters,
                    width="74px",
                    class_name="m0 p0",
                )
        with tgb.layout(columns="4*1", gap="24px", class_name="align-columns-center"):
            for number, label in [
                ("matching_count", "{matching_label}"),
                ("urgent_count", "Высокая и критическая"),
                ("older_count", "Старше 3 суток"),
                ("sla_count", "Нарушен срок взятия в работу"),
            ]:
                with tgb.part(class_name="kpi"):
                    tgb.text("{" + number + "}", class_name="kpi-number h3 m0")
                    tgb.text(label, class_name="color-primary d-block mt-half")
        with tgb.layout(columns="1.3 .7 1", gap="24px"):
            with (
                tgb.part(class_name="panel queue-panel") as queue_panel,
                tgb.layout(
                    columns="1fr 230px",
                    gap="10px",
                    class_name="panel-header align-columns-center",
                ),
            ):
                tgb.text("Очередь", class_name="panel-title text-weight700")
                tgb.input(
                    "{search}",
                    label="Номер или тип",
                    width="230px",
                    change_delay=300,
                    class_name="m0",
                )

            with tgb.part(class_name="panel targets-panel"):
                with tgb.layout(
                    columns="1", gap="0", class_name="panel-header align-columns-center"
                ):
                    tgb.text(
                        "Повторяющиеся активные цели",
                        class_name="panel-title text-weight700",
                    )
                chart("targets")
            with tgb.part(class_name="panel age-panel"):
                with tgb.layout(
                    columns="1", gap="0", class_name="panel-header align-columns-center"
                ):
                    tgb.text(
                        "Возраст инцидентов", class_name="panel-title text-weight700"
                    )
                chart("age")
        with tgb.layout(columns="1 1 1.35", gap="24px"):
            for name, title in [
                ("types", "Типы инцидентов"),
                ("comparison", "Типы инцидентов за сутки и в среднем"),
            ]:
                with tgb.part(class_name="panel " + name + "-panel"):
                    with tgb.layout(
                        columns="1",
                        gap="0",
                        class_name="panel-header align-columns-center",
                    ):
                        tgb.text(title, class_name="panel-title text-weight700")
                    chart(name)
            with tgb.part(class_name="panel arrivals-panel"):
                with tgb.layout(
                    columns="1fr auto",
                    gap="10px",
                    class_name="panel-header align-columns-center",
                ):
                    tgb.text(
                        "{arrivals_title}", class_name="panel-title text-weight700"
                    )
                    tgb.toggle(
                        "{period}",
                        lov=["7 дней", "30 дней"],
                        class_name="period-toggle m0",
                    )
                chart("arrivals")
        with tgb.layout(
            columns="1 1 1.35", gap="24px", class_name="align-columns-center"
        ):
            with tgb.part():
                pass
            with tgb.layout(columns="auto auto", gap="16px"):
                tgb.text("За 24 часа", class_name="current-key")
                tgb.text("{baseline_label}", class_name="baseline-key")
            with tgb.layout(
                columns="auto auto auto auto auto",
                gap="10px",
                class_name="align-columns-center",
            ):
                for level, label in SEVERITY_LABELS.items():
                    tgb.button(
                        label,
                        on_action=toggle_severity,
                        id="severity-" + level,
                        class_name="{severity_" + level + "_class}",
                    )
    with tgb.dialog(
        "{detail_open}",
        close_label="Закрыть",
        labels="Закрыть",
        on_action=close_detail,
        width="780px",
        class_name="incident-dialog",
    ):
        with tgb.part(render="{detail_id is not None}"):
            tgb.text("{detail_label}", class_name="h6 text-weight700 d-block mb1")
        tgb.text("{detail_text}", mode="md")

pages = {"overview": page, "response": ml_dashboard.page}


def create_server():
    server = Flask(__name__)

    @server.get("/tab_session.js")
    def tab_session():
        return send_from_directory(Path(__file__).parent, "tab_session.js")

    @server.after_request
    def isolate_tab_session(response):
        if request.path in ("/overview", "/response") and response.status_code == 200:
            document = response.get_data(as_text=True)
            if "</head>" not in document:
                raise ValueError("The dashboard document must contain a head element.")
            response.set_data(
                document.replace(
                    "</head>", '<script src="/tab_session.js"></script></head>', 1
                )
            )
        return response

    @server.get("/")
    def home():
        query = (
            "?" + request.query_string.decode("ascii") if request.query_string else ""
        )
        return redirect("/overview" + query)

    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5011)
    args = parser.parse_args()
    gui = Gui(css_file="styles.css", flask=create_server())
    queue_partial = gui.add_partial(queue_content)
    with queue_panel:
        tgb.part(partial="{queue_partial}", class_name="queue-region")
    ml_dashboard.configure_gui(gui)
    gui.add_pages(pages)
    gui.run(
        title="Инциденты SOC",
        host="127.0.0.1",
        port=args.port,
        dark_mode=False,
        time_zone="Europe/Moscow",
        async_mode="threading",
        single_client=False,
        state_retention_period=60,
        allow_unsafe_werkzeug=True,
        use_reloader=False,
        run_browser=False,
        watermark="",
        stylekit=STYLEKIT,
        theme=THEME,
    )
