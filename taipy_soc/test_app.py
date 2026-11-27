"""Check date filters and incident-dialog state transitions."""

import importlib
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pandas as pd
from datasets import DashboardData
from model import DATA_PATH


class FakeState(SimpleNamespace):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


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
        cls.data = DashboardData(cls.cards, snapshot, DATA_PATH)
        with (
            patch("datasets.load_cards") as old_loader,
            patch("datasets.load_ml_data") as new_loader,
        ):
            cls.app = importlib.import_module("app")
            old_loader.assert_not_called()
            new_loader.assert_not_called()

    def setUp(self):
        self.state = SimpleNamespace(
            detail_open=False,
            detail_text=self.app.detail_text,
            detail_id=self.app.detail_id,
            dashboard="overview",
        )
        self.patch_cards = patch.object(
            self.app, "load_dashboard", return_value=self.data
        )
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
        state = FakeState(
            types_data=self.app.types_figure(self.cards), incident_types=[], ready=True
        )
        with patch.object(self.app, "refresh") as refresh:
            self.app.on_chart_selection(state, "types_selection", [[0]])
            self.assertEqual(state.incident_types, ["Scan"])
            self.app.on_chart_selection(state, "types_selection", [[0]])
            self.assertEqual(state.incident_types, [])
            self.assertEqual(refresh.call_count, 2)

    def test_native_queue_link_uses_the_source_row_index(self):
        state = SimpleNamespace(queue_data=self.cards, dashboard="overview")
        with patch.object(self.app, "open_details") as open_details:
            self.app.on_queue_action(
                state, "queue_data", {"reason": "button", "col": "incident", "index": 0}
            )
            open_details.assert_called_once_with(state, 42)

    def test_shap_click_uses_the_filtered_queue_card_for_any_cell(self):
        page = self.app.shap_dashboard
        queue = pd.DataFrame({"id": [521305, 520825]})
        state = FakeState(shap_case_table=queue, shap_card_ids=[])
        with (
            patch.object(page, "load_shap_data") as load,
            patch.object(page, "select_cards") as select,
        ):
            page.on_card_click(
                state,
                "shap_case_table",
                {"reason": "click", "col": "outcome", "index": 1},
            )
            select.assert_called_once_with(state, load.return_value, [520825], queue)

    def test_shap_multi_selection_averages_absolute_contributions(self):
        page = self.app.shap_dashboard
        data = SimpleNamespace(
            cards=pd.DataFrame({"outcome": ["FN", "FP"]}, index=[1, 2]),
            contributions=pd.DataFrame(
                {"A": [-3.0, 3.0], "B": [1.0, 3.0]}, index=[1, 2]
            ),
        )
        with patch.object(page, "card_values") as single_card:
            view = page.selection_values(data, [1, 2], "Водопад")
        single_card.assert_not_called()
        self.assertEqual(tuple(view["shap_contribution_plot"].data[0].x), (3.0, 2.0))

    def test_shap_card_number_opens_details_without_changing_chart_selection(self):
        page = self.app.shap_dashboard
        state = FakeState(shap_case_table=pd.DataFrame({"id": [521305, 520825]}))
        with (
            patch.object(page, "load_shap_data") as load,
            patch.object(page, "open_card_details") as details,
            patch.object(page, "select_cards") as select,
        ):
            page.on_card_click(
                state,
                "shap_case_table",
                {"reason": "button", "col": "card", "index": 1},
            )
            details.assert_called_once_with(state, load.return_value, 520825)
            select.assert_not_called()

    def test_refresh_updates_the_native_queue_partial_and_releases_loading(self):
        state = FakeState(refresh_version=1)
        values = {"queue_data": self.cards}
        partial = Mock()
        with (
            patch.object(self.app, "queue_partial", partial),
            patch.object(self.app, "resume_control") as resume,
        ):
            self.app.finish_refresh(state, True, 1, values)
        self.assertIs(state.queue_data, self.cards)
        partial.update_content.assert_called_once_with(state, self.app.queue_content)
        resume.assert_called_once_with(state)

    def test_old_refresh_cannot_overwrite_another_dashboard(self):
        state = SimpleNamespace(refresh_version=2, matching_count="22")
        with patch.object(self.app, "resume_control") as resume:
            self.app.finish_refresh(state, True, 1, {"matching_count": "129"})
        self.assertEqual(state.matching_count, "22")
        resume.assert_not_called()

    def test_root_link_preserves_incident_query(self):
        server = self.app.create_server()
        response = server.test_client().get("/?incident=42")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "/overview?incident=42")

    def test_tab_session_script_loads_before_deferred_taipy_scripts_run(self):
        server = self.app.create_server()

        @server.get("/overview")
        @server.get("/response")
        @server.get("/shap")
        def page():
            return '<html><head><script defer src="taipy.js"></script></head></html>'

        client = server.test_client()
        for route in ("/overview", "/response", "/shap"):
            document = client.get(route).get_data(as_text=True)
            self.assertIn('<script src="/tab_session.js"></script></head>', document)
            self.assertEqual(document.count('src="/tab_session.js"'), 1)
        with client.get("/tab_session.js") as script:
            self.assertEqual(script.status_code, 200)

    def test_tab_session_bootstrap_does_not_change_api_responses(self):
        server = self.app.create_server()

        @server.get("/data")
        def data():
            return {"count": 22}

        response = server.test_client().get("/data")
        self.assertEqual(response.json, {"count": 22})

    def test_incomplete_date_input_does_not_change_the_applied_filter(self):
        state = SimpleNamespace(
            ready=True, filter_date_range=["2025-09-01", "2025-09-03"]
        )
        with patch.object(self.app, "refresh") as refresh:
            self.app.on_date_range_change(state, "date_range", [None, None])
        self.assertEqual(state.filter_date_range, ["2025-09-01", "2025-09-03"])
        refresh.assert_not_called()

    def test_reset_applies_default_dates_and_refreshes_once(self):
        app = self.app

        class ReactiveState(FakeState):
            def __setattr__(self, name, value):
                super().__setattr__(name, value)
                app.on_change(self, name, value)

        state = ReactiveState(
            ready=True,
            applying_filters=False,
            dashboard="overview",
            filter_date_range=["2025-09-02", "2025-09-03"],
        )
        with patch.object(app, "refresh") as refresh:
            app.reset_filters(state)
        self.assertEqual(state.filter_date_range, app.initial_date_range(self.data))
        self.assertEqual(state.date_range, state.filter_date_range)
        self.assertEqual(state.statuses, ["Open"])
        self.assertEqual(state.days, [])
        self.assertFalse(state.applying_filters)
        refresh.assert_called_once_with(state)

    def test_virtual_table_placeholders_remain_blank(self):
        self.assertEqual(
            self.app.severity_label(None, float("nan"), 0, {}, "priority"), ""
        )
        self.assertEqual(self.app.age_text(None, float("nan"), 0, {}, "age_days"), "")


if __name__ == "__main__":
    unittest.main()
