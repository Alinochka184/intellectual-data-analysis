# SOC dashboard

Run from the project directory:

```sh
nix-shell --run 'python taipy_soc/app.py'
```

Open http://127.0.0.1:5011. Use `--port` to select another port. The app reads `data/iavd_incidents_raw_target.parquet` directly.

The queue, recurring active targets, and incident ages occupy the upper row. Incident types, the daily comparison, and the 7/30-day histogram occupy the lower row. Filters sit beside the title, with current selections above them. The white layout has no panel borders or chart grids and fits desktop viewports of 1280×720 or larger. Native Plotly tooltips show nonzero counts for the whole category, with the date shown once in the histogram. Both daily-comparison bars show the same pair of values. Control tooltips remain hidden. Critical incidents use red, high severity uses rose, and the remaining levels use cool greys. The daily comparison uses separate charcoal and warm-grey colors.

| Control | Scope |
| --- | --- |
| Status | KPIs, queue, types, age, recurring active targets, and type-filter ranking; ignored by the histogram and daily comparison |
| Severity, incident type, selected dates, age, and targets | All KPIs and charts |
| 7/30 days | Histogram, daily comparison, and type-filter ranking |
| Queue search and sorting | Queue only |

Values within a dimension are combined with OR; different dimensions intersect. An empty selection includes every value. Click bars to toggle selections. Axis labels are not interactive. The severity legend also selects values. The current-selections strip supports clearing a dimension and editing its values in a searchable dropdown. A chart retains its own dimension as context and fades unselected values; other selected dimensions constrain its data. The recurring-target chart always uses active incidents and displays targets occurring in more than one incident.

The incident-type filter is ordered by critical incident count, then total count, in the chosen period and statuses. All recorded types remain selectable, including those absent from the period. Chart updates run in the background with a small spinner and white overlay that temporarily blocks further interactions.

The histogram shows 7 or 30 complete Moscow calendar days before the snapshot date. Every day is labeled when space permits; narrower plots reduce label frequency. The daily comparison uses the latest rolling 24 hours against the average daily count of the preceding 6 or 29 days. It shows the six incident types with the largest absolute increase: latest count minus previous daily average. Selecting the time-window button does not restrict the queue; selecting specific dates does.

All displayed timestamps use Moscow time (MSK). The snapshot is the latest creation, assignment, or actual closure timestamp. Age is elapsed time since creation at that snapshot. Open incidents have no `Закрыт` workflow token. SLA counts and red age values preserve the recorded overdue flag, even when assignment timestamps disagree with it. Missing type and rule names remain in counts and are labeled `Не указано`. Target identities come from the source export; compound IP/hostname values are displayed on separate lines without merging aliases.

The queue includes matching incidents of every age. Search matches only the displayed incident number and type. Native table headers sort one column at a time. Numeric ages and severity priorities retain their underlying values for sorting. The table loads records as it scrolls and shows creation timestamps. Incident-number buttons open local details without reloading the page; `/?incident=ID` also supports direct navigation.

The interface uses native Taipy selectors, buttons, table, charts, dialog, and loading blocker. Figures use Taipy's documented Plotly `figure` property. Python callbacks provide incident aggregations, filter scopes, chart-selection mapping, cell formatting, and incident details. CSS controls the white layout, spacing, severity swatches, and overdue age color. There are no custom JavaScript components, Taipy dependency-manifest access, or DOM event hooks.

Run the model checks:

```sh
nix-shell --run 'python -m unittest discover -s taipy_soc -p "test_*.py" -v'
```
