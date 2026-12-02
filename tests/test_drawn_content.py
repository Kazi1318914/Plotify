"""Checks that charts draw what their input data says, for every chart category.

``tests/test_contract.py`` checks that every chart renders and saves. These
tests go further for at least one chart per category: the drawn marks must
match the input data, on both backends.
"""

import numpy as np
import pandas as pd
import pytest

from plotify import (
    BarPlot,
    BubbleMap,
    ConnectedScatterPlot,
    GroupedBarPlot,
    LineChart,
    NetworkDiagram,
    PieChart,
    SankeyDiagram,
    ScatterPlot,
)

POINTS = pd.DataFrame({"x": [1.0, 2.0, 3.0, 4.0], "y": [10.0, 30.0, 20.0, 40.0]})
CATEGORIES = pd.DataFrame({"cat": ["A", "B", "C", "D"], "val": [10, 20, 15, 8]})
SALES = pd.DataFrame(
    {
        "region": ["North", "North", "South", "South", "East", "East"],
        "product": ["Widgets", "Gadgets"] * 3,
        "sales": [30, 12, 25, 40, 18, 22],
    }
)
DATES = pd.date_range("2024-01-01", periods=12, freq="MS")
SERIES = pd.DataFrame(
    {
        "date": list(DATES) * 3,
        "group": ["A"] * 12 + ["B"] * 12 + ["C"] * 12,
        "value": np.arange(36, dtype=float),
    }
)
CITIES = pd.DataFrame(
    {
        "lat": [48.86, 51.51, 52.52],
        "lon": [2.35, -0.13, 13.40],
        "pop": [2.1, 8.9, 3.7],
    }
)


def _points_drawn(ax):
    return np.vstack([c.get_offsets() for c in ax.collections if len(c.get_offsets())])


# --------------------------------------------------------------------------- #
# Numerical
# --------------------------------------------------------------------------- #
def test_scatter_draws_one_point_per_row_seaborn():
    ax = ScatterPlot(POINTS, x="x", y="y").fig.axes[0]
    np.testing.assert_allclose(_points_drawn(ax), POINTS[["x", "y"]].to_numpy())


def test_scatter_draws_one_point_per_row_plotly():
    (trace,) = ScatterPlot(POINTS, x="x", y="y", backend="plotly").fig.data
    np.testing.assert_allclose(trace.x, POINTS["x"])
    np.testing.assert_allclose(trace.y, POINTS["y"])


@pytest.mark.xfail(
    strict=True,
    reason="the Seaborn backend draws a plain line without markers, unlike Plotly",
)
def test_connected_scatter_draws_points_and_a_line_seaborn():
    (line,) = ConnectedScatterPlot(POINTS, x="x", y="y").fig.axes[0].lines
    np.testing.assert_allclose(line.get_xydata(), POINTS[["x", "y"]].to_numpy())
    assert line.get_marker() not in (None, "None", "", " "), "no point markers"


def test_connected_scatter_draws_points_and_a_line_plotly():
    (trace,) = ConnectedScatterPlot(POINTS, x="x", y="y", backend="plotly").fig.data
    np.testing.assert_allclose(trace.x, POINTS["x"])
    np.testing.assert_allclose(trace.y, POINTS["y"])
    assert set(trace.mode.split("+")) == {"lines", "markers"}


# --------------------------------------------------------------------------- #
# Categoric
# --------------------------------------------------------------------------- #
def test_bar_heights_match_values_seaborn():
    ax = BarPlot(CATEGORIES, x="cat", y="val").fig.axes[0]
    (bars,) = ax.containers
    assert [bar.get_height() for bar in bars] == CATEGORIES["val"].tolist()
    assert [t.get_text() for t in ax.get_xticklabels()] == CATEGORIES["cat"].tolist()


def test_bar_heights_match_values_plotly():
    (trace,) = BarPlot(CATEGORIES, x="cat", y="val", backend="plotly").fig.data
    assert list(trace.x) == CATEGORIES["cat"].tolist()
    assert list(trace.y) == CATEGORIES["val"].tolist()


def test_pie_wedges_are_proportional_to_values_seaborn():
    wedges = PieChart(CATEGORIES, names="cat", values="val").fig.axes[0].patches
    angles = [w.theta2 - w.theta1 for w in wedges]
    expected = 360 * CATEGORIES["val"] / CATEGORIES["val"].sum()
    np.testing.assert_allclose(angles, expected, atol=1e-3)


def test_pie_values_match_plotly():
    (trace,) = PieChart(CATEGORIES, names="cat", values="val", backend="plotly").fig.data
    assert list(trace.labels) == CATEGORIES["cat"].tolist()
    assert list(trace.values) == CATEGORIES["val"].tolist()


# --------------------------------------------------------------------------- #
# Num & Cat
# --------------------------------------------------------------------------- #
def _sales_by_product():
    regions = SALES["region"].unique().tolist()
    return {
        product: rows.set_index("region").loc[regions, "sales"].tolist()
        for product, rows in SALES.groupby("product", sort=False)
    }


def test_grouped_bars_match_each_group_seaborn():
    ax = GroupedBarPlot(SALES, x="region", y="sales", hue="product").fig.axes[0]
    legend = [t.get_text() for t in ax.get_legend().get_texts()]
    drawn = {
        product: [bar.get_height() for bar in bars]
        for product, bars in zip(legend, ax.containers)
    }
    assert drawn == _sales_by_product()


def test_grouped_bars_match_each_group_plotly():
    fig = GroupedBarPlot(SALES, x="region", y="sales", hue="product", backend="plotly").fig
    drawn = {trace.name: list(trace.y) for trace in fig.data}
    assert drawn == _sales_by_product()
    assert fig.layout.barmode == "group"


# --------------------------------------------------------------------------- #
# Time series
# --------------------------------------------------------------------------- #
def test_line_chart_draws_one_full_line_per_group_seaborn():
    ax = LineChart(SERIES, x="date", y="value", hue="group").fig.axes[0]
    data_lines = [line for line in ax.lines if len(line.get_xdata())]
    assert len(data_lines) == 3
    drawn = sorted(tuple(line.get_ydata()) for line in data_lines)
    expected = sorted(tuple(rows["value"]) for _, rows in SERIES.groupby("group"))
    assert drawn == expected


def test_line_chart_draws_one_full_line_per_group_plotly():
    fig = LineChart(SERIES, x="date", y="value", hue="group", backend="plotly").fig
    drawn = {trace.name: list(trace.y) for trace in fig.data}
    expected = {g: rows["value"].tolist() for g, rows in SERIES.groupby("group")}
    assert drawn == expected


# --------------------------------------------------------------------------- #
# Network
# --------------------------------------------------------------------------- #
EDGES = [("A", "B"), ("B", "C"), ("C", "D")]


def test_network_draws_every_node_with_its_label_seaborn():
    ax = NetworkDiagram(edges=EDGES, layout="circular").fig.axes[0]
    assert {t.get_text() for t in ax.texts} == {"A", "B", "C", "D"}
    nodes = [c for c in ax.collections if len(c.get_offsets()) == 4]
    assert len(nodes) == 1, "expected one collection holding the 4 nodes"


def test_sankey_links_match_input_plotly():
    source, target, value = [0, 1, 0], [2, 2, 1], [5, 3, 2]
    labels = ["In", "Mid", "Out"]
    (trace,) = SankeyDiagram(
        source=source, target=target, value=value, labels=labels, backend="plotly"
    ).fig.data
    assert list(trace.link.source) == source
    assert list(trace.link.target) == target
    assert list(trace.link.value) == value
    assert list(trace.node.label) == labels


# --------------------------------------------------------------------------- #
# Maps
# --------------------------------------------------------------------------- #
def test_bubbles_sit_at_each_location_seaborn():
    ax = BubbleMap(CITIES, lat="lat", lon="lon", size="pop").fig.axes[0]
    np.testing.assert_allclose(_points_drawn(ax), CITIES[["lon", "lat"]].to_numpy())


def test_bubbles_sit_at_each_location_plotly():
    (trace,) = BubbleMap(CITIES, lat="lat", lon="lon", size="pop", backend="plotly").fig.data
    np.testing.assert_allclose(trace.lat, CITIES["lat"])
    np.testing.assert_allclose(trace.lon, CITIES["lon"])
