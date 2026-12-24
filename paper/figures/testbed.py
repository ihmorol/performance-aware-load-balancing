"""Draws testbed.png, Figure 1 of the paper. Needs matplotlib: python paper/figures/testbed.py"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

INK, MUTED, BLUE = "#1f1f1d", "#6b6a63", "#2a78d6"
fig, ax = plt.subplots(figsize=(8.6, 3.5), facecolor="white")
ax.set_xlim(0, 100)
ax.set_ylim(0, 42)
ax.axis("off")


def box(x, y, w, h, title, lines, edge=INK, face="white"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.2", linewidth=1.2,
                                edgecolor=edge, facecolor=face))
    ax.text(x + w / 2, y + h - 2.8, title, ha="center", va="center", fontsize=10, color=INK, weight="bold")
    for i, line in enumerate(lines):
        ax.text(x + w / 2, y + h - 6.4 - 3.1 * i, line, ha="center", va="center", fontsize=8.5, color=INK)


def arrow(start, end):
    ax.annotate("", end, start, arrowprops={"arrowstyle": "<|-|>", "color": MUTED, "linewidth": 1.3,
                                            "shrinkA": 0, "shrinkB": 0})


box(1, 1, 98, 40, "One virtual machine on one PC (no internet, one core per container)", [], MUTED, "#f7f7f4")
box(4, 11, 23, 16, "Load generator", ["sends each image at its", "planned time and measures", "the response time"])
box(38, 11, 25, 16, "Dispatcher", ["picks a worker by one of", "the four rules, counts", "unfinished requests"], BLUE)
box(74, 21, 22, 12.5, "Worker 1", ["queue of 32,", "one image at a time"])
box(74, 4, 22, 12.5, "Worker 2", ["the same, with a 50% CPU", "quota in scenario 3"])
arrow((27, 19), (38, 19))
arrow((63, 21), (74, 27))
arrow((63, 17), (74, 10.5))
ax.text(32.5, 21, "image\nand reply", ha="center", va="bottom", fontsize=8.5, color=MUTED)
fig.subplots_adjust(0, 0, 1, 1)
fig.savefig(Path(__file__).with_name("testbed.png"), dpi=200)
