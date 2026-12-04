"""Tests for ScatterPlot across both backends."""

import os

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
