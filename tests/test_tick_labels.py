"""Tick labels must stay readable when a chart is drawn or saved at a small size."""

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
import pytest

from plotify import BarPlot, LineChart, theme
from tests.test_contract import save_and_find_overlapping_tick_labels

REGIONS = pd.DataFrame(
    {
        "region": [
            "North America",
            "South America",
            "Western Europe",
            "Eastern Europe",
            "Southeast Asia",
            "Oceania",
        ],
        "sales": [12, 9, 15, 7, 11, 4],
    }
)
MONTHS = pd.DataFrame(
    {"date": pd.date_range("2024-01-01", periods=12, freq="MS"), "value": range(12)}
)


@pytest.fixture(autouse=True)
def _reset_theme_after_test():
    yield
    theme.set("publication")


def _x_rotation(plot):
    return plot.fig.axes[0].get_xticklabels()[0].get_rotation()


def test_long_category_names_turn_vertical_only_when_they_do_not_fit(tmp_path):
    plot = BarPlot(REGIONS, x="region", y="sales")
    assert save_and_find_overlapping_tick_labels(plot, tmp_path / "narrow.png", (3.5, 2.6)) == []

    drawn_rotations = []
    callback = plot.fig.canvas.mpl_connect(
        "draw_event", lambda event: drawn_rotations.append(_x_rotation(plot))
    )
    plot.save_plot("narrow.png", folder=str(tmp_path), size=(3.5, 2.6))
    plot.save_plot("wide.png", folder=str(tmp_path), size=(14, 6))
    plot.fig.canvas.mpl_disconnect(callback)

    assert 90 in drawn_rotations
    assert 0 in drawn_rotations


def test_saving_small_leaves_the_figure_as_it_was(tmp_path):
    plot = BarPlot(REGIONS, x="region", y="sales")
    plot.fig.set_size_inches(14, 6)
    plot.save_plot("narrow.png", folder=str(tmp_path), size=(3.5, 2.6))
    assert _x_rotation(plot) == 0


def test_labels_rotated_by_the_caller_are_left_alone(tmp_path):
    plot = BarPlot(REGIONS, x="region", y="sales")
    plot.fig.axes[0].tick_params(axis="x", labelrotation=45)
    plot.save_plot("narrow.png", folder=str(tmp_path), size=(3.5, 2.6))
    assert _x_rotation(plot) == 45


def test_date_axes_use_concise_labels(tmp_path):
    plot = LineChart(MONTHS, x="date", y="value")
    axis = plot.fig.axes[0].xaxis
    assert isinstance(axis.get_major_formatter(), mdates.ConciseDateFormatter)
    assert save_and_find_overlapping_tick_labels(plot, tmp_path / "narrow.png", (3.5, 2.6)) == []


def test_none_theme_keeps_matplotlib_date_labels():
    theme.set("none")
    plot = LineChart(MONTHS, x="date", y="value")
    formatter = plot.fig.axes[0].xaxis.get_major_formatter()
    assert not isinstance(formatter, mdates.ConciseDateFormatter)
    plt.close(plot.fig)
