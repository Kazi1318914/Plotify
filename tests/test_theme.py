"""Tests for the plotify.theme system."""

import matplotlib as mpl
import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import pandas as pd
import plotly.io as pio
import pytest

from plotify import LineChart, PieChart, SankeyDiagram, ScatterPlot, theme


@pytest.fixture(autouse=True)
def _reset_theme_after_test():
    """Undo theme changes and global settings after each test so we don't leak state."""
    default_template = pio.templates.default
    with mpl.rc_context():
        yield
    theme.set("publication")
    pio.templates.default = default_template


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


MONTHS = pd.DataFrame(
    {
        "date": list(pd.date_range("2024-01-01", periods=6, freq="MS")) * 2,
        "group": ["Control"] * 6 + ["Treated"] * 6,
        "value": [5, 6, 7, 6, 8, 9, 4, 4, 5, 6, 6, 7],
    }
)


def _points(px_size):
    """Plotly sizes are pixels at Plotify's 100 pixels per inch."""
    return px_size * 72 / 100


def test_journal_theme_has_journal_text_sizes():
    journal = theme.set("journal")
    assert (journal.title_size, journal.label_size, journal.tick_size) == (9, 8, 7)
    assert (journal.legend_size, journal.text_size) == (7, 8)


def test_journal_text_sizes_on_a_matplotlib_chart():
    theme.set("journal")
    with mpl.rc_context():
        ax = LineChart(MONTHS, x="date", y="value", hue="group", title="T").fig.axes[0]
        legend = ax.get_legend()
        assert ax.title.get_fontsize() == 9
        assert ax.xaxis.label.get_fontsize() == 8
        assert {label.get_fontsize() for label in ax.get_xticklabels()} == {7}
        assert {text.get_fontsize() for text in legend.get_texts()} == {7}
        assert legend.get_title().get_fontsize() == 8


def test_axis_labels_have_the_themes_label_size_not_the_text_size():
    with mpl.rc_context():
        ax = LineChart(MONTHS, x="date", y="value", hue="group").fig.axes[0]
    assert theme.get_current().label_size != mpl.rcParams["font.size"]
    assert [ax.xaxis.label.get_fontsize(), ax.yaxis.label.get_fontsize()] == [11, 11]


def test_journal_sizes_other_text():
    """Matplotlib sizes pie labels like tick labels and other text with font.size."""
    theme.set("journal")
    with mpl.rc_context():
        pie = PieChart(pd.DataFrame({"n": ["a", "b"], "v": [1, 2]}), names="n", values="v")
        texts = pie.fig.axes[0].texts
        assert {t.get_fontsize() for t in texts if t.get_text().endswith("%")} == {8}
        assert {t.get_fontsize() for t in texts if not t.get_text().endswith("%")} == {7}


def test_publication_keeps_your_own_text_and_legend_sizes():
    with mpl.rc_context({"font.size": 12, "legend.fontsize": "small"}):
        theme.set("publication")
        theme.apply_current("seaborn")
        assert mpl.rcParams["font.size"] == 12
        assert mpl.rcParams["legend.fontsize"] == "small"


def test_switching_back_from_journal_restores_text_and_legend_sizes():
    theme.set("journal")
    theme.apply_current("seaborn")
    assert mpl.rcParams["font.size"] == 8
    theme.set("publication")
    theme.apply_current("seaborn")
    assert mpl.rcParams["font.size"] == mpl.rcParamsDefault["font.size"]
    assert mpl.rcParams["legend.fontsize"] == mpl.rcParamsDefault["legend.fontsize"]
    assert mpl.rcParams["legend.title_fontsize"] is None
    mpl.rcParams["font.size"] = 14
    theme.apply_current("seaborn")
    assert mpl.rcParams["font.size"] == 14


@pytest.mark.parametrize(
    "name,title,label,tick,legend,legend_title,text",
    [("journal", 9, 8, 7, 7, 8, 8), ("publication", 14, 11, 10, 10, 10, 10)],
)
def test_plotly_text_has_the_same_point_sizes_as_matplotlib(name, title, label, tick, legend, legend_title, text):
    theme.set(name)
    theme.apply_current("plotly")
    layout = pio.templates["plotify"].layout
    for axis in (layout.xaxis, layout.yaxis):
        assert _points(axis.title.font.size) == pytest.approx(label)
        assert _points(axis.tickfont.size) == pytest.approx(tick)
    assert _points(layout.title.font.size) == pytest.approx(title)
    assert _points(layout.legend.font.size) == pytest.approx(legend)
    assert _points(layout.legend.title.font.size) == pytest.approx(legend_title)
    assert _points(layout.font.size) == pytest.approx(text)


def test_plotly_margins_start_small_and_grow_with_text():
    theme.apply_current("plotly")
    layout = pio.templates["plotify"].layout
    assert (layout.margin.l, layout.margin.r, layout.margin.t, layout.margin.b) == (10, 10, 10, 10)
    assert layout.title.automargin is True
    for axis in (layout.xaxis, layout.yaxis):
        assert axis.automargin is True
        assert axis.title.standoff > 0


def _sankey(title="Flows"):
    return SankeyDiagram(source=[0, 1], target=[2, 2], value=[3, 4], labels=["A", "B", "C"], title=title, backend="plotly")


def test_sankey_gets_room_above_for_its_title():
    plot = _sankey()
    title_px = theme.get_current().title_size * 100 / 72
    assert plot.fig.layout.margin.t > 1.5 * title_px


def test_none_theme_leaves_plotly_margins_alone():
    theme.set("none")
    plot = _sankey()
    assert plot.fig.layout.margin.t is None
