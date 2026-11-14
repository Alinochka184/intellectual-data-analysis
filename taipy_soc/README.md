# SOC dashboards

```sh
nix-shell --run 'python taipy_soc/app.py'
```

Open http://127.0.0.1:5011. Both pages link to each other; `--port` changes the port.

| | Incident overview (`/overview`) | ML predictions (`/response`) |
| --- | --- | --- |
| Purpose | Review open work, age, SLA and arrivals | Review model decisions, analyst verdicts and false-alert history |
| Files in `data/` | `iavd_incidents_raw_target.parquet` | `iavd_incidents_raw3_target.parquet` and `MODEL_PREDICTIONS_target.parquet`, joined by incident ID |
| Date filter | Creation date, across the whole page | Assessment date, across the whole page |
| Other filters | Status, severity, incident type, selected days, age and target | Severity, category, selected rules and ML score range |
| Queue | Number/type search; sort using column headings | All model decisions by default; number/category search; decision/verdict selection; column sorting |

Dates default to 30 inclusive days ending at each dataset's snapshot. Times are MSK. Tabs keep independent selections. Values within a filter use OR; different filters intersect. Chart clicks and the severity key select values. Search and sorting affect only the queue. Incident numbers open details without reloading.

Status does not filter the incident overview's arrivals or daily comparison, which show incoming work across statuses. Their 7/30-day buttons change the comparison window. In the ML export, all recorded SIEM statuses are `New`; it provides no open/closed distinction or SLA data.

The ML score chart follows all filters. Its 20-percentage-point grid stays fixed; only the first and last bins are clipped to the selected score range and decision threshold.

The ML decision threshold starts at 18%; changing it recalculates decisions and quality metrics. Scores are model estimates, not calibrated confidence; values ≥85% are highlighted. The queue shows the decision separately from the score. Only analyst labels 0 and 1 enter quality metrics. Predictions without incident cards are excluded.

The two bottom charts switch independently between categories and the five leading correlation rules. The center compares TP and FP counts; the right shows FN counts by severity. An incident linked to several rules appears under each rule.

Matrix percentages use each analyst-verdict row as the denominator. Incident-history FP percentages use `FP / (TP + FP)`: false alerts among reviewed model alerts. History respects current filters and excludes the selected incident. Clicking a matrix cell changes only the queue view.

Nonzero bar segments have a 2% display minimum; labels and hover retain real counts.
