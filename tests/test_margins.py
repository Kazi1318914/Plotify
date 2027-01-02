"""Tests for saving charts at fixed margins, so that separate figures line up.

Constrained layout gives each figure the margins its own labels need, so two
figures saved at the same size can have their axes in different places.
``save_plot(margins=...)`` fixes the plot area instead, and
``plotify.shared_margins`` measures margins that fit several charts.
"""

import math
import re
import warnings
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pytest
from PIL import Image

import plotify
from plotify import theme
from plotify.categorical import ParallelCoordinates, RadarChart
from plotify.numerical import Boxplot
from plotify.timeseries import LineChart
from tests.test_contract import (
    _check_the_saved_drawing,
    _ink_at_the_edge,
    drawn_outside_the_image,
    plot_area_margins,
    plotly_plot_area,
)

SIZE = plotify.SIZE_PRESETS["single-column"]
SIDES = ("left", "right", "bottom", "top")
MONTHS = pd.date_range("2024-01-01", periods=12, freq="MS")


@pytest.fixture(autouse=True)
def _journal_theme():
    theme.set("journal")
    yield
    theme.set("publication")


def short_labels():
    """A line chart with y tick labels such as "70"."""
    data = pd.DataFrame({"month": MONTHS, "accuracy (%)": np.linspace(62, 91, 12)})
    return LineChart(data, x="month", y="accuracy (%)", title="(a) Accuracy")


def long_labels():
    """A line chart with y tick labels such as "0.004"."""
    data = pd.DataFrame({"month": MONTHS, "error rate": np.linspace(0.0098, 0.0021, 12)})
    return LineChart(data, x="month", y="error rate", title="(b) Error rate")


def saved_plot_area(plot, tmp_path, size=SIZE, **save_kwargs):
    """The margins, in inches, around the axes in the image ``save_plot`` writes."""
    return _check_the_saved_drawing(
        plot, tmp_path / "chart.png", size, lambda fig, renderer: plot_area_margins(fig), **save_kwargs
    )


def too_small_warnings(caught):
    return [str(w.message) for w in caught if "too small" in str(w.message)]


def left_spine_column(path):
    """The first pixel column of ``path`` that is dark for much of the image's height."""
    pixels = np.asarray(Image.open(path).convert("L"))
    return int(np.argmax((pixels < 80).sum(axis=0) > 0.4 * pixels.shape[0]))


def test_without_margins_the_plot_areas_differ(tmp_path):
    short = saved_plot_area(short_labels(), tmp_path)
    long = saved_plot_area(long_labels(), tmp_path)
    assert long["left"] - short["left"] > 0.1


def test_figures_saved_with_the_same_margins_have_the_same_plot_area(tmp_path):
    margins = {"left": 0.7, "right": 0.1, "bottom": 0.5, "top": 0.35}
    for make in (short_labels, long_labels):
        assert saved_plot_area(make(), tmp_path, margins=margins) == pytest.approx(margins, abs=0.005)


def test_the_y_axes_line_up_in_the_saved_images(tmp_path):
    def spines(**save_kwargs):
        paths = [
            make().save_plot(f"{make.__name__}.png", folder=str(tmp_path), size=SIZE, dpi=300, **save_kwargs)
            for make in (short_labels, long_labels)
        ]
        return [left_spine_column(path) for path in paths]

    short, long = spines()
    assert long - short > 20, "the test charts should need different margins"
    short, long = spines(margins={"left": 0.7})
    assert abs(short - long) <= 1
    assert short == pytest.approx(0.7 * 300, abs=3)


def test_sides_left_out_stay_automatic(tmp_path):
    auto = saved_plot_area(long_labels(), tmp_path)
    fixed = saved_plot_area(long_labels(), tmp_path, margins={"left": 0.8})
    assert fixed["left"] == pytest.approx(0.8, abs=0.005)
    for side in ("right", "bottom", "top"):
        assert fixed[side] == pytest.approx(auto[side], abs=0.005)


def test_a_margin_too_small_for_the_labels_warns_and_keeps_them_inside(tmp_path):
    with pytest.warns(UserWarning, match=r"left 0\.2 in \(needs 0\.6\d in\)"):
        area, cut_off = _check_the_saved_drawing(
            long_labels(),
            tmp_path / "chart.png",
            SIZE,
            lambda fig, renderer: (plot_area_margins(fig), drawn_outside_the_image(fig, renderer)),
            margins={"left": 0.2},
        )
    assert cut_off == []
    assert area["left"] > 0.5


def test_a_margin_a_hair_too_small_is_kept_without_a_warning(tmp_path):
    """Text measures slightly differently in each format, so margins measured
    in one can be a hair small in another; the edge padding absorbs that."""
    needed = saved_plot_area(long_labels(), tmp_path)["left"]
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        area, cut_off = _check_the_saved_drawing(
            long_labels(),
            tmp_path / "chart.png",
            SIZE,
            lambda fig, renderer: (plot_area_margins(fig), drawn_outside_the_image(fig, renderer)),
            margins={"left": needed - 0.012},
        )
    assert too_small_warnings(caught) == []
    assert cut_off == []
    assert area["left"] == pytest.approx(needed - 0.012, abs=0.005)


def test_margins_that_fit_do_not_warn(tmp_path):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        long_labels().save_plot("chart.png", folder=str(tmp_path), size=SIZE, margins={"left": 0.8})
    assert too_small_warnings(caught) == []


def test_saving_with_margins_leaves_the_figure_as_it_was(tmp_path):
    plot = long_labels()
    size = plot.fig.get_size_inches().copy()
    plot.fig.canvas.draw()
    before = plot_area_margins(plot.fig)

    plot.save_plot("chart.png", folder=str(tmp_path), size=SIZE, margins={"left": 0.9, "top": 0.5})

    plot.fig.canvas.draw()
    assert tuple(plot.fig.get_size_inches()) == tuple(size)
    assert plot_area_margins(plot.fig) == pytest.approx(before, abs=0.005)


def test_shared_margins_give_every_chart_the_same_plot_area(tmp_path):
    charts = [short_labels(), long_labels()]
    margins = plotify.shared_margins(charts, size=SIZE)
    assert set(margins) == set(SIDES)
    for chart in charts:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            area = saved_plot_area(chart, tmp_path, margins=margins)
        assert too_small_warnings(caught) == []
        assert area == pytest.approx(margins, abs=0.005)


@pytest.mark.parametrize(
    "name, dpi",
    [
        ("chart.png", 72),
        ("chart.png", 120),
        ("chart.png", 150),
        ("chart.png", 600),
        ("chart.jpg", 150),
        ("chart.pdf", 300),
        ("chart.svg", 300),
        ("chart.eps", 300),
    ],
)
def test_shared_margins_hold_in_every_format(name, dpi, tmp_path):
    charts = [short_labels(), long_labels()]
    margins = plotify.shared_margins(charts, size=SIZE)
    for chart in charts:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            area = _check_the_saved_drawing(
                chart, tmp_path / name, SIZE, lambda fig, renderer: plot_area_margins(fig), margins=margins, dpi=dpi
            )
        assert too_small_warnings(caught) == []
        assert area == pytest.approx(margins, abs=0.005)


def test_shared_margins_are_the_widest_each_chart_needs_rounded_up(tmp_path):
    short, long = short_labels(), long_labels()
    own = [plotify.shared_margins([chart], size=SIZE) for chart in (short, long)]
    margins = plotify.shared_margins([short, long], size=SIZE)
    assert margins == {side: max(chart[side] for chart in own) for side in SIDES}
    assert margins["left"] == own[1]["left"] > own[0]["left"]
    for side in SIDES:
        assert margins[side] * 100 == pytest.approx(round(margins[side] * 100))
    for chart in (short, long):
        auto = saved_plot_area(chart, tmp_path)
        assert all(auto[side] <= margins[side] + 0.015 for side in SIDES)


def test_shared_margins_take_size_presets_and_leave_the_charts_unchanged():
    chart = long_labels()
    size = chart.fig.get_size_inches().copy()
    chart.fig.canvas.draw()
    before = plot_area_margins(chart.fig)

    assert plotify.shared_margins([chart], size="single-column") == plotify.shared_margins([chart], size=SIZE)

    chart.fig.canvas.draw()
    assert tuple(chart.fig.get_size_inches()) == tuple(size)
    assert plot_area_margins(chart.fig) == pytest.approx(before, abs=0.005)


@pytest.mark.parametrize(
    "margins, message",
    [
        ({"lft": 0.5}, "Unknown margin 'lft'"),
        ({"left": -0.1}, "left"),
        ({"left": math.nan}, "left"),
        ({"left": math.inf}, "left"),
        ({"left": True}, "left"),
        ({"left": "0.5"}, "left"),
        ([0.5, 0.5], "dict"),
        ({"left": 2.0, "right": 1.5}, "no room"),
        ({"bottom": 1.5, "top": 1.2}, "no room"),
    ],
)
def test_bad_margins_raise(margins, message, tmp_path):
    with pytest.raises(ValueError, match=message):
        long_labels().save_plot("chart.png", folder=str(tmp_path), size=SIZE, margins=margins)
    assert not (tmp_path / "chart.png").exists()


def test_shared_margins_need_at_least_one_chart():
    with pytest.raises(ValueError, match="at least one chart"):
        plotify.shared_margins([], size=SIZE)


def _groups():
    rng = np.random.default_rng(0)
    return pd.DataFrame({"group": list("ABCD") * 10, "value": rng.normal(size=40) * 1000})


def test_margins_on_your_own_constrained_figure(tmp_path):
    fig, (upper, lower) = plt.subplots(2, 1, layout="constrained")
    Boxplot(_groups(), x="group", y="value", ax=upper, title="(a)")
    plot = Boxplot(_groups(), x="group", y="value", ax=lower, title="(b)")
    area = saved_plot_area(plot, tmp_path, size=(3.5, 4), margins={"left": 0.8, "bottom": 0.5})
    assert area["left"] == pytest.approx(0.8, abs=0.005)
    assert area["bottom"] == pytest.approx(0.5, abs=0.005)


def test_margins_need_a_constrained_layout(tmp_path):
    fig, ax = plt.subplots()
    plot = Boxplot(_groups(), x="group", y="value", ax=ax)
    with pytest.raises(ValueError, match='layout="constrained"'):
        plot.save_plot("chart.png", folder=str(tmp_path), size=SIZE, margins={"left": 0.8})


# --------------------------------------------------------------------------- #
# Plotly
# --------------------------------------------------------------------------- #
def short_labels_plotly():
    data = pd.DataFrame({"month": MONTHS, "accuracy (%)": np.linspace(62, 91, 12)})
    return LineChart(data, x="month", y="accuracy (%)", title="(a) Accuracy", backend="plotly")


def long_labels_plotly():
    data = pd.DataFrame({"month": MONTHS, "error rate": np.linspace(0.0098, 0.0021, 12)})
    return LineChart(data, x="month", y="error rate", title="(b) Error rate", backend="plotly")


def saved_plotly_plot_area(plot, tmp_path, name="chart.png", size=SIZE, **save_kwargs):
    """The margins, in inches, around the plot area of the figure Plotly writes to a file."""
    written = []
    real = go.Figure.write_image

    def record(fig, *args, **kwargs):
        written.append(go.Figure(fig))
        return real(fig, *args, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(go.Figure, "write_image", record)
        plot.save_plot(name, folder=str(tmp_path), size=size, **save_kwargs)
    assert len(written) == 1
    return plotly_plot_area(written[0], size)


# Plotly lays figures out in whole pixels, 0.01 in at Plotify's 100 pixels per inch.
PLOTLY_INCH = 0.011


@pytest.fixture
def kaleido(kaleido_server):
    return kaleido_server


def test_without_margins_plotly_plot_areas_differ(kaleido, tmp_path):
    short = saved_plotly_plot_area(short_labels_plotly(), tmp_path)
    long = saved_plotly_plot_area(long_labels_plotly(), tmp_path)
    assert long["left"] - short["left"] > 0.1


def test_plotly_figures_saved_with_the_same_margins_have_the_same_plot_area(kaleido, tmp_path):
    margins = {"left": 0.7, "right": 0.1, "bottom": 0.5, "top": 0.4}
    for make in (short_labels_plotly, long_labels_plotly):
        for name in ("chart.png", "chart.svg", "chart.pdf"):
            area = saved_plotly_plot_area(make(), tmp_path, name, margins=margins)
            assert area == pytest.approx(margins, abs=PLOTLY_INCH), name


def test_plotly_y_axes_line_up_in_the_saved_images(kaleido, tmp_path):
    def spines(**save_kwargs):
        paths = [
            make().save_plot(f"{make.__name__}.png", folder=str(tmp_path), size=SIZE, dpi=300, **save_kwargs)
            for make in (short_labels_plotly, long_labels_plotly)
        ]
        return [left_spine_column(path) for path in paths]

    short, long = spines()
    assert long - short > 20, "the test charts should need different margins"
    short, long = spines(margins={"left": 0.7})
    assert abs(short - long) <= 1
    assert short == pytest.approx(0.7 * 300, abs=3)


def test_plotly_sides_left_out_stay_automatic(kaleido, tmp_path):
    auto = saved_plotly_plot_area(long_labels_plotly(), tmp_path)
    fixed = saved_plotly_plot_area(long_labels_plotly(), tmp_path, margins={"left": 0.8})
    assert fixed["left"] == pytest.approx(0.8, abs=PLOTLY_INCH)
    for side in ("right", "bottom", "top"):
        assert fixed[side] == pytest.approx(auto[side], abs=PLOTLY_INCH)


def test_plotly_margin_too_small_warns_and_keeps_the_labels_inside(kaleido, tmp_path):
    with pytest.warns(UserWarning, match=r"left 0\.1 in \(needs 0\.\d\d in\)"):
        area = saved_plotly_plot_area(long_labels_plotly(), tmp_path, margins={"left": 0.1})
    assert area["left"] > 0.3
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        path = long_labels_plotly().save_plot("edge.png", folder=str(tmp_path), size=SIZE, dpi=100, margins={"left": 0.1})
    assert _ink_at_the_edge(path) == 0


def test_plotly_margins_that_fit_do_not_warn(kaleido, tmp_path):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        long_labels_plotly().save_plot("chart.png", folder=str(tmp_path), size=SIZE, margins={"left": 0.8})
    assert too_small_warnings(caught) == []


def test_plotly_saving_with_margins_leaves_the_figure_as_it_was(kaleido, tmp_path):
    plot = long_labels_plotly()
    before = plot.fig.to_plotly_json()
    plot.save_plot("chart.png", folder=str(tmp_path), size=SIZE, margins={"left": 0.9, "top": 0.5})
    assert plot.fig.to_plotly_json()["layout"] == before["layout"]


def test_shared_margins_give_plotly_charts_the_same_plot_area(kaleido, tmp_path):
    charts = [short_labels_plotly(), long_labels_plotly()]
    margins = plotify.shared_margins(charts, size=SIZE)
    assert set(margins) == set(SIDES)
    for chart in charts:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            area = saved_plotly_plot_area(chart, tmp_path, margins=margins)
        assert too_small_warnings(caught) == []
        assert area == pytest.approx(margins, abs=PLOTLY_INCH)


def test_shared_margins_take_charts_on_both_backends(kaleido):
    matplotlib_chart, plotly_chart = long_labels(), short_labels_plotly()
    own = [plotify.shared_margins([chart], size=SIZE) for chart in (matplotlib_chart, plotly_chart)]
    both = plotify.shared_margins([matplotlib_chart, plotly_chart], size=SIZE)
    assert both == {side: max(chart[side] for chart in own) for side in SIDES}


PLOTLY_OUTER_LABELS = {
    "radar": lambda: RadarChart(
        pd.DataFrame({"person": ["Alice", "Bob"], "strength": [7, 5], "speed": [6, 8], "stamina": [5, 7]}),
        categories=["strength", "speed", "stamina"],
        group_col="person",
        backend="plotly",
    ),
    "parallel coordinates": lambda: ParallelCoordinates(
        pd.DataFrame({"w": [1.0, 2.5, 0.3], "x": [4.0, 1.2, 3.3], "class": [0, 1, 1]}), class_column="class", backend="plotly"
    ),
}


@pytest.mark.parametrize("make", PLOTLY_OUTER_LABELS.values(), ids=PLOTLY_OUTER_LABELS.keys())
def test_plotly_charts_with_labels_outside_the_plot_area_keep_room_for_them(make, kaleido, tmp_path):
    """Plotly's automargin doesn't see these labels; the theme's room for them is the least margin."""
    tiny = {side: 0.02 for side in SIDES}
    with pytest.warns(UserWarning, match="too small"):
        path = make().save_plot("chart.png", folder=str(tmp_path), size=SIZE, dpi=100, margins=tiny)
    assert _ink_at_the_edge(path) == 0


def test_plotly_html_is_saved_with_the_margins(tmp_path):
    plot = long_labels_plotly()
    path = plot.save_plot("chart.html", folder=str(tmp_path), size=SIZE, margins={"left": 0.8, "top": 0.5})
    html = Path(path).read_text()
    assert re.search(r'"margin":\{[^}]*"l":80', html) and re.search(r'"margin":\{[^}]*"t":50', html)
    assert plot.fig.layout.margin.l is None
