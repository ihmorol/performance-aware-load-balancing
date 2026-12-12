"""The paper's figures, as PNG files: p95 against rate, and p95 per size class.

Colours are the validated default categorical palette, one fixed hue per rule
(the dataviz skill's slots 1 to 4). Two of them sit below 3:1 contrast on the
surface, so every line also has a direct label and its own marker shape, and
conditions.csv holds the same numbers as a table.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (the backend must be set first)

from experiments.analysis import RULE_NAMES, RULES, spread  # noqa: E402

COLOURS = {"rr": "#2a78d6", "wrr": "#eb6834", "lur": "#1baf7a", "feedback": "#eda100"}
MARKERS = {"rr": "o", "wrr": "s", "lur": "^", "feedback": "D"}
SURFACE, INK, MUTED, GRID = "#fcfcfb", "#1f1f1d", "#6b6a63", "#e7e6e1"
SCENARIO_TITLES = {1: "Scenario 1: uniform images", 2: "Scenario 2: mixed images",
                   3: "Scenario 3: mixed images, worker 2 slowed"}
CLASSES = ("small", "medium", "large")


def _style(ax) -> None:
    ax.set_facecolor(SURFACE)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(MUTED)
    ax.tick_params(colors=MUTED, labelcolor=INK, labelsize=9)


def _figure(panels: int):
    fig, axes = plt.subplots(1, panels, figsize=(4.2 * panels, 3.8), facecolor=SURFACE, squeeze=False)
    for ax in axes[0]:
        _style(ax)
    return fig, axes[0]


def _legend(fig) -> None:
    handles = [plt.Line2D([], [], color=COLOURS[r], marker=MARKERS[r], linewidth=2, markersize=7) for r in RULES]
    fig.legend(handles, [RULE_NAMES[r] for r in RULES], loc="upper center", ncol=4, frameon=False,
               fontsize=9, labelcolor=INK, bbox_to_anchor=(0.5, 1.0))


def p95_against_rate(runs: list[dict], path: Path) -> None:
    """One panel per scenario: median p95 per rule as a line, the min to max band, and every run as a dot."""
    scenarios = sorted({run["scenario"] for run in runs})
    fig, axes = _figure(len(scenarios))
    for ax, scenario in zip(axes, scenarios):
        rates = sorted({run["rate"] for run in runs if run["scenario"] == scenario})
        step = min((b - a for a, b in zip(rates, rates[1:])), default=1.0)
        ends = []  # (median at the last rate, rule), for the direct labels
        for i, rule in enumerate(RULES):
            # A small sideways shift per rule keeps the dots of the four rules apart.
            shift = (i - 1.5) * step * 0.04
            stats = [spread(run["p95_ms"] for run in runs
                            if (run["scenario"], run["rate"], run["rule"]) == (scenario, rate, rule)) for rate in rates]
            xs = [rate + shift for rate, s in zip(rates, stats) if s["n"]]
            known = [s for s in stats if s["n"]]
            if not known:
                continue
            ax.fill_between(xs, [s["min"] for s in known], [s["max"] for s in known], color=COLOURS[rule],
                            alpha=0.12, linewidth=0)
            ax.plot(xs, [s["median"] for s in known], color=COLOURS[rule], linewidth=2, marker=MARKERS[rule],
                    markersize=7, markeredgecolor=SURFACE, markeredgewidth=1.5, zorder=3)
            dots = [(run["rate"] + shift, run["p95_ms"]) for run in runs
                    if run["scenario"] == scenario and run["rule"] == rule and run["p95_ms"] is not None]
            ax.scatter([x for x, _ in dots], [y for _, y in dots], s=12, color=COLOURS[rule], alpha=0.55,
                       linewidths=0, zorder=2)
            ends.append((known[-1]["median"], rule))
        ax.set_title(SCENARIO_TITLES.get(scenario, f"Scenario {scenario}"), fontsize=10, color=INK, loc="left")
        ax.set_xticks(rates, [f"{rate:g}" for rate in rates])
        ax.set_xlim(rates[0] - step * 0.3, rates[-1] + step * 1.3)
        ax.set_xlabel("Offered rate (requests per s)", fontsize=9, color=INK)
        ax.set_ylim(bottom=0)
        # Labels in a column right of the last rate, pushed apart so they never overlap.
        low, high = ax.get_ylim()
        gap = (high - low) * 0.07
        placed = []
        for y, rule in sorted(ends):
            y = max(y, placed[-1] + gap) if placed else y
            placed.append(y)
            ax.annotate(RULE_NAMES[rule], (rates[-1] + step * 0.12, y), va="center", fontsize=8, color=INK)
        if placed:
            ax.set_ylim(top=max(high, placed[-1] + gap))
    axes[0].set_ylabel("p95 response time (ms)", fontsize=9, color=INK)
    _legend(fig)
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)


def p95_per_size_class(runs: list[dict], scenario: int, path: Path) -> None:
    """One panel per rate: grouped bars of median p95 per size class and rule, min to max whiskers, runs as dots."""
    rates = sorted({run["rate"] for run in runs if run["scenario"] == scenario})
    fig, axes = _figure(len(rates))
    width = 0.19
    for ax, rate in zip(axes, rates):
        for i, rule in enumerate(RULES):
            group = [run for run in runs if (run["scenario"], run["rate"], run["rule"]) == (scenario, rate, rule)]
            for c, name in enumerate(CLASSES):
                values = [run[f"p95_{name}_ms"] for run in group]
                s = spread(values)
                if not s["n"]:
                    continue
                x = c + (i - 1.5) * (width + 0.02)  # 0.02 leaves a gap of surface between bars
                ax.bar(x, s["median"], width, color=COLOURS[rule], zorder=2)
                ax.plot([x, x], [s["min"], s["max"]], color=INK, linewidth=1, zorder=3)
                known = [v for v in values if v is not None]
                ax.scatter([x] * len(known), known, s=8, color=INK, alpha=0.5, linewidths=0, zorder=4)
        ax.set_xticks(range(len(CLASSES)), CLASSES)
        ax.set_title(f"{rate:g} requests per s", fontsize=10, color=INK, loc="left")
        ax.set_xlabel("Image size class", fontsize=9, color=INK)
    axes[0].set_ylabel("p95 response time (ms)", fontsize=9, color=INK)
    handles = [plt.Rectangle((0, 0), 1, 1, color=COLOURS[r]) for r in RULES]
    fig.legend(handles, [RULE_NAMES[r] for r in RULES], loc="upper center", ncol=4, frameon=False, fontsize=9,
               labelcolor=INK, bbox_to_anchor=(0.5, 1.0))
    fig.suptitle(SCENARIO_TITLES.get(scenario, f"Scenario {scenario}"), x=0.01, y=0.9, ha="left", fontsize=10,
                 color=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.84))
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)
