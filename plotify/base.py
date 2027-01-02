"""
plotify.base
============

Base class that every Plotify plot inherits from.

The class provides:

* A **dual backend** dispatch — every concrete plot class ships two render
  implementations, ``_plot_seaborn`` (Matplotlib / Seaborn) and
  ``_plot_plotly`` (Plotly). The backend is chosen at construction time.
* A common ``save_plot`` helper that knows how to write both matplotlib
  figures (``.png`` / ``.svg`` / ``.pdf`` via ``matplotlib.figure.Figure``)
  and Plotly figures (static via ``kaleido`` or interactive ``.html``).
* A consistent lifecycle that preserves the "plot on instantiation" behaviour
  of the original :mod:`numerical` module, so user code such as
  ``Boxplot(df, x="cat", y="val")`` continues to render immediately.

A subclass only needs to implement :py:meth:`_plot_seaborn` and
:py:meth:`_plot_plotly` (either one may raise :class:`NotImplementedError` if
that backend has no sensible equivalent — e.g. Venn diagrams in Plotly).
"""

import math
import numbers
import os
import re
import warnings
import weakref
import zlib
from collections.abc import Mapping
from contextlib import contextmanager

import matplotlib as mpl
import matplotlib.pyplot as plt
import plotly.graph_objects as go
from matplotlib.category import StrCategoryLocator
from matplotlib.layout_engine import ConstrainedLayoutEngine, PlaceHolderLayoutEngine
from matplotlib.ticker import FixedLocator

# Plotly lays figures out in pixels; Plotify converts inches at this rate.
_PLOTLY_PX_PER_INCH = 100
# Browsers, and so kaleido's PDF and SVG pages, use 96 CSS pixels per inch.
_CSS_PX_PER_INCH = 96
# TrueType (Type 42) fonts keep text in PDF and EPS files editable, and pass
# journal checks such as IEEE PDF eXpress, which reject Type 3 fonts.
_SAVE_RC = {"pdf.fonttype": 42, "ps.fonttype": 42}
_RASTER_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")
# x axes whose tick labels Plotify turned vertical because they overlapped.
_TURNED_VERTICAL = weakref.WeakSet()

# Figure sizes in inches for journals: the usual width of one and of two text
# columns. A single-column figure is 3/4 as tall as it is wide (Matplotlib's
# default shape); a double-column figure, which usually holds panels side by
# side, is half as tall as it is wide.
SIZE_PRESETS = {
    "single-column": (3.5, 2.625),
    "double-column": (7.2, 3.6),
}

# Sides of the figure whose margin ``save_plot(margins=...)`` can fix.
_MARGIN_SIDES = ("left", "right", "bottom", "top")
# A plot area this close, in inches, to the margins asked for is there.
_MARGIN_TOLERANCE = 0.001
# Layout passes to move the plot area to the margins asked for. The first
# pass usually gets there; tick labels that change with the plot's width can
# take another.
_MARGIN_PASSES = 5
# Raster text is snapped to whole pixels, so its width changes a little with
# the dpi: one test chart's tick labels are 0.03 in wider at 150 dpi than at
# 100. shared_margins measures at these common dpis; the edge padding absorbs
# the differences at others and in vector formats.
_MEASURED_DPIS = (72, 96, 100, 150, 200, 300, 600)
# Plotly lays figures out in whole pixels, so its margins land within one.
_PLOTLY_MARGIN_TOLERANCE = 1 / _PLOTLY_PX_PER_INCH
# Plotly's names for the sides of its margins.
_PLOTLY_SIDES = {"left": "l", "right": "r", "top": "t", "bottom": "b"}
# Colour of the transparent rectangle that shows where a Plotly plot area is.
_PROBE_COLOR = "rgba(1,2,3,0)"


class BasePlot:
    """
    Abstract base class for every Plotify plot.

    Parameters
    ----------
    backend : {"seaborn", "plotly"}, default="seaborn"
        Which rendering engine to use. ``"seaborn"`` uses Seaborn/Matplotlib
        and produces static images; ``"plotly"`` produces interactive figures.
    title : str, optional
        Optional title applied after rendering.
    ax : matplotlib.axes.Axes, optional
        Axes to draw into (Seaborn/Matplotlib backend), for classes that
        accept ``ax``. The chart's :attr:`fig` is then the figure holding
        ``ax``, and :meth:`save_plot` saves that whole figure.

    Attributes
    ----------
    SUPPORTED_BACKENDS : tuple[str, ...]
        Backends this class can render on. Subclasses may override this to
        advertise that they only support a subset (e.g. Word Cloud supports
        only ``"seaborn"``).
    _fig : matplotlib.figure.Figure | plotly.graph_objects.Figure | None
        The rendered figure, populated by :py:meth:`_render`.
    """

    # The set of backends this *class* can render on. Subclasses with
    # single-backend support should override this so the base validator
    # raises a clear message (rather than letting the render method fail).
    SUPPORTED_BACKENDS = ("seaborn", "plotly")

    def __init__(self, backend="seaborn", title=None, ax=None):
        """
        Initialise the base plot.

        Parameters
        ----------
        backend : {"seaborn", "plotly"}, default="seaborn"
            The rendering backend for this instance.
        title : str, optional
            Plot title. Applied uniformly across both backends.
        ax : matplotlib.axes.Axes, optional
            Axes to draw into on the Seaborn/Matplotlib backend. Ignored by
            the Plotly backend.

        Raises
        ------
        ValueError
            If ``backend`` is not one of ``self.SUPPORTED_BACKENDS``.
        """
        # Validate early — easier to debug than a KeyError deep in a render path.
        if backend not in self.SUPPORTED_BACKENDS:
            raise ValueError(
                f"Backend {backend!r} not supported by {type(self).__name__}. "
                f"Supported: {self.SUPPORTED_BACKENDS}"
            )

        self._backend = backend
        self._title = title
        self._ax = ax
        self._fig = None  # populated by _render() in the concrete subclass
        self._rc = {}
        # Room, in pixels per side, the theme made in a Plotly figure's margins
        # for labels that Plotly's automargin doesn't see.
        self._label_margins = {}

    @property
    def fig(self):
        """The underlying figure object.

        Returns the active :class:`matplotlib.figure.Figure` (Seaborn
        backend) or :class:`plotly.graph_objects.Figure` (Plotly backend).
        Useful in notebooks: ``MyPlot(...).fig`` displays the plot inline,
        and Plotly figures expose their full ``.show()`` / ``.update_*``
        APIs.
        """
        return self._fig

    # ------------------------------------------------------------------ #
    # Render dispatch
    # ------------------------------------------------------------------ #
    def _render(self):
        """
        Dispatch to the correct backend render method.

        Subclasses should call this at the end of their ``__init__`` after
        all plot-specific attributes have been stored.

        The current theme applies while the chart is drawn: Matplotlib's
        settings and Plotly's default template are changed for the chart only.
        """
        # Imported lazily to avoid the import cycle between base.py and the
        # concrete plot modules that theme.py touches when
        # ``apply_smart_ticks_to_current_axes`` runs.
        from plotify import theme as _theme

        # Single place that routes to one of the two private render methods.
        # Each subclass implements them; if a backend is unsupported it can
        # either raise NotImplementedError inside that method or narrow
        # ``SUPPORTED_BACKENDS`` so the ValueError is raised in ``__init__``.
        if self._backend == "plotly":
            _theme._warn_if_plotly_lacks_fonts()
            with _theme._plotly_chart_template():
                self._plot_plotly()
            self._label_margins = _theme._fit_plotly_margins(self._fig) or {}
            return

        # Kept for save_plot, which draws the chart again.
        self._rc = _theme._chart_rc()
        with mpl.rc_context(self._rc):
            self._render_seaborn()

    def _render_seaborn(self):
        """Draw the chart on the Seaborn/Matplotlib backend, under the theme's settings."""
        from plotify import theme as _theme

        if self._ax is not None:
            # Draw into the caller's axes without opening a figure. Making
            # them current sends any plt.* calls in the subclass there too;
            # only figures that pyplot manages can be made current.
            if getattr(self._ax.figure.canvas, "manager", None) is not None:
                plt.sca(self._ax)
            _theme._style_axes(self._ax, self._rc)
            self._plot_seaborn()
            self._fig = self._ax.figure
            # Format only the chart's own axes, not the caller's other ones.
            _theme.apply_smart_ticks([self._ax])
            _fit_category_labels(self._fig, self._chart_axes())
        else:
            # Open a fresh matplotlib figure so we never inherit stale axis
            # state (e.g., a categorical converter set by a prior plot)
            # from whatever was last drawn onto pyplot's global state.
            # Constrained layout fits titles, labels, colorbars and legends
            # inside the figure at whatever size it is drawn or saved.
            opened = plt.figure(layout="constrained")
            self._plot_seaborn()
            # Capture whichever figure ended up active. Seaborn helpers
            # like ``lmplot`` / ``catplot`` create their own FacetGrid, so
            # we cannot assume our ``plt.figure()`` above is what got drawn.
            self._fig = plt.gcf()
            # A chart that drew on a figure of its own leaves the one opened
            # above empty; close it so it doesn't stay open.
            if self._fig is not opened and not opened.axes:
                plt.close(opened)
            # Figures a chart drew on itself get the same layout, unless
            # the chart chose one.
            if isinstance(self._fig.get_layout_engine(), (type(None), PlaceHolderLayoutEngine)):
                self._fig.set_layout_engine("constrained")
            # Apply tick formatters that rcParams cannot express directly
            # (12K / 3.4M / etc., short date labels). Category axes and
            # formatters set by the chart are left alone.
            _theme.apply_smart_ticks_to_current_axes()
            _fit_category_labels(self._fig, self._chart_axes())

    def _chart_axes(self):
        """The axes this chart drew: the caller's ``ax``, or all of its own figure."""
        return [self._ax] if self._ax is not None else list(self._fig.axes)

    def _plot_seaborn(self):
        """Render using Seaborn / Matplotlib. Must be implemented by subclasses."""
        raise NotImplementedError(
            f"{type(self).__name__} does not implement a Seaborn/Matplotlib backend."
        )

    def _plot_plotly(self):
        """Render using Plotly. Must be implemented by subclasses."""
        raise NotImplementedError(
            f"{type(self).__name__} does not implement a Plotly backend."
        )

    # ------------------------------------------------------------------ #
    # Saving
    # ------------------------------------------------------------------ #
    def save_plot(self, file_name, folder=None, size=(10, 6), dpi=300, margins=None):
        """
        Save the rendered figure to disk.

        On the Seaborn/Matplotlib backend the figure is saved as drawn, so
        changes made through :attr:`fig` (labels, annotations, limits) appear
        in the file. The figure keeps its own size after saving.

        Figures Plotify creates use Matplotlib's constrained layout, so titles,
        axis labels, tick labels and legends fit inside the image at any
        ``size``. Each figure gets the margins its own labels need, so to put
        the axes in the same place in several figures, pass ``margins``. To
        place the axes yourself, call ``plot.fig.set_layout_engine("none")``
        and then ``ax.set_position(...)``; Matplotlib ignores
        ``fig.subplots_adjust`` once constrained layout has been switched off.
        A chart drawn into your own ``ax`` keeps your figure's layout; create
        it with ``plt.subplots(..., layout="constrained")`` for the same
        effect.

        Parameters
        ----------
        file_name : str
            The target file name. Extension determines the output format:

            * Seaborn backend: ``.png``, ``.jpg``, ``.pdf``, ``.svg`` — anything
              :func:`matplotlib.pyplot.savefig` accepts.
            * Plotly backend: ``.html`` writes an interactive figure,
              anything else is treated as a static image and rendered via
              :mod:`kaleido`.
        folder : str, optional
            Directory to place the file in. Created if missing.
        size : tuple[float, float] or str, default=(10, 6)
            Figure size as ``(width, height)`` in inches, which is also the
            page size of SVG and PDF files. Instead of inches you can name a
            journal size: ``"single-column"`` (3.5×2.625 in) or
            ``"double-column"`` (7.2×3.6 in), listed in
            :data:`plotify.SIZE_PRESETS`. For a preset width with your own
            height, give both: ``("double-column", 3)``. Plotly lays the chart
            out at 100 pixels per inch, so ``(10, 6)`` is a 1000×600 layout.
        dpi : float, default=300
            Resolution of raster files (``.png``, ``.jpg``, ``.webp``): the
            image is ``size × dpi`` pixels, and the dpi is recorded in PNG and
            JPEG files so documents place them at ``size``. Vector files
            (``.svg``, ``.pdf``) keep their page size; on the Seaborn backend,
            ``dpi`` sets the resolution of any images inside them. Ignored for
            ``.html``.
        margins : dict, optional
            Space, in inches, between the edges of the image and the plot
            area (the box around the axes), for any of ``"left"``,
            ``"right"``, ``"bottom"`` and ``"top"``. Sides left out are sized
            to fit the labels, as without ``margins``. Figures saved at the
            same ``size`` and ``margins`` have their axes in the same place,
            so they line up when stacked or set side by side in a document;
            :func:`plotify.shared_margins` measures margins that fit several
            charts. A margin too small for the labels next to it is widened
            to fit them, with a warning. On the Seaborn/Matplotlib backend,
            the figure must use constrained layout, as figures Plotify
            creates do. On Plotly, the plot area is the part of the figure
            inside Plotly's margins, and a legend or colorbar beside it sits
            in the margin; an ``.html`` file gets the margins but no warning,
            since checking would take a browser.

        Returns
        -------
        str
            The absolute or relative path the file was written to.

        Raises
        ------
        ValueError
            If ``size`` is not two positive numbers, a preset name, or a
            preset name and a height, or if ``dpi`` is not a positive number.
            If ``margins`` are not inches for known sides, leave no room for
            the plot, or are given for a Matplotlib figure without
            constrained layout.
        """
        size = _resolve_size(size)
        if not _is_positive_number(dpi):
            raise ValueError(f"dpi must be a positive number, got {dpi!r}")
        margins = _resolve_margins(margins, size) or None

        # Resolve final path, creating the folder if needed.
        if folder:
            if not os.path.exists(folder):
                os.makedirs(folder)
            file_name = os.path.join(folder, file_name)

        # Dispatch based on backend so callers do not need to care which one
        # produced the figure.
        if self._backend == "seaborn":
            self._save_seaborn(file_name, size, dpi, margins)
        else:
            self._save_plotly(file_name, size, dpi, margins)

        return file_name

    def _save_seaborn(self, file_name, size, dpi, margins=None):
        """Save the drawn figure to ``file_name`` at ``size`` inches and ``dpi``.

        The figure is saved exactly as drawn, so edits made through
        :attr:`fig` and Plotify's tick formatting are kept. It is resized
        only while saving, then restored to its previous size. PDF and EPS
        text is embedded as TrueType fonts. Matplotlib's settings are those
        the chart was drawn with, and only for the duration of the save.
        With ``margins``, the plot area is placed there while saving.
        """
        if self._fig is None:
            raise RuntimeError(
                "Matplotlib figure has not been drawn; did _plot_seaborn() run?"
            )

        with mpl.rc_context({**self._rc, **_SAVE_RC}), self._laid_out_at(size, margins) as layout:
            self._fig.savefig(file_name, dpi=dpi)
            if margins is not None:
                needs = {side: layout.fitted[side] + layout.reach(side) for side in _MARGIN_SIDES}
                _warn_if_widened(margins, layout.fitted, size, 2 * _MARGIN_TOLERANCE, needs)

    def _fitted_margins(self, size, margins):
        """The widest margins, in inches, this chart's plot area gets when saved at ``size`` with ``margins``.

        Matplotlib figures are measured at each of :data:`_MEASURED_DPIS`;
        Plotly lays text out the same at any resolution.
        """
        if self._backend == "plotly":
            with self._plotly_margins_applied(margins):
                return _plotly_plot_area_margins(self._fig, size)
        fig = self._fig
        fitted = []
        with mpl.rc_context({**self._rc, **_SAVE_RC}), self._laid_out_at(size, margins) as layout:
            dpi = fig.dpi
            try:
                for each in _MEASURED_DPIS:
                    fig.dpi = each
                    fig.draw_without_rendering()
                    fitted.append(layout.fitted)
            finally:
                fig.dpi = dpi
        return {side: max(got[side] for got in fitted) for side in _MARGIN_SIDES}

    @contextmanager
    def _laid_out_at(self, size, margins=None):
        """Lay the figure out at ``size`` inches, then put it back as it was.

        With ``margins`` (which may be empty), the figure is laid out with
        its plot area at those margins, by a :class:`_MarginsLayout` that is
        yielded; without, ``None`` is yielded.
        """
        fig = self._fig
        axes = self._chart_axes()
        engine = fig.get_layout_engine()
        layout = None
        if margins is not None:
            if not isinstance(engine, ConstrainedLayoutEngine):
                raise ValueError(
                    "margins need a figure with constrained layout. Figures Plotify "
                    "creates have it; for your own axes, create the figure with "
                    'plt.subplots(..., layout="constrained").'
                )
            layout = _MarginsLayout.like(engine, margins)
            fig.set_layout_engine(layout)
        original_size = fig.get_size_inches().copy()
        fig.set_size_inches(size)
        try:
            _fit_category_labels(fig, axes)
            yield layout
        finally:
            if layout is not None:
                fig.set_layout_engine(engine)
            fig.set_size_inches(original_size)
            _fit_category_labels(fig, axes)

    @contextmanager
    def _plotly_margins_applied(self, margins):
        """Give the Plotly figure ``margins``, in inches, then put its own margins back.

        Plotly's automargin still widens a margin that is too small for the
        labels next to it. No side gets less than the room the theme made for
        labels that automargin doesn't see, such as a radar chart's categories.
        """
        if not margins:
            yield
            return
        layout = self._fig.layout
        original = layout.margin.to_plotly_json()
        layout.margin.update(
            {
                _PLOTLY_SIDES[side]: max(inches * _PLOTLY_PX_PER_INCH, self._label_margins.get(side, 0))
                for side, inches in margins.items()
            }
        )
        try:
            yield
        finally:
            layout.margin = original or None

    def _save_plotly(self, file_name, size, dpi, margins=None):
        """Persist the stored Plotly figure to ``file_name``, with ``margins`` if given.

        With ``margins``, the plot area is measured before a static image is
        written, and a warning says which margins the labels widened. An
        ``.html`` file gets the margins, but isn't measured: that would take
        a browser.
        """
        if self._fig is None:
            # Defensive: concrete subclasses should always populate _fig.
            raise RuntimeError(
                "Plotly figure has not been constructed; did _plot_plotly() run?"
            )

        # Convert the (width, height) inch tuple to layout pixels, so that a
        # size of (10, 6) maps to a 1000×600 layout.
        width_px = size[0] * _PLOTLY_PX_PER_INCH
        height_px = size[1] * _PLOTLY_PX_PER_INCH

        # ``.html`` -> interactive; anything else -> static image via kaleido.
        lower = file_name.lower()
        got = None
        with self._plotly_margins_applied(margins):
            if margins and not lower.endswith(".html"):
                got = _plotly_plot_area_margins(self._fig, size)
            if lower.endswith(".html"):
                self._fig.update_layout(width=width_px, height=height_px)
                self._fig.write_html(file_name)
            elif lower.endswith(_RASTER_EXTENSIONS):
                # ``scale`` multiplies the pixels without changing the layout.
                self._fig.write_image(
                    file_name,
                    width=width_px,
                    height=height_px,
                    scale=dpi / _PLOTLY_PX_PER_INCH,
                )
                _record_dpi(file_name, dpi)
            else:
                # Vector pages are measured at 96 pixels per inch, so scale the
                # 100-per-inch layout down to make the page exactly ``size``.
                self._fig.write_image(
                    file_name,
                    width=width_px,
                    height=height_px,
                    scale=_CSS_PX_PER_INCH / _PLOTLY_PX_PER_INCH,
                )
        if got is not None:
            _warn_if_widened(margins, got, size, _PLOTLY_MARGIN_TOLERANCE, got)


def _is_positive_number(value):
    return (
        isinstance(value, numbers.Real)
        and not isinstance(value, bool)
        and 0 < value < math.inf
    )


def _is_non_negative_number(value):
    return (
        isinstance(value, numbers.Real)
        and not isinstance(value, bool)
        and 0 <= value < math.inf
    )


def _resolve_size(size):
    """Return ``size`` as ``(width, height)`` in inches.

    ``size`` is ``(width, height)`` in inches, a name from
    :data:`SIZE_PRESETS`, or a preset name and a height in inches.
    """
    if isinstance(size, str):
        return _preset(size)
    try:
        width, height = size
    except (TypeError, ValueError):
        raise ValueError(
            f"size must be (width, height) in inches or a preset name, got {size!r}"
        ) from None
    if isinstance(width, str):
        width = _preset(width)[0]
    if not (_is_positive_number(width) and _is_positive_number(height)):
        raise ValueError(
            f"size must be two positive numbers of inches, got {size!r}"
        )
    return float(width), float(height)


def _preset(name):
    if name not in SIZE_PRESETS:
        names = ", ".join(repr(preset) for preset in SIZE_PRESETS)
        raise ValueError(
            f"Unknown size preset {name!r}. Use one of {names}, or (width, height) in inches."
        )
    return SIZE_PRESETS[name]


def shared_margins(plots, size=(10, 6)):
    """Margins that fit every chart in ``plots``, so that saved separately they line up.

    Each side is the widest margin any of the charts needs there for its
    labels at ``size``, rounded up to 0.01 in. Save each chart with
    ``save_plot(..., size=size, margins=shared_margins(...))``: the figures
    then have their axes in the same place, so they line up when stacked or
    set side by side in a document. The margins can also be reused for
    figures made later.

    Parameters
    ----------
    plots : iterable of BasePlot
        Charts on either backend, or both. They are not changed. Plotly
        charts are drawn as SVGs to measure them, which needs Kaleido, as
        saving static images does.
    size : tuple[float, float] or str, default=(10, 6)
        The size the charts will be saved at, as for
        :meth:`BasePlot.save_plot`.

    Returns
    -------
    dict
        ``{"left": ..., "right": ..., "bottom": ..., "top": ...}``, in inches.

    Raises
    ------
    ValueError
        If ``plots`` is empty, ``size`` is not a size, or a Matplotlib
        chart's figure does not use constrained layout.
    TypeError
        If something in ``plots`` is not a Plotify chart.
    """
    size = _resolve_size(size)
    plots = list(plots)
    if not plots:
        raise ValueError("shared_margins needs at least one chart.")
    for plot in plots:
        if not isinstance(plot, BasePlot):
            raise TypeError(f"shared_margins takes Plotify charts, got {type(plot).__name__}.")

    # A chart can need more room at the shared margins than at its own, for
    # example when a narrower plot turns its labels vertical; measure again
    # until no chart needs more.
    margins = {}
    for _ in range(_MARGIN_PASSES):
        fitted = [plot._fitted_margins(size, margins) for plot in plots]
        widest = {side: max(got[side] for got in fitted) for side in _MARGIN_SIDES}
        needed = {
            side: margins[side]
            if side in margins and widest[side] <= margins[side] + _MARGIN_TOLERANCE
            else _round_up(widest[side])
            for side in _MARGIN_SIDES
        }
        if needed == margins:
            break
        margins = needed
    return margins


def _resolve_margins(margins, size):
    """Check ``margins`` for a figure of ``size`` inches; return them as floats, or ``None``."""
    if margins is None:
        return None
    if not isinstance(margins, Mapping):
        raise ValueError(f"margins must be a dict of inches, such as {{'left': 0.6}}, got {margins!r}")
    for side, inches in margins.items():
        if side not in _MARGIN_SIDES:
            names = ", ".join(repr(name) for name in _MARGIN_SIDES)
            raise ValueError(f"Unknown margin {side!r}. Use {names}.")
        if not _is_non_negative_number(inches):
            raise ValueError(f"margins[{side!r}] must be inches, 0 or more, got {inches!r}")
    width, height = size
    for low, high, length, name in (("left", "right", width, "wide"), ("bottom", "top", height, "tall")):
        if margins.get(low, 0) + margins.get(high, 0) >= length:
            raise ValueError(
                f"margins {low} and {high} leave no room for the plot in a figure {length:g} in {name}."
            )
    return {side: float(inches) for side, inches in margins.items()}


def _plot_area_margins(fig):
    """Inches between each edge of ``fig`` and the box around its axes, as laid out."""
    width, height = fig.get_size_inches()
    boxes = [ax.get_position(original=True) for ax in fig.axes if ax.get_visible()]
    return {
        "left": min(box.x0 for box in boxes) * width,
        "right": (1 - max(box.x1 for box in boxes)) * width,
        "bottom": min(box.y0 for box in boxes) * height,
        "top": (1 - max(box.y1 for box in boxes)) * height,
    }


class _MarginsLayout(ConstrainedLayoutEngine):
    """Constrained layout with the plot area at fixed ``margins``, in inches.

    The plot area is the box around the figure's axes. Constrained layout
    still fits titles, labels and legends, but into part of the figure,
    moved and resized until the plot area lands at ``margins``. Constrained
    layout keeps a pad between the labels and the figure's edge; that part
    may reach into up to half of the pad, which absorbs the slightly
    different text sizes of each file format and dpi, but no further, so a
    margin too small for the labels next to it comes out wider. Sides not in
    ``margins`` keep their automatic size. The layout runs each time the
    figure is drawn, including while it is saved, so text is measured as the
    file draws it.
    """

    def __init__(self, margins, **params):
        super().__init__(**params)
        self.margins = margins
        # The margins the plot area got at the last layout.
        self.fitted = None

    def reach(self, side):
        """Inches the layout may reach past the figure's edge on ``side``."""
        pad = self.get()["w_pad" if side in ("left", "right") else "h_pad"]
        return pad / 2

    @classmethod
    def like(cls, engine, margins):
        """A layout with the padding and spacing of ``engine``, a constrained layout."""
        params = {key: value for key, value in engine.get().items() if key != "rect"}
        return cls(margins, compress=getattr(engine, "_compress", False), **params)

    def execute(self, fig):
        width, height = fig.get_size_inches()
        lowest = {side: -self.reach(side) / length for side, length in (("left", width), ("bottom", height))}
        highest = {side: 1 + self.reach(side) / length for side, length in (("right", width), ("top", height))}
        # Edges of the part of the figure the layout fills, as fractions of it.
        left, bottom, right, top = 0.0, 0.0, 1.0, 1.0
        for _ in range(_MARGIN_PASSES):
            self.set(rect=(left, bottom, right - left, top - bottom))
            result = super().execute(fig)
            got = _plot_area_margins(fig)
            short = {side: inches - got[side] for side, inches in self.margins.items()}
            if all(abs(inches) < _MARGIN_TOLERANCE for inches in short.values()):
                break
            edges = (
                max(left + short.get("left", 0) / width, lowest["left"]),
                max(bottom + short.get("bottom", 0) / height, lowest["bottom"]),
                min(right - short.get("right", 0) / width, highest["right"]),
                min(top - short.get("top", 0) / height, highest["top"]),
            )
            if edges == (left, bottom, right, top):
                break
            left, bottom, right, top = edges
        self.fitted = got
        return result


def _round_up(inches):
    """``inches`` rounded up to 0.01 in."""
    return math.ceil(round(inches * 100, 6)) / 100


def _warn_if_widened(asked, got, size, tolerance, needs):
    """Warn if the plot area got wider margins than ``asked``, because its labels needed them.

    ``needs`` is the margin, per side, to suggest instead.
    """
    widened = [side for side, inches in asked.items() if got[side] > inches + tolerance]
    if not widened:
        return
    sides = ", ".join(f"{side} {asked[side]:g} in (needs {_round_up(needs[side]):.2f} in)" for side in widened)
    warnings.warn(
        f"Margins too small for this chart's labels at {size[0]:g} x {size[1]:g} in: {sides}. "
        "The labels were kept inside the image, so the plot area is not where you asked. "
        "plotify.shared_margins() measures margins that fit several charts.",
        UserWarning,
        stacklevel=4,
    )


def _plotly_plot_area_margins(fig, size):
    """Inches between each edge of the Plotly ``fig``, drawn at ``size``, and its plot area.

    The plot area is the part inside the margins Plotly used once automargin
    widened them for the labels, where "paper" coordinates run from 0 to 1.
    Plotly doesn't report those margins, so a transparent rectangle over the
    plot area, in a copy of the figure drawn as an SVG, shows where it is.
    """
    probe = go.Figure(fig)
    probe.add_shape(
        type="rect", xref="paper", yref="paper", x0=0, y0=0, x1=1, y1=1, line=dict(width=1, color=_PROBE_COLOR)
    )
    width, height = size[0] * _PLOTLY_PX_PER_INCH, size[1] * _PLOTLY_PX_PER_INCH
    svg = probe.to_image(format="svg", width=width, height=height).decode()
    outline = re.search(r'<path [^>]*?d="([^"]+)"[^>]*?stroke: rgb\(1, 2, 3\)', svg).group(1)
    numbers = [float(number) for number in re.findall(r"-?[\d.]+", outline)]
    xs, ys = numbers[0::2], numbers[1::2]
    return {
        "left": min(xs) / _PLOTLY_PX_PER_INCH,
        "right": (width - max(xs)) / _PLOTLY_PX_PER_INCH,
        "top": min(ys) / _PLOTLY_PX_PER_INCH,
        "bottom": (height - max(ys)) / _PLOTLY_PX_PER_INCH,
    }


def _fit_category_labels(fig, axes):
    """Turn x tick labels vertical on ``axes`` where, side by side, they would overlap.

    Only axes that label fixed positions, such as categories or dendrogram
    leaves, are checked: numeric axes already choose fewer ticks when space is
    short, and date axes use short labels. Labels rotated by anyone else are
    left alone. The check is redone at each size, so labels that fit again are
    turned back.
    """
    to_check = [
        ax.xaxis
        for ax in axes
        if ax.axison
        and ax.name == "rectilinear"
        and isinstance(ax.xaxis.get_major_locator(), (FixedLocator, StrCategoryLocator))
        and _label_rotation(ax.xaxis) == (90 if ax.xaxis in _TURNED_VERTICAL else 0)
    ]
    if not to_check:
        return
    for axis in to_check:
        axis.set_tick_params(labelrotation=0)
        _TURNED_VERTICAL.discard(axis)
    fig.draw_without_rendering()
    renderer = fig.canvas.get_renderer()
    for axis in to_check:
        if _labels_collide(axis, renderer):
            axis.set_tick_params(labelrotation=90)
            _TURNED_VERTICAL.add(axis)


def _label_rotation(axis):
    labels = axis.get_ticklabels()
    return labels[0].get_rotation() if labels else 0


def _labels_collide(axis, renderer):
    """Whether neighbouring x tick labels touch or overlap."""
    low, high = sorted(axis.get_view_interval())
    boxes = sorted(
        (
            label.get_window_extent(renderer)
            for label in axis.get_ticklabels()
            if label.get_visible() and label.get_text() and low <= label.get_position()[0] <= high
        ),
        key=lambda box: box.x0,
    )
    gap = renderer.points_to_pixels(2)
    return any(left.x1 + gap > right.x0 for left, right in zip(boxes, boxes[1:]))


def _record_dpi(path, dpi):
    """Store ``dpi`` in a PNG or JPEG file written by Plotly, which leaves it unset.

    Without it, documents assume 72 or 96 dpi and place the image far larger
    than ``size``. Only the resolution field changes; the image data is not
    decoded or compressed again.
    """
    with open(path, "rb") as handle:
        data = handle.read()
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        data = _png_with_dpi(data, dpi)
    elif data[2:4] == b"\xff\xe0" and data[6:11] == b"JFIF\x00":
        density = min(round(dpi), 0xFFFF).to_bytes(2, "big")
        data = data[:13] + b"\x01" + density + density + data[18:]
    else:
        return
    with open(path, "wb") as handle:
        handle.write(data)


def _png_with_dpi(data, dpi):
    """Return PNG ``data`` with a ``pHYs`` chunk saying ``dpi``.

    An existing ``pHYs`` chunk is replaced; otherwise the new one goes right
    after the ``IHDR`` header chunk, before the image data as PNG requires.
    """
    pixels_per_metre = round(dpi / 0.0254).to_bytes(4, "big")
    body = b"pHYs" + pixels_per_metre + pixels_per_metre + b"\x01"
    chunk = (9).to_bytes(4, "big") + body + zlib.crc32(body).to_bytes(4, "big")

    position = 8
    while position < len(data):
        length = int.from_bytes(data[position : position + 4], "big")
        kind = data[position + 4 : position + 8]
        end = position + 12 + length
        if kind == b"pHYs":
            return data[:position] + chunk + data[end:]
        if kind == b"IDAT":
            break
        position = end
    header_end = 8 + 12 + 13
    return data[:header_end] + chunk + data[header_end:]
