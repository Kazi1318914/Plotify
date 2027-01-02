"""Contract tests: every chart class must render and save on every backend it supports.

Each chart class has one entry in ``CASES`` that builds it from minimal valid
inputs for a given backend. Extra keyword arguments, such as ``title``, are
passed through to the chart. The tests below run every case on every supported
backend and file format. ``test_every_chart_class_has_a_case`` fails when a
chart class has no entry, so a new chart cannot skip this coverage.
"""

import inspect
import logging
import re
import warnings
from collections import Counter
from pathlib import Path

import matplotlib as mpl
import matplotlib.colors as mcolors
import matplotlib.figure
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
import pytest
from PIL import Image

import plotify
from plotify import theme
from plotify import (
    ArcDiagram,
    AreaChart,
    BarPlot,
    BoxPlotByGroup,
    Boxplot,
    BubbleMap,
    Cartogram,
    ChordDiagram,
    ChoroplethMap,
    CircularPacking,
    ConnectedScatterPlot,
    ConnectionMap,
    Dendrogram,
    DensityPlot,
    DoughnutChart,
    GroupedBarPlot,
    GroupedScatter,
    HexbinMap,
    HierarchicalEdgeBundling,
    LineChart,
    LollipopChart,
    NetworkDiagram,
    ParallelCoordinates,
    PieChart,
    RadarChart,
    SankeyDiagram,
    ScatterPlot,
    StackedAreaChart,
    StackedBarPlot,
    StreamGraph,
    SunburstDiagram,
    Treemap,
    VennDiagram,
    Violinplot,
    WordCloudPlot,
)
from plotify.base import BasePlot

BACKENDS = ("seaborn", "plotly")

SAVE_FORMATS = {
    "seaborn": ("png", "svg", "pdf"),
    "plotly": ("html", "png", "svg", "pdf"),
}


# --------------------------------------------------------------------------- #
# Minimal input data. Each helper returns a fresh object so no case can leak
# mutations into another.
# --------------------------------------------------------------------------- #
def _category_values():
    return pd.DataFrame({"cat": ["A", "B", "C", "D"], "val": [10, 20, 15, 8]})


def _mixed():
    rng = np.random.default_rng(42)
    return pd.DataFrame(
        {
            "cat": list("AABBCCABCA"),
            "val": rng.normal(0, 1, size=10),
            "val2": rng.normal(5, 2, size=10),
        }
    )


def _numeric_with_class():
    rng = np.random.default_rng(7)
    df = pd.DataFrame(rng.normal(size=(8, 4)), columns=list("wxyz"))
    df["class"] = np.repeat([0, 1], 4)
    return df


def _grouped():
    rng = np.random.default_rng(3)
    return pd.DataFrame(
        [
            {"region": region, "product": product, "sales": int(rng.integers(10, 100))}
            for region in ["North", "South", "East"]
            for product in ["Widgets", "Gadgets"]
        ]
    )


def _hierarchy():
    return pd.DataFrame(
        {
            "level1": ["X", "X", "Y", "Y"],
            "level2": ["a", "b", "c", "d"],
            "val": [3, 5, 4, 6],
        }
    )


def _timeseries():
    rng = np.random.default_rng(11)
    dates = pd.date_range("2024-01-01", periods=12, freq="MS")
    return pd.DataFrame(
        [
            {"date": date, "group": group, "value": float(rng.integers(5, 50))}
            for group in "ABC"
            for date in dates
        ]
    )


def _cities():
    return pd.DataFrame(
        {
            "city": ["Paris", "London", "Berlin", "Rome", "Madrid"],
            "lat": [48.8566, 51.5074, 52.5200, 41.9028, 40.4168],
            "lon": [2.3522, -0.1278, 13.4050, 12.4964, -3.7038],
            "pop": [2.1, 8.9, 3.7, 2.8, 3.3],
        }
    )


def _point_cloud():
    rng = np.random.default_rng(0)
    return pd.DataFrame(
        {"lat": rng.uniform(40, 55, size=200), "lon": rng.uniform(-5, 15, size=200)}
    )


def _choropleth(backend, **kw):
    if backend == "seaborn":
        gpd = pytest.importorskip("geopandas")
        from shapely.geometry import box

        regions = gpd.GeoDataFrame(
            {"value": [1.0, 2.5, 1.7]},
            geometry=[box(i, 0, i + 1, 1) for i in range(3)],
        )
        return ChoroplethMap(regions, value="value", backend=backend, **kw)
    countries = pd.DataFrame({"country": ["FRA", "DEU", "ESP"], "value": [1.0, 2.5, 1.7]})
    return ChoroplethMap(
        countries,
        value="value",
        locations="country",
        locationmode="ISO-3",
        backend=backend,
        **kw,
    )


# --------------------------------------------------------------------------- #
# The registry: one factory per chart class, taking the backend name.
# --------------------------------------------------------------------------- #
CASES = {
    # Numerical
    Boxplot: lambda b, **kw: Boxplot(_mixed(), x="cat", y="val", backend=b, **kw),
    DensityPlot: lambda b, **kw: DensityPlot(_mixed(), x="val", backend=b, **kw),
    Violinplot: lambda b, **kw: Violinplot(_mixed(), x="cat", y="val", backend=b, **kw),
    ScatterPlot: lambda b, **kw: ScatterPlot(_mixed(), x="val", y="val2", backend=b, **kw),
    ConnectedScatterPlot: lambda b, **kw: ConnectedScatterPlot(
        _mixed(), x="val", y="val2", backend=b, **kw
    ),
    # Categoric
    BarPlot: lambda b, **kw: BarPlot(_category_values(), x="cat", y="val", backend=b, **kw),
    LollipopChart: lambda b, **kw: LollipopChart(
        _category_values(), x="cat", y="val", backend=b, **kw
    ),
    RadarChart: lambda b, **kw: RadarChart(
        pd.DataFrame(
            {
                "person": ["Alice", "Bob"],
                "strength": [7, 5],
                "speed": [6, 8],
                "stamina": [5, 7],
            }
        ),
        categories=["strength", "speed", "stamina"],
        group_col="person",
        backend=b,
        **kw,
    ),
    ParallelCoordinates: lambda b, **kw: ParallelCoordinates(
        _numeric_with_class(), class_column="class", backend=b, **kw
    ),
    WordCloudPlot: lambda b, **kw: WordCloudPlot(
        text="plotify plots data plotify charts data plotify", backend=b, **kw
    ),
    PieChart: lambda b, **kw: PieChart(
        _category_values(), names="cat", values="val", backend=b, **kw
    ),
    DoughnutChart: lambda b, **kw: DoughnutChart(
        _category_values(), names="cat", values="val", backend=b, **kw
    ),
    Treemap: lambda b, **kw: Treemap(
        _category_values(), labels="cat", values="val", backend=b, **kw
    ),
    CircularPacking: lambda b, **kw: CircularPacking(
        _category_values(), labels="cat", values="val", backend=b, **kw
    ),
    SunburstDiagram: lambda b, **kw: SunburstDiagram(
        _hierarchy(), path=["level1", "level2"], values="val", backend=b, **kw
    ),
    VennDiagram: lambda b, **kw: VennDiagram(sets=[{1, 2, 3}, {2, 3, 4}], backend=b, **kw),
    Dendrogram: lambda b, **kw: Dendrogram(
        _numeric_with_class()[list("wxyz")],
        labels=[f"row{i}" for i in range(8)],
        backend=b,
        **kw,
    ),
    # Num & Cat
    GroupedBarPlot: lambda b, **kw: GroupedBarPlot(
        _grouped(), x="region", y="sales", hue="product", backend=b, **kw
    ),
    StackedBarPlot: lambda b, **kw: StackedBarPlot(
        _grouped(), x="region", y="sales", hue="product", backend=b, **kw
    ),
    GroupedScatter: lambda b, **kw: GroupedScatter(
        _mixed(), x="val", y="val2", hue="cat", backend=b, **kw
    ),
    BoxPlotByGroup: lambda b, **kw: BoxPlotByGroup(
        _grouped(), x="region", y="sales", hue="product", backend=b, **kw
    ),
    # Time series
    LineChart: lambda b, **kw: LineChart(
        _timeseries(), x="date", y="value", hue="group", backend=b, **kw
    ),
    AreaChart: lambda b, **kw: AreaChart(
        _timeseries().query("group == 'A'"), x="date", y="value", backend=b, **kw
    ),
    StackedAreaChart: lambda b, **kw: StackedAreaChart(
        _timeseries(), x="date", y="value", hue="group", backend=b, **kw
    ),
    StreamGraph: lambda b, **kw: StreamGraph(
        _timeseries(), x="date", y="value", hue="group", backend=b, **kw
    ),
    # Network
    NetworkDiagram: lambda b, **kw: NetworkDiagram(
        edges=[("A", "B"), ("A", "C"), ("B", "C"), ("C", "D")],
        layout="circular",
        backend=b,
        **kw,
    ),
    ChordDiagram: lambda b, **kw: ChordDiagram(
        matrix=[[0, 5, 3], [5, 0, 4], [3, 4, 0]], labels=["A", "B", "C"], backend=b, **kw
    ),
    SankeyDiagram: lambda b, **kw: SankeyDiagram(
        source=[0, 1, 0, 2],
        target=[2, 3, 3, 4],
        value=[8, 4, 2, 8],
        labels=["A1", "A2", "B1", "B2", "C1"],
        backend=b,
        **kw,
    ),
    ArcDiagram: lambda b, **kw: ArcDiagram(
        edges=[("A", "B"), ("A", "C"), ("B", "D")],
        node_order=["A", "B", "C", "D"],
        backend=b,
        **kw,
    ),
    HierarchicalEdgeBundling: lambda b, **kw: HierarchicalEdgeBundling(
        leaves=list("ABCDEF"),
        connections=[("A", "D"), ("B", "E"), ("C", "F")],
        backend=b,
        **kw,
    ),
    # Maps
    ChoroplethMap: _choropleth,
    BubbleMap: lambda b, **kw: BubbleMap(
        _cities(), lat="lat", lon="lon", size="pop", backend=b, **kw
    ),
    HexbinMap: lambda b, **kw: HexbinMap(_point_cloud(), lat="lat", lon="lon", backend=b, **kw),
    Cartogram: lambda b, **kw: Cartogram(
        _cities(), label="city", lon="lon", lat="lat", value="pop", max_radius=2, backend=b, **kw
    ),
    ConnectionMap: lambda b, **kw: ConnectionMap(
        starts=[(2.35, 48.86), (-0.13, 51.51)],
        ends=[(-3.70, 40.42), (12.50, 41.90)],
        backend=b,
        **kw,
    ),
}


# --------------------------------------------------------------------------- #
# What each chart should draw, given its inputs in CASES.
# --------------------------------------------------------------------------- #
PLOTLY_TRACES = {
    Boxplot: {"box": 1},
    DensityPlot: {"histogram": 1, "violin": 1},
    Violinplot: {"violin": 1},
    ScatterPlot: {"scatter": 1},
    ConnectedScatterPlot: {"scatter": 1},
    BarPlot: {"bar": 1},
    LollipopChart: {"scatter": 1},
    RadarChart: {"scatterpolar": 2},  # one per person
    ParallelCoordinates: {"parcoords": 1},
    PieChart: {"pie": 1},
    DoughnutChart: {"pie": 1},
    Treemap: {"treemap": 1},
    SunburstDiagram: {"sunburst": 1},
    Dendrogram: {"scatter": 7},  # one link per merge: 8 rows, 7 merges
    GroupedBarPlot: {"bar": 2},  # one per product
    StackedBarPlot: {"bar": 2},  # one per product
    GroupedScatter: {"scatter": 3},  # one per category
    BoxPlotByGroup: {"box": 2},  # one per product
    LineChart: {"scatter": 3},  # one per group
    AreaChart: {"scatter": 1},
    StackedAreaChart: {"scatter": 3},  # one per group
    NetworkDiagram: {"scatter": 2},  # edges and nodes
    SankeyDiagram: {"sankey": 1},
    ChoroplethMap: {"choropleth": 1},
    BubbleMap: {"scattergeo": 1},
    HexbinMap: {"choroplethmap": 1},
    ConnectionMap: {"scattergeo": 2},  # one per connection
}

# (x label, y label) for charts drawn from x and y columns. None skips a check.
AXIS_LABELS = {
    Boxplot: ("cat", "val"),
    DensityPlot: ("val", None),
    Violinplot: ("cat", "val"),
    ScatterPlot: ("val", "val2"),
    ConnectedScatterPlot: ("val", "val2"),
    BarPlot: ("cat", "val"),
    LollipopChart: ("cat", "val"),
    GroupedBarPlot: ("region", "sales"),
    StackedBarPlot: ("region", "sales"),
    GroupedScatter: ("val", "val2"),
    BoxPlotByGroup: ("region", "sales"),
    LineChart: ("date", "value"),
    AreaChart: ("date", "value"),
    StackedAreaChart: ("date", "value"),
    StreamGraph: ("date", "value"),
}


# --------------------------------------------------------------------------- #
# Parameter lists
# --------------------------------------------------------------------------- #
def _seaborn_classes():
    return [
        pytest.param(cls, id=cls.__name__)
        for cls in CASES
        if "seaborn" in cls.SUPPORTED_BACKENDS
    ]


def _plotly_classes():
    return [
        pytest.param(cls, id=cls.__name__)
        for cls in CASES
        if "plotly" in cls.SUPPORTED_BACKENDS
    ]


def _axis_label_targets():
    return [
        pytest.param(cls, backend, id=f"{cls.__name__}-{backend}")
        for cls in AXIS_LABELS
        for backend in cls.SUPPORTED_BACKENDS
    ]


def _supported():
    return [
        pytest.param(cls, backend, id=f"{cls.__name__}-{backend}")
        for cls in CASES
        for backend in cls.SUPPORTED_BACKENDS
    ]


def _save_targets():
    return [
        pytest.param(cls, backend, ext, id=f"{cls.__name__}-{backend}-{ext}")
        for cls in CASES
        for backend in cls.SUPPORTED_BACKENDS
        for ext in SAVE_FORMATS[backend]
    ]


def _unsupported():
    return [
        pytest.param(cls, backend, id=f"{cls.__name__}-{backend}")
        for cls in CASES
        for backend in ("bokeh",) + tuple(
            b for b in BACKENDS if b not in cls.SUPPORTED_BACKENDS
        )
    ]


def _all_subclasses(cls):
    for sub in cls.__subclasses__():
        yield sub
        yield from _all_subclasses(sub)


def drawn_outside_the_image(fig, renderer):
    """Names of the titles, labels, tick labels and legends drawn past the figure's edge."""
    parts = []
    for ax in fig.axes:
        if not ax.get_visible():
            continue
        if ax.axison:
            parts += [("x axis", ax.xaxis.get_tightbbox(renderer))]
            parts += [("y axis", ax.yaxis.get_tightbbox(renderer))]
        if ax.title.get_text():
            parts += [("title", ax.title.get_window_extent(renderer))]
        if ax.get_legend():
            parts += [("legend", ax.get_legend().get_window_extent(renderer))]
        parts += [("other text in the axes", ax.get_tightbbox(renderer))]
    parts += [("figure text", t.get_window_extent(renderer)) for t in fig.texts if t.get_text()]
    if fig._suptitle is not None and fig._suptitle.get_text():
        parts += [("figure title", fig._suptitle.get_window_extent(renderer))]
    parts += [("figure legend", legend.get_window_extent(renderer)) for legend in fig.legends]

    edge = fig.bbox
    return sorted(
        {
            name
            for name, box in parts
            if box is not None
            and (
                box.x0 < edge.x0 - 1
                or box.y0 < edge.y0 - 1
                or box.x1 > edge.x1 + 1
                or box.y1 > edge.y1 + 1
            )
        }
    )


def plot_area_margins(fig):
    """Inches between each edge of ``fig`` and the box around its axes, as laid out."""
    width, height = fig.get_size_inches()
    boxes = [ax.get_position(original=True) for ax in fig.axes if ax.get_visible()]
    return {
        "left": min(box.x0 for box in boxes) * width,
        "right": (1 - max(box.x1 for box in boxes)) * width,
        "bottom": min(box.y0 for box in boxes) * height,
        "top": (1 - max(box.y1 for box in boxes)) * height,
    }


def plotly_plot_area(fig, size):
    """Inches between each edge of a Plotly figure drawn at ``size`` and its plot area.

    The plot area is the part inside the margins Plotly used, where "paper"
    coordinates run from 0 to 1. A transparent rectangle over it, in a copy
    of the figure, shows where that is in the SVG.
    """
    probe = go.Figure(fig)
    index = len(probe.layout.shapes)
    probe.add_shape(
        type="rect", xref="paper", yref="paper", x0=0, y0=0, x1=1, y1=1,
        line=dict(width=1, color="rgba(0,0,0,0)"),
    )
    width, height = size[0] * 100, size[1] * 100
    svg = probe.to_image(format="svg", width=width, height=height).decode()
    path = re.search(rf'<path data-index="{index}"[^>]*? d="([^"]+)"', svg).group(1)
    numbers = [float(n) for n in re.findall(r"-?[\d.]+", path)]
    xs, ys = numbers[0::2], numbers[1::2]
    return {
        "left": min(xs) / 100,
        "right": (width - max(xs)) / 100,
        "top": min(ys) / 100,
        "bottom": (height - max(ys)) / 100,
    }


def _check_the_saved_drawing(plot, path, size, check, **save_kwargs):
    """Save ``plot`` at ``size`` and return ``check(figure, renderer)`` for the saved image.

    The figure may also be drawn before and after the real save, at other
    sizes or with other settings, so only the last drawing at ``size`` counts.
    ``save_kwargs`` go to ``save_plot``.
    """
    results = []

    def record(event):
        figure = event.canvas.figure
        if tuple(figure.get_size_inches()) == pytest.approx(size):
            results.append(check(figure, event.renderer))

    callback = plot.fig.canvas.mpl_connect("draw_event", record)
    try:
        plot.save_plot(path.name, folder=str(path.parent), size=size, **save_kwargs)
    finally:
        plot.fig.canvas.mpl_disconnect(callback)
    assert results, "the figure was not drawn while saving"
    return results[-1]


def save_and_find_cut_off(plot, path, size):
    """Save ``plot`` at ``size`` and return what fell outside the saved image."""
    return _check_the_saved_drawing(plot, path, size, drawn_outside_the_image)


def overlapping_tick_labels(fig, renderer):
    """Pairs of neighbouring tick labels, on the same axis, that are drawn on top of each other."""
    pairs = []
    for ax in fig.axes:
        if not ax.get_visible() or not ax.axison or ax.name != "rectilinear":
            continue
        for axis, limits in ((ax.xaxis, ax.get_xlim()), (ax.yaxis, ax.get_ylim())):
            low, high = sorted(limits)
            along = 0 if axis.axis_name == "x" else 1
            shown = sorted(
                (
                    (label.get_text(), label.get_window_extent(renderer))
                    for label in axis.get_ticklabels()
                    if label.get_visible()
                    and label.get_text()
                    and low <= label.get_position()[along] <= high
                ),
                key=lambda item: item[1].x0 if along == 0 else item[1].y0,
            )
            for (first, a), (second, b) in zip(shown, shown[1:]):
                width = min(a.x1, b.x1) - max(a.x0, b.x0)
                height = min(a.y1, b.y1) - max(a.y0, b.y0)
                if width > 0.5 and height > 0.5:
                    pairs.append(f"{axis.axis_name} axis: {first!r} and {second!r}")
    return pairs


def save_and_find_overlapping_tick_labels(plot, path, size):
    """Save ``plot`` at ``size`` and return the tick labels that overlap in the saved image."""
    return _check_the_saved_drawing(plot, path, size, overlapping_tick_labels)


def _assert_valid_file(path, ext):
    data = Path(path).read_bytes()
    assert data, f"{path} is empty"
    if ext == "png":
        assert data.startswith(b"\x89PNG\r\n\x1a\n"), "not a PNG file"
    elif ext == "pdf":
        assert data.startswith(b"%PDF"), "not a PDF file"
    elif ext == "svg":
        assert b"<svg" in data[:4096], "not an SVG file"
    elif ext == "html":
        assert b"<html" in data[:4096].lower(), "not an HTML file"
        assert b"plotly" in data.lower(), "HTML has no Plotly figure"


# --------------------------------------------------------------------------- #
# Tests
# --------------------------------------------------------------------------- #
def test_every_chart_class_has_a_case():
    exported = {
        obj
        for name in plotify.__all__
        if inspect.isclass(obj := getattr(plotify, name)) and issubclass(obj, BasePlot)
    }
    defined = {
        cls for cls in _all_subclasses(BasePlot) if cls.__module__.startswith("plotify.")
    }
    missing = sorted(cls.__name__ for cls in (exported | defined) - CASES.keys())
    assert not missing, f"Add these classes to CASES in tests/test_contract.py: {missing}"


@pytest.mark.parametrize("cls,backend", _supported())
def test_renders_a_figure(cls, backend):
    plot = CASES[cls](backend)
    if backend == "seaborn":
        assert isinstance(plot.fig, matplotlib.figure.Figure)
        assert any(ax.has_data() for ax in plot.fig.axes), "nothing was drawn"
    else:
        assert isinstance(plot.fig, go.Figure)
        assert len(plot.fig.data) > 0, "figure has no traces"


@pytest.mark.parametrize("cls,backend,ext", _save_targets())
def test_saves_every_format(cls, backend, ext, tmp_path, request):
    if backend == "plotly" and ext != "html":
        request.getfixturevalue("kaleido_server")
    plot = CASES[cls](backend)
    out = plot.save_plot(f"chart.{ext}", folder=str(tmp_path))
    _assert_valid_file(out, ext)


@pytest.mark.parametrize("cls,backend", _unsupported())
def test_rejects_unsupported_backend(cls, backend):
    with pytest.raises(ValueError, match="not supported"):
        CASES[cls](backend)


@pytest.mark.parametrize("cls,backend", _supported())
def test_title_is_applied(cls, backend):
    plot = CASES[cls](backend, title="Contract title")
    if backend == "seaborn":
        titles = [ax.get_title() for ax in plot.fig.axes]
        if plot.fig._suptitle is not None:
            titles.append(plot.fig._suptitle.get_text())
        assert "Contract title" in titles
    else:
        assert plot.fig.layout.title.text == "Contract title"


@pytest.mark.parametrize("cls", _plotly_classes())
def test_plotly_draws_the_expected_traces(cls):
    assert cls in PLOTLY_TRACES, f"Add the traces {cls.__name__} draws to PLOTLY_TRACES"
    plot = CASES[cls]("plotly")
    assert dict(Counter(trace.type for trace in plot.fig.data)) == PLOTLY_TRACES[cls]


@pytest.mark.parametrize("cls,backend", _axis_label_targets())
def test_axes_are_labelled_with_column_names(cls, backend):
    expected_x, expected_y = AXIS_LABELS[cls]
    plot = CASES[cls](backend)
    if backend == "seaborn":
        ax = plot.fig.axes[0]
        x_label, y_label = ax.get_xlabel(), ax.get_ylabel()
    else:
        x_label = plot.fig.layout.xaxis.title.text
        y_label = plot.fig.layout.yaxis.title.text
    assert x_label == expected_x
    if expected_y is not None:
        assert y_label == expected_y


@pytest.mark.parametrize("cls", _seaborn_classes())
def test_opens_exactly_one_figure(cls):
    before = set(plt.get_fignums())
    plot = CASES[cls]("seaborn")
    assert set(plt.get_fignums()) - before == {plot.fig.number}


@pytest.mark.parametrize("cls", _seaborn_classes())
def test_save_leaves_no_extra_figures_open(cls, tmp_path):
    plot = CASES[cls]("seaborn")
    before = len(plt.get_fignums())
    plot.save_plot("chart.png", folder=str(tmp_path))
    assert len(plt.get_fignums()) == before


@pytest.mark.parametrize("cls,backend", _supported())
def test_png_has_the_requested_size_at_300_dpi(cls, backend, tmp_path, request):
    if backend == "plotly":
        request.getfixturevalue("kaleido_server")
    out = CASES[cls](backend).save_plot("chart.png", folder=str(tmp_path), size=(4, 3))
    with Image.open(out) as img:
        img.load()
        assert img.size == (1200, 900)
        assert img.info["dpi"] == pytest.approx((300, 300), abs=0.05)


@pytest.mark.parametrize("cls", _seaborn_classes())
def test_saved_image_is_not_blank(cls, tmp_path):
    out = CASES[cls]("seaborn").save_plot("chart.png", folder=str(tmp_path))
    with Image.open(out) as img:
        rgba = img.convert("RGBA")
    on_white = Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba)
    darkest, _ = on_white.convert("L").getextrema()
    assert darkest < 250, "the saved image is blank"


@pytest.mark.parametrize("theme_name", ["publication", "journal", "none"])
@pytest.mark.parametrize("cls", _seaborn_classes())
def test_drawing_and_saving_change_no_global_settings(cls, theme_name, tmp_path):
    """The theme styles Plotify's charts, not the user's own figures."""
    theme.set(theme_name)
    try:
        with plt.style.context("default"):
            before = mpl.rcParams.copy()
            CASES[cls]("seaborn").save_plot("chart.png", folder=str(tmp_path), dpi=30)
            changed = sorted(key for key in before if mpl.rcParams[key] != before[key])
    finally:
        theme.set("publication")
    assert changed == [], f"drawing changed global Matplotlib settings: {changed}"


@pytest.mark.parametrize("cls", _plotly_classes())
def test_plotly_charts_leave_the_default_template_alone(cls, monkeypatch):
    monkeypatch.setattr(pio.templates, "default", "plotly")
    CASES[cls]("plotly")
    assert pio.templates.default == "plotly"


@pytest.mark.parametrize("cls", _seaborn_classes())
def test_axes_use_the_theme_background(cls):
    with mpl.rc_context():
        plot = CASES[cls]("seaborn")
    background = theme.get_current().background
    for ax in plot.fig.axes:
        assert mcolors.same_color(ax.get_facecolor(), background)


LAYOUT_SIZES = {"single-column 3.5x2.6in": (3.5, 2.6), "default 10x6in": (10, 6)}


@pytest.mark.parametrize("size", LAYOUT_SIZES.values(), ids=LAYOUT_SIZES.keys())
@pytest.mark.parametrize("cls", _seaborn_classes())
def test_saved_image_fits_titles_labels_and_legends(cls, size, tmp_path):
    plot = CASES[cls]("seaborn", title="A chart title")
    assert save_and_find_cut_off(plot, tmp_path / "chart.png", size) == []


@pytest.mark.parametrize("cls", _seaborn_classes())
def test_saved_at_fixed_margins_the_plot_area_is_where_asked(cls, tmp_path):
    """Separately saved figures line up when they are saved at the same margins."""
    plot = CASES[cls]("seaborn", title="A chart title")
    size = plotify.SIZE_PRESETS["single-column"]
    margins = {side: inches + 0.1 for side, inches in plotify.shared_margins([plot], size=size).items()}
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        area, cut_off = _check_the_saved_drawing(
            plot,
            tmp_path / "chart.png",
            size,
            lambda fig, renderer: (plot_area_margins(fig), drawn_outside_the_image(fig, renderer)),
            margins=margins,
        )
    assert [str(w.message) for w in caught if "too small" in str(w.message)] == []
    assert area == pytest.approx(margins, abs=0.005)
    assert cut_off == []


@pytest.mark.parametrize("cls", _plotly_classes())
def test_plotly_saved_at_fixed_margins_the_plot_area_is_where_asked(cls, tmp_path, request, monkeypatch):
    """Separately saved Plotly figures line up when they are saved at the same margins.

    Wider margins than a chart needs can make it need more still: Plotly
    turns tick labels that no longer fit side by side, and they take more
    room below. shared_margins allows for that, so its margins hold.
    """
    request.getfixturevalue("kaleido_server")
    plot = CASES[cls]("plotly", title="A chart title")
    size = plotify.SIZE_PRESETS["single-column"]
    # Tick labels such as "-0.0012" need a wide left margin, which moves the
    # plot area of the chart under test.
    reference = LineChart(
        pd.DataFrame({"month": pd.date_range("2024-01-01", periods=6, freq="MS"), "v": np.linspace(-0.0012, -0.0001, 6)}),
        x="month", y="v", backend="plotly",
    )
    margins = plotify.shared_margins([plot, reference], size=size)
    own = plotify.shared_margins([plot], size=size)
    assert any(margins[side] > own[side] for side in margins), "the plot area should move"
    written = []
    real = go.Figure.write_image
    monkeypatch.setattr(go.Figure, "write_image", lambda fig, *a, **k: (written.append(go.Figure(fig)), real(fig, *a, **k)))
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        path = plot.save_plot("chart.png", folder=str(tmp_path), size=size, dpi=100, margins=margins)
    assert [str(w.message) for w in caught if "too small" in str(w.message)] == []
    assert plotly_plot_area(written[0], size) == pytest.approx(margins, abs=0.011)
    assert _ink_at_the_edge(path) == 0


@pytest.mark.parametrize("cls", _seaborn_classes())
def test_draws_on_the_one_figure_plotify_lays_out(cls, monkeypatch):
    """A colorbar can only be laid out if the layout is on when it is created,
    so charts must draw on the figure Plotify creates with the layout."""
    created = []
    real_figure = plt.figure

    def record(*args, **kwargs):
        created.append(real_figure(*args, **kwargs))
        return created[-1]

    monkeypatch.setattr(plt, "figure", record)
    plot = CASES[cls]("seaborn")
    assert created == [plot.fig]


@pytest.mark.parametrize("cls", _seaborn_classes())
def test_pdf_text_uses_truetype_fonts_not_type3(cls, tmp_path):
    """Journal PDF checks such as IEEE PDF eXpress reject Type 3 fonts."""
    plot = CASES[cls]("seaborn", title="A chart title")
    data = Path(plot.save_plot("chart.pdf", folder=str(tmp_path))).read_bytes()
    assert not re.search(rb"/Subtype\s*/Type3", data)
    assert re.search(rb"/Subtype\s*/(TrueType|CIDFontType2)", data)


@pytest.mark.parametrize("cls", _seaborn_classes())
def test_gridlines_sit_behind_the_data(cls):
    plot = CASES[cls]("seaborn")
    assert all(ax.get_axisbelow() is True for ax in plot.fig.axes)


@pytest.mark.parametrize("cls", _plotly_classes())
def test_plotly_pdf_text_uses_embedded_outline_fonts_not_type3(cls, tmp_path, request):
    """Journal PDF checks such as IEEE PDF eXpress reject Type 3 fonts."""
    request.getfixturevalue("kaleido_server")
    plot = CASES[cls]("plotly", title="A chart title")
    data = Path(plot.save_plot("chart.pdf", folder=str(tmp_path))).read_bytes()
    assert not re.search(rb"/Subtype\s*/Type3", data)
    assert re.search(rb"/FontFile[23]?\s", data), "no font is embedded"


@pytest.mark.parametrize("cls", _plotly_classes())
def test_plotly_text_falls_back_to_a_generic_font(cls, tmp_path, request):
    request.getfixturevalue("kaleido_server")
    svg = Path(CASES[cls]("plotly", title="A chart title").save_plot("chart.svg", folder=str(tmp_path))).read_text()
    families = set(re.findall(r"font-family:\s*([^;\"]+)", svg))
    assert families
    last = {family.split(",")[-1].strip().strip("'\"") for family in families}
    assert last <= {"serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui"}, families


NO_TRANSPARENCY_OF_THEIR_OWN = [
    BarPlot, ScatterPlot, LineChart, GroupedBarPlot, StackedBarPlot, GroupedScatter, BoxPlotByGroup,
]


@pytest.mark.parametrize("cls", NO_TRANSPARENCY_OF_THEIR_OWN, ids=lambda cls: cls.__name__)
def test_eps_saves_without_a_transparency_warning(cls, caplog, tmp_path):
    """PostScript has no transparency, so the theme's gridlines and legend boxes are solid."""
    plot = CASES[cls]("seaborn")
    with caplog.at_level(logging.WARNING, logger="matplotlib"):
        plot.save_plot("chart.eps", folder=str(tmp_path))
    assert "transparency" not in caplog.text


def _page_inches(path):
    """Page size of a saved PDF (MediaBox, in points) or SVG (width/height) in inches."""
    data = Path(path).read_bytes()
    if path.endswith(".pdf"):
        x0, y0, x1, y1 = (float(v) for v in re.search(rb"/MediaBox\s*\[([^\]]+)\]", data).group(1).split())
        return (x1 - x0) / 72, (y1 - y0) / 72
    per_inch = {"pt": 72, "px": 96, "": 96, "in": 1}
    root = data[: data.index(b">", data.index(b"<svg")) + 1].decode()
    sizes = []
    for attribute in ("width", "height"):
        value, unit = re.search(attribute + r'="([\d.]+)([a-z]*)"', root).groups()
        sizes.append(float(value) / per_inch[unit])
    return tuple(sizes)


VECTOR_TARGETS = [
    pytest.param(cls, backend, ext, id=f"{cls.__name__}-{backend}-{ext}")
    for cls in CASES
    for backend in cls.SUPPORTED_BACKENDS
    for ext in ("svg", "pdf")
]


@pytest.mark.parametrize("cls,backend,ext", VECTOR_TARGETS)
def test_vector_page_matches_size(cls, backend, ext, tmp_path, request):
    if backend == "plotly":
        request.getfixturevalue("kaleido_server")
    out = CASES[cls](backend).save_plot(f"chart.{ext}", folder=str(tmp_path), size=(4, 3))
    assert _page_inches(out) == pytest.approx((4, 3), abs=0.01)


@pytest.mark.parametrize(
    "size", [(3.5, 2.6), (7.2, 4), (10, 6)], ids=["single-column", "double-column", "default"]
)
@pytest.mark.parametrize("cls", _seaborn_classes())
def test_tick_labels_do_not_overlap(cls, size, tmp_path):
    plot = CASES[cls]("seaborn", title="A chart title")
    assert save_and_find_overlapping_tick_labels(plot, tmp_path / "chart.png", size) == []


def _ink_at_the_edge(path, border=2):
    """Dark pixels within ``border`` pixels of the image edge, where text would be cut off."""
    with Image.open(path) as img:
        grey = np.asarray(img.convert("L"), dtype=float)
    strips = (grey[:border], grey[-border:], grey[:, :border], grey[:, -border:])
    return int(sum((strip < 200).sum() for strip in strips))


PLOTLY_EDGE_CASES = [
    pytest.param(cls, theme_name, size, id=f"{cls.__name__}-{theme_name}-{label}")
    for cls in CASES
    if "plotly" in cls.SUPPORTED_BACKENDS
    for theme_name, size, label in (
        ("publication", (3.5, 2.625), "single-column"),
        ("publication", (10, 6), "default"),
        ("journal", (3.5, 2.625), "single-column"),
    )
]


@pytest.mark.parametrize("cls,theme_name,size", PLOTLY_EDGE_CASES)
def test_plotly_text_is_not_cut_off_at_the_edge(cls, theme_name, size, tmp_path, request):
    request.getfixturevalue("kaleido_server")
    theme.set(theme_name)
    try:
        plot = CASES[cls]("plotly", title="A chart title")
    finally:
        theme.set("publication")
    out = plot.save_plot("chart.png", folder=str(tmp_path), size=size, dpi=100)
    assert _ink_at_the_edge(out) == 0


def _plotly_plot_area_share(svg, size):
    """Share of the figure taken by the largest cartesian plot area in a Plotly SVG."""
    areas = re.findall(
        r'<clipPath id="clip[^"]*?xy\d*plot"[^>]*><rect[^>]*width="([\d.]+)" height="([\d.]+)"', svg
    )
    width, height = max((float(w), float(h)) for w, h in areas)
    return width * height / (size[0] * 96 * size[1] * 96)


CARTESIAN_PLOTLY = [
    pytest.param(cls, id=cls.__name__)
    for cls in (BarPlot, Boxplot, LineChart, ScatterPlot, GroupedBarPlot, StackedAreaChart, DensityPlot)
]


@pytest.mark.parametrize("cls", CARTESIAN_PLOTLY)
def test_plotly_charts_fill_a_single_column_figure(cls, tmp_path, request):
    """Plotly's default margins (80-100 px) left 15-19% of a 3.5 in figure for the data."""
    request.getfixturevalue("kaleido_server")
    size = (3.5, 2.625)
    svg = Path(CASES[cls]("plotly", title="A chart title").save_plot("chart.svg", folder=str(tmp_path), size=size)).read_text()
    assert _plotly_plot_area_share(svg, size) > 0.35
