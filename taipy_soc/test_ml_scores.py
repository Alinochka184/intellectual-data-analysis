"""Verify score filtering and decision-threshold recalculation."""

import unittest
from unittest.mock import patch

import pandas as pd
import test_datasets
from ml_dashboard import ml_view_values, on_ml_chart, open_ml_details
from ml_model import classify, confusion_counts, score_figure
from test_ml_dashboard import FakeState


class ScoreControlTests(unittest.TestCase):
    def setUp(self):
        export = test_datasets.CorrectedExportTests()
        export.setUp()
        self.addCleanup(export.doCleanups)
        self.data = export.data
        self.selections = export.selections
        self.dates = export.dates
        self.dimensions = {"outcomes": "categories", "missed": "rules"}

    def test_range_includes_both_endpoints_and_allows_one_value(self):
        selected = self.data.select(self.selections, self.dates, score_range=[17, 30])
        self.assertEqual(selected.id.tolist(), [103, 107, 108])
        selected = self.data.select(self.selections, self.dates, score_range=[18, 18])
        self.assertEqual(selected.id.tolist(), [108])
        self.assertTrue(
            self.data.select(self.selections, self.dates, score_range=[0, 0]).empty
        )

    def test_score_chart_clips_to_the_estimate_range(self):
        with patch("ml_dashboard.load_dashboard", return_value=self.data):
            values = ml_view_values(
                self.selections, self.dates, "all", "", self.dimensions, [18, 18], 0.18
            )
        self.assertEqual(values["ml_queue"].id.tolist(), [108])
        figure = values["ml_scores_figure"]
        self.assertEqual(list(figure.layout.xaxis.categoryarray), ["18–18"])
        self.assertEqual(
            sum(point["count"] for trace in figure.data for point in trace.customdata),
            1,
        )

    def test_score_chart_keeps_date_dimension_and_threshold_filters(self):
        selections = {**self.selections, "severities": ["High"], "rules": ["R1"]}
        with patch("ml_dashboard.load_dashboard", return_value=self.data):
            values = ml_view_values(
                selections,
                ["2025-11-29", "2025-11-29"],
                "all",
                "",
                self.dimensions,
                [0, 100],
                0.86,
            )
        self.assertEqual(values["ml_queue"].id.tolist(), [101, 102])
        figure = values["ml_scores_figure"]
        self.assertEqual(list(figure.layout.xaxis.categoryarray), ["86–90", "90–100"])
        self.assertEqual(
            [
                (trace.name, point["value"], point["count"])
                for trace in figure.data
                for point in trace.customdata
            ],
            [("Высокая", "90–100", 1)],
        )

    def test_score_bins_trim_only_edges_and_include_the_selected_maximum(self):
        cards = classify(
            pd.DataFrame(
                {
                    "score": [0.42, 0.499, 0.5, 0.699, 0.7, 0.88],
                    "actual": [1] * 6,
                    "severity": ["Medium"] * 6,
                }
            ),
            0.18,
        )
        figure = score_figure(cards, [42, 88], 0.18)
        self.assertEqual(
            list(figure.layout.xaxis.categoryarray), ["42–50", "50–70", "70–88"]
        )
        self.assertEqual(
            [point["count"] for point in figure.data[0].customdata], [2, 2, 2]
        )
        self.assertEqual(
            [point["interval"] for point in figure.data[0].customdata],
            [[42, 50], [50, 70], [70, 88]],
        )
        state = FakeState(
            ml_ready=True,
            ml_applying=False,
            ml_scores_figure=figure,
            ml_score_range=[42, 88],
        )
        with patch("ml_dashboard.refresh_ml") as refresh:
            on_ml_chart(state, "ml_scores_selection", [[1]])
        self.assertEqual(state.ml_score_range, [50, 70])
        refresh.assert_called_once_with(state)

    def test_score_bins_start_at_the_threshold_even_when_the_first_bin_is_empty(self):
        cards = self.data.select(self.selections, self.dates)
        figure = score_figure(cards, [0, 100], 0.18)
        self.assertEqual(
            list(figure.layout.xaxis.categoryarray),
            ["18–30", "30–50", "50–70", "70–90", "90–100"],
        )
        cards = cards.loc[cards.score.ge(0.85)]
        figure = score_figure(cards, [0, 100], 0.42)
        self.assertEqual(
            list(figure.layout.xaxis.categoryarray),
            ["42–50", "50–70", "70–90", "90–100"],
        )
        self.assertFalse(
            any(
                point["value"] == "42–50"
                for trace in figure.data
                for point in trace.customdata
            )
        )

    def test_threshold_recalculates_views_without_changing_the_export(self):
        original = self.data.cards.copy(deep=True)
        with patch("ml_dashboard.load_dashboard", return_value=self.data):
            values = ml_view_values(
                self.selections, self.dates, "all", "", self.dimensions, [0, 100], 0.86
            )
        self.assertEqual(values["ml_alerts_count"], "1")
        self.assertEqual(values["ml_urgent_count"], "1")
        self.assertEqual(values["ml_false_count"], "0")
        self.assertEqual(values["ml_threshold_label"], "Порог ML: 86%")
        queue = values["ml_queue"]
        self.assertEqual(queue.loc[queue.predicted.eq(1), "id"].tolist(), [101])
        selected = self.data.select(self.selections, self.dates, threshold=0.86)
        self.assertEqual(
            confusion_counts(selected), {"TP": 1, "FN": 1, "FP": 0, "TN": 2}
        )
        pd.testing.assert_frame_equal(self.data.cards, original)

    def test_details_and_history_use_the_current_threshold(self):
        state = FakeState(
            ml_filter_dates=self.dates,
            ml_score_range=[0, 100],
            ml_threshold=86,
            **{"ml_" + field: values for field, values in self.selections.items()},
        )
        with patch("ml_dashboard.load_dashboard", return_value=self.data):
            open_ml_details(state, 102)
        self.assertEqual(state.ml_detail_prediction, "Не инцидент")
        self.assertEqual(state.ml_detail_verdict, "Нормальное поведение")
        self.assertEqual(
            state.ml_detail_context.rate.tolist(), ["FP: 0,0% (0 / 1)"] * 3
        )

    def test_lower_threshold_keeps_new_alerts_below_eighteen_percent_visible(self):
        selected = self.data.select(self.selections, self.dates, threshold=0.1)
        figure = score_figure(selected, [0, 100], 0.1)
        self.assertIn("10–30", figure.layout.xaxis.categoryarray)
        self.assertEqual(selected.loc[selected.id.eq(103), "outcome"].item(), "TP")

    def test_zero_and_one_thresholds_include_exact_boundary_scores(self):
        cards = pd.DataFrame({"score": [0.0, 1.0], "actual": [0, 1]})
        self.assertEqual(classify(cards, 0).predicted.tolist(), [1, 1])
        self.assertEqual(classify(cards, 1).predicted.tolist(), [0, 1])
        self.assertNotIn("predicted", cards)
