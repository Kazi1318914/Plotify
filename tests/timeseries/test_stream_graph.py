"""Tests for StreamGraph. Seaborn-only."""

import os

import pytest

from plotify.timeseries import StreamGraph


def test_stream_graph(timeseries_df, tmp_path):
    plot = StreamGraph(timeseries_df, x="date", y="value", hue="group")
    out = plot.save_plot("stream.png", folder=str(tmp_path))
    assert os.path.exists(out) and os.path.getsize(out) > 0


def test_stream_graph_plotly_unsupported(timeseries_df):
    with pytest.raises(ValueError):
        StreamGraph(timeseries_df, x="date", y="value", hue="group", backend="plotly")


def test_wide_form_labels_only_the_x_axis(timeseries_wide_df):
    """Wide form stacks several columns, so there is no single y column name."""
    ax = StreamGraph(timeseries_wide_df, x="date", y=["A", "B", "C"]).fig.axes[0]
    assert (ax.get_xlabel(), ax.get_ylabel()) == ("date", "")
