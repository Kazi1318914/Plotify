"""The theme styles Plotify's charts only, and settings you change yourself win."""

import contextlib

import matplotlib as mpl
import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
import pytest

from plotify import LineChart, PieChart, theme

MONTHS = pd.DataFrame(
    {
        "date": list(pd.date_range("2024-01-01", periods=6, freq="MS")) * 2,
        "group": ["Control"] * 6 + ["Treated"] * 6,
        "value": [5, 6, 7, 6, 8, 9, 4, 4, 5, 6, 6, 7],
    }
)
OKABE_ITO_BLUE = "#0072b2"
BIG_TITLES = "axes.titlesize: 20\n"


@pytest.fixture(autouse=True)
def _isolate_global_settings(monkeypatch):
    """Start from Matplotlib's defaults, and undo global changes afterwards."""
    monkeypatch.setattr(theme, "_APPLIED_GLOBALLY", {})
    default_template = pio.templates.default
    with plt.style.context("default"):
        yield
    theme.set("publication")
    pio.templates.default = default_template


def _line_chart(**kwargs):
    return LineChart(MONTHS, x="date", y="value", hue="group", title="T", **kwargs)


def test_your_own_figures_keep_matplotlibs_look():
    _line_chart()
    fig, ax = plt.subplots()
    ax.set_title("Mine")
    assert ax.spines["top"].get_visible()
    assert ax.title.get_fontsize() == 12
    assert mpl.rcParams["axes.prop_cycle"] == mpl.rcParamsDefault["axes.prop_cycle"]


def _with_rcparams(tmp_path):
    mpl.rcParams["axes.titlesize"] = 20
    return contextlib.nullcontext()


def _with_a_style_sheet(tmp_path):
    path = tmp_path / "big-titles.mplstyle"
    path.write_text(BIG_TITLES)
    return plt.style.context(str(path))


def _with_an_rc_context(tmp_path):
    return mpl.rc_context({"axes.titlesize": 20})


def _with_a_matplotlibrc_file(tmp_path):
    path = tmp_path / "matplotlibrc"
    path.write_text(BIG_TITLES)
    mpl.rc_file(str(path))
    return contextlib.nullcontext()


@pytest.mark.parametrize(
    "way",
    [_with_rcparams, _with_a_style_sheet, _with_an_rc_context, _with_a_matplotlibrc_file],
    ids=["plt.rcParams", "style sheet", "rc_context", "matplotlibrc"],
)
def test_your_settings_win_inside_charts(way, tmp_path):
    with way(tmp_path):
        ax = _line_chart().fig.axes[0]
    assert ax.title.get_fontsize() == 20
    assert ax.xaxis.label.get_fontsize() == 11, "settings you didn't change come from the theme"
    assert not ax.spines["top"].get_visible()
    assert any(line.get_visible() for line in ax.get_ygridlines())


def test_a_style_sheet_wins_and_the_theme_fills_in_the_rest():
    with plt.style.context("ggplot"):
        ax = _line_chart().fig.axes[0]
        ax.figure.canvas.draw()
    assert mcolors.to_hex(ax.get_facecolor()) == "#e5e5e5"
    assert {mcolors.to_hex(line.get_color()) for line in ax.get_ygridlines()} == {"#ffffff"}
    assert not ax.spines["top"].get_visible()
    assert {label.get_fontsize() for label in ax.get_yticklabels()} == {10}


def test_charts_keep_the_theme_when_redrawn_at_another_size():
    theme.set("journal")
    ax = _line_chart().fig.axes[0]
    ax.figure.set_size_inches(12, 3)
    ax.figure.canvas.draw()
    ticks = ax.xaxis.get_major_ticks() + ax.yaxis.get_major_ticks()
    assert {tick.label1.get_fontsize() for tick in ticks} == {7}
    assert {mcolors.to_hex(tick.gridline.get_color()) for tick in ticks} == {"#efefef"}


def test_apply_globally_gives_your_own_figures_the_theme():
    theme.apply_globally()
    fig, ax = plt.subplots()
    assert not ax.spines["top"].get_visible()
    assert mcolors.to_hex(ax.plot([0, 1])[0].get_color()) == OKABE_ITO_BLUE
    assert pio.templates.default == "plotify"
    assert go.Figure().layout.template.layout.margin.l == 10


def test_apply_globally_keeps_your_settings():
    mpl.rcParams["axes.titlesize"] = 20
    pio.templates.default = "plotly_dark"
    theme.apply_globally()
    assert mpl.rcParams["axes.titlesize"] == 20
    assert pio.templates.default == "plotly_dark"


def test_charts_follow_the_theme_after_apply_globally_with_another():
    theme.set("journal")
    theme.apply_globally()
    theme.set("publication")
    pie = PieChart(pd.DataFrame({"n": ["a", "b"], "v": [1, 2]}), names="n", values="v", title="T")
    ax = pie.fig.axes[0]
    assert ax.title.get_fontsize() == 14
    assert {text.get_fontsize() for text in ax.texts} == {10}


def test_plotly_charts_leave_plotlys_default_template_alone():
    chart = _line_chart(backend="plotly")
    assert pio.templates.default == "plotly"
    assert go.Figure().layout.template.layout.colorway == pio.templates["plotly"].layout.colorway
    assert chart.fig.layout.template.layout.colorway[0].lower() == OKABE_ITO_BLUE
    assert chart.fig.layout.template.layout.margin.l == 10


def test_your_plotly_template_wins_inside_charts():
    pio.templates.default = "plotly_dark"
    layout = _line_chart(backend="plotly").fig.layout.template.layout
    assert layout.paper_bgcolor == pio.templates["plotly_dark"].layout.paper_bgcolor
    assert layout.margin.l == 10, "settings your template doesn't have come from the theme"
    assert pio.templates.default == "plotly_dark"


def _seaborn_theme():
    import seaborn as sns

    sns.set_theme()


def test_seaborns_theme_wins_by_default():
    _seaborn_theme()
    ax = _line_chart().fig.axes[0]
    assert mcolors.to_hex(ax.get_facecolor()) == "#eaeaf2"


def test_override_lets_the_theme_win_over_seaborns_theme():
    _seaborn_theme()
    theme.set("publication", override=True)
    ax = _line_chart().fig.axes[0]
    assert mcolors.to_hex(ax.get_facecolor()) == "#ffffff"
    assert mcolors.to_hex(ax.lines[0].get_color()) == OKABE_ITO_BLUE
    assert ax.title.get_fontsize() == 14
    assert mcolors.to_hex(mpl.rcParams["axes.facecolor"]) == "#eaeaf2", "your own figures keep seaborn's look"


def test_override_wins_over_your_rcparams_without_changing_them():
    mpl.rcParams["axes.titlesize"] = 20
    theme.set("journal", override=True)
    ax = _line_chart().fig.axes[0]
    assert ax.title.get_fontsize() == 9
    assert mpl.rcParams["axes.titlesize"] == 20


def test_override_lasts_until_the_next_set():
    mpl.rcParams["axes.titlesize"] = 20
    theme.set("journal", override=True)
    theme.set("journal")
    assert _line_chart().fig.axes[0].title.get_fontsize() == 20


def test_a_set_that_fails_changes_nothing():
    mpl.rcParams["axes.titlesize"] = 20
    theme.set("journal", override=True)
    with pytest.raises(ValueError, match="Unknown theme"):
        theme.set("no-such-theme")
    assert theme.get_current().name == "journal"
    assert _line_chart().fig.axes[0].title.get_fontsize() == theme.JOURNAL.title_size


def test_override_wins_over_your_plotly_template():
    pio.templates.default = "plotly_dark"
    theme.set("publication", override=True)
    layout = _line_chart(backend="plotly").fig.layout.template.layout
    assert layout.paper_bgcolor == "white"
    assert layout.colorway[0].lower() == OKABE_ITO_BLUE
    assert pio.templates.default == "plotly_dark"


def test_apply_globally_with_override_replaces_your_settings():
    mpl.rcParams["axes.titlesize"] = 20
    pio.templates.default = "plotly_dark"
    theme.set("publication", override=True)
    theme.apply_globally()
    assert mpl.rcParams["axes.titlesize"] == 14
    assert pio.templates.default == "plotify"
