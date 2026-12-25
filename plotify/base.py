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
import weakref
import zlib

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.category import StrCategoryLocator
from matplotlib.layout_engine import PlaceHolderLayoutEngine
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
            with _theme._plotly_chart_template():
                self._plot_plotly()
            _theme._fit_plotly_margins(self._fig)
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
    def save_plot(self, file_name, folder=None, size=(10, 6), dpi=300):
        """
        Save the rendered figure to disk.

        On the Seaborn/Matplotlib backend the figure is saved as drawn, so
        changes made through :attr:`fig` (labels, annotations, limits) appear
        in the file. The figure keeps its own size after saving.

        Figures Plotify creates use Matplotlib's constrained layout, so titles,
        axis labels, tick labels and legends fit inside the image at any
        ``size``. To place the axes yourself, call
        ``plot.fig.set_layout_engine("none")`` first. A chart drawn into your
        own ``ax`` keeps your figure's layout; create it with
        ``plt.subplots(..., layout="constrained")`` for the same effect.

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

        Returns
        -------
        str
            The absolute or relative path the file was written to.

        Raises
        ------
        ValueError
            If ``size`` is not two positive numbers, a preset name, or a
            preset name and a height, or if ``dpi`` is not a positive number.
        """
        size = _resolve_size(size)
        if not _is_positive_number(dpi):
            raise ValueError(f"dpi must be a positive number, got {dpi!r}")

        # Resolve final path, creating the folder if needed.
        if folder:
            if not os.path.exists(folder):
                os.makedirs(folder)
            file_name = os.path.join(folder, file_name)

        # Dispatch based on backend so callers do not need to care which one
        # produced the figure.
        if self._backend == "seaborn":
            self._save_seaborn(file_name, size, dpi)
        else:
            self._save_plotly(file_name, size, dpi)

        return file_name

    def _save_seaborn(self, file_name, size, dpi):
        """Save the drawn figure to ``file_name`` at ``size`` inches and ``dpi``.

        The figure is saved exactly as drawn, so edits made through
        :attr:`fig` and Plotify's tick formatting are kept. It is resized
        only while saving, then restored to its previous size. PDF and EPS
        text is embedded as TrueType fonts. Matplotlib's settings are those
        the chart was drawn with, and only for the duration of the save.
        """
        if self._fig is None:
            raise RuntimeError(
                "Matplotlib figure has not been drawn; did _plot_seaborn() run?"
            )

        original_size = self._fig.get_size_inches().copy()
        with mpl.rc_context({**self._rc, **_SAVE_RC}):
            self._fig.set_size_inches(size)
            try:
                _fit_category_labels(self._fig, self._chart_axes())
                self._fig.savefig(file_name, dpi=dpi)
            finally:
                self._fig.set_size_inches(original_size)
                _fit_category_labels(self._fig, self._chart_axes())

    def _save_plotly(self, file_name, size, dpi):
        """Persist the stored Plotly figure to ``file_name``."""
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


def _is_positive_number(value):
    return (
        isinstance(value, numbers.Real)
        and not isinstance(value, bool)
        and 0 < value < math.inf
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
