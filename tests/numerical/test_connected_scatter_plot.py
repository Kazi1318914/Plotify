"""Tests for ConnectedScatterPlot across both backends."""

import os

import pytest

from plotify.numerical import ConnectedScatterPlot


@pytest.mark.parametrize("backend,ext", [("seaborn", "png"), ("plotly", "html")])
def test_connected_scatter(sample_df, tmp_path, backend, ext):
    plot = ConnectedScatterPlot(sample_df, x="val", y="val2", backend=backend)
    out = plot.save_plot(f"conn_scatter.{ext}", folder=str(tmp_path))
    assert os.path.exists(out) and os.path.getsize(out) > 0


def _axis_labels(plot, backend):
    if backend == "seaborn":
        ax = plot.fig.axes[0]
        return ax.get_xlabel() or None, ax.get_ylabel() or None
    layout = plot.fig.layout
    return layout.xaxis.title.text, layout.yaxis.title.text


@pytest.mark.parametrize("backend", ["seaborn", "plotly"])
def test_only_shared_columns_label_the_axes(sample_df, backend):
    """Two series sharing x but not y: label x, leave y to the legend."""
    plots = [
        {"x": "val", "y": "val2", "label": "val2"},
        {"x": "val", "y": "size", "label": "size"},
    ]
    plot = ConnectedScatterPlot(sample_df, plots=plots, backend=backend)
    assert _axis_labels(plot, backend) == ("val", None)


def test_an_explicit_marker_overrides_the_default(sample_df):
    plot = ConnectedScatterPlot(sample_df, x="val", y="val2", marker="s")
    (line,) = plot.fig.axes[0].lines
    assert line.get_marker() == "s"
