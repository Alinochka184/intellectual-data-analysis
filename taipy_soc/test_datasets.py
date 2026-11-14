"""Check corrected joins, label denominators, date scopes and dataset lifetime."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from datasets import _load_dashboard, load_dashboard
from ml_model import (
    ModelData,
    confusion_counts,
    context_history,
    load_ml_data,
    queue_table,
)


class CorrectedExportTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.cards_path = Path(self.directory.name) / "cards.parquet"
        self.predictions_path = Path(self.directory.name) / "predictions.parquet"
        self.raw = pd.DataFrame(
            {
                "incident_id": range(101, 109),
                "Критичность": [
                    "Высокая",
                    "Высокая",
                    "Критическая",
                    "Средняя",
                    "Средняя",
                    "Высокая",
                    "Отсутствует",
                    "Средняя",
                ],
                "Пиктограмма IRP": ["Сетевая безопасность"] * 2
                + ["Вредоносное ПО"] * 2
                + ["Сетевая безопасность"] * 3
                + ["Управление УЗ"],
                "Hostname Цели": ["192.0.2.1"] * 2
                + [r"\nb9723.dl.lan\nb9723"] * 2
                + ["192.0.2.1"] * 2
                + [None, "host-b"],
                "Правило корреляции SIEM": [json.dumps(["R1"])] * 2
                + [None, json.dumps(["R2", "R3", "R2"])]
                + [json.dumps(["R1"])] * 2
                + [json.dumps(["R3"]), json.dumps(["R4"])],
                "Дата создания в источнике": ["2025-09-01 00:00:00+00"] * 6
                + [None, "2025-11-28 00:00:00+00"],
            }
        )
        self.predictions = pd.DataFrame(
            {
                "incident_id": range(101, 110),
                "timestamp": pd.to_datetime(
                    [
                        "2025-11-29 03:00Z",
                        "2025-11-28 21:30Z",
                        "2025-11-28 12:00Z",
                        "2025-11-27 12:00Z",
                        "2025-11-20 12:00Z",
                        "2025-10-01 12:00Z",
                        "2025-11-29 00:30Z",
                        "2025-11-28 11:00Z",
                        "2025-11-29 02:00Z",
                    ],
                    format="mixed",
                ),
                "y": [1, 0, 1, 0, -1, 1, -2, None, None],
                "y_pred": [1, 1, 0, 0, 1, 1, 1, 1, 1],
                "true_incident_proba": [
                    0.9,
                    0.85,
                    0.17,
                    0.05,
                    0.5,
                    0.95,
                    0.3,
                    0.18,
                    0.7,
                ],
            }
        )
        self.raw.to_parquet(self.cards_path)
        self.predictions.to_parquet(self.predictions_path)
        self.data = load_ml_data(self.cards_path, self.predictions_path)
        self.selections = {field: [] for field in ["severities", "categories", "rules"]}
        self.dates = ["2025-10-31", "2025-11-29"]

    def test_join_retains_cards_and_counts_unmatched_predictions(self):
        self.assertEqual(len(self.data.cards), 8)
        self.assertEqual(self.data.prediction_count, 9)
        self.assertEqual(self.data.unmatched_predictions, 1)
        self.assertTrue(self.data.cards.id.is_unique)
        self.assertNotIn(109, self.data.cards.id.tolist())
        self.assertEqual(
            self.data.cards.loc[self.data.cards.id.eq(108), "category"].iloc[0],
            "Управление учётными записями",
        )

    def test_date_filter_uses_assessment_days_in_moscow(self):
        selected = self.data.select(self.selections, ["2025-11-29", "2025-11-29"])
        self.assertEqual(selected.id.tolist(), [101, 102, 107])
        self.assertTrue(selected.created.isna().any())

    def test_unknown_and_excluded_labels_do_not_enter_the_matrix(self):
        selected = self.data.select(self.selections, self.dates)
        self.assertEqual(len(selected), 7)
        self.assertEqual(
            confusion_counts(selected), {"TP": 1, "FN": 1, "FP": 1, "TN": 1}
        )
        self.assertEqual(len(queue_table(selected)), 5)
        self.assertEqual(queue_table(selected, "FN").id.tolist(), [103])

    def test_dimensions_intersect_and_values_within_them_use_or(self):
        selections = {
            **self.selections,
            "severities": ["High", "Critical"],
            "categories": ["Сетевая безопасность"],
        }
        self.assertEqual(
            self.data.select(selections, self.dates).id.tolist(), [101, 102]
        )
        selections = {**self.selections, "rules": ["R1", "R4"]}
        self.assertEqual(
            self.data.select(selections, self.dates).id.tolist(), [101, 102, 105, 108]
        )

    def test_score_range_and_threshold_apply_before_outcome_counts(self):
        selected = self.data.select(
            self.selections, self.dates, score_range=[17, 85], threshold=0.5
        )
        self.assertEqual(selected.id.tolist(), [102, 103, 105, 107, 108])
        self.assertEqual(
            confusion_counts(selected), {"TP": 0, "FN": 1, "FP": 1, "TN": 0}
        )
        with self.assertRaises(ValueError):
            self.data.select(self.selections, self.dates, score_range=[90, 10])
        with self.assertRaises(ValueError):
            self.data.select(self.selections, self.dates, threshold=1.1)

    def test_history_excludes_selected_incident_and_nonbinary_labels(self):
        selected = self.data.select(self.selections, self.dates)
        row = selected.loc[selected.id.eq(101)].iloc[0]
        history = context_history(selected, row)
        self.assertEqual(
            [(item["false"], item["total"]) for item in history], [(1, 1)] * 3
        )
        missing = context_history(selected, selected.loc[selected.id.eq(107)].iloc[0])
        self.assertEqual(missing[1]["total"], 0)

    def test_backslashes_in_target_names_are_not_escape_sequences(self):
        self.assertEqual(
            self.data.cards.loc[self.data.cards.id.eq(103), "target"].iloc[0],
            r"\nb9723.dl.lan\nb9723",
        )

    def test_malformed_rules_and_wrong_predictions_are_rejected(self):
        self.raw.loc[0, "Правило корреляции SIEM"] = "invalid JSON"
        self.raw.to_parquet(self.cards_path)
        with self.assertRaises(ValueError):
            load_ml_data(self.cards_path, self.predictions_path)
        self.raw.loc[0, "Правило корреляции SIEM"] = json.dumps(["R1"])
        self.raw.to_parquet(self.cards_path)
        self.predictions.loc[0, "y_pred"] = 0
        self.predictions.to_parquet(self.predictions_path)
        with self.assertRaisesRegex(ValueError, "18% threshold"):
            load_ml_data(self.cards_path, self.predictions_path)


class DatasetLifetimeTests(unittest.TestCase):
    def test_navigation_evicts_the_inactive_export(self):
        _load_dashboard.cache_clear()
        self.addCleanup(_load_dashboard.cache_clear)
        cards = pd.DataFrame()
        snapshot = pd.Timestamp("2025-11-20", tz="UTC")
        model_data = ModelData(cards, snapshot, 0, 0)
        with (
            patch("datasets.load_cards", return_value=(cards, snapshot)) as overview,
            patch("datasets.load_ml_data", return_value=model_data) as corrected,
        ):
            self.assertEqual(_load_dashboard.cache_info().currsize, 0)
            load_dashboard("overview")
            corrected.assert_not_called()
            self.assertIs(load_dashboard("response"), model_data)
            self.assertEqual(_load_dashboard.cache_info().currsize, 1)
            load_dashboard("overview")
            self.assertEqual(overview.call_count, 2)
            self.assertEqual(corrected.call_count, 1)


if __name__ == "__main__":
    unittest.main()
