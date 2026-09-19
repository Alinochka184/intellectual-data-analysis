# Data Mining and Visualization

Section 1.4 — Track B (ML Engineering). Environment only; no coursework implementation yet.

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
