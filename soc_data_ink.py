"""Derive and render the SOC dashboard for a data-ink comparison."""

import textwrap

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import MaxNLocator

FIELDS = {
    "EntityId": "card_id",
    "Создан": "created",
    "Критичность": "severity",
    "Тип инцидента": "incident_type",
    "Фаза реагирования": "phase",
    "Hostname Цели": "target",
    "SLA просрочен (взятие в работу)": "sla_overdue",
}
SEVERITY = {
    "Критическая": "#B42318",
    "Высокая": "#D97706",
    "Средняя": "#3977A8",
    "Низкая": "#A9B0B7",
}
STACK_ORDER = list(reversed(SEVERITY))
AGE_LABELS = ["<1h", "1–4h", "4–24h", "1–3d", ">3d"]
TEXT = "#17212B"
GRID = "#E5E9ED"


def severity_counts(frame, category):
    return pd.crosstab(frame[category], frame.severity).reindex(
        columns=STACK_ORDER, fill_value=0
    )


def derive_dashboard(df, days=7):
    if days not in {7, 30}:
        raise ValueError("The trend window must be 7 or 30 days.")
    cards = df[list(FIELDS)].rename(columns=FIELDS).copy()
    if cards.card_id.isna().any() or cards.card_id.duplicated().any():
        raise ValueError("Incident IDs must be present and unique.")
    if cards[["created", "severity", "phase"]].isna().any().any():
        raise ValueError("Creation time, severity, and workflow phase are required.")

    snapshot = cards.created.max()
    start = snapshot - pd.Timedelta(days=days)
    cutoff = snapshot - pd.Timedelta(days=1)
    closed = cards.phase.str.split("~~||~~", regex=False).map(
        lambda phases: "Закрыт" in phases
    )
    active = cards.loc[~closed].copy()
    window = cards.loc[cards.created.ge(start)].copy()
    displayed_severities = set(active.severity) | set(window.severity)
    if displayed_severities - SEVERITY.keys():
        raise ValueError("The dashboard window contains an unsupported severity.")

    edges = pd.date_range(start, snapshot, freq="6h")
    window["interval"] = pd.cut(
        window.created, edges, labels=edges[:-1], include_lowest=True
    )
    trend = severity_counts(window, "interval").reindex(edges[:-1], fill_value=0)

    age_hours = (snapshot - active.created).dt.total_seconds() / 3600
    active["age"] = pd.cut(
        age_hours,
        [0, 1, 4, 24, 72, np.inf],
        labels=AGE_LABELS,
        right=False,
    )
    age = severity_counts(active, "age").reindex(AGE_LABELS, fill_value=0)
    top_types = active.incident_type.value_counts().head(6).index
    types = severity_counts(active, "incident_type").reindex(top_types)

    last_day = window.loc[window.created.gt(cutoff)]
    current = last_day.incident_type.value_counts()
    baseline = window.loc[window.created.le(cutoff)].incident_type.value_counts() / (
        days - 1
    )
    comparison = pd.concat(
        [current.rename("current"), baseline.rename("baseline")], axis=1
    ).fillna(0)
    comparison["increase"] = comparison.current - comparison.baseline
    comparison = comparison.sort_values("increase", ascending=False).head(6)

    targets = active[["card_id", "target"]].copy()
    targets["target"] = targets.target.str.split("~~||~~", regex=False)
    targets = targets.explode("target")
    targets["target"] = targets.target.str.split("\\", regex=False).str[1]
    targets = targets.loc[targets.target.notna() & targets.target.ne("")]
    targets = targets.drop_duplicates(["card_id", "target"])
    targets = targets.target.value_counts().head(6)

    metrics = {
        "ACTIVE": len(active),
        "HIGH / CRITICAL": active.severity.isin(list(SEVERITY)[:2]).sum(),
        "> 3 DAYS OLD": age_hours.ge(72).sum(),
        "SLA OVERDUE": active.sla_overdue.eq("True").sum(),
    }
    return {
        "snapshot": snapshot,
        "window_days": days,
        "metrics": metrics,
        "new_24h": len(last_day),
        "trend": trend,
        "age": age,
        "types": types,
        "comparison": comparison,
        "targets": targets,
    }


def clean_axis(ax, grid_axis):
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(axis="both", which="both", length=0)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def title(ax, label):
    ax.set_title(label, loc="left", fontsize=12, fontweight="bold", pad=10)


def stacked_bars(ax, counts):
    positions = np.arange(len(counts))
    left = np.zeros(len(counts))
    for severity in STACK_ORDER:
        values = counts[severity].to_numpy()
        ax.barh(
            positions,
            values,
            left=left,
            height=0.62,
            color=SEVERITY[severity],
            edgecolor="none",
        )
        left += values
    ax.set_yticks(positions, [textwrap.fill(s, 27) for s in counts.index], fontsize=8)
    ax.invert_yaxis()
    for y, total in enumerate(left):
        ax.annotate(
            str(int(total)),
            (total, y),
            xytext=(5, 0),
            textcoords="offset points",
            va="center",
            fontsize=8.2,
        )
    ax.set_xlim(0, left.max() * 1.18)
    ax.set_xlabel("Incidents", fontsize=8.5)


def create_dashboard(data):
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 9.5,
            "text.color": TEXT,
            "axes.labelcolor": TEXT,
            "axes.titlecolor": TEXT,
            "xtick.color": TEXT,
            "ytick.color": TEXT,
        }
    )
    fig = plt.figure(figsize=(16, 9), dpi=180, facecolor="white")
    fig.text(
        0.05,
        0.955,
        f"SOC incident overview  ·  {data['snapshot']:%d %b %Y %H:%M} UTC",
        fontsize=21,
        fontweight="bold",
        ha="left",
        va="top",
    )
    for x, (severity, color) in zip([0.67, 0.755, 0.83, 0.905], SEVERITY.items()):
        fig.text(x, 0.948, "■", color=color, fontsize=9.5, va="center")
        fig.text(x + 0.013, 0.948, severity, fontsize=8.3, va="center")
    for x, (label, value) in zip([0.05, 0.28, 0.51, 0.74], data["metrics"].items()):
        fig.text(x, 0.855, label, fontsize=9, fontweight="bold", va="bottom")
        fig.text(x, 0.812, f"{value:,}", fontsize=28, fontweight="bold", va="bottom")

    ax1 = fig.add_axes([0.05, 0.455, 0.55, 0.285])
    trend = data["trend"]
    bottom = np.zeros(len(trend))
    for severity in STACK_ORDER:
        values = trend[severity].to_numpy()
        ax1.bar(
            trend.index,
            values,
            bottom=bottom,
            width=pd.Timedelta(hours=5),
            color=SEVERITY[severity],
            edgecolor="none",
            zorder=2,
        )
        bottom += values
    title(ax1, f"Incident inflow · {data['window_days']} days")
    ax1.text(
        0.995,
        1.03,
        f"{data['new_24h']} in last 24h",
        transform=ax1.transAxes,
        ha="right",
        fontweight="bold",
        fontsize=9,
    )
    clean_axis(ax1, "y")
    ax1.set_ylabel("Incidents", fontsize=8.5)
    ax1.set_xlim(
        trend.index.min() - pd.Timedelta(hours=4),
        trend.index.max() + pd.Timedelta(hours=4),
    )
    ax1.set_yticks(np.arange(0, 351, 50))
    ax1.xaxis.set_major_locator(mdates.DayLocator(tz="UTC"))
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%d %b", tz="UTC"))
    ax1.set_ylim(0, bottom.max() * 1.10)

    ax2 = fig.add_axes([0.65, 0.455, 0.295, 0.285])
    stacked_bars(ax2, data["age"])
    title(ax2, "Active backlog age")
    clean_axis(ax2, "x")
    ax2.set_xticks(np.arange(0, 101, 20))
    ax2.set_xlim(0, 100)

    ax3 = fig.add_axes([0.05, 0.09, 0.27, 0.275])
    stacked_bars(ax3, data["types"])
    title(ax3, "Active incident types")
    clean_axis(ax3, "x")
    ax3.set_xticks(np.arange(0, 51, 10))
    ax3.set_xlim(0, 50)

    ax4 = fig.add_axes([0.405, 0.09, 0.27, 0.275])
    comparison = data["comparison"]
    y = np.arange(len(comparison))
    ax4.barh(
        y - 0.16, comparison.current, height=0.32, color="#3977A8", label="Last 24h"
    )
    ax4.barh(
        y + 0.16,
        comparison.baseline,
        height=0.32,
        color="#A9B0B7",
        label="Prior daily avg"
        if data["window_days"] == 7
        else f"Prior {data['window_days'] - 1}-day daily avg",
    )
    ax4.set_yticks(y, [textwrap.fill(s, 25) for s in comparison.index], fontsize=7.8)
    ax4.invert_yaxis()
    ax4.set_xlim(0, comparison[["current", "baseline"]].to_numpy().max() * 1.06)
    if data["window_days"] == 7:
        ax4.set_xticks(np.arange(0, 121, 20))
    else:
        ax4.xaxis.set_major_locator(MaxNLocator(nbins=4, integer=True))
    ax4.set_xlabel("Incidents / day", fontsize=8.5)
    title(ax4, "Incident types · 24h vs baseline")
    clean_axis(ax4, "x")
    ax4.legend(
        loc="upper left",
        bbox_to_anchor=(0, -0.13),
        frameon=False,
        ncol=2,
        fontsize=7.8,
        handlelength=1.2,
    )

    ax5 = fig.add_axes([0.765, 0.09, 0.18, 0.275])
    targets = data["targets"]
    y = np.arange(len(targets))
    ax5.barh(y, targets.to_numpy(), height=0.62, color="#56616D")
    ax5.set_yticks(y, targets.index, fontsize=8)
    ax5.invert_yaxis()
    for yi, total in enumerate(targets):
        ax5.annotate(
            str(total),
            (total, yi),
            xytext=(5, 0),
            textcoords="offset points",
            va="center",
            fontsize=8.2,
        )
    ax5.set_xlim(0, targets.max() * 1.12)
    ax5.set_xticks(np.arange(0, 21, 5))
    ax5.set_xlabel("Active incidents", fontsize=8.5)
    title(ax5, "Recurring active targets")
    clean_axis(ax5, "x")
    return fig


def remove_non_data_ink(fig):
    """Remove redundant grid lines without changing data marks or labels."""
    for ax in [fig.axes[1], fig.axes[2], fig.axes[4]]:
        ax.grid(False, axis="x")
    ax = fig.axes[0]
    for value, line in zip(ax.get_yticks(), ax.get_ygridlines()):
        line.set_visible(value % 100 == 0)
    ax = fig.axes[3]
    for value, line in zip(ax.get_xticks(), ax.get_xgridlines()):
        line.set_visible(value % 40 == 0)
