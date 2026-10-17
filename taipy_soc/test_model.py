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
    queue_table,
    rank_types,
    row_layout,
    selected_dates,
    targets_figure,
    types_figure,
)


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = pd.Timestamp("2025-09-03 12:00", tz="UTC")
        self.date_range = ["2025-08-04", "2025-09-02"]
        self.dates = selected_dates(self.date_range)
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

    def test_date_range_includes_both_endpoints(self):
        dates = selected_dates(["2025-09-01", "2025-09-03"])
        self.assertEqual(dates, ["2025-09-01", "2025-09-02", "2025-09-03"])
        selected = cohort(self.cards, date_range=["2025-09-01", "2025-09-02"])
        self.assertEqual(selected.id.tolist(), [2, 6])
        with self.assertRaises(ValueError):
            selected_dates(["2025-09-03", "2025-09-01"])

    def test_histogram_limit_uses_latest_selected_dates(self):
        self.assertEqual(selected_dates(self.date_range, limit=7), self.dates[-7:])
        self.assertEqual(selected_dates(self.date_range, limit=30), self.dates)
        sparse = ["2025-08-04", "2025-08-15", "2025-09-02"]
        for limit in [7, 30]:
            self.assertEqual(selected_dates(self.date_range, sparse, limit), sparse)
        self.assertEqual(selected_dates(self.date_range, sparse, 2), sparse[-2:])
        longer_range = ["2025-01-01", "2025-09-03"]
        for limit in [7, 30]:
            dates = selected_dates(longer_range, limit=limit)
            self.assertEqual(len(dates), limit)
            self.assertEqual(dates[-1], "2025-09-03")

    def test_individual_days_intersect_range_and_other_filters(self):
        selected = cohort(
            self.cards,
            date_range=["2025-08-20", "2025-09-03"],
            days=["2025-08-01", "2025-09-01", "2025-09-03"],
            statuses=["Open"],
        )
        self.assertEqual(selected.id.tolist(), [2, 5])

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
            rank_types(self.cards, self.dates), ["Scan", "Recent", "Malware"]
        )
        self.assertEqual(
            rank_types(self.cards, self.dates[-7:]), ["Recent", "Scan", "Malware"]
        )
        self.assertEqual(
            rank_types(self.cards, self.dates, ["Open"]),
            ["Recent", "Scan", "Malware"],
        )
        self.assertEqual(rank_types(self.cards, self.dates, ["Closed"])[0], "Scan")

    def test_native_queue_preserves_old_incidents_and_numeric_sort_values(self):
        table = queue_table(cohort(self.cards, statuses=["Open"]))
        self.assertEqual(table.id.tolist(), [1, 2, 5, 6])
        self.assertGreater(table.iloc[0].age_days, 30)
        self.assertEqual(table.sort_values("priority").iloc[0].id, 1)
        self.assertEqual(table.sort_values("created").iloc[0].id, 1)
        self.assertIsNone(table.created.dt.tz)
        self.assertTrue(table.iloc[0].overdue)

    def test_queue_search_matches_only_visible_number_and_type(self):
        self.assertTrue(queue_table(self.cards, "host-a").empty)
        self.assertTrue(queue_table(self.cards, "network").empty)
        self.assertEqual(queue_table(self.cards, "2").id.tolist(), [2])
        self.assertEqual(queue_table(self.cards, "scan").id.tolist(), [2, 3, 5])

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
            (arrivals_figure(self.cards, self.dates), "days"),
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
                self.assertTrue(trace.hovertemplate)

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
        figure = arrivals_figure(self.cards, self.dates)
        self.assertEqual(len(figure.layout.xaxis.tickvals), 30)
        self.assertEqual(sum(sum(trace.y) for trace in figure.data), 4)
        self.assertEqual(figure.layout.hovermode, "closest")
        for trace in figure.data:
            self.assertTrue(all(value > 0 for value in trace.y))
            self.assertTrue(trace.hovertemplate)
            self.assertTrue(
                all(text.count("<extra>") == 1 for text in trace.hovertemplate)
            )

    def test_month_labels_remain_independent_of_day_tick_spacing(self):
        figure = arrivals_figure(
            self.cards, selected_dates(["2025-08-05", "2025-09-03"])
        )
        months = [a for a in figure.layout.annotations if a.name == "calendar-month"]
        self.assertEqual([a.text for a in months], ["авг", "сен"])
        self.assertEqual([a.x for a in months], ["2025-08-05", "2025-09-01"])
        self.assertEqual(figure.layout.xaxis.tickmode, "auto")

    def test_histogram_handles_empty_moscow_time_windows(self):
        cards = self.cards.copy()
        cards["created"] = cards.created.dt.tz_convert("Europe/Moscow").dt.as_unit("us")
        for selected in [
            cohort(cards, kinds=["Malware"], statuses=["Open"]),
            cards.iloc[:0],
        ]:
            for days in [7, 30]:
                with self.subTest(records=len(selected), days=days):
                    figure = arrivals_figure(selected, self.dates[-days:])
                    self.assertEqual(len(figure.data), 0)
                    self.assertEqual(len(figure.layout.xaxis.tickvals), days)
                    self.assertEqual(len(figure.layout.meta["values"]), days)

    def test_sparse_histogram_contains_only_requested_dates(self):
        dates = ["2025-08-01", "2025-09-01", "2025-09-03"]
        figure = arrivals_figure(self.cards, dates)
        self.assertEqual(list(figure.layout.xaxis.categoryarray), dates)
        self.assertEqual(list(figure.layout.xaxis.tickvals), dates)
        self.assertEqual(sum(sum(trace.y) for trace in figure.data), 3)
        self.assertEqual(
            {point["value"] for trace in figure.data for point in trace.customdata},
            set(dates),
        )

    def test_age_buckets_preserve_all_incidents(self):
        figure = age_figure(self.cards)
        self.assertEqual(sum(sum(trace.x) for trace in figure.data), len(self.cards))
        self.assertEqual(figure.layout.hovermode, "closest")
        for trace in figure.data:
            self.assertTrue(all(value > 0 for value in trace.x))
            self.assertTrue(trace.hovertemplate)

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
            self.assertTrue(trace.hovertemplate)
        self.assertEqual(len(positions), 2)

    def test_figures_have_only_bars_white_background_and_no_grid(self):
        figures = [
            arrivals_figure(self.cards, self.dates),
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


class MinimumBarLengthTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = pd.Timestamp("2025-09-03 12:00", tz="UTC")
        self.cards = pd.DataFrame(
            {
                "id": range(1002),
                "severity": ["Medium"] * 1000 + ["Critical", "High"],
                "status": "Waiting",
                "kind": ["Scan"] * 1001 + ["Other"],
                "target": ["host-a"] * 1001 + ["host-b"],
                "age_bucket": [AGE_LABELS[0]] * 1001 + [AGE_LABELS[1]],
                "created": [self.snapshot - pd.Timedelta(hours=12)] * 1001
                + [self.snapshot - pd.Timedelta(days=2)],
            }
        )
        self.cards["created_day"] = self.cards.created.dt.strftime("%Y-%m-%d")

    def test_every_stacked_chart_enlarges_tiny_segments_and_preserves_counts(self):
        original = self.cards.copy(deep=True)
        figures = [
            types_figure(self.cards),
            age_figure(self.cards),
            targets_figure(self.cards),
            arrivals_figure(self.cards, ["2025-09-01", "2025-09-02", "2025-09-03"]),
        ]
        for figure in figures:
            with self.subTest(dimension=figure.layout.meta["field"]):
                critical = next(t for t in figure.data if t.name == "Критическая")
                lengths = critical.x if critical.orientation == "h" else critical.y
                self.assertAlmostEqual(lengths[0], 20.02)
                self.assertEqual(critical.customdata[0]["count"], 1)
                self.assertIn("Критическая: 1", critical.hovertemplate[0])
                self.assertTrue(
                    all(
                        point["count"] > 0
                        for trace in figure.data
                        for point in trace.customdata
                    )
                )
                self.assertEqual(critical.marker.line.color, "white")
        pd.testing.assert_frame_equal(self.cards, original)

    def test_total_labels_stay_exact_and_follow_displayed_bar_ends(self):
        figure = types_figure(self.cards)
        totals = {a.text.strip(): a.x for a in figure.layout.annotations}
        self.assertAlmostEqual(totals["1 001"], 1020.02)
        self.assertAlmostEqual(totals["1"], 20.02)
        self.assertGreater(figure.layout.xaxis.range[1], max(totals.values()))

    def test_comparison_keeps_fractional_average_in_hover(self):
        figure = comparison_figure(self.cards, self.snapshot, 30)
        baseline = next(t for t in figure.data if t.name == "Среднее за 29 дн.")
        self.assertAlmostEqual(baseline.x[0], 20.02)
        self.assertAlmostEqual(baseline.customdata[0]["count"], 1 / 29)
        self.assertIn("0,03", baseline.hovertemplate[0])
        self.assertNotIn("20,02", baseline.hovertemplate[0])
        self.assertEqual(baseline.customdata[0]["value"], "Other")


if __name__ == "__main__":
    unittest.main()
