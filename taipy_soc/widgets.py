"""Taipy controls for incident tables and linked chart selections."""

import json
from pathlib import Path

import taipy.gui
from taipy.gui.extension import Element, ElementLibrary, ElementProperty, PropertyType


class SocWidgets(ElementLibrary):
    def __init__(self):
        manifest_path = (
            Path(taipy.gui.__file__).parent / "webapp/taipy-gui-deps-manifest.json"
        )
        manifest = json.loads(manifest_path.read_text())
        react_module = manifest["content"]["./node_modules/react/index.js"]["id"]
        self.elements = {
            "incident_link": Element(
                "value",
                {
                    "value": ElementProperty(PropertyType.dynamic_string),
                    "on_action": ElementProperty(PropertyType.function),
                    "react_module": ElementProperty(PropertyType.number, react_module),
                },
            ),
            "queue": Element(
                "value",
                {
                    "value": ElementProperty(PropertyType.dynamic_string),
                    "on_action": ElementProperty(PropertyType.function),
                    "react_module": ElementProperty(PropertyType.number, react_module),
                },
            ),
        }

    def get_name(self):
        return "soc_widgets"

    def get_elements(self):
        return self.elements

    def get_scripts(self):
        return ["widgets.js"]
