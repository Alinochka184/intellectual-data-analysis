"""Normalize the two incident exports and retain one active dataset in memory."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from threading import RLock

import pandas as pd
from ml_model import load_ml_data
from model import DATA_PATH, cohort, load_cards

FILTER_ARGUMENTS = {
    "statuses": "statuses",
    "severities": "severities",
    "incident_types": "kinds",
    "days": "days",
    "ages": "ages",
    "targets": "targets",
}


@dataclass(frozen=True)
class DashboardData:
    cards: pd.DataFrame
    snapshot: pd.Timestamp
    path: Path

    def select(self, selections, date_range, exclude=()):
        arguments = {
            FILTER_ARGUMENTS[field]: values
            for field, values in selections.items()
            if field not in exclude
        }
        return cohort(self.cards, date_range=date_range, **arguments)


_dataset_lock = RLock()


@lru_cache(maxsize=1)
def _load_dashboard(name):
    if name == "overview":
        cards, snapshot = load_cards()
        return DashboardData(cards, snapshot, DATA_PATH)
    if name == "response":
        return load_ml_data()
    raise ValueError(f"Unknown dashboard: {name}")


def load_dashboard(name):
    with _dataset_lock:
        return _load_dashboard(name)
