"""
plotify.theme
=============

The Plotify theme system. A *theme* bundles up colour palette, fonts,
spine visibility, gridlines, and tick formatting in one place; calling
:func:`apply_current` translates the current theme into the global state
of whichever backend is about to render.

The shipped ``"publication"`` theme is applied automatically — every
Plotify plot picks it up unless the caller disables theming via
``theme.set("none")``. Custom themes can be registered with
:func:`register`.
"""

from dataclasses import dataclass, field

import matplotlib as mpl
import matplotlib.colors as mcolors
import matplotlib.dates as mdates
import matplotlib.ticker as mticker
import plotly.graph_objects as go
import plotly.io as pio


@dataclass(frozen=True)
class Theme:
    """A single visual theme.

    Attributes are intentionally backend-agnostic — the ``_apply_*`` helpers
    below translate them into matplotlib rcParams or a Plotly template.
    """

    name: str
    palette: tuple[str, ...]
    background: str = "white"
    grid_color: str = "#E5E5E5"
    font_family: str = "DejaVu Sans"
    title_size: int = 14
    label_size: int = 11
    tick_size: int = 10
    # Which spines (axes borders) to keep visible.
    spines: tuple[str, ...] = ("left", "bottom")
    # If True, format large numeric ticks as 12K / 3.4M / 5B etc.
    smart_ticks: bool = True
    # Extra metadata set by helpers — not user-facing but lets the theme be
    # extended without breaking the dataclass signature.
    extras: dict = field(default_factory=dict)


# Okabe & Ito 2008 — colourblind-safe qualitative palette. Order chosen so
# the first 4 colours look good on bar charts, the remaining 4 fill in
# without overwhelming.
_OKABE_ITO = (
    "#0072B2",  # blue
    "#E69F00",  # orange
    "#009E73",  # green
    "#D55E00",  # vermilion
    "#56B4E9",  # sky blue
    "#F0E442",  # yellow
    "#CC79A7",  # purple
    "#000000",  # black
)


PUBLICATION = Theme(
    name="publication",
    palette=_OKABE_ITO,
    background="white",
    grid_color="#E5E5E5",
    font_family="DejaVu Sans",
    title_size=14,
    label_size=11,
    tick_size=10,
    spines=("left", "bottom"),
    smart_ticks=True,
)


# A no-op theme that resets matplotlib/Plotly to their library defaults.
NONE = Theme(
    name="none",
    palette=(),
    background="white",
    grid_color="#CCCCCC",
    spines=("left", "bottom", "top", "right"),
    smart_ticks=False,
)


# ---- registry -----------------------------------------------------------

_REGISTRY: dict[str, Theme] = {
    PUBLICATION.name: PUBLICATION,
    NONE.name: NONE,
}

# Module-level current theme. Defaulted to PUBLICATION so a fresh
# `import plotify` immediately produces the polished output.
_CURRENT: Theme = PUBLICATION


def register(theme: Theme) -> None:
    """Register a custom theme so it can be selected by name."""
    _REGISTRY[theme.name] = theme


def get_current() -> Theme:
    """Return the currently active theme."""
    return _CURRENT


def set(name_or_theme) -> Theme:  # noqa: A001  (deliberately shadows builtin `set`)
    """Switch the active theme.

    Parameters
    ----------
    name_or_theme : str or Theme
        Either the registered name of a theme (``"publication"`` /
        ``"none"`` / any name passed to :func:`register`) or a
        :class:`Theme` instance.

    Returns
    -------
    Theme
        The newly active theme.
    """
    global _CURRENT
    if isinstance(name_or_theme, Theme):
        _CURRENT = name_or_theme
    else:
        if name_or_theme not in _REGISTRY:
            raise ValueError(
                f"Unknown theme {name_or_theme!r}. Registered: {list(_REGISTRY)}"
            )
        _CURRENT = _REGISTRY[name_or_theme]
    return _CURRENT


# ---- apply --------------------------------------------------------------

def apply_current(backend: str) -> None:
    """Apply the current theme to a backend's global state.

    Called by :class:`plotify.base.BasePlot._render` immediately before
    rendering, so the most recent ``set()`` always wins.
    """
    if _CURRENT.name == "none":
        # Skip mutation entirely so the user's pre-existing matplotlib /
        # Plotly settings are preserved.
        return
    if backend == "seaborn":
        _apply_matplotlib(_CURRENT)
    else:
        _apply_plotly(_CURRENT)


# Gridlines are drawn as ``grid_color`` at this opacity over the background.
_GRID_OPACITY = 0.6
# CSS generic font families, which every browser can render.
_GENERIC_FONT_FAMILIES = ("serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui")


def _blend(color: str, background: str, opacity: float) -> str:
    """The solid colour that ``color`` shows at ``opacity`` over ``background``.

    PostScript has no transparency, so a solid gridline colour keeps EPS
    output identical and free of warnings.
    """
    top, bottom = mcolors.to_rgb(color), mcolors.to_rgb(background)
    return mcolors.to_hex(tuple(opacity * t + (1 - opacity) * b for t, b in zip(top, bottom)))


def _css_font_family(family: str) -> str:
    """``family`` followed by a generic family for browsers that lack it.

    Plotly renders through a browser, and Chrome has no DejaVu Sans; without a
    fallback it uses its default serif font.
    """
    if family.split(",")[-1].strip().lower() in _GENERIC_FONT_FAMILIES:
        return family
    return f"{family}, sans-serif"


def _apply_matplotlib(theme: Theme) -> None:
    """Translate ``theme`` into matplotlib rcParams + a default cycler."""
    spines_visible = {s: (s in theme.spines) for s in ("top", "right", "left", "bottom")}

    palette = list(theme.palette) or mpl.rcParams["axes.prop_cycle"].by_key().get(
        "color", []
    )

    rc = {
        # Spines
        "axes.spines.top": spines_visible["top"],
        "axes.spines.right": spines_visible["right"],
        "axes.spines.left": spines_visible["left"],
        "axes.spines.bottom": spines_visible["bottom"],
        # Grid
        "axes.grid": True,
        "axes.grid.axis": "y",
        "axes.axisbelow": True,
        "grid.color": _blend(theme.grid_color, theme.background, _GRID_OPACITY),
        "grid.alpha": 1.0,
        "grid.linewidth": 0.7,
        "legend.framealpha": 1.0,
        # Type
        "font.family": theme.font_family,
        "axes.titlesize": theme.title_size,
        "axes.titleweight": "bold",
        "axes.labelsize": theme.label_size,
        "xtick.labelsize": theme.tick_size,
        "ytick.labelsize": theme.tick_size,
        # Background
        "figure.facecolor": theme.background,
        "axes.facecolor": theme.background,
        # Margins
        "axes.titlepad": 12,
        "axes.labelpad": 6,
    }
    if palette:
        rc["axes.prop_cycle"] = mpl.cycler(color=palette)

    mpl.rcParams.update(rc)


def _apply_plotly(theme: Theme) -> None:
    """Build a Plotly template that mirrors ``theme`` and make it the default.

    Notes
    -----
    We deliberately do **not** set ``tickformat`` on the axes. Setting a
    numeric format such as ``"~s"`` here would apply globally and break
    date axes (they would render as ``"~s"`` literals). Plotly already
    auto-detects axis types and formats accordingly; users who want SI
    suffixes on a specific numeric axis can opt in per-plot via
    ``fig.update_yaxes(tickformat="~s")``.
    """
    template = go.layout.Template()
    template.layout = go.Layout(
        colorway=list(theme.palette),
        plot_bgcolor=theme.background,
        paper_bgcolor=theme.background,
        font=dict(family=_css_font_family(theme.font_family), size=theme.label_size),
        title=dict(
            font=dict(family=_css_font_family(theme.font_family), size=theme.title_size),
        ),
        xaxis=dict(
            gridcolor=theme.grid_color,
            zeroline=False,
            showline="bottom" in theme.spines,
            linecolor="#444444",
        ),
        yaxis=dict(
            gridcolor=theme.grid_color,
            zeroline=False,
            showline="left" in theme.spines,
            linecolor="#444444",
        ),
    )
    pio.templates["plotify"] = template
    pio.templates.default = "plotify"


# ---- helpers ------------------------------------------------------------

# Axes whose largest tick reaches this use K/M/B. Below it, numbers are
# written in full, so years stay 2016 instead of 2K, as in Plotly.
_ABBREVIATE_FROM = 10_000
_SCALES = ((1e9, "B"), (1e6, "M"), (1e3, "K"))


def _tick_step(locs) -> float | None:
    """Smallest gap between neighbouring ticks, or None with fewer than two."""
    distinct = sorted({float(loc) for loc in locs})
    gaps = [high - low for low, high in zip(distinct, distinct[1:])]
    return min(gaps) if gaps else None


def _decimals_for(step: float) -> int:
    """Fewest decimals that show a tick gap of ``step`` exactly (at most 12)."""
    for decimals in range(13):
        scaled = step * 10**decimals
        if abs(scaled - round(scaled)) <= 1e-6 * max(1.0, abs(scaled)):
            return decimals
    return 12


def _trim(text: str) -> str:
    """Drop trailing zeros after a decimal point: ``1.50`` -> ``1.5``, ``2.0`` -> ``2``."""
    return text.rstrip("0").rstrip(".") if "." in text else text


class _SmartFormatter(mticker.Formatter):
    """Tick labels such as ``2016``, ``15K``, ``1.25M`` and ``3B``."""

    _ticks = ()

    def set_locs(self, locs):
        # Matplotlib passes every tick position here before asking for labels.
        super().set_locs(locs)
        self._ticks = tuple(locs)

    def __call__(self, value, pos=None):
        if value == 0:
            return "0"
        step = _tick_step(self._ticks)
        largest = max((abs(tick) for tick in self._ticks), default=abs(value))
        if largest >= _ABBREVIATE_FROM and abs(value) >= 1_000:
            scale, suffix = next(pair for pair in _SCALES if abs(value) >= pair[0])
            decimals = 1 if step is None else _decimals_for(step / scale)
            return _trim(f"{value / scale:.{decimals}f}") + suffix
        if step is None:
            return f"{int(value)}" if float(value).is_integer() else f"{value:.6g}"
        return _trim(f"{value:.{_decimals_for(step)}f}")


def smart_formatter() -> mticker.Formatter:
    """Return a Matplotlib formatter that prints ``2016``, ``15K``, ``1.25M`` or ``3B``.

    Numbers are written in full unless the axis reaches 10,000; from there K,
    M and B are used. Each tick gets just enough decimals to tell it apart
    from its neighbours, and trailing zeros are dropped. This matches the
    labels Plotly draws by default, so the Plotly backend needs no formatter.
    """
    return _SmartFormatter()


def apply_smart_ticks_to_current_axes() -> None:
    """Apply :func:`smart_formatter` to every axes of the current figure.

    Called after a seaborn render so the tick formatting reflects the theme
    even though it lives in axis-formatter space (which rcParams cannot
    express directly).
    """
    import matplotlib.pyplot as plt  # local: avoids import-time backend lock

    apply_smart_ticks(plt.gcf().get_axes())


def apply_smart_ticks(axes) -> None:
    """Apply Plotify's tick labels to the numeric and date axes of ``axes``.

    Numeric axes that still use Matplotlib's default ``ScalarFormatter`` get
    :func:`smart_formatter`. Date axes that still use the default
    ``AutoDateFormatter`` get Matplotlib's ``ConciseDateFormatter``, whose
    short labels (``2024``, ``Mar``, ``May``) fit narrow figures. Category and
    log axes, and formatters set by the caller, are left alone. Wrapped in
    try/except per axis so a chart with unusual ticks never breaks.
    """
    if not _CURRENT.smart_ticks or _CURRENT.name == "none":
        return

    for ax in axes:
        for axis in (ax.xaxis, ax.yaxis):
            try:
                formatter = axis.get_major_formatter()
                if isinstance(formatter, mticker.ScalarFormatter):
                    axis.set_major_formatter(smart_formatter())
                elif isinstance(formatter, mdates.AutoDateFormatter):
                    axis.set_major_formatter(
                        mdates.ConciseDateFormatter(axis.get_major_locator())
                    )
            except Exception:
                continue


__all__ = [
    "Theme",
    "PUBLICATION",
    "NONE",
    "register",
    "get_current",
    "set",
    "apply_current",
    "apply_smart_ticks",
    "apply_smart_ticks_to_current_axes",
    "smart_formatter",
]
