"""Contract tests: every chart class must render and save on every backend it supports.

Each chart class has one entry in ``CASES`` that builds it from minimal valid
inputs for a given backend. The tests below run every case on every supported
backend and file format. ``test_every_chart_class_has_a_case`` fails when a
chart class has no entry, so a new chart cannot skip this coverage.
"""

import inspect
from pathlib import Path

import matplotlib.figure
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pytest

import plotify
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


def _choropleth(backend):
    if backend == "seaborn":
        gpd = pytest.importorskip("geopandas")
        from shapely.geometry import box

        regions = gpd.GeoDataFrame(
            {"value": [1.0, 2.5, 1.7]},
            geometry=[box(i, 0, i + 1, 1) for i in range(3)],
        )
        return ChoroplethMap(regions, value="value", backend=backend)
    countries = pd.DataFrame(
        {"country": ["France", "Germany", "Spain"], "value": [1.0, 2.5, 1.7]}
    )
    return ChoroplethMap(
        countries,
        value="value",
        locations="country",
        locationmode="country names",
        backend=backend,
    )


# --------------------------------------------------------------------------- #
# The registry: one factory per chart class, taking the backend name.
# --------------------------------------------------------------------------- #
CASES = {
    # Numerical
    Boxplot: lambda b: Boxplot(_mixed(), x="cat", y="val", backend=b),
    DensityPlot: lambda b: DensityPlot(_mixed(), x="val", backend=b),
    Violinplot: lambda b: Violinplot(_mixed(), x="cat", y="val", backend=b),
    ScatterPlot: lambda b: ScatterPlot(_mixed(), x="val", y="val2", backend=b),
    ConnectedScatterPlot: lambda b: ConnectedScatterPlot(
        _mixed(), x="val", y="val2", backend=b
    ),
    # Categoric
    BarPlot: lambda b: BarPlot(_category_values(), x="cat", y="val", backend=b),
    LollipopChart: lambda b: LollipopChart(
        _category_values(), x="cat", y="val", backend=b
    ),
    RadarChart: lambda b: RadarChart(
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
    ),
    ParallelCoordinates: lambda b: ParallelCoordinates(
        _numeric_with_class(), class_column="class", backend=b
    ),
    WordCloudPlot: lambda b: WordCloudPlot(
        text="plotify plots data plotify charts data plotify", backend=b
    ),
    PieChart: lambda b: PieChart(
        _category_values(), names="cat", values="val", backend=b
    ),
    DoughnutChart: lambda b: DoughnutChart(
        _category_values(), names="cat", values="val", backend=b
    ),
    Treemap: lambda b: Treemap(
        _category_values(), labels="cat", values="val", backend=b
    ),
    CircularPacking: lambda b: CircularPacking(
        _category_values(), labels="cat", values="val", backend=b
    ),
    SunburstDiagram: lambda b: SunburstDiagram(
        _hierarchy(), path=["level1", "level2"], values="val", backend=b
    ),
    VennDiagram: lambda b: VennDiagram(sets=[{1, 2, 3}, {2, 3, 4}], backend=b),
    Dendrogram: lambda b: Dendrogram(
        _numeric_with_class()[list("wxyz")],
        labels=[f"row{i}" for i in range(8)],
        backend=b,
    ),
    # Num & Cat
    GroupedBarPlot: lambda b: GroupedBarPlot(
        _grouped(), x="region", y="sales", hue="product", backend=b
    ),
    StackedBarPlot: lambda b: StackedBarPlot(
        _grouped(), x="region", y="sales", hue="product", backend=b
    ),
    GroupedScatter: lambda b: GroupedScatter(
        _mixed(), x="val", y="val2", hue="cat", backend=b
    ),
    BoxPlotByGroup: lambda b: BoxPlotByGroup(
        _grouped(), x="region", y="sales", hue="product", backend=b
    ),
    # Time series
    LineChart: lambda b: LineChart(
        _timeseries(), x="date", y="value", hue="group", backend=b
    ),
    AreaChart: lambda b: AreaChart(
        _timeseries().query("group == 'A'"), x="date", y="value", backend=b
    ),
    StackedAreaChart: lambda b: StackedAreaChart(
        _timeseries(), x="date", y="value", hue="group", backend=b
    ),
    StreamGraph: lambda b: StreamGraph(
        _timeseries(), x="date", y="value", hue="group", backend=b
    ),
    # Network
    NetworkDiagram: lambda b: NetworkDiagram(
        edges=[("A", "B"), ("A", "C"), ("B", "C"), ("C", "D")],
        layout="circular",
        backend=b,
    ),
    ChordDiagram: lambda b: ChordDiagram(
        matrix=[[0, 5, 3], [5, 0, 4], [3, 4, 0]], labels=["A", "B", "C"], backend=b
    ),
    SankeyDiagram: lambda b: SankeyDiagram(
        source=[0, 1, 0, 2],
        target=[2, 3, 3, 4],
        value=[8, 4, 2, 8],
        labels=["A1", "A2", "B1", "B2", "C1"],
        backend=b,
    ),
    ArcDiagram: lambda b: ArcDiagram(
        edges=[("A", "B"), ("A", "C"), ("B", "D")],
        node_order=["A", "B", "C", "D"],
        backend=b,
    ),
    HierarchicalEdgeBundling: lambda b: HierarchicalEdgeBundling(
        leaves=list("ABCDEF"),
        connections=[("A", "D"), ("B", "E"), ("C", "F")],
        backend=b,
    ),
    # Maps
    ChoroplethMap: _choropleth,
    BubbleMap: lambda b: BubbleMap(
        _cities(), lat="lat", lon="lon", size="pop", backend=b
    ),
    HexbinMap: lambda b: HexbinMap(_point_cloud(), lat="lat", lon="lon", backend=b),
    Cartogram: lambda b: Cartogram(
        _cities(), label="city", lon="lon", lat="lat", value="pop", max_radius=2, backend=b
    ),
    ConnectionMap: lambda b: ConnectionMap(
        starts=[(2.35, 48.86), (-0.13, 51.51)],
        ends=[(-3.70, 40.42), (12.50, 41.90)],
        backend=b,
    ),
}


# --------------------------------------------------------------------------- #
# Parameter lists
# --------------------------------------------------------------------------- #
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
