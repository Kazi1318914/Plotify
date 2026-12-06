"""Tests for the plotify.theme system."""

import matplotlib as mpl
import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import pandas as pd
import plotly.io as pio
import pytest

from plotify import ScatterPlot, theme


@pytest.fixture(autouse=True)
def _reset_theme_after_test():
    """Restore the publication theme after each test so we don't leak state."""
    yield
    theme.set("publication")


def test_default_theme_is_publication():
    assert theme.get_current().name == "publication"


def test_set_by_name():
    t = theme.set("none")
    assert t.name == "none"
    assert theme.get_current().name == "none"


def test_set_unknown_name_raises():
    with pytest.raises(ValueError):
        theme.set("does-not-exist")


def test_set_with_theme_instance():
    custom = theme.Theme(name="rose", palette=("#FF1493",))
    theme.register(custom)
    theme.set("rose")
    assert theme.get_current() is custom


def test_apply_seaborn_updates_rcparams():
    theme.set("publication")
    theme.apply_current("seaborn")
    # Spines collapse to left/bottom; the publication theme drops top/right.
    assert mpl.rcParams["axes.spines.top"] is False
    assert mpl.rcParams["axes.spines.right"] is False
    # Palette first colour matches the Okabe-Ito blue.
    cycle_colors = mpl.rcParams["axes.prop_cycle"].by_key()["color"]
    assert cycle_colors[0].lower() == "#0072b2"


def test_apply_plotly_registers_template():
    theme.set("publication")
    theme.apply_current("plotly")
    assert "plotify" in pio.templates
    assert pio.templates.default == "plotify"


def test_none_theme_is_noop():
    theme.set("publication")
    theme.apply_current("seaborn")
    rc_before = dict(mpl.rcParams)
    theme.set("none")
    theme.apply_current("seaborn")
    # The "none" theme intentionally leaves rcParams alone.
    assert mpl.rcParams["axes.spines.top"] == rc_before["axes.spines.top"]


def test_smart_formatter_examples():
    fmt = theme.smart_formatter()
    assert fmt(0, 0) == "0"
    assert fmt(500, 0) == "500"
    assert fmt(1500, 0) == "1500"
    assert fmt(2016, 0) == "2016"
    assert fmt(15_000, 0) == "15K"
    assert fmt(2_500_000, 0) == "2.5M"
    assert fmt(3_400_000_000, 0) == "3.4B"
    assert fmt(-15_000, 0) == "-15K"


def _tick_labels(ticks):
    """Labels the smart formatter gives an axis with exactly these ticks."""
    fig, ax = plt.subplots()
    try:
        ax.set_ylim(min(ticks), max(ticks))
        ax.set_yticks(ticks)
        ax.yaxis.set_major_formatter(theme.smart_formatter())
        fig.canvas.draw()
        return [label.get_text() for label in ax.get_yticklabels()]
    finally:
        plt.close(fig)


@pytest.mark.parametrize(
    "ticks,expected",
    [
        ([2016, 2018, 2020, 2022], ["2016", "2018", "2020", "2022"]),
        ([1000, 2000, 3000], ["1000", "2000", "3000"]),
        ([10_000, 20_000, 30_000], ["10K", "20K", "30K"]),
        ([0, 500_000, 1_000_000, 1_500_000], ["0", "500K", "1M", "1.5M"]),
        (
            [1_000_000, 1_250_000, 1_500_000, 1_750_000, 2_000_000],
            ["1M", "1.25M", "1.5M", "1.75M", "2M"],
        ),
        ([0, 0.25, 0.5, 0.75], ["0", "0.25", "0.5", "0.75"]),
        ([2015, 2017.5, 2020], ["2015", "2017.5", "2020"]),
        ([1e9, 1.5e9, 2e9], ["1B", "1.5B", "2B"]),
    ],
)
def test_smart_formatter_labels_match_tick_spacing(ticks, expected):
    assert _tick_labels(ticks) == expected


@pytest.mark.parametrize(
    "low,high",
    [
        (2015, 2024),
        (0, 1),
        (0.001, 0.005),
        (1000, 5000),
        (9000, 11_000),
        (10_000, 50_000),
        (1_000_000, 1_900_000),
        (1_000_000, 1_010_000),
        (1e9, 3e9),
        (-50_000, 50_000),
    ],
)
def test_neighbouring_ticks_never_share_a_label(low, high):
    fig, ax = plt.subplots()
    try:
        ax.set_ylim(low, high)
        ax.yaxis.set_major_formatter(theme.smart_formatter())
        fig.canvas.draw()
        drawn = [
            label.get_text()
            for tick, label in zip(ax.get_yticks(), ax.get_yticklabels())
            if low <= tick <= high
        ]
    finally:
        plt.close(fig)
    assert len(drawn) >= 2
    assert len(set(drawn)) == len(drawn), f"repeated tick labels: {drawn}"


def test_year_axis_keeps_full_years():
    """Years on a Plotify chart stay 2016, 2018, … instead of 2K, 2K, …"""
    df = pd.DataFrame({"year": range(2015, 2025), "value": range(10)})
    ax = ScatterPlot(df, x="year", y="value").fig.axes[0]
    ax.figure.canvas.draw()
    low, high = sorted(ax.get_xlim())
    years = [
        label.get_text()
        for tick, label in zip(ax.get_xticks(), ax.get_xticklabels())
        if low <= tick <= high
    ]
    assert years and all(label.isdigit() and len(label) == 4 for label in years)
    assert len(set(years)) == len(years)


GENERIC_FONT_FAMILIES = {"serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui"}


def test_plotly_fonts_end_with_a_generic_family():
    """Chrome has no DejaVu Sans, so without a generic fallback it uses Times."""
    theme.apply_current("plotly")
    layout = pio.templates["plotify"].layout
    for family in (layout.font.family, layout.title.font.family):
        assert family.startswith("DejaVu Sans")
        assert family.split(",")[-1].strip() in GENERIC_FONT_FAMILIES


def test_gridlines_are_drawn_behind_the_data():
    theme.apply_current("seaborn")
    assert mpl.rcParams["axes.axisbelow"] is True


def test_gridlines_are_solid_with_the_old_blended_shade():
    """#E5E5E5 at 60% opacity over white looks like #EFEFEF."""
    theme.apply_current("seaborn")
    assert mpl.rcParams["grid.alpha"] == 1
    assert mcolors.to_hex(mpl.rcParams["grid.color"]) == "#efefef"
