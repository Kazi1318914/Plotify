"""Plotly charts keep their labels readable at a journal column's size.

Each test looks at the pixels one part of a chart draws: the chart is
rendered twice, once with that part's text made transparent, and the pixels
that differ are the part's ink. The layout is the same in both renderings.
"""

import io
import re

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pytest
from PIL import Image
from scipy import ndimage

from plotify import theme
from plotify.categorical import ParallelCoordinates, RadarChart
from plotify.network import NetworkDiagram

CLEAR = "rgba(0,0,0,0)"
# Plotify lays Plotly charts out at 100 pixels per inch; render at 3 device pixels to each.
SCALE = 3
# Pieces of ink closer than 4 layout pixels are one label: the gap at a decimal
# point or after a minus sign is smaller, and labels that run together leave
# less.
JOIN = 2 * SCALE
SIZES = [
    pytest.param("publication", (3.5, 2.625), id="publication-single-column"),
    pytest.param("journal", (3.5, 2.625), id="journal-single-column"),
    pytest.param("publication", (10, 6), id="publication-default"),
]


@pytest.fixture(autouse=True)
def _kaleido(kaleido_server):
    yield
    theme.set("publication")


def _pixels(fig, size):
    data = fig.to_image(format="png", width=size[0] * 100, height=size[1] * 100, scale=SCALE)
    with Image.open(io.BytesIO(data)) as img:
        return np.asarray(img.convert("L"), dtype=int)


def ink_of(fig, hide, size):
    """Where the part of ``fig`` that ``hide`` makes transparent draws, as a boolean image."""
    hidden = go.Figure(fig)
    hide(hidden)
    return np.abs(_pixels(fig, size) - _pixels(hidden, size)) > 40


def blobs(ink, join):
    """Boxes (top, left, bottom, right) around the separate pieces of ``ink``.

    Pieces closer than ``2 * join`` pixels count as one, so the letters of one
    label make one piece; the boxes are of the ink itself.
    """
    labels, _ = ndimage.label(ndimage.binary_dilation(ink, iterations=join))
    boxes = []
    for region in ndimage.find_objects(labels):
        rows, cols = np.nonzero(ink[region])
        top, left = region[0].start, region[1].start
        boxes.append((top + rows.min(), left + cols.min(), top + rows.max() + 1, left + cols.max() + 1))
    return sorted(boxes, key=lambda box: (box[1], box[0]))


def spans(ink, join):
    """Spans (left, right) of ink along a row of labels, such as tick labels.

    Columns with ink that are fewer than ``2 * join`` pixels apart are one
    label. Only the horizontal gaps count, so the shapes of the letters
    don't matter.
    """
    columns = np.flatnonzero(ink.any(axis=0))
    found = []
    for column in columns:
        if found and column - found[-1][1] < 2 * join:
            found[-1][1] = column + 1
        else:
            found.append([column, column + 1])
    return found


def _overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _network(**kwargs):
    return NetworkDiagram(
        edges=[("A", "B"), ("A", "C"), ("B", "C"), ("C", "D")], layout="circular", backend="plotly", **kwargs
    )


@pytest.mark.parametrize("theme_name,size", SIZES)
def test_network_labels_are_whole_and_clear_of_the_title(theme_name, size):
    theme.set(theme_name)
    fig = _network(title="A network").fig
    labels = ink_of(fig, lambda f: f.update_traces(textfont_color=CLEAR, selector=dict(mode="markers+text")), size)
    title = ink_of(fig, lambda f: f.update_layout(title_font_color=CLEAR), size)

    boxes = blobs(labels, join=JOIN)
    assert len(boxes) == 4, boxes
    heights = [bottom - top for top, _, bottom, _ in boxes]
    assert max(heights) - min(heights) <= SCALE, f"a label is cut off: heights {heights}"
    height, width = labels.shape
    assert all(top > 0 and left > 0 and bottom < height and right < width for top, left, bottom, right in boxes)
    (title_box,) = blobs(title, join=10 * SCALE)
    assert not any(_overlap(title_box, box) for box in boxes)


RADARS = {
    "0-8": (pd.DataFrame({"person": ["Alice", "Bob"], "strength": [7, 5], "speed": [6, 8], "stamina": [5, 7]}), 3),
    "0-100": (
        pd.DataFrame(
            {"person": ["Alice", "Bob"], "strength": [70, 50], "speed": [60, 100], "stamina": [50, 70], "focus": [90, 40]}
        ),
        4,
    ),
}


def _radial_tick_labels(fig, size):
    svg = fig.to_image(format="svg", width=size[0] * 100, height=size[1] * 100).decode()
    (axis,) = [part for part in svg.split('class="polarsublayer ') if part.startswith("radial-axis")]
    return re.findall(r'<g class="xtick"><text[^>]*transform="([^"]*)"[^>]*>([^<]*)</text>', axis)


@pytest.mark.parametrize("data", RADARS, ids=RADARS.keys())
@pytest.mark.parametrize("theme_name,size", SIZES)
def test_radar_radial_tick_labels_do_not_run_together(theme_name, size, data):
    theme.set(theme_name)
    frame, count = RADARS[data]
    fig = RadarChart(frame, categories=list(frame.columns[1 : 1 + count]), group_col="person", backend="plotly").fig
    ticks = _radial_tick_labels(fig, size)
    assert len(ticks) >= 3
    assert not [transform for transform, _ in ticks if "rotate" in transform], "Plotly turned the labels sideways"
    ink = ink_of(fig, lambda f: f.update_polars(radialaxis_tickfont_color=CLEAR), size)
    assert len(spans(ink, join=JOIN)) == len(ticks)


def _measurements():
    rng = np.random.default_rng(7)
    frame = pd.DataFrame(rng.normal(size=(8, 3)), columns=list("wxy"))
    frame["year"] = [2019, 2020, 2021, 2022, 2023, 2024, 2019, 2021]
    frame["class"] = np.repeat([0, 1], 4)
    return frame


@pytest.mark.parametrize("theme_name,size", SIZES)
def test_parallel_coordinates_range_values_do_not_run_together(theme_name, size):
    theme.set(theme_name)
    fig = ParallelCoordinates(_measurements(), class_column="class", backend="plotly", title="Measurements").fig
    ink = ink_of(fig, lambda f: f.update_traces(rangefont_color=CLEAR), size)
    middle = ink.shape[0] // 2
    for row in (ink[:middle], ink[middle:]):
        assert len(spans(row, join=JOIN)) == len(fig.data[0].dimensions)


def test_parallel_coordinates_range_ends_are_round_numbers_around_the_data():
    frame = _measurements()
    fig = ParallelCoordinates(frame, class_column="class", backend="plotly").fig
    for dimension in fig.data[0].dimensions:
        low, high = dimension.range
        values = frame[dimension.label]
        assert low <= values.min() and values.max() <= high
        assert all(float(f"{end:.6g}") == end and len(f"{end:g}") <= 5 for end in (low, high)), (low, high)


@pytest.mark.parametrize("theme_name,size", SIZES)
def test_radar_legend_leaves_the_category_labels_whole(theme_name, size):
    """The legend sits in a row under the chart, below the category at the bottom."""
    theme.set(theme_name)
    frame, count = RADARS["0-100"]
    fig = RadarChart(frame, categories=list(frame.columns[1 : 1 + count]), group_col="person", backend="plotly").fig
    hide_labels = lambda f: f.update_polars(angularaxis_tickfont_color=CLEAR)  # noqa: E731
    with_legend = ink_of(fig, hide_labels, size).sum()
    without_legend = ink_of(go.Figure(fig).update_layout(showlegend=False), hide_labels, size).sum()
    assert with_legend >= 0.98 * without_legend, "the legend covers a category label"
