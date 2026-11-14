"""Shared native Taipy theme and control sizing."""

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
