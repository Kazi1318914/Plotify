"""Tests for LollipopChart across both backends."""

import os

import pytest

from plotify.categorical import LollipopChart


@pytest.mark.parametrize("backend,ext", [("seaborn", "png"), ("plotly", "html")])
def test_lollipop(category_value_df, tmp_path, backend, ext):
    plot = LollipopChart(category_value_df, x="cat", y="val", backend=backend)
    out = plot.save_plot(f"loll.{ext}", folder=str(tmp_path))
    assert os.path.exists(out) and os.path.getsize(out) > 0


@pytest.mark.parametrize("backend", ["seaborn", "plotly"])
def test_horizontal_lollipop_swaps_axis_labels(category_value_df, backend):
    """Horizontal lollipops put values on the x axis and categories on the y axis."""
    fig = LollipopChart(
        category_value_df, x="cat", y="val", orient="h", backend=backend
    ).fig
    if backend == "seaborn":
        ax = fig.axes[0]
        labels = (ax.get_xlabel(), ax.get_ylabel())
    else:
        labels = (fig.layout.xaxis.title.text, fig.layout.yaxis.title.text)
    assert labels == ("val", "cat")
