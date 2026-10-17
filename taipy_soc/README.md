# SOC dashboard

Run from the project directory:

```sh
nix-shell --run 'python taipy_soc/app.py'
```

Open http://127.0.0.1:5011. Use `--port` to select another port. The app reads `data/iavd_incidents_raw_target.parquet` directly.

The queue, recurring active targets, and incident ages occupy the upper row. Incident types, the daily comparison, and the 7/30-day histogram occupy the lower row. Filters sit beside the title, with current selections above them. The white layout has no panel borders or chart grids and fits desktop viewports of 1280×720 or larger. Native Plotly tooltips show nonzero counts for the whole category, with the date shown once in the histogram. Both daily-comparison bars show the same pair of values. Control tooltips remain hidden. Critical incidents use red, high severity uses rose, and the remaining levels use cool greys. The daily comparison uses separate charcoal and warm-grey colors.

Every nonzero bar or stacked segment has a display minimum of 2% of the chart's largest original bar, using the total for stacked bars. Hover values, total labels, KPIs, and filtering retain the original counts; zero values remain absent. Small segments are enlarged visually, and the minimum scales with the chart rather than using a fixed pixel size.

| Control | Scope |
| --- | --- |
| Status | KPIs, queue, types, age, recurring active targets, and type-filter ranking; ignored by the histogram and daily comparison |
| Creation date range | All KPIs, the queue, and every chart; both endpoints are included |
| Severity, incident type, selected dates, age, and targets | All KPIs and charts |
| 7/30 days | Histogram, daily comparison, and type-filter ranking |
| Queue search and sorting | Queue only |

Values within a dimension are combined with OR; different dimensions intersect. An empty dimension selection includes every value within the creation-date range. Click bars to toggle selections. Axis labels are not interactive. The severity legend also selects values. The current-selections strip supports clearing a dimension and editing its values in a searchable dropdown. A chart retains its own dimension as context and fades unselected values; the histogram displays only selected dates. The recurring-target chart always uses active incidents and displays targets occurring in more than one incident.

The incident-type filter is ordered by critical incident count, then total count, in the chosen period and statuses. All recorded types remain selectable, including those absent from the period. Chart updates run in the background with a small spinner and white overlay that temporarily blocks further interactions.

The native Taipy date-range picker defaults to 30 Moscow calendar dates ending on the snapshot date, including its partial day. Dates use `dd.MM.yyyy` with a dash and no start/end labels. Individual dates can be selected in the histogram and edited through the current-selections strip. Changing the range clears that individual-day selection; reset restores the default range.

The histogram shows the latest selected dates, capped at 7 or 30 by its existing buttons. Its title reports the number of dates actually displayed, including dates with zero incidents. Nonconsecutive dates occupy separate columns without adding unselected dates. Month labels remain visible when day ticks are thinned automatically. The daily comparison retains its rolling 24-hour reference at the snapshot and the preceding 6/29-day baseline, with the creation-date selection applied to its incident counts. It shows the six incident types with the largest absolute increase: latest count minus previous daily average. Selecting the time-window button does not restrict the queue.

All displayed timestamps use Moscow time (MSK). The snapshot is the latest creation, assignment, or actual closure timestamp. Age is elapsed time since creation at that snapshot. Open incidents have no `Закрыт` workflow token. SLA counts and red age values preserve the recorded overdue flag, even when assignment timestamps disagree with it. Missing type and rule names remain in counts and are labeled `Не указано`. Target identities come from the source export; compound IP/hostname values are displayed on separate lines without merging aliases.

The queue includes matching incidents within the creation-date selection. Search matches only the displayed incident number and type. Native table headers sort one column at a time. Numeric ages and severity priorities retain their underlying values for sorting. The table loads records as it scrolls and shows creation timestamps. Incident types wrap to at most two lines. Incident-number buttons open local details without reloading the page; `/?incident=ID` also supports direct navigation.

The interface uses native Taipy selectors, buttons, table, charts, dialog, and loading blocker. Figures use Taipy's documented Plotly `figure` property. Python callbacks provide incident aggregations, filter scopes, chart-selection mapping, cell formatting, and incident details. CSS controls the white layout, spacing, severity swatches, and overdue age color. There are no custom JavaScript components, Taipy dependency-manifest access, or DOM event hooks.

Run the model checks:

```sh
nix-shell --run 'python -m unittest discover -s taipy_soc -p "test_*.py" -v'
```
