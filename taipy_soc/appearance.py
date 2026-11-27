"""Shared native Taipy theme and control sizing."""

from contextlib import contextmanager

import taipy.gui.builder as tgb

STYLEKIT = {
    "color_primary": "#657589",
    "color_secondary": "#C71E42",
    "color_background_light": "#FFFFFF",
    "color_paper_light": "#FFFFFF",
    "root_margin": "0px",
    "font_family": "sans-serif",
    "border_radius": 0,
    "input_button_height": "28px",
}

THEME = {
    "palette": {
        "text": {"primary": "#25313F", "secondary": "#627183"},
        "action": {"hoverOpacity": 0, "selectedOpacity": 0},
    },
    "typography": {
        "fontSize": 12,
        "body1": {"fontSize": 12},
        "body2": {"fontSize": 12},
        "button": {"fontSize": 12, "textTransform": "none"},
    },
    "shadows": ["none"] * 25,
    "components": {
        "MuiTextField": {"defaultProps": {"size": "small", "variant": "standard"}},
        "MuiFormControl": {"defaultProps": {"variant": "standard"}},
        "MuiSelect": {"defaultProps": {"variant": "standard"}},
        "MuiInput": {"defaultProps": {"disableUnderline": True}},
        "MuiChip": {"defaultProps": {"size": "small"}},
    },
}


@contextmanager
def dashboard_header(
    title, filter_columns, *, caption=None, brand_width=208, gap=26, filter_gap=14
):
    with tgb.layout(
        columns=f"{brand_width}px 1fr",
        gap=f"{gap}px",
        class_name="page-header align-columns-center",
    ):
        with tgb.part(class_name="brand"):
            tgb.text(title, class_name="brand-title h5 m0")
            if caption is not None:
                tgb.text(caption, class_name="color-primary")
        with tgb.layout(
            columns=filter_columns,
            gap=f"{filter_gap}px",
            class_name="align-columns-center",
        ):
            yield


def dashboard_navigation(*links):
    with tgb.part(class_name="dashboard-nav"):
        for label, action, route_id in links:
            properties = {"id": route_id} if route_id is not None else {}
            tgb.button(
                label,
                on_action=action,
                class_name="dashboard-link m0 p0 color-primary",
                **properties,
            )


@contextmanager
def selection_chip(render, clear, control_id):
    with tgb.part(render=render, class_name="selection-chip"):
        yield
        tgb.button(
            "×",
            on_action=clear,
            id=control_id,
            width="16px",
            class_name="m0 p0 color-primary",
        )


def queue_control(data, *, selected, columns, on_action, size="medium", **properties):
    return tgb.table(
        data,
        selected=selected,
        columns=columns,
        auto_loading=True,
        size=size,
        editable=False,
        on_edit=False,
        on_add=False,
        on_delete=False,
        height="100%",
        on_action=on_action,
        class_name="queue-control rows-similar m0",
        **properties,
    )
