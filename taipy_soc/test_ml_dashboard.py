"""Check ML page interactions without changing the overview's state or charts."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import ml_dashboard as page
import test_datasets
from ml_model import category_figure, confusion_figure


class FakeState(SimpleNamespace):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class ModelPageTests(unittest.TestCase):
    def setUp(self):
        self.export = test_datasets.CorrectedExportTests()
        self.export.setUp()
        self.addCleanup(self.export.doCleanups)
        self.data = self.export.data
        self.selections = self.export.selections
        self.dates = self.export.dates
        self.loader = patch.object(page, "load_dashboard", return_value=self.data)
        self.loader.start()
        self.addCleanup(self.loader.stop)

    def test_queue_view_and_search_do_not_filter_quality_metrics(self):
        baseline = page.ml_view_values(self.selections, self.dates, "incident", "")
        filtered = page.ml_view_values(self.selections, self.dates, "FN", "103")
        for key in [
            "ml_cards_count",
            "ml_alerts_count",
            "ml_false_count",
        ]:
            self.assertEqual(baseline[key], filtered[key])
        self.assertEqual(filtered["ml_queue"].id.tolist(), [103])
        self.assertEqual(baseline["ml_cards_count"], "7")
        self.assertEqual(baseline["ml_false_count"], "1")

    def test_matrix_cell_changes_only_the_queue_view(self):
        cards = self.data.select(self.selections, self.dates)
        figure = confusion_figure(cards)
        state = FakeState(
            ml_ready=True,
            ml_applying=False,
            ml_matrix_figure=figure,
            ml_queue_view="incident",
        )
        with patch.object(page, "refresh_ml") as refresh:
            page.on_ml_chart(state, "ml_matrix_selection", [[1], []])
        self.assertEqual(state.ml_queue_view, "FP")
        self.assertIs(state.ml_matrix_figure, figure)
        refresh.assert_called_once_with(state, queue_only=True)

    def test_category_chart_toggles_global_selection(self):
        cards = self.data.select(self.selections, self.dates)
        figure = category_figure(cards)
        state = FakeState(
            ml_ready=True,
            ml_applying=False,
            ml_categories_figure=figure,
            ml_categories=[],
        )
        selection = [[] for _ in figure.data]
        selection[0] = [0]
        category = figure.data[0].customdata[0]["value"]
        with patch.object(page, "refresh_ml") as refresh:
            page.on_ml_chart(state, "ml_categories_selection", selection)
            self.assertEqual(state.ml_categories, [category])
            page.on_ml_chart(state, "ml_categories_selection", selection)
        self.assertEqual(state.ml_categories, [])
        self.assertEqual(refresh.call_count, 2)

    def test_native_queue_button_uses_the_source_row_index(self):
        state = SimpleNamespace(
            ml_queue=self.data.cards.iloc[[1, 0]].reset_index(drop=True)
        )
        with patch.object(page, "open_ml_details") as open_details:
            page.on_ml_queue(
                state, "ml_queue", {"reason": "button", "col": "incident", "index": 1}
            )
        open_details.assert_called_once_with(state, 101)

    def test_details_keep_fp_rate_beside_context_without_counting_the_case(self):
        state = FakeState(
            ml_filter_dates=self.dates,
            **{"ml_" + name: values for name, values in self.selections.items()},
        )
        page.open_ml_details(state, 101)
        self.assertTrue(state.ml_detail_open)
        self.assertEqual(state.ml_detail_title, "Инцидент № 101")
        self.assertEqual(
            state.ml_detail_context.rate.tolist(), ["FP: 100,0% (1 / 1)"] * 3
        )
        self.assertEqual(state.ml_detail_verdict, "Подтверждённый инцидент")
        self.assertIn("color-secondary", state.ml_detail_score_class)

    def test_display_threshold_does_not_change_predictions(self):
        self.assertEqual(
            page.ml_score_style(None, 0.85, 0, {}, "score"), "color-secondary"
        )
        self.assertEqual(page.ml_score_style(None, 0.849, 0, {}, "score"), "")
        self.assertEqual(page.ml_score_text(None, 0.85, 0, {}, "score"), "85,00")
        self.assertEqual(page.ml_score_text(None, float("nan"), 0, {}, "score"), "")
        self.assertEqual(
            self.data.cards.loc[self.data.cards.id.eq(108), "predicted"].iloc[0], 1
        )

    def test_queue_displays_the_recorded_decision_below_the_red_score_threshold(self):
        values = page.ml_view_values(self.selections, self.dates, "all", "")
        rows = values["ml_queue"].set_index("id")
        self.assertEqual(rows.loc[108, "predicted"], 1)
        self.assertEqual(rows.loc[103, "predicted"], 0)
        self.assertEqual(
            page.ml_prediction_text(
                None, rows.loc[108, "predicted"], 0, {}, "predicted"
            ),
            "Инцидент",
        )
        self.assertEqual(
            page.ml_prediction_text(
                None, rows.loc[103, "predicted"], 0, {}, "predicted"
            ),
            "Не инцидент",
        )
        self.assertEqual(
            page.ml_prediction_text(None, float("nan"), 0, {}, "predicted"), ""
        )

    def test_queue_change_refreshes_the_native_partial(self):
        state = FakeState(
            ml_filter_dates=self.dates,
            ml_queue_view="TN",
            ml_search="",
            **{"ml_" + field: values for field, values in self.selections.items()},
        )
        partial = Mock()
        with patch.object(page, "ml_queue_partial", partial):
            page.refresh_ml(state, queue_only=True)
        self.assertEqual(state.ml_queue.id.tolist(), [104])
        partial.update_content.assert_called_once_with(state, page.queue_content)

    def test_incomplete_dates_and_stale_callbacks_do_not_overwrite_filters(self):
        state = FakeState(
            ml_ready=True,
            ml_applying=False,
            ml_filter_dates=self.dates,
            ml_active=True,
            ml_refresh_version=2,
        )
        with patch.object(page, "refresh_ml") as refresh:
            page.on_ml_dates(state, "ml_date_range", [None, None])
        refresh.assert_not_called()
        self.assertEqual(state.ml_filter_dates, self.dates)
        with patch.object(page, "resume_control") as resume:
            page.finish_ml_refresh(state, True, 1, {"ml_cards_count": "wrong"})
        resume.assert_not_called()


if __name__ == "__main__":
    unittest.main()
