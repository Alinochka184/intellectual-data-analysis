# Intermediate tasks and setup

## Environment setup

From the repository directory, enable the Nix environment and install the locked Python dependencies.

```sh
direnv allow
poetry install
```

To enter the same environment without Direnv, run `nix develop path:.` before running `poetry install`. Nix provides Python 3.11, Poetry, Ruff, basedpyright, and the native libraries used by the scientific Python packages. Poetry installs dependencies into `.venv` from [`poetry.lock`](poetry.lock).

For the SOC exploration, static renderer, and incident overview, place the course export at `data/iavd_incidents_raw_target.parquet`. Course exports are supplied separately and ignored by Git. The other dashboards use the inputs listed in the [Taipy dashboard README](taipy_soc/README.md).

### Environment checks

```sh
poetry --version
python --version
python -c "import numpy, pandas, sklearn, joblib, shap; print('OK')"
```

### Dependency source

Python 3.11 meets the template's Python 3.10–3.11 requirement. NumPy, pandas, scikit-learn, joblib, and SHAP are included for the course import check. See the [Taipy template](https://github.com/buldakova-mariaa/ia-and-dv/blob/taipy/pyproject.toml) and the [section 1.4 instructions](https://github.com/buldakova-mariaa/ia-and-dv/tree/main/1.4_Пр_Практикум).

## Notebooks

Start Jupyter from the repository directory.

```sh
nix-shell --run 'jupyter notebook'
```

- The SOC exploratory analysis answers the 75 dataset questions in [`dataset_eda.ipynb`](dataset_eda.ipynb).
- The Anscombe exercise compares statistics and scatter plots using [`data/anscombe_quartet.csv`](data/anscombe_quartet.csv). [Notebook](anscombe_quartet.ipynb).
- The SOC data-ink exercise records the original overview, an inventory of its elements, the rationale for removals, and the resulting image. See the [notebook](soc_data_ink.ipynb) and [rendering functions](soc_data_ink.py).

The committed notebooks omit outputs and execution counts. Generated images go in `outputs/`, which is ignored by Git.

## Static SOC incident overview

The [static renderer](soc_analyst_dashboard.py) reads the raw Parquet export directly. The commands below generate the cleaned 30-day and original seven-day views.

```sh
nix-shell --run 'python soc_analyst_dashboard.py'
nix-shell --run 'python soc_analyst_dashboard.py --days 7'
```

The default output is `outputs/soc_data_ink.png`. Use `--output` to choose another destination.

The default 30-day view uses 120 six-hour histogram intervals and compares the latest day with the preceding 29-day daily average. The seven-day view uses 28 intervals and a six-day daily average. The notebook uses the rendering functions' seven-day default to reproduce the before-and-after comparison. The cleanup removes 24 of 32 grid lines while preserving the bars and labels.

The five panels show incoming incidents, backlog age, active incident types, the latest 24 hours versus the preceding daily average, and recurring targets. The snapshot is the latest creation timestamp. Cards without a `Закрыт` token in the workflow count as active. Severity and service-level agreement (SLA) flags come from the export. Target counts use distinct cards per recorded hostname.
