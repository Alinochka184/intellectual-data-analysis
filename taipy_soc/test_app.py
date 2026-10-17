"""Check date filters and incident-dialog state transitions."""

import importlib
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd


class IncidentDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        snapshot = pd.Timestamp("2025-09-03 12:00", tz="Europe/Moscow")
        cls.cards = pd.DataFrame(
            {
                "id": [42],
                "created": [snapshot - pd.Timedelta(days=1)],
                "closed": [pd.NaT],
                "severity": ["High"],
                "priority": [1],
                "status": ["New"],
                "kind": ["Scan"],
                "rule": ["Rule 42"],
                "target": ["host-a"],
                "overdue": [False],
                "age_days": [1.0],
                "created_day": ["2025-09-02"],
                "age_bucket": ["1–3 суток"],
            }
        )
        with patch("model.load_cards", return_value=(cls.cards, snapshot)):
            cls.app = importlib.import_module("app")

    def setUp(self):
        self.state = SimpleNamespace(
            detail_open=False,
            detail_text=self.app.detail_text,
            detail_id=self.app.detail_id,
        )
        self.patch_cards = patch.object(self.app, "cards", self.cards)
        self.patch_cards.start()
        self.addCleanup(self.patch_cards.stop)

    def test_missing_incident_has_no_initial_link(self):
        self.app.open_details(self.state, 99)
        self.assertIsNone(self.state.detail_id)
        self.assertIn("Инцидент не найден", self.state.detail_text)
        self.assertTrue(self.state.detail_open)

    def test_missing_incident_clears_previous_link_and_valid_card_recovers(self):
        details = pd.DataFrame(
            {"Вердикт": ["False Positive"], "Описание инцидента": ["Description 42"]}
        )
        with patch.object(self.app.pd, "read_parquet", return_value=details) as read:
            self.app.open_details(self.state, 42)
            self.assertEqual(self.state.detail_id, 42)
            self.app.close_detail(self.state)

            self.app.open_details(self.state, 99)
            self.assertIsNone(self.state.detail_id)
            self.assertIn("Инцидент не найден", self.state.detail_text)
            self.assertNotIn("Description 42", self.state.detail_text)
            self.assertTrue(self.state.detail_open)

            self.assertEqual(read.call_count, 1)
            self.app.close_detail(self.state)

            self.app.open_details(self.state, 42)
            self.assertEqual(self.state.detail_id, 42)
            self.assertNotIn("Инцидент не найден", self.state.detail_text)
            self.assertIn("Description 42", self.state.detail_text)
            self.assertTrue(self.state.detail_open)

    def test_date_range_filters_queue_kpis_and_all_charts(self):
        selections = {field: [] for field in self.app.FILTER_FIELDS}
        for start, expected in [("2025-09-01", 1), ("2025-09-03", 0)]:
            with self.subTest(start=start):
                values = self.app.view_values(
                    selections, "30 дней", "", [start, "2025-09-03"]
                )
                self.assertEqual(values["matching_count"], str(expected))
                self.assertEqual(len(values["queue_data"]), expected)
                for name in self.app.CHART_NAMES:
                    figure = values[name + "_data"]
                    if not expected:
                        self.assertFalse(figure.data)

    def test_histogram_title_reports_actual_selected_day_count(self):
        selections = {field: [] for field in self.app.FILTER_FIELDS}
        for period in ["7 дней", "30 дней"]:
            values = self.app.view_values(
                selections, period, "", ["2025-09-01", "2025-09-03"]
            )
            self.assertEqual(values["arrivals_title"], "Новые инциденты за 3 дн.")
            self.assertEqual(len(values["arrivals_data"].layout.xaxis.tickvals), 3)

    def test_native_bar_selection_toggles_the_source_dimension(self):
        state = SimpleNamespace(
            types_data=self.app.types_figure(self.cards), incident_types=[]
        )
        with patch.object(self.app, "refresh") as refresh:
            self.app.on_chart_selection(state, "types_selection", [[0]])
            self.assertEqual(state.incident_types, ["Scan"])
            self.app.on_chart_selection(state, "types_selection", [[0]])
            self.assertEqual(state.incident_types, [])
            self.assertEqual(refresh.call_count, 2)

    def test_native_queue_link_uses_the_source_row_index(self):
        state = SimpleNamespace(queue_data=self.cards)
        with patch.object(self.app, "open_details") as open_details:
            self.app.on_queue_action(
                state, "queue_data", {"reason": "button", "col": "incident", "index": 0}
            )
            open_details.assert_called_once_with(state, 42)


if __name__ == "__main__":
    unittest.main()
