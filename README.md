# Data Mining and Visualization

Track B (ML Engineering): project environment, dataset exploration, and a SOC triage dashboard prototype.

## Setup

Run from the repository directory:

```sh
direnv allow
poetry install
```

Nix provides Python 3.11, Poetry, Ruff, basedpyright, and native libraries for the scientific Python packages. Poetry installs dependencies into `.venv` using `poetry.lock`. Run `nix develop path:.` to enter the environment without Direnv.

Place the course export at `data/iavd_incidents_raw_target.parquet` before running the SOC analysis or dashboard. The `data/` directory is ignored by Git; the export is supplied separately.

## Environment checks

```sh
poetry --version
python --version
python -c "import numpy, pandas, sklearn, joblib, shap; print('OK')"
```

## Dependency source

Dependencies follow the instructor's [Taipy template](https://github.com/buldakova-mariaa/ia-and-dv/blob/taipy/pyproject.toml). The environment uses Python 3.11 to satisfy its Python >=3.10,<3.12 constraint. NumPy, pandas, scikit-learn, joblib, and SHAP are included for the course import check.

[Section 1.4 instructions](https://github.com/buldakova-mariaa/ia-and-dv/tree/main/1.4_Пр_Практикум)

## SOC incident overview

Render the five-panel overview directly from the raw Parquet export:

```sh
nix-shell --run 'python soc_analyst_dashboard.py'
nix-shell --run 'python soc_analyst_dashboard.py --days 7'
```

The output is `outputs/soc_data_ink.png`. Use `--output` to choose the image destination. No aggregate JSON file is required.

The default window is 30 days. The histogram contains 120 six-hour intervals, its title states 30 days, and the comparison baseline is the preceding 29-day daily average. Use `--days 7` to reproduce the original cleaned image with 28 intervals and a six-day daily average.

The panels show incident inflow, backlog age, active incident types, the latest 24 hours versus the preceding daily average, and recurring targets. The programmatic renderer defaults to the original seven-day mode so `soc_data_ink.ipynb` continues to reproduce its original before and after images. In that mode, the data-ink cleanup reduces 32 grid lines to 8 without changing any bars or labels.

The snapshot is the latest creation timestamp. Active incidents have no `Закрыт` token in the SOAR workflow. Severity and SLA flags come directly from the export. Target counts count distinct cards per recorded hostname.

## Notebooks

```sh
nix-shell --run 'jupyter notebook'
```

- `dataset_eda.ipynb`: answers to the 75 dataset questions.
- `anscombe_quartet.ipynb`: statistical comparisons and scatter plots using `data/anscombe_quartet.csv`.
- `soc_data_ink.ipynb`: the original dashboard, element inventory, removal rationale, and resulting image. Its rendering functions are in `soc_data_ink.py`.

Notebook outputs and execution counts are omitted from Git. Generated images belong in `outputs/`, which is ignored.
