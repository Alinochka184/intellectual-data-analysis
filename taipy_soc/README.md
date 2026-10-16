# SOC dashboard

Run from the project directory:

```sh
nix-shell --run 'python taipy_soc/app.py'
```

Open http://127.0.0.1:5011. Use `--port` to select another port. The app reads `data/iavd_incidents_raw_target.parquet` directly.

The layout follows the notebook: incident arrivals and age above, incident types and a daily comparison below, alongside a linked incident queue. The background is white, with no panel borders or chart grids. Critical incidents are red; other severity colors are neutral. The layout targets desktop windows of 1366×768 or larger.

| Control | Scope |
| --- | --- |
| Status | KPIs, queue, types, age, and type-filter ranking |
| Severity and incident type | All KPIs and charts |
| 7/30 days | Histogram, daily comparison, and type-filter ranking |
| Queue search, sorting, pagination | Queue only |

The three filters support multiple selections. Values within a filter are combined with OR; different filters intersect. An empty selection includes every value. Incident types are ordered by critical incident count, then total count, in the chosen period and statuses. All recorded types remain selectable, including those absent from the period.

The histogram shows 7 or 30 complete UTC days before the snapshot date. All days are labeled. Its hover shows the date once and omits zero counts. The comparison uses the latest 24 hours against the daily average of the preceding 6 or 29 days. The queue includes matching incidents of every age.

The snapshot is the latest creation, assignment, or actual closure timestamp. Open incidents have no `Закрыт` workflow token. SLA counts use the recorded flag. Missing type and rule names remain in counts and are labeled `Не указано`.

Queue IDs open incident details with the source-system links recorded in the export.

Run the model checks:

```sh
nix-shell --run 'python -m unittest discover -s taipy_soc -p "test_*.py" -v'
```
