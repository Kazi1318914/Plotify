"""
Plotify
=======

A dual-backend (Seaborn/Matplotlib + Plotly) plotting package.

Top-level convenience imports re-export the plot classes from each
subpackage. For larger applications, prefer importing from the relevant
subpackage directly (e.g. ``from plotify.network import SankeyDiagram``).
"""

__version__ = "0.6.0"

# Smart picker + theme layer — the headline features.
from plotify import theme
from plotify.auto import Suggestion, auto, suggest
from plotify.base import SIZE_PRESETS, shared_margins

from plotify.categorical import (
    BarPlot,
    CircularPacking,
    Dendrogram,
    DoughnutChart,
    LollipopChart,
    ParallelCoordinates,
    PieChart,
    RadarChart,
    SpiderChart,
    SunburstDiagram,
    Treemap,
    VennDiagram,
    WordCloudPlot,
)
from plotify.maps import (
    BubbleMap,
    Cartogram,
    ChoroplethMap,
    ConnectionMap,
    HexbinMap,
)
from plotify.network import (
    ArcDiagram,
    ChordDiagram,
    HierarchicalEdgeBundling,
    NetworkDiagram,
    SankeyDiagram,
)
from plotify.num_cat import (
    BoxPlotByGroup,
    GroupedBarPlot,
    GroupedScatter,
    StackedBarPlot,
)
from plotify.numerical import (
    Boxplot,
    ConnectedScatterPlot,
    DensityPlot,
    ScatterPlot,
    Violinplot,
)
from plotify.timeseries import (
    AreaChart,
    LineChart,
    StackedAreaChart,
    StreamGraph,
)

__all__ = [
    "__version__",
    # smart picker + theme
    "Suggestion",
    "auto",
    "suggest",
    "theme",
    # journal figure sizes, and margins that line figures up
    "SIZE_PRESETS",
    "shared_margins",
    # numerical
    "Boxplot",
    "ConnectedScatterPlot",
    "DensityPlot",
    "ScatterPlot",
    "Violinplot",
    # categorical
    "BarPlot",
    "CircularPacking",
    "Dendrogram",
    "DoughnutChart",
    "LollipopChart",
    "ParallelCoordinates",
    "PieChart",
    "RadarChart",
    "SpiderChart",
    "SunburstDiagram",
    "Treemap",
    "VennDiagram",
    "WordCloudPlot",
    # num_cat
    "BoxPlotByGroup",
    "GroupedBarPlot",
    "GroupedScatter",
    "StackedBarPlot",
    # timeseries
    "AreaChart",
    "LineChart",
    "StackedAreaChart",
    "StreamGraph",
    # network
    "ArcDiagram",
    "ChordDiagram",
    "HierarchicalEdgeBundling",
    "NetworkDiagram",
    "SankeyDiagram",
    # maps
    "BubbleMap",
    "Cartogram",
    "ChoroplethMap",
    "ConnectionMap",
    "HexbinMap",
]
