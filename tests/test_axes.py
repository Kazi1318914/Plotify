"""Tests for drawing charts into axes the caller provides (``ax=``).

Every chart class that accepts ``ax`` is found from its signature, so a class
that gains ``ax`` later is covered automatically.
"""

import inspect

import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import pandas as pd
import pytest
from PIL import Image

from plotify import Boxplot, ScatterPlot, theme
from tests.test_contract import CASES

AX_CLASSES = [
    pytest.param(cls, id=cls.__name__)
    for cls in CASES
    if "ax" in inspect.signature(cls.__init__).parameters
]


def test_ax_classes_are_found():
    assert len(AX_CLASSES) >= 5


@pytest.mark.parametrize("cls", AX_CLASSES)
def test_draws_into_the_given_axes(cls):
    fig, (left, right) = plt.subplots(1, 2)
    plot = CASES[cls]("seaborn", ax=right)
    assert plot.fig is fig
    assert right.has_data(), "nothing was drawn into the given axes"
    assert not left.has_data(), "the chart drew into the wrong axes"
    assert plt.get_fignums() == [fig.number], "a stray figure was opened"


@pytest.mark.parametrize("cls", AX_CLASSES)
def test_title_goes_on_the_given_axes(cls):
    fig, (left, right) = plt.subplots(1, 2)
    CASES[cls]("seaborn", ax=right, title="Panel B")
    assert right.get_title() == "Panel B"
    assert left.get_title() == ""


@pytest.mark.parametrize("cls", AX_CLASSES)
def test_smart_ticks_apply_to_the_given_axes_only(cls):
    fig, (left, right) = plt.subplots(1, 2)
    left.plot([0, 1], [0, 50_000])
    CASES[cls]("seaborn", ax=right)
    assert not isinstance(right.yaxis.get_major_formatter(), mticker.ScalarFormatter)
    assert isinstance(left.yaxis.get_major_formatter(), mticker.ScalarFormatter), (
        "the caller's other axes were reformatted"
    )


@pytest.mark.parametrize("cls", AX_CLASSES)
def test_save_writes_the_whole_figure(cls, tmp_path):
    fig, (left, right) = plt.subplots(1, 2)
    plot = CASES[cls]("seaborn", ax=right)
    out = plot.save_plot("panel.png", folder=str(tmp_path), size=(8, 3))
    with Image.open(out) as img:
        dpi_x, dpi_y = img.info["dpi"]
        assert (img.width / dpi_x, img.height / dpi_y) == pytest.approx((8, 3), abs=0.02)
        darkest, _ = img.convert("L").getextrema()
    assert darkest < 250, "the saved image is blank"


def test_two_charts_share_one_figure():
    df = pd.DataFrame({"g": list("AABB"), "x": [1.0, 2, 3, 4], "y": [3.0, 1, 4, 1]})
    fig, (left, right) = plt.subplots(1, 2)
    box = Boxplot(df, x="g", y="y", ax=left)
    scatter = ScatterPlot(df, x="x", y="y", ax=right)
    assert box.fig is scatter.fig is fig
    assert left.has_data() and right.has_data()
    assert plt.get_fignums() == [fig.number]


def test_lm_style_cannot_draw_into_given_axes():
    df = pd.DataFrame({"x": [1.0, 2, 3, 4], "y": [3.0, 1, 4, 1]})
    fig, ax = plt.subplots()
    with pytest.raises(ValueError, match="lm"):
        ScatterPlot(df, x="x", y="y", style="lm", ax=ax)


@pytest.mark.parametrize("cls", AX_CLASSES)
def test_leaves_the_callers_layout_alone(cls):
    fig, ax = plt.subplots()
    CASES[cls]("seaborn", ax=ax)
    assert fig.get_layout_engine() is None


def _look(ax):
    """What the theme sets on axes: spines, background, gridlines and text."""
    ax.figure.canvas.draw()
    x_ticks, y_ticks = ax.xaxis.get_major_ticks(), ax.yaxis.get_major_ticks()
    return {
        "spines": {side: spine.get_visible() for side, spine in ax.spines.items()},
        "background": mcolors.to_hex(ax.get_facecolor()),
        "gridlines": [any(tick.gridline.get_visible() for tick in ticks) for ticks in (x_ticks, y_ticks)],
        "gridline colours": {mcolors.to_hex(tick.gridline.get_color()) for tick in x_ticks + y_ticks},
        "gridlines behind": ax.get_axisbelow(),
        "tick label sizes": {tick.label1.get_fontsize() for tick in x_ticks + y_ticks},
        "tick label fonts": {tick.label1.get_fontfamily()[0] for tick in x_ticks + y_ticks},
        "axis label sizes": [ax.xaxis.label.get_fontsize(), ax.yaxis.label.get_fontsize()],
        "axis label pads": [ax.xaxis.labelpad, ax.yaxis.labelpad],
        "title": [ax.title.get_fontsize(), ax.title.get_fontweight(), ax.title.get_fontfamily()[0]],
    }


@pytest.mark.parametrize("cls", AX_CLASSES)
def test_axes_made_before_the_chart_get_the_theme(cls):
    """Your own axes look as they would on a figure Plotify made for the chart."""
    theme.set("journal")
    try:
        with plt.style.context("default"):
            fig, ax = plt.subplots()
            CASES[cls]("seaborn", ax=ax, title="T")
            own = CASES[cls]("seaborn", title="T")
            assert _look(ax) == _look(own.fig.axes[0])
    finally:
        theme.set("publication")


def test_settings_you_changed_win_on_your_own_axes():
    df = pd.DataFrame({"g": list("AABB"), "y": [3.0, 1, 4, 1]})
    with plt.style.context("default"), plt.rc_context({"axes.spines.left": False, "xtick.labelsize": 13}):
        fig, ax = plt.subplots()
        Boxplot(df, x="g", y="y", ax=ax)
    assert [ax.spines[side].get_visible() for side in ("left", "bottom", "top")] == [False, True, False]
    assert {label.get_fontsize() for label in ax.get_xticklabels()} == {13}
    assert {label.get_fontsize() for label in ax.get_yticklabels()} == {10}
