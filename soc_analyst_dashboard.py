"""Reproduce the SOC incident dashboard from the raw Parquet export."""

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from soc_data_ink import FIELDS, create_dashboard, derive_dashboard, remove_non_data_ink

DATA_PATH = Path(__file__).resolve().parent / "data/iavd_incidents_raw_target.parquet"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, choices=[7, 30], default=30)
    parser.add_argument("--output", type=Path, default=Path("outputs/soc_data_ink.png"))
    args = parser.parse_args()
    df = pd.read_parquet(DATA_PATH, columns=list(FIELDS))
    data = derive_dashboard(df, days=args.days)
    figure = create_dashboard(data)
    remove_non_data_ink(figure)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(args.output, bbox_inches="tight")
    plt.close(figure)
    print(f"Created: {args.output}")


if __name__ == "__main__":
    main()
