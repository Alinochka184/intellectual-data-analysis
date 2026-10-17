"""Check incident selection, time windows, and chart contents."""

import unittest

import pandas as pd
from model import (
    AGE_BOUNDS,
    AGE_LABELS,
    COLORS,
    age_figure,
    arrivals_figure,
    cohort,
    comparison_counts,
    comparison_figure,
    complete_days,
    period_cards,
    queue_payload,
    queue_rows,
    rank_types,
    row_layout,
    targets_figure,
    types_figure,
    update_sort,
)


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = pd.Timestamp("2025-09-03 12:00", tz="UTC")
        self.cards = pd.DataFrame(
            {
                "id": [1, 2, 3, 4, 5, 6],
                "severity": ["Critical", "High", "Critical", "Low", "High", "Critical"],
                "status": [
                    "Waiting",
                    "In progress",
                    "Closed",
                    "Closed",
                    "New",
                    "Waiting",
                ],
                "kind": ["Malware", "Scan", "Scan", "Malware", "Scan", "Recent"],
                "created": pd.to_datetime(
                    [
                        "2025-08-01",
                        "2025-09-01",
                        "2025-08-20",
                        "2025-08-22",
                        "2025-09-03 08:00",
                        "2025-09-02 15:00",
                    ],
                    format="mixed",
                    utc=True,
                ),
                "rule": [
                    "Malware on host",
                    "Network scan",
                    "Scan completed",
                    "Old malware",
                    "Fresh scan",
                    "Recent alert",
                ],
                "target": [None, "host-a", "host-b", "host-c", "host-d", "host-e"],
                "overdue": [True, False, False, False, False, False],
            }
        )
        self.cards["priority"] = self.cards.severity.map(
            {level: i for i, level in enumerate(COLORS)}
        )
        self.cards["age_days"] = (
            self.snapshot - self.cards.created
        ).dt.total_seconds() / 86400

        self.cards["created_day"] = self.cards.created.dt.strftime("%Y-%m-%d")
        self.cards["age_bucket"] = pd.cut(
            self.cards.age_days * 24, AGE_BOUNDS, labels=AGE_LABELS, right=False
        )

    def test_complete_days_exclude_partial_snapshot_day(self):
        dates = complete_days(self.snapshot, 30)
        self.assertEqual(len(dates), 30)
        self.assertEqual(dates[0], pd.Timestamp("2025-08-04", tz="UTC"))
        self.assertEqual(dates[-1], pd.Timestamp("2025-09-02", tz="UTC"))
        self.assertEqual(period_cards(self.cards, self.snapshot, 7).id.tolist(), [2, 6])

    def test_multiple_values_are_unioned_and_filters_intersect(self):
        selected = cohort(
            self.cards,
            severities=["Critical", "High"],
            kinds=["Malware", "Scan"],
            statuses=["Waiting", "Closed"],
        )
        self.assertEqual(selected.id.tolist(), [1, 3])
        self.assertEqual(
            cohort(self.cards, statuses=["Open"]).id.tolist(), [1, 2, 5, 6]
        )
        self.assertEqual(
            len(cohort(self.cards, statuses=["Open", "Closed"])), len(self.cards)
        )
        self.assertEqual(len(cohort(self.cards)), len(self.cards))

    def test_type_ranking_changes_with_period_and_status(self):
        self.assertEqual(
            rank_types(self.cards, self.snapshot, 30), ["Scan", "Recent", "Malware"]
        )
        self.assertEqual(
            rank_types(self.cards, self.snapshot, 7), ["Recent", "Scan", "Malware"]
        )
        self.assertEqual(
            rank_types(self.cards, self.snapshot, 30, ["Open"]),
            ["Recent", "Scan", "Malware"],
        )
        self.assertEqual(
            rank_types(self.cards, self.snapshot, 30, ["Closed"])[0], "Scan"
        )

    def test_queue_preserves_old_incidents_and_sorts(self):
        rows = queue_rows(
            cohort(self.cards, statuses=["Open"]),
            [("priority", True), ("age_days", False)],
        )
        self.assertEqual(rows.id.tolist(), [1, 6, 2, 5])
        self.assertGreater(rows.iloc[0].age_days, 30)
        self.assertEqual(
            queue_rows(self.cards, [("created", False)], "scan").id.tolist(), [5, 2, 3]
        )

    def test_queue_search_does_not_match_hidden_rule_or_target_fields(self):
        self.assertTrue(queue_rows(self.cards, [], "host-a").empty)
        self.assertTrue(queue_rows(self.cards, [], "network").empty)
        self.assertEqual(queue_rows(self.cards, [], "2").id.tolist(), [2])

    def test_sorting_remembers_previous_fields_and_toggles(self):
        order = update_sort([], "age_days", False)
        order = update_sort(order, "priority", True)
        self.assertEqual(order, [("priority", True), ("age_days", False)])
        self.assertEqual(
            update_sort(order, "priority", False),
            [("priority", False), ("age_days", False)],
        )
        self.assertEqual(update_sort(order, "priority", True), [("age_days", False)])

    def test_queue_window_shows_creation_time_and_keeps_overdue_flag(self):
        payload = queue_payload(self.cards, [], offset=0)
        self.assertEqual(payload["count"], 6)
        self.assertEqual(payload["rows"][0]["id"], 1)
        self.assertEqual(payload["rows"][0]["created"], "01.08.2025 00:00")
        self.assertTrue(payload["rows"][0]["overdue"])
        self.assertEqual(queue_payload(self.cards, [], "absent")["count"], 0)
        self.assertEqual(queue_payload(self.cards, [], offset=4)["rows"][0]["id"], 5)

    def test_chart_dimensions_filter_with_and_and_or(self):
        self.assertEqual(
            cohort(self.cards, days=["2025-09-01", "2025-09-02"]).id.tolist(), [2, 6]
        )
        self.assertEqual(
            cohort(self.cards, days=["2025-09-01"], targets=["host-a"]).id.tolist(), [2]
        )
        self.assertEqual(
            cohort(self.cards, ages=["Более 3 суток"], statuses=["Open"]).id.tolist(),
            [1],
        )
        self.assertEqual(
            cohort(self.cards, targets=["host-a", "host-e"]).id.tolist(), [2, 6]
        )

    def test_bar_clicks_carry_exact_dimension_values(self):
        figures = [
            (arrivals_figure(self.cards, self.snapshot, 30), "days"),
            (types_figure(self.cards), "incident_types"),
            (age_figure(self.cards), "ages"),
            (comparison_figure(self.cards, self.snapshot, 30), "incident_types"),
        ]
        for figure, field in figures:
            self.assertEqual(figure.layout.meta["field"], field)
            for trace in figure.data:
                self.assertTrue(
                    all(point["field"] == field for point in trace.customdata)
                )
                self.assertEqual(trace.hoverinfo, "none")

    def test_multiline_labels_have_larger_row_allocation(self):
        positions, extent = row_layout(
            ["Short", "Two<br>lines", "Three<br>separate<br>lines"]
        )
        self.assertGreater(positions[2] - positions[1], positions[1] - positions[0])
        self.assertGreater(extent, positions[-1])

    def test_recurring_targets_count_incidents_once_per_host(self):
        cards = self.cards.copy()
        cards.loc[cards.id.eq(1), "target"] = "host-a~~||~~host-a"
        figure = targets_figure(cards)
        self.assertEqual(sum(sum(trace.x) for trace in figure.data), 2)
        self.assertEqual(figure.layout.meta["values"], ["host-a"])
        self.assertEqual(figure.layout.hovermode, "closest")

    def test_histogram_labels_every_day_and_omits_zero_hover_rows(self):
        figure = arrivals_figure(self.cards, self.snapshot, 30)
        self.assertEqual(len(figure.layout.xaxis.tickvals), 30)
        self.assertEqual(sum(sum(trace.y) for trace in figure.data), 4)
        self.assertEqual(figure.layout.hovermode, "closest")
        for trace in figure.data:
            self.assertTrue(all(value > 0 for value in trace.y))
            self.assertEqual(trace.hoverinfo, "none")
            self.assertIsNone(trace.hovertemplate)

    def test_histogram_handles_empty_moscow_time_windows(self):
        cards = self.cards.copy()
        cards["created"] = cards.created.dt.tz_convert("Europe/Moscow").dt.as_unit("us")
        snapshot = self.snapshot.tz_convert("Europe/Moscow")
        for selected in [
            cohort(cards, kinds=["Malware"], statuses=["Open"]),
            cards.iloc[:0],
        ]:
            for days in [7, 30]:
                with self.subTest(records=len(selected), days=days):
                    figure = arrivals_figure(selected, snapshot, days)
                    self.assertEqual(len(figure.data), 0)
                    self.assertEqual(len(figure.layout.xaxis.tickvals), days)
                    self.assertEqual(len(figure.layout.meta["values"]), days)

    def test_age_buckets_preserve_all_incidents(self):
        figure = age_figure(self.cards)
        self.assertEqual(sum(sum(trace.x) for trace in figure.data), len(self.cards))
        self.assertEqual(figure.layout.hovermode, "closest")
        for trace in figure.data:
            self.assertTrue(all(value > 0 for value in trace.x))
            self.assertEqual(trace.hoverinfo, "none")

    def test_comparison_uses_previous_days_as_daily_average(self):
        counts = comparison_counts(self.cards, self.snapshot, 7)
        self.assertEqual(counts.loc["Scan", "current"], 1)
        self.assertEqual(counts.loc["Scan", "baseline"], 1 / 6)
        self.assertEqual(counts.loc["Recent", "current"], 1)
        self.assertEqual(counts.loc["Recent", "baseline"], 0)

    def test_comparison_groups_current_and_average_by_type(self):
        figure = comparison_figure(self.cards, self.snapshot, 7)
        self.assertEqual(figure.layout.hovermode, "closest")
        positions = {}
        for trace in figure.data:
            for point, position in zip(trace.customdata, trace.y):
                category = point["value"]
                if category in positions:
                    self.assertEqual(position, positions[category])
                positions[category] = position
            self.assertTrue(all(value > 0 for value in trace.x))
            self.assertEqual(trace.hoverinfo, "none")
        self.assertEqual(len(positions), 2)

    def test_figures_have_only_bars_white_background_and_no_grid(self):
        figures = [
            arrivals_figure(self.cards, self.snapshot, 30),
            age_figure(self.cards),
            types_figure(self.cards),
            comparison_figure(self.cards, self.snapshot, 30),
        ]
        for figure in figures:
            self.assertTrue(all(trace.type == "bar" for trace in figure.data))
            self.assertEqual(figure.layout.paper_bgcolor, "white")
            self.assertEqual(figure.layout.plot_bgcolor, "white")
            for axis in [figure.layout.xaxis, figure.layout.yaxis]:
                self.assertFalse(axis.showgrid)
                self.assertFalse(axis.showline)
                self.assertFalse(axis.zeroline)
                self.assertFalse(axis.showspikes)
            self.assertFalse(figure.layout.shapes)


if __name__ == "__main__":
    unittest.main()
