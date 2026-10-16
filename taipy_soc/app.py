"""Run the SOC dashboard with Taipy GUI."""

import argparse
import html
from html.parser import HTMLParser
from urllib.parse import urlparse

import pandas as pd
import taipy.gui.builder as tgb
from model import (
    DATA_PATH,
    PAGE_SIZE,
    SEVERITY_LABELS,
    SORT_LABELS,
    STATUS_LABELS,
    age_figure,
    arrivals_figure,
    cohort,
    comparison_figure,
    complete_days,
    load_cards,
    queue_rows,
    queue_values,
    rank_types,
    types_figure,
)
from taipy.gui import Gui


class SourceLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            for name, value in attrs:
                if (
                    name == "href"
                    and urlparse(value).scheme in {"http", "https"}
                    and value not in self.urls
                ):
                    self.urls.append(value)


cards, snapshot = load_cards()
statuses = ["Open"]
severities = []
incident_types = []
period = "30 дней"
queue_sort = "priority"
search = ""
queue_page = 0
detail_open = False
detail_title = ""
detail_text = ""
status_options = list(STATUS_LABELS.items())
severity_options = list(SEVERITY_LABELS.items())
sort_options = list(SORT_LABELS.items())
snapshot_label = f"Срез на {snapshot:%d.%m.%Y, %H:%M} UTC"
plot_config = {
    "displayModeBar": False,
    "responsive": True,
    "scrollZoom": False,
    "locale": "ru",
}


def selection_summary(values, labels):
    return (
        ", ".join(labels[value] for value in values)
        if len(values) < 3
        else f"Выбрано: {len(values)}"
    )


def view_values(
    statuses, severities, incident_types, period, queue_sort, search, queue_page
):
    trends = cohort(cards, severities, incident_types)
    selected = cohort(trends, statuses=statuses)
    days = int(period.split()[0])
    dates = complete_days(snapshot, days)
    rows, count, queue_page, last = queue_rows(selected, queue_sort, search, queue_page)
    ranked = rank_types(cards, snapshot, days, statuses)
    return {
        "matching_count": f"{len(selected):,}".replace(",", " "),
        "matching_label": "Открытые инциденты"
        if statuses == ["Open"]
        else "Выбранные инциденты",
        "urgent_count": f"{selected.severity.isin(['Critical', 'High']).sum():,}".replace(
            ",", " "
        ),
        "older_count": f"{selected.age_days.gt(3).sum():,}".replace(",", " "),
        "sla_count": f"{selected.overdue.sum():,}".replace(",", " "),
        "sla_note": f"Из {selected.sla.notna().sum():,} инцидентов с указанным признаком нарушения срока".replace(
            ",", " "
        ),
        "arrivals_plot": arrivals_figure(trends, snapshot, days),
        "comparison_plot": comparison_figure(trends, snapshot, days),
        "types_plot": types_figure(selected),
        "age_plot": age_figure(selected),
        "queue_cells": queue_values(rows),
        "queue_empty": "Нет инцидентов по выбранным фильтрам." if rows.empty else "",
        "queue_position": f"{queue_page * PAGE_SIZE + 1 if count else 0}–{min((queue_page + 1) * PAGE_SIZE, count)} из {count:,}".replace(
            ",", " "
        ),
        "queue_page": queue_page,
        "previous_active": queue_page > 0,
        "next_active": queue_page < last,
        "arrivals_title": f"Новые инциденты за {days} дней",
        "baseline_label": f"Среднее за {days - 1} дн.",
        "date_range": f"{dates[0]:%d.%m.%Y}–{dates[-1]:%d.%m.%Y}, полные сутки UTC",
        "type_options": [(value, value.replace("~~||~~", " / ")) for value in ranked],
        "status_summary": selection_summary(statuses, STATUS_LABELS),
        "severity_summary": selection_summary(severities, SEVERITY_LABELS),
        "type_summary": ", ".join(incident_types)
        if len(incident_types) < 2
        else f"Выбрано: {len(incident_types)}",
    }


globals().update(
    view_values(
        statuses, severities, incident_types, period, queue_sort, search, queue_page
    )
)
QUEUE_FIELDS = {
    "queue_cells",
    "queue_empty",
    "queue_position",
    "queue_page",
    "previous_active",
    "next_active",
}
PERIOD_FIELDS = {
    "arrivals_plot",
    "comparison_plot",
    "arrivals_title",
    "baseline_label",
    "date_range",
    "type_options",
}


def refresh(state, scope="all", reset_page=True):
    values = view_values(
        state.statuses,
        state.severities,
        state.incident_types,
        state.period,
        state.queue_sort,
        state.search,
        0 if reset_page else state.queue_page,
    )
    if scope == "queue":
        values = {key: value for key, value in values.items() if key in QUEUE_FIELDS}
    elif scope == "period":
        values = {key: value for key, value in values.items() if key in PERIOD_FIELDS}
    elif scope == "workload":
        values = {
            key: value
            for key, value in values.items()
            if key not in PERIOD_FIELDS or key == "type_options"
        }
    with state:
        for key, value in values.items():
            setattr(state, key, value)


def on_change(state, name, value):
    if name in {"severities", "incident_types"}:
        refresh(state)
    elif name == "statuses":
        refresh(state, scope="workload")
    elif name == "period":
        refresh(state, scope="period", reset_page=False)
    elif name in {"search", "queue_sort"}:
        refresh(state, scope="queue")


def reset_filters(state):
    with state:
        state.statuses = ["Open"]
        state.severities = []
        state.incident_types = []
        state.period = "30 дней"
        state.queue_sort = "priority"
        state.search = ""
    refresh(state)


def previous_page(state):
    state.queue_page -= 1
    refresh(state, scope="queue", reset_page=False)


def next_page(state):
    state.queue_page += 1
    refresh(state, scope="queue", reset_page=False)


def close_detail(state):
    state.detail_open = False


def on_navigate(state, page_name, params):
    if "incident" not in params:
        return page_name
    incident_id = int(params["incident"])
    match = cards.loc[cards.id.eq(incident_id)]
    if match.empty:
        state.detail_title = "Инцидент не найден"
        state.detail_text = "В выгрузке нет инцидента с таким номером."
        state.detail_open = True
        return page_name
    row = match.iloc[0]
    details = pd.read_parquet(
        DATA_PATH,
        columns=["EntityId", "Вердикт", "Описание инцидента", "Инцидент в Источнике"],
        filters=[("EntityId", "=", incident_id)],
    ).iloc[0]
    parser = SourceLinks()
    if pd.notna(details["Инцидент в Источнике"]):
        parser.feed(details["Инцидент в Источнике"])
    verdict = (
        "Ложное срабатывание"
        if details["Вердикт"] == "False Positive"
        else str(details["Вердикт"])
    )
    text = (
        f"**Критичность:** {SEVERITY_LABELS[row.severity]}\n\n"
        f"**Статус:** {STATUS_LABELS[row.status]}\n\n"
        f"**Создан:** {row.created:%d.%m.%Y %H:%M} UTC\n\n"
        f"**Тип:** {html.escape(row.kind)}\n\n"
        f"**Правило в источнике:** {html.escape(row.rule)}\n\n"
        f"**Вердикт:** {html.escape(verdict)}\n\n"
    )
    if pd.notna(row.closed):
        text += f"**Закрыт:** {row.closed:%d.%m.%Y %H:%M} UTC\n\n"
    if pd.notna(row.target):
        text += f"**Узел:** `{row.target}`\n\n"
    if pd.notna(details["Описание инцидента"]):
        text += html.escape(details["Описание инцидента"]) + "\n\n"
    text += "\n\n".join(
        f"[Открыть запись в SIEM № {i}]({url})" for i, url in enumerate(parser.urls, 1)
    )
    if not parser.urls:
        text += "Ссылка на источник не указана."
    state.detail_title = f"Инцидент № {incident_id}"
    state.detail_text = text
    state.detail_open = True
    return page_name


with tgb.Page() as page:
    with tgb.part(class_name="soc-shell"):
        with tgb.part(class_name="page-header"):
            tgb.text("Инциденты SOC", class_name="brand-title")
            tgb.text("{snapshot_label}", class_name="snapshot-label")
            with tgb.part(class_name="severity-key"):
                for level, label in SEVERITY_LABELS.items():
                    tgb.text(
                        label, class_name="severity-key-item severity-" + level.lower()
                    )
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
                hover_text="Можно выбрать несколько статусов. Пустой выбор — все статусы. Статус влияет на показатели, возраст, типы и очередь, но не на число новых инцидентов.",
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
                hover_text="Можно выбрать несколько уровней. Пустой выбор — все уровни. Фильтр применяется ко всем диаграммам и очереди.",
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
                hover_text="Можно выбрать несколько типов. Пустой выбор — все типы. Сначала идут типы с наибольшим числом критических инцидентов за выбранный период и для выбранных статусов.",
            )
            tgb.button("Сбросить", on_action=reset_filters, class_name="reset-button")
        with tgb.part(class_name="kpi-row"):
            for number, label in [
                ("matching_count", "{matching_label}"),
                ("urgent_count", "Высокая и критическая"),
                ("older_count", "Старше 3 суток"),
                ("sla_count", "Нарушен срок взятия в работу"),
            ]:
                with tgb.part(class_name="kpi"):
                    tgb.text("{" + number + "}", class_name="kpi-number")
                    tgb.text(
                        label,
                        class_name="kpi-label",
                        hover_text="{sla_note}" if number == "sla_count" else "",
                    )
        with tgb.part(class_name="top-row"):
            with tgb.part(class_name="panel arrivals-panel"):
                with tgb.part(class_name="panel-header"):
                    tgb.text(
                        "{arrivals_title}",
                        class_name="panel-title",
                        hover_text="{date_range}",
                    )
                    tgb.toggle(
                        "{period}",
                        lov=["7 дней", "30 дней"],
                        class_name="period-toggle",
                        hover_text="Период меняет гистограмму, сравнение суточных значений и порядок типов в фильтре. Очередь включает инциденты любого возраста.",
                    )
                tgb.chart(
                    figure="{arrivals_plot}",
                    height="100%",
                    width="100%",
                    plot_config=plot_config,
                    class_name="panel-chart",
                )
            with tgb.part(class_name="panel age-panel"):
                with tgb.part(class_name="panel-header"):
                    tgb.text(
                        "Возраст инцидентов",
                        class_name="panel-title",
                        hover_text="Время с момента создания до даты среза. Применяются все фильтры, кроме периода.",
                    )
                tgb.chart(
                    figure="{age_plot}",
                    height="100%",
                    width="100%",
                    plot_config=plot_config,
                    class_name="panel-chart",
                )
        with tgb.part(class_name="bottom-row"):
            with tgb.part(class_name="panel types-panel"):
                with tgb.part(class_name="panel-header"):
                    tgb.text("Типы инцидентов", class_name="panel-title")
                tgb.chart(
                    figure="{types_plot}",
                    height="100%",
                    width="100%",
                    plot_config=plot_config,
                    class_name="panel-chart",
                )
            with tgb.part(class_name="panel comparison-panel"):
                with tgb.part(class_name="panel-header"):
                    tgb.text("За сутки и в среднем", class_name="panel-title")
                with tgb.part(class_name="comparison-key"):
                    tgb.text("За 24 часа", class_name="current-key")
                    tgb.text("{baseline_label}", class_name="baseline-key")
                tgb.chart(
                    figure="{comparison_plot}",
                    height="100%",
                    width="100%",
                    plot_config=plot_config,
                    class_name="panel-chart",
                )
            with tgb.part(class_name="panel queue-panel"):
                with tgb.part(class_name="panel-header"):
                    tgb.text("Очередь", class_name="panel-title")
                    tgb.selector(
                        "{queue_sort}",
                        lov="{sort_options}",
                        value_by_id=True,
                        dropdown=True,
                        class_name="queue-sort",
                        label="Сортировка",
                    )
                with tgb.part(class_name="queue-tools"):
                    tgb.input(
                        "{search}",
                        label="Номер, тип или узел",
                        change_delay=300,
                        class_name="queue-search",
                    )
                    tgb.button(
                        "←",
                        on_action=previous_page,
                        active="{previous_active}",
                        hover_text="Предыдущие",
                        class_name="page-button",
                    )
                    tgb.button(
                        "→",
                        on_action=next_page,
                        active="{next_active}",
                        hover_text="Следующие",
                        class_name="page-button",
                    )
                with tgb.part(class_name="queue-content"):
                    with tgb.html("table"):
                        with tgb.html("thead"):
                            with tgb.html("tr"):
                                for label in ["Номер", "Тип", "Уровень", "Суток"]:
                                    tgb.html("th", label)
                        with tgb.html("tbody"):
                            for row in range(PAGE_SIZE):
                                with tgb.html("tr"):
                                    for column in range(4):
                                        with tgb.html("td"):
                                            tgb.text(
                                                f"{{queue_cells[{row}][{column}]}}",
                                                mode="md" if column == 0 else "raw",
                                            )
                    tgb.text("{queue_empty}")
                tgb.text("{queue_position}", class_name="queue-position")
    with tgb.dialog(
        "{detail_open}",
        title="Карточка инцидента",
        labels="Закрыть",
        on_action=close_detail,
        width="780px",
        class_name="incident-dialog",
    ):
        tgb.text("{detail_title}", class_name="detail-card-id")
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
            "color_primary": "#607D98",
            "color_secondary": "#D62828",
            "color_background_light": "#FFFFFF",
            "color_paper_light": "#FFFFFF",
            "root_margin": "0px",
            "font_family": "sans-serif",
        },
    )
