"""Tests that save_plot writes the chart the user sees, at the requested size.

The Seaborn/Matplotlib backend must save the figure as drawn, including edits
made through ``plot.fig`` and Plotify's tick formatting, and leave the figure
itself unchanged.
"""

import xml.etree.ElementTree as ET

import matplotlib
import matplotlib.pyplot as plt
import pandas as pd
import pytest
from PIL import Image

from plotify import ScatterPlot

MILLIONS = pd.DataFrame(
    {"x": [1, 2, 3, 4], "y": [1_000_000, 2_500_000, 1_800_000, 4_000_000]}
)


def _scatter():
    return ScatterPlot(MILLIONS, x="x", y="y")


def _save_svg(plot, tmp_path, size=(10, 6)):
    # Write text as <text> elements instead of paths so it can be searched.
    with matplotlib.rc_context({"svg.fonttype": "none"}):
        return plot.save_plot("chart.svg", folder=str(tmp_path), size=size)


def _svg_texts(path):
    root = ET.parse(path).getroot()
    return {
        "".join(el.itertext()).strip()
        for el in root.iter("{http://www.w3.org/2000/svg}text")
    }


def _png_inches(path):
    with Image.open(path) as img:
        dpi_x, dpi_y = img.info["dpi"]
        return img.width / dpi_x, img.height / dpi_y


def _png_is_blank(path):
    with Image.open(path) as img:
        rgba = img.convert("RGBA")
    on_white = Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba)
    darkest, _ = on_white.convert("L").getextrema()
    return darkest >= 250


def test_save_keeps_edits_made_through_fig(tmp_path):
    plot = _scatter()
    ax = plot.fig.axes[0]
    ax.set_ylabel("Edited y label")
    ax.annotate("Peak", xy=(4, 4_000_000))
    assert {"Edited y label", "Peak"} <= _svg_texts(_save_svg(plot, tmp_path))


def test_save_keeps_smart_tick_labels(tmp_path):
    plot = _scatter()
    saved = _svg_texts(_save_svg(plot, tmp_path, size=(10, 6)))

    plot.fig.set_size_inches(10, 6)
    plot.fig.canvas.draw()
    ax = plot.fig.axes[0]
    low, high = sorted(ax.get_ylim())
    on_screen = {
        label.get_text()
        for tick, label in zip(ax.get_yticks(), ax.get_yticklabels())
        if low <= tick <= high  # ticks outside the limits are not drawn
    } - {""}

    assert any(label.endswith("M") for label in on_screen)
    assert on_screen <= saved


def test_save_leaves_the_figure_size_unchanged(tmp_path):
    plot = _scatter()
    before = tuple(plot.fig.get_size_inches())
    plot.save_plot("chart.png", folder=str(tmp_path), size=(4, 3))
    assert tuple(plot.fig.get_size_inches()) == pytest.approx(before)


def test_repeated_saves_use_each_requested_size(tmp_path):
    plot = _scatter()
    for size in [(4, 3), (8, 5)]:
        out = plot.save_plot(f"chart_{size[0]}x{size[1]}.png", folder=str(tmp_path), size=size)
        assert _png_inches(out) == pytest.approx(size, abs=0.02)


def test_save_works_after_pyplot_figures_are_closed(tmp_path):
    """Jupyter's inline backend closes figures after each cell is shown."""
    plot = _scatter()
    plt.close("all")
    out = plot.save_plot("chart.png", folder=str(tmp_path))
    assert not _png_is_blank(out)
