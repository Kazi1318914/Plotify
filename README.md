# Plotify

[![PyPI version](https://img.shields.io/pypi/v/plotify-charts.svg)](https://pypi.org/project/plotify-charts/)
[![Python versions](https://img.shields.io/pypi/pyversions/plotify-charts.svg)](https://pypi.org/project/plotify-charts/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Tests](https://github.com/Kazi1318914/Plotify/actions/workflows/test.yml/badge.svg)](https://github.com/Kazi1318914/Plotify/actions/workflows/test.yml)

Plotify is a Python plotting package built around two ideas:

1. **Auto-pick** — given a dataframe and column names, Plotify infers the
   right chart from the data shape and types. No need to remember which
   function to call.
2. **Publication-ready by default** — every chart ships with a
   colourblind-safe palette, smart tick formatting (2016, 12K, 3.4M),
   minimalist spines, and consistent typography on both backends.

Every plot can render on either Seaborn/Matplotlib (static images) or
Plotly (interactive HTML).

The chart catalogue and category split (Numerical, Categoric, Num & Cat,
Time series, Network, Maps) are inspired by
[data-to-viz.com](https://www.data-to-viz.com/).

## Demo notebooks

The fastest way to see what Plotify can do — runnable notebooks under
[`notebooks/`](https://github.com/Kazi1318914/Plotify/tree/main/notebooks) with every chart class rendered on both backends:

- [`00_quickstart.ipynb`](https://github.com/Kazi1318914/Plotify/blob/main/notebooks/00_quickstart.ipynb) — `auto`, `suggest`, themes
- [`01_numerical.ipynb`](https://github.com/Kazi1318914/Plotify/blob/main/notebooks/01_numerical.ipynb) — Boxplot, Density, Violin, Scatter, ConnectedScatter
- [`02_categorical.ipynb`](https://github.com/Kazi1318914/Plotify/blob/main/notebooks/02_categorical.ipynb) — all 12 categoric charts
- [`03_num_cat.ipynb`](https://github.com/Kazi1318914/Plotify/blob/main/notebooks/03_num_cat.ipynb) — GroupedBar, StackedBar, GroupedScatter, BoxPlotByGroup
- [`04_timeseries.ipynb`](https://github.com/Kazi1318914/Plotify/blob/main/notebooks/04_timeseries.ipynb) — Line, Area, StackedArea, StreamGraph
- [`05_network.ipynb`](https://github.com/Kazi1318914/Plotify/blob/main/notebooks/05_network.ipynb) — Network, Chord, Sankey, Arc, HierarchicalEdgeBundling
- [`06_maps.ipynb`](https://github.com/Kazi1318914/Plotify/blob/main/notebooks/06_maps.ipynb) — Choropleth, Bubble, Hexbin, Cartogram, Connection

Outputs are committed, so the notebooks render fully on GitHub without
running them.

## Two-line example

```python
import pandas as pd, plotify

df = pd.DataFrame({
    "date": pd.date_range("2024-01-01", periods=12, freq="MS"),
    "sales": [120, 140, 90, 200, 220, 260, 240, 310, 280, 330, 360, 410],
    "region": ["North"] * 6 + ["South"] * 6,
})

plotify.auto(df, x="date", y="sales", color="region", backend="plotly")\
       .save_plot("sales.html")
```

`plotify.auto` looks at the dtypes (datetime, numeric, low-cardinality
group), picks `LineChart`, and returns a beautifully themed figure.

## What `auto` actually picks

```python
plotify.suggest(df, x="date", y="sales", color="region")
# → [Suggestion(LineChart,        score=0.96, reason="datetime x + numeric y + low-cardinality group → multi-series line chart"),
#    Suggestion(StackedAreaChart, score=0.72, reason="stacked area variant for compositional time series")]
```

Suggestions come ranked, each with a one-line reason — useful for
debugging or for showing the user *why* a chart was picked.

You can also pass an `intent` to override the rules:

```python
plotify.auto(df, x="region", y="sales", intent="distribution")
# → Violinplot
```

## Themes

`plotify.theme` controls the look of every chart on both backends.

```python
import plotify

plotify.theme.get_current().name      # "publication" — applied automatically
plotify.theme.set("journal")          # 9 pt titles, 8 pt labels, 7 pt ticks and legends
plotify.theme.set("none")             # opt out, use library defaults
plotify.theme.register(plotify.theme.Theme(name="brand", palette=("#FF1493", "#00CED1")))
plotify.theme.set("brand")
```

For a journal figure, switch to the `"journal"` theme before drawing, then save
at a journal size. Its text matches a journal's captions at that size:

```python
from plotify import LineChart

plotify.theme.set("journal")
LineChart(df, x="date", y="sales", hue="region").save_plot("fig1.pdf", size="single-column")
```

To set the charts in your paper's font when it isn't installed, for example
one that came with a LaTeX template, give the theme the font's files:

```python
import dataclasses

acm = dataclasses.replace(
    plotify.theme.JOURNAL,
    name="acm",
    font_family="Libertinus Serif",
    font_files=["fonts/libertinus"],   # font files, or folders of them
    convert_cff=True,                  # for .otf fonts; see below
)
plotify.theme.set(acm)
```

`theme.set` loads the files into Matplotlib for the session, and PDFs embed
the font, never as Type 3. If `font_family` isn't a font in the files, `set` raises
and lists the fonts it found. If Matplotlib can't find a theme's font and there
are no `font_files`, `set` warns. Plotly charts draw their text in a browser,
which only has installed fonts, so they warn when their font comes from
`font_files`.

Most `.otf` fonts from TeX, Libertinus among them, have CFF (PostScript)
outlines. Matplotlib puts those in PDF and EPS files labelled as TrueType.
EPS files with them can't be read: Ghostscript stops with `/invalidfont`.
PDF viewers draw them, but the PDF standard doesn't allow it, and Poppler's
`pdffonts` reports "Mismatch between font type and embedded font file".
With `convert_cff=True`, `set` loads a TrueType copy of each of those fonts
instead, made once and kept in Matplotlib's cache folder, so the files hold
what they say. Text looks the same in PDFs, and in PNGs it is as wide as with
the original font to within a pixel.
If the font's license reserves a name its family holds, as the SIL Open Font
License allows, the copy gets a family name without it; `font_family` still
names the original.

The theme styles Plotify's charts only. Figures you make yourself with
Matplotlib or Plotly keep their own look, and settings you change yourself win
over the theme inside Plotify charts too. The theme fills in the rest:

```python
import matplotlib.pyplot as plt

plt.rcParams["axes.titlesize"] = 20   # also a style sheet, an rc_context or matplotlibrc
LineChart(df, x="date", y="sales", title="Sales")   # 20 pt title, the theme's labels and grid
```

On Plotly, a default template you chose (`plotly.io.templates.default`) goes
over the theme's in the same way. A setting changed to Matplotlib's own default
value, such as `axes.spines.top = True`, can't be told apart from an unchanged
one, so the theme's value is used; change the chart through `plot.fig` instead.

To let the theme win over your settings instead, for example after
`sns.set_theme()`, set it with `override=True`. Your own figures still keep
their look:

```python
plotify.theme.set("publication", override=True)
```

To give your own figures the theme as well, call `plotify.theme.apply_globally()`.

## Package structure

```
plotify/
├── base.py              # BasePlot — backend dispatch + save
├── numerical/           # Boxplot, DensityPlot, Violinplot, ScatterPlot, ConnectedScatterPlot
├── categorical/         # BarPlot, PieChart, Treemap, Sunburst, Venn, Dendrogram, etc. (12)
├── num_cat/             # GroupedBarPlot, StackedBarPlot, GroupedScatter, BoxPlotByGroup
├── timeseries/          # LineChart, AreaChart, StackedAreaChart, StreamGraph
├── network/             # NetworkDiagram, ChordDiagram, SankeyDiagram, ArcDiagram, HierarchicalEdgeBundling
└── maps/                # ChoroplethMap, BubbleMap, HexbinMap, Cartogram, ConnectionMap
```

## Installation

```bash
pip install plotify-charts          # PyPI distribution name
pip install plotify-charts[maps]    # adds geopandas for ChoroplethMap's seaborn path
pip install plotify-charts[full]    # all optional extras
```

The Python import name is `plotify` regardless of which install variant
you pick:

```python
import plotify
```

Saving a Plotly chart as `.png`, `.svg` or `.pdf` uses Kaleido, which renders
through Google Chrome. If Chrome isn't installed, run this once:

```bash
plotly_get_chrome
```

Saving as `.html`, and every Seaborn/Matplotlib format, works without Chrome.

If you've cloned the repo for development, install with Poetry instead:

```bash
poetry install --with dev --extras full
```

## Usage

```python
import pandas as pd
from plotify.numerical import Boxplot
from plotify.categorical import BarPlot, PieChart
from plotify.timeseries import LineChart
from plotify.network import SankeyDiagram

df = pd.DataFrame({"cat": list("AAABBB"), "val": [1, 2, 3, 4, 5, 6]})

# Seaborn/Matplotlib backend → static image.
Boxplot(df, x="cat", y="val", backend="seaborn").save_plot("box.png")

# Size is in inches, or a journal size: "single-column" (3.5 in wide) or
# "double-column" (7.2 in), optionally with your own height in inches.
# PNG and JPEG files are 300 dpi unless you pass dpi=.
Boxplot(df, x="cat", y="val").save_plot("box_column.pdf", size="single-column")
Boxplot(df, x="cat", y="val").save_plot("box_wide.png", size=("double-column", 3), dpi=600)

# Plotly backend → interactive HTML (or static image via kaleido).
BarPlot(df, x="cat", y="val", backend="plotly").save_plot("bar.html")
PieChart(df, names="cat", values="val", backend="plotly").save_plot("pie.html")

# Sankey flow with explicit source/target/value lists.
SankeyDiagram(
    source=[0, 1, 0],
    target=[2, 2, 3],
    value=[8, 4, 2],
    labels=["A", "B", "C", "D"],
    backend="plotly",
).save_plot("sankey.html")
```

Every plot class accepts `backend="seaborn"` (default) or `backend="plotly"`.
A few classes only support one backend — `WordCloudPlot`, `VennDiagram`,
`CircularPacking`, `StreamGraph`, `ChordDiagram`, `ArcDiagram`,
`HierarchicalEdgeBundling`, and `Cartogram` are Seaborn-only because Plotly
has no native equivalent. Requesting an unsupported backend raises a
`ValueError` at construction time.

### Multi-panel figures

`Boxplot`, `DensityPlot`, `Violinplot`, `ScatterPlot` and `ConnectedScatterPlot`
can draw into Matplotlib axes you provide with `ax=`, so several charts can
share one figure. `save_plot` then saves the whole figure. Plotify lays out the
figures it creates so titles and labels always fit; for your own figure, pass
`layout="constrained"` to get the same:

```python
import matplotlib.pyplot as plt
from plotify.numerical import Boxplot, ScatterPlot

fig, (left, right) = plt.subplots(1, 2, layout="constrained")
Boxplot(df, x="cat", y="val", ax=left, title="(a)")
ScatterPlot(df, x="val", y="val", ax=right, title="(b)").save_plot("figure.pdf", size=("double-column", 3))
```

### Figures that line up

Each figure gets the margins its own labels need, so two figures saved at the
same size can still have their axes in different places: tick labels like
`0.004` need a wider left margin than `70`. To stack separate figures in a
paper with their axes lined up, save them with the same `margins`, in inches.
`plotify.shared_margins` measures margins that fit all of them:

```python
import plotify
from plotify import LineChart

accuracy = LineChart(df, x="month", y="accuracy", title="(a)")
error = LineChart(df, x="month", y="error_rate", title="(b)")

margins = plotify.shared_margins([accuracy, error], size="single-column")
# {'left': 0.79, 'right': 0.05, 'bottom': 0.53, 'top': 0.37}
accuracy.save_plot("accuracy.pdf", size="single-column", margins=margins)
error.save_plot("error.pdf", size="single-column", margins=margins)
```

You can also give the margins yourself, such as `margins={"left": 0.8}` to
line up only the y-axes; sides you leave out are sized to fit as usual. The
same margins work for figures you make later. If a margin is too small for a
chart's labels, Plotify widens it so nothing is cut off, and warns. Margins
work on both backends; on Plotly, the plot area is the part inside Plotly's
margins.

## Chart catalogue (all implemented)

| Category | Classes |
|---|---|
| Numerical | `Boxplot`, `DensityPlot`, `Violinplot`, `ScatterPlot`, `ConnectedScatterPlot` |
| Categoric | `BarPlot`, `LollipopChart`, `RadarChart`, `ParallelCoordinates`, `WordCloudPlot`, `PieChart`, `DoughnutChart`, `Treemap`, `CircularPacking`, `SunburstDiagram`, `VennDiagram`, `Dendrogram` |
| Num & Cat | `GroupedBarPlot`, `StackedBarPlot`, `GroupedScatter`, `BoxPlotByGroup` |
| Time series | `LineChart`, `AreaChart`, `StackedAreaChart`, `StreamGraph` |
| Network | `NetworkDiagram`, `ChordDiagram`, `SankeyDiagram`, `ArcDiagram`, `HierarchicalEdgeBundling` |
| Maps | `ChoroplethMap`, `BubbleMap`, `HexbinMap`, `Cartogram`, `ConnectionMap` |

## Development

Run the test suite:

```bash
poetry run pytest
```

The notebooks under [`notebooks/`](https://github.com/Kazi1318914/Plotify/tree/main/notebooks) are **generated** from
[`scripts/build_notebooks.py`](https://github.com/Kazi1318914/Plotify/blob/main/scripts/build_notebooks.py) — please don't
hand-edit them. After changing an API or a chart class, install the
notebook tools once, then rebuild and re-execute in a single step:

```bash
poetry install --with dev,notebooks --extras full
poetry run python scripts/build_notebooks.py --execute
```

The `--execute` flag runs each notebook via `jupyter nbconvert` so the
rendered outputs are embedded in the committed `.ipynb` files. The script
sets `PYTHONPATH` to the repo root automatically, so it works without
pip-installing the package.

