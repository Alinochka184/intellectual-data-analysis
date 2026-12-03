# Data Mining and Visualization

Track B (ML Engineering). The project follows the work of a security operations center (SOC), from managing the open queue to prioritizing cards with machine learning (ML) and explaining individual model scores.

## Run the dashboards

The dashboards share one Taipy application in [`taipy_soc/`](taipy_soc/). Set up the [Nix and Poetry environment](intermediate-tasks.md#environment-setup), then follow the [dashboard README for data requirements and launch instructions](taipy_soc/README.md). Once the application is running, use the local links in the table.

## Main tasks

| Task | Purpose | Links | Preview |
| --- | --- | --- | --- |
| 1. SOC incident overview | Track open incidents, backlog age, service deadlines, and incoming work. | [Open locally](http://127.0.0.1:5011/overview)<br>[Page code](taipy_soc/app.py) | <a href="docs/images/overview.jpg"><img src="docs/images/overview.jpg" alt="SOC incident overview dashboard" width="220"></a> |
| 2. ML predictions | Prioritize cards by model score, review false alarms and missed incidents, and compare thresholds. | [Open locally](http://127.0.0.1:5011/response)<br>[Analyst scenarios](reports/ml-dashboard.md)<br>[Page code](taipy_soc/ml_dashboard.py) | <a href="docs/images/ml-predictions.jpg"><img src="docs/images/ml-predictions.jpg" alt="ML predictions dashboard" width="220"></a> |
| 3. SHAP explanations | Show how features influenced scores and investigate errors and missing values across the eight cards in set 1. | [Open locally](http://127.0.0.1:5011/shap)<br>[Set 1 report](reports/shap-set-1.md)<br>[Page code](taipy_soc/shap_dashboard.py) | <a href="docs/images/shap-explanations.jpg"><img src="docs/images/shap-explanations.jpg" alt="SHAP explanations dashboard" width="220"></a> |
| 4. Storytelling | Present all three dashboards in a three-minute walkthrough of the SOC workflow. | [Script and storyboard](reports/soc-storytelling.md) | |

The [dashboard object guide](reports/dashboard-objects.md) explains what each filter, indicator, chart, and queue is for across the three dashboards.

## Intermediate tasks

- [Environment setup and import checks](intermediate-tasks.md#environment-setup).
- [SOC dataset exploration](dataset_eda.ipynb) answers 75 questions about the incident export.
- [Anscombe’s quartet](anscombe_quartet.ipynb) compares summary statistics and scatter plots for four datasets.
- [SOC data-ink review](soc_data_ink.ipynb) documents the before-and-after redesign of the static incident overview. The [rendering guide](intermediate-tasks.md#static-soc-incident-overview) reproduces the seven-day and 30-day views.

Notebook launch instructions and the original setup notes are in [Intermediate tasks and setup](intermediate-tasks.md).
