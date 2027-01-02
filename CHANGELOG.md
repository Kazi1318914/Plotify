# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

While the package is on `0.x` the API may change between minor releases.

## [Unreleased]

### Added
- `save_plot(..., margins={...})` puts the plot area at fixed margins, in
  inches, so separately saved figures have their axes in the same place and
  line up when stacked in a paper. Each figure used to get the margins its own
  labels needed: at single-column size under the journal theme, y-axes with
  `70` and `0.004` tick labels were 0.15 in apart. A margin too small for the
  labels is widened so nothing is cut off, with a warning. On Plotly, where
  y-axes with those labels were 0.13 in apart, the plot area is the part
  inside Plotly's margins, and Plotly's automargin does the widening.
- `plotify.shared_margins(charts, size=...)` measures margins that fit every
  chart in a list, on either backend, to pass to `save_plot(margins=...)`.
- `Theme(font_files=[...])` gives a theme fonts that aren't installed, such as
  a paper's body font from a LaTeX template: font files (`.ttf`, `.otf`,
  `.ttc`) or folders of them. `theme.set()` loads them into Matplotlib for the
  session, and PDFs embed them, never as Type 3. If `font_family` isn't a
  font in the files, `set()` raises and lists the fonts in them. Plotly charts can
  only use installed fonts, and warn once when their font comes from
  `font_files`.
- `Theme(convert_cff=True)` loads a TrueType copy of each font in
  `font_files` with CFF outlines (most `.otf` fonts from TeX), made once and
  kept in Matplotlib's cache folder. Matplotlib embeds CFF fonts in PDF and
  EPS files labelled as TrueType: Ghostscript can't read such EPS files
  (`/invalidfont`), and in PDFs, which the standard doesn't allow, Poppler's
  `pdffonts` reports "Mismatch between font type and embedded font file".
  With the copy, both hold TrueType outlines. A copy whose family name
  holds a name the font's license reserves (SIL Open Font License) gets a
  family name without it. fontTools (4.22 or later, which Matplotlib already
  needs) is now a direct dependency.

### Changed
- A font in `font_files` takes the place of any font Matplotlib already has
  with the same name and style, such as an installed copy of it. The
  installed one used to win.
- `theme.set()` warns when Matplotlib can't find the theme's font. Charts
  then use Matplotlib's default font, and Matplotlib logged a "findfont: Font
  family not found" warning for each piece of text (325 for one line chart).

### Fixed
- The `save_plot` docstring said `fig.set_layout_engine("none")` lets you
  place the axes yourself, but Matplotlib then ignores `fig.subplots_adjust`.
  It now says to use `ax.set_position`.
- `theme.set()` with an unknown theme name changed the `override` setting
  before raising. A `set()` that raises now changes nothing.
- Plotly charts at a journal column's size:
  - `NetworkDiagram`: the label above the top node was cut in half. Node
    labels may now reach past the plot area, and the margins make room for
    them.
  - `RadarChart`: the radial tick labels ran together, or Plotly turned them
    sideways. The radial axis now has at most five ticks (0 2 4 6 8 instead
    of 0 to 8).
  - `RadarChart`: under the journal theme, the legend covered the category
    at the bottom. The room for the legend row now allows for its symbols.
  - `ParallelCoordinates`: the values at the ends of neighbouring axes ran
    together (`−1.8417−0.9916`). Each axis now starts and ends on round
    numbers around its data, such as `−2` and `0.5`.

## [0.6.0] - 2026-12-25

Themes style Plotify's charts only, and settings you change yourself win over
the theme inside them.

Upgrading from 0.5.x:
- Figures you make yourself with Matplotlib or Plotly no longer pick up
  Plotify's style after a Plotify chart. Call `theme.apply_globally()` to give
  them the theme.
- Settings you changed yourself now win inside Plotify charts:
  `sns.set_theme()`, style sheets, `plt.rcParams`, an `rc_context`, a
  `matplotlibrc` file and Plotly's default template. For the theme to win, as
  before, use `theme.set("publication", override=True)`.
- Plotify needs Matplotlib 3.7.1 or later.

### Added
- `theme.apply_globally()` gives figures you make yourself, with Matplotlib or
  Plotly, the current theme, as every chart used to do to them.
- `theme.set(..., override=True)` lets the theme win over settings you changed
  yourself, such as `sns.set_theme()`, inside Plotify charts, as it did before.
  Your own figures still keep their look.

### Changed
- Themes no longer change Matplotlib's global settings or Plotly's default
  template. Plotify charts still get the theme, but figures you make yourself
  keep Matplotlib's and Plotly's own look. Before, the first Plotify chart
  restyled every figure that came after it: the publication theme changed 17
  of Matplotlib's settings, and Plotly's default template.
- Settings you change yourself now win over the theme inside Plotify charts,
  and the theme fills in the rest. On Matplotlib that's `plt.rcParams[...]`, a
  style sheet (`plt.style.use`), an `rc_context` or a `matplotlibrc` file; on
  Plotly, `plotly.io.templates.default`, which goes over the theme's template.
  Before, the theme overwrote them at every chart: a title size set to 20 came
  out at the theme's 14 pt.
- Axes you pass as `ax=` get the theme's spines, gridlines, background and
  text sizes, as charts on their own figure do. Before, axes made before the
  first Plotify chart didn't get the theme at all.
- Plotify needs Matplotlib 3.7.1 or later, up from 3.7. Matplotlib 3.7.0
  ignores the axis label size on new axes, so axis labels came out at the text
  size instead of the theme's: 10 pt instead of 11 pt under the publication
  theme.

## [0.5.0] - 2026-12-21

A journal theme with text sized for a single column, and Plotly charts that
fill the figure at journal sizes.

Upgrading from 0.4.x:
- Plotly charts have smaller margins, so the plot area is larger, and their
  text follows the theme's sizes in points. Under the publication theme,
  Plotly text is about 40% larger than before.
- Plotly radar charts show their legend below the chart instead of beside it.
- `ScatterPlot(style="lm")` with several series in `plots=` now raises
  `ValueError` on the Seaborn/Matplotlib backend. Use `style="reg"` to draw
  several series with regression lines on one plot.

### Added
- `theme.set("journal")`, a theme with text sized for a journal column: 9 pt
  titles, 8 pt axis labels and other text, and 7 pt tick labels and legends.
  Use it with `save_plot(size="single-column")`.
- `Theme(legend_size=..., text_size=...)` set the size of legend text and of
  any other text, such as pie percentages, in points. Themes that leave them
  out keep Matplotlib's own sizes, so the publication theme looks as before.

### Changed
- Plotly charts use small margins that Plotly widens only as far as titles,
  axis labels and legends need, instead of its fixed 80–100 px margins. At
  `size="single-column"` a bar or scatter chart's plot area grew from about
  19% of the figure to about 60%; at 10×6 in, from about 64% to 87%.
  Parallel coordinates, Sankey and radar charts, whose labels Plotly doesn't
  make room for, get margins sized from the theme's text and, for radar
  charts, from the category names on each side.
- Plotly radar charts show their legend in a row below the chart instead of
  beside it, where it covered category labels and left little room for the
  circle in a narrow figure.
- Plotly charts now take the theme's text sizes in points, as Matplotlib does,
  so text is the same size on both backends. Under the publication theme,
  Plotly text is about 40% larger than before (axis titles 15 px instead of
  11 px, the 11 pt label size), and tick labels, legends and titles follow the
  theme's own sizes.

### Fixed
- `ScatterPlot(style="lm")` with several series in `plots=` drew each series as
  a figure of its own, kept only the last one as `plot.fig`, and left the
  others open. On the Seaborn/Matplotlib backend it now raises a `ValueError`
  that points to `style="reg"`, which draws several series with regression
  lines on one plot. The Plotly backend already drew them all and is
  unchanged.
- A faceted `ScatterPlot(style="lm", col=...)` or `row=...` with a title no
  longer replaces the last panel's label with the title. The title goes above
  all panels, and each panel keeps its own label.

## [0.4.0] - 2026-12-18

Journal sizes for `save_plot` (`size="single-column"` and `"double-column"`),
and tick labels that stay readable at those sizes.

Upgrading from 0.3.x:
- Date axes on the Seaborn/Matplotlib backend show short labels ("2024, Mar,
  May") instead of "2024-01, 2024-03".
- Category labels that don't fit side by side, such as long bar names, are now
  drawn vertically.
- Plotly SVG and PDF files are about 4% smaller than before, now exactly
  `size`.
- An invalid `size` now raises `ValueError`.

### Fixed
- An invalid `size` in `save_plot`, such as `(0, 3)`, a negative number or
  text, now raises a clear `ValueError` before anything is written.
- Plotly images whose `size` isn't a whole number of layout pixels, such as a
  height of 2.625 in, are no longer a pixel or two too small.
- Tick labels no longer run into each other when a chart is drawn or saved at a
  small size. At 3.5×2.6 in, a single journal column, the dates of `LineChart`,
  `AreaChart`, `StackedAreaChart` and `StreamGraph` and the leaf names of
  `Dendrogram` overlapped.
- Plotly SVG and PDF files are now exactly `size`. They came out 4% larger
  (10.42×6.25 in for `size=(10, 6)`), because Plotify lays Plotly charts out at
  100 pixels per inch and browsers print at 96. The page is now scaled to fit;
  the chart looks the same, and it matches the PNG of the same `size`.

### Added
- Journal sizes for `save_plot`: `size="single-column"` (3.5×2.625 in) and
  `size="double-column"` (7.2×3.6 in). For a preset width with your own height,
  give both, such as `size=("double-column", 3)`. The sizes are also available
  as `plotify.SIZE_PRESETS`, for your own multi-panel figures.

### Changed
- Date axes on the Seaborn/Matplotlib backend show short labels, such as
  "2024, Mar, May", instead of "2024-01, 2024-03" (Matplotlib's
  `ConciseDateFormatter`). With `theme.set("none")` they keep Matplotlib's own.
- Category labels, such as bar names or dendrogram leaves, are turned vertical
  when they don't fit side by side, and stay horizontal when they do. This is
  checked again at every `save_plot` size. Labels you rotate yourself are left
  as they are.

## [0.3.0] - 2026-12-06

Saved figures are now ready for journals: titles and labels fit at any size,
PNG and JPEG files are 300 dpi, and PDF text uses TrueType fonts.

Upgrading from 0.2.x:
- PNG and JPEG files are now 300 dpi by default, nine times as many pixels as
  before. Pass `dpi=100` to `save_plot` for the old resolution.
- Plotify's figures now use Matplotlib's constrained layout, so
  `plot.fig.subplots_adjust()` no longer moves their axes. Call
  `plot.fig.set_layout_engine("none")` first to place the axes yourself.

### Fixed
- Plotly charts now use a sans-serif font. The Plotly theme asked for
  "DejaVu Sans", which browsers such as Chrome (used to save images) usually
  don't have, so text fell back to a serif font such as Times. The theme now
  asks for "DejaVu Sans, sans-serif".
- Gridlines are drawn behind bars, boxes and other filled shapes instead of
  across them (Seaborn/Matplotlib).
- Saving an EPS file no longer warns that "the PostScript backend does not
  support transparency" for charts without transparency of their own.
  Gridlines are now a solid colour with the same shade as before, and legend
  boxes are opaque.
- PDF and EPS files saved with `save_plot` now embed text as TrueType (Type 42)
  fonts instead of Type 3. The text stays editable, and the files pass journal
  checks such as IEEE PDF eXpress, which reject Type 3 fonts. Matplotlib's own
  settings are only changed while the file is saved.
- Titles, axis labels, tick labels and legends are no longer cut off when a
  chart is saved at a small `size`. At 3.5×2.6 in, a single journal column, 19
  chart classes lost part of their axis labels, and `StackedBarPlot` lost its x
  label even at the default 10×6 in. Figures Plotify creates now use
  Matplotlib's constrained layout, which makes room for them at any size, both
  on screen and in saved files.
- `NetworkDiagram` titles are now visible. The graph filled the whole figure,
  so the title was drawn above the top edge.
- `ScatterPlot(style="lm")` titles are now visible, and a `hue` legend keeps its
  own space beside the plot at any size.

### Added
- `save_plot(..., dpi=300)` sets the resolution of PNG, JPEG and WebP files on
  both backends: the image is `size × dpi` pixels. SVG and PDF files keep their
  page size.

### Changed
- PNG and JPEG files are now saved at 300 dpi by default (3000×1800 pixels at
  the default 10×6 in) instead of 100 dpi, as journals usually ask for. Pass
  `dpi=100` for the old resolution. Plotly PNG and JPEG files now record their
  dpi too, so Word, LaTeX and other documents place them at `size` instead of
  much larger.
- Because Plotify's figures now have a layout engine, `plot.fig.subplots_adjust()`
  no longer moves their axes. Call `plot.fig.set_layout_engine("none")` first to
  place the axes yourself. Charts drawn into your own `ax` keep your figure's
  layout; the README example now uses `plt.subplots(..., layout="constrained")`.

## [0.2.1] - 2026-12-03

### Fixed
- Links in the README to the demo notebooks and the notebook builder now work on
  the PyPI project page. They were relative links, which only work on GitHub.

### Added
- Releases are published to PyPI from GitHub Actions with Trusted Publishing
  (`.github/workflows/publish.yml`).

## [0.2.0] - 2026-12-03

Upgrading from 0.1.0: Plotify now needs `plotly >= 6.4`, `seaborn >= 0.13.1`
and `kaleido >= 1.3`. Saving Plotly charts as PNG, SVG or PDF now uses Google
Chrome; run `plotly_get_chrome` once if it isn't installed.

### Fixed
- `ScatterPlot` no longer switches on Seaborn's "darkgrid" style. Scatter plots
  now use the Plotify theme instead of a grey background. Before, every chart
  drawn after a `ScatterPlot`, Plotify's or your own, lost its axis lines and
  tick marks, even with `theme.set("none")`.
- Drawing into your own axes with `ax=` (`Boxplot`, `DensityPlot`, `Violinplot`,
  `ScatterPlot`, `ConnectedScatterPlot`) now works fully. `plot.fig` is the
  figure that holds `ax` instead of an empty stray figure, no stray figure is
  left open, the title goes on `ax`, tick formatting applies to `ax` without
  touching your other axes, and `save_plot` saves the whole figure instead of
  a blank image. `ScatterPlot(style="lm", ax=...)` raises a clear `ValueError`,
  because `lmplot` always draws its own figure.
- Seaborn/Matplotlib tick labels no longer collapse nearby values. Years such as
  2016 and 2018 were both shown as "2K", and a narrow range such as
  1,000,000–1,010,000 showed "1M" on every tick. Numbers are now written in
  full unless the axis reaches 10,000, and each tick gets enough decimals to
  differ from its neighbours (for example 1.25M, 1.5M, 1.75M), as Plotly's
  labels already did. As a result, 1,500 now shows as "1500" instead of "1.5K".
- `HexbinMap` Plotly backend crashed on Plotly 7, which removed
  `figure_factory.create_hexbin_mapbox`. It now uses `create_hexbin_map`.
- Saving a Plotly chart as `.png`, `.svg` or `.pdf` failed on current Plotly,
  because `kaleido` was pinned to 0.2.1. Plotify now requires `kaleido >= 1.3`,
  which renders through Google Chrome (`plotly_get_chrome` installs it if missing).
- `save_plot` on the Seaborn/Matplotlib backend now saves the figure as drawn
  instead of drawing the chart again. Edits made through `plot.fig` and the
  1.2K/3.4M tick labels now appear in saved files, and `ConnectedScatterPlot`
  no longer saves a blank image.
- `save_plot` no longer switches on Matplotlib's interactive mode for the whole
  session.
- `CircularPacking`, `SunburstDiagram`, `StackedBarPlot`, `ChordDiagram`,
  `SankeyDiagram`, `ArcDiagram`, `HierarchicalEdgeBundling`, `ChoroplethMap` and
  `Cartogram` no longer leave an empty figure open, and `save_plot` now saves
  them at the requested `size` instead of the default 6.4×4.8 in.
- `ConnectedScatterPlot` now draws point markers on the Seaborn/Matplotlib
  backend, as it already did on Plotly. Pass `marker=` to choose another marker.
- Axes are now labelled with their column names in `ConnectedScatterPlot` and
  `LollipopChart` (both backends), and in `AreaChart`, `StackedAreaChart` and
  `StreamGraph` (Seaborn/Matplotlib). A horizontal `LollipopChart` labels its
  value axis and category axis to match. A `ConnectedScatterPlot` with several
  series labels an axis only when every series uses the same column for it.

### Changed
- Minimum versions raised to `plotly >= 6.4`, the first release with
  `create_hexbin_map`, and `kaleido >= 1.3`.
- Minimum seaborn version raised to 0.13.1. On 0.13.0, `Boxplot` and
  `Violinplot` crashed when no `hue` was given.
- `ChoroplethMap` docs and the maps demo notebook use ISO-3 country codes
  (`locationmode="ISO-3"`). Plotly deprecated `locationmode="country names"`.

### Added
- Contract tests (`tests/test_contract.py`) that build every chart class on every
  supported backend and save it in every supported format. They also check that
  drawing a chart changes no global Matplotlib settings beyond the theme's, and
  none at all with `theme.set("none")`.
- `plotify.theme.apply_smart_ticks(axes)`, which applies Plotify's tick labels
  to specific Matplotlib axes.
- A "Multi-panel figures" section in the README, showing `ax=`.

## [0.1.0] - 2026-05-10

### Added
- Initial public release.
- Dual-backend (Seaborn/Matplotlib + Plotly) plot classes across six categories:
  - **Numerical** — `Boxplot`, `DensityPlot`, `Violinplot`, `ScatterPlot`, `ConnectedScatterPlot`.
  - **Categoric** — `BarPlot`, `LollipopChart`, `RadarChart` (alias `SpiderChart`),
    `ParallelCoordinates`, `WordCloudPlot`, `PieChart`, `DoughnutChart`, `Treemap`,
    `CircularPacking`, `SunburstDiagram`, `VennDiagram`, `Dendrogram`.
  - **Num & Cat** — `GroupedBarPlot`, `StackedBarPlot`, `GroupedScatter`, `BoxPlotByGroup`.
  - **Time series** — `LineChart`, `AreaChart`, `StackedAreaChart`, `StreamGraph`.
  - **Network** — `NetworkDiagram`, `ChordDiagram`, `SankeyDiagram`, `ArcDiagram`,
    `HierarchicalEdgeBundling`.
  - **Maps** — `ChoroplethMap`, `BubbleMap`, `HexbinMap`, `Cartogram`, `ConnectionMap`.
- `plotify.auto()` and `plotify.suggest()` smart chart picker — infers an appropriate
  chart from inferred dataframe column kinds (numeric / datetime / categorical / boolean),
  with optional `intent=` overrides.
- `plotify.theme` system — auto-applied colourblind-safe Okabe-Ito **publication** theme on
  both backends; `theme.set("none")` to opt out, `theme.register(Theme(...))` for custom
  themes.
- Smart matplotlib tick formatting (1.2K / 3.4M / 5.6B) for numeric axes.
- 7 demo notebooks under `notebooks/` covering every chart class on both backends, with
  rendered outputs committed.
- `scripts/build_notebooks.py --execute` to regenerate the notebook suite.
- 125 pytest tests across all subpackages.

[Unreleased]: https://github.com/Kazi1318914/Plotify/compare/v0.6.0...HEAD
[0.6.0]: https://github.com/Kazi1318914/Plotify/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/Kazi1318914/Plotify/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/Kazi1318914/Plotify/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/Kazi1318914/Plotify/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/Kazi1318914/Plotify/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/Kazi1318914/Plotify/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Kazi1318914/Plotify/releases/tag/v0.1.0
