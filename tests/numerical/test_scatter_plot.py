"""Tests for ScatterPlot across both backends."""

import os

import matplotlib.pyplot as plt
import pytest

from plotify.numerical import ScatterPlot
from tests.test_contract import save_and_find_cut_off


@pytest.mark.parametrize("backend,ext", [("seaborn", "png"), ("plotly", "html")])
def test_scatter_basic(sample_df, tmp_path, backend, ext):
    plot = ScatterPlot(sample_df, x="val", y="val2", backend=backend)
    out = plot.save_plot(f"scatter.{ext}", folder=str(tmp_path))
    assert os.path.exists(out) and os.path.getsize(out) > 0


@pytest.mark.parametrize("backend,ext", [("seaborn", "png"), ("plotly", "html")])
def test_scatter_with_regression(sample_df, tmp_path, backend, ext):
    plot = ScatterPlot(sample_df, x="val", y="val2", style="reg", backend=backend)
    out = plot.save_plot(f"scatter_reg.{ext}", folder=str(tmp_path))
    assert os.path.exists(out) and os.path.getsize(out) > 0


def test_lm_title_and_legend_fit_beside_the_plot(sample_df, tmp_path):
    plot = ScatterPlot(
        sample_df, x="val", y="val2", style="lm", hue="cat", title="A chart title"
    )
    assert save_and_find_cut_off(plot, tmp_path / "lm.png", (5, 3.5)) == []

    plot.fig.draw_without_rendering()
    renderer = plot.fig.canvas.get_renderer()
    (legend,) = plot.fig.legends
    (ax,) = plot.fig.axes
    assert legend.get_window_extent(renderer).x0 >= ax.get_window_extent(renderer).x1


TWO_SERIES = [{"x": "val", "y": "val2"}, {"x": "val2", "y": "val"}]


def test_lm_with_several_series_raises_on_seaborn(sample_df):
    before = set(plt.get_fignums())
    with pytest.raises(ValueError, match="style='reg'"):
        ScatterPlot(sample_df, plots=TWO_SERIES, style="lm")
    assert set(plt.get_fignums()) == before


def test_lm_with_several_series_still_draws_on_plotly(sample_df):
    plot = ScatterPlot(sample_df, plots=TWO_SERIES, style="lm", backend="plotly")
    assert [trace.mode for trace in plot.fig.data] == ["markers", "lines", "markers", "lines"]


def test_lm_with_one_series_in_plots_draws_one_figure(sample_df):
    before = set(plt.get_fignums())
    plot = ScatterPlot(sample_df, plots=TWO_SERIES[:1], style="lm")
    assert set(plt.get_fignums()) - before == {plot.fig.number}


def test_faceted_lm_titles_the_figure_and_keeps_panel_labels(sample_df, tmp_path):
    plot = ScatterPlot(sample_df, x="val", y="val2", style="lm", col="cat", title="A chart title")
    panel_titles = [ax.get_title() for ax in plot.fig.axes]
    assert panel_titles == [f"cat = {name}" for name in sample_df["cat"].unique()]
    assert plot.fig._suptitle.get_text() == "A chart title"
    assert save_and_find_cut_off(plot, tmp_path / "lm.png", (7.2, 3.6)) == []
