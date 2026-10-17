"""Check incident-dialog state transitions."""

import importlib
import json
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
            detail_link=self.app.detail_link,
        )
        self.patch_cards = patch.object(self.app, "cards", self.cards)
        self.patch_cards.start()
        self.addCleanup(self.patch_cards.stop)

    def test_missing_incident_has_no_initial_link(self):
        self.app.open_details(self.state, 99)
        self.assertIsNone(json.loads(self.state.detail_link)["id"])
        self.assertIn("Инцидент не найден", self.state.detail_text)
        self.assertTrue(self.state.detail_open)

    def test_missing_incident_clears_previous_link_and_valid_card_recovers(self):
        details = pd.DataFrame(
            {"Вердикт": ["False Positive"], "Описание инцидента": ["Description 42"]}
        )
        with patch.object(self.app.pd, "read_parquet", return_value=details) as read:
            self.app.open_details(self.state, 42)
            self.assertEqual(json.loads(self.state.detail_link)["id"], 42)
            self.app.close_detail(self.state)

            self.app.open_details(self.state, 99)
            self.assertIsNone(json.loads(self.state.detail_link)["id"])
            self.assertIn("Инцидент не найден", self.state.detail_text)
            self.assertNotIn("Description 42", self.state.detail_text)
            self.assertTrue(self.state.detail_open)
            self.assertEqual(read.call_count, 1)
            self.app.close_detail(self.state)

            self.app.open_details(self.state, 42)
            self.assertEqual(json.loads(self.state.detail_link)["id"], 42)
            self.assertNotIn("Инцидент не найден", self.state.detail_text)
            self.assertIn("Description 42", self.state.detail_text)
            self.assertTrue(self.state.detail_open)


if __name__ == "__main__":
    unittest.main()
