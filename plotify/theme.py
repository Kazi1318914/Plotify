"""
plotify.theme
=============

The Plotify theme system. A *theme* bundles up colour palette, fonts,
spine visibility, gridlines, and tick formatting in one place.

The shipped ``"publication"`` theme is applied automatically — every
Plotify plot picks it up unless the caller disables theming via
``theme.set("none")``. ``theme.set("journal")`` switches to text sized for a
journal column (9 pt titles, 8 pt labels, 7 pt ticks and legends), to use with
``save_plot(size="single-column")``. Custom themes can be registered with
:func:`register`.

The theme styles Plotify's charts only: Matplotlib's ``rcParams`` and Plotly's
default template are changed while a chart is drawn or saved, then put back.
Settings you changed yourself, such as ``plt.rcParams[...]``, a style sheet, an
``rc_context`` or ``plotly.io.templates.default``, win over the theme inside
Plotify charts too, unless the theme is set with ``set(..., override=True)``.
:func:`apply_globally` gives your own figures the theme.
"""

import builtins
import math
import os
import warnings
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import matplotlib as mpl
import matplotlib.colors as mcolors
import matplotlib.dates as mdates
import matplotlib.ticker as mticker
from matplotlib import font_manager
import plotly.graph_objects as go
import plotly.io as pio

from plotify import _truetype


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
    # Legend entries, in points. The legend title then uses ``label_size``.
    # ``None`` keeps Matplotlib's own legend sizes.
    legend_size: float | None = None
    # Any other text, such as pie labels and annotations, in points. ``None``
    # keeps Matplotlib's own size.
    text_size: float | None = None
    # Font files (.ttf, .otf, .ttc), or folders of them, for fonts that aren't
    # installed, such as a paper's body font from a LaTeX template. They are
    # loaded into Matplotlib when the theme is set, and ``font_family`` names
    # a font in them. Plotly charts can only use installed fonts.
    font_files: tuple[str, ...] = ()
    # Load a TrueType copy of each font in ``font_files`` with CFF outlines
    # (most .otf fonts from TeX), so PDF and EPS files embed it as the
    # TrueType font they say it is: Ghostscript can't read EPS files with the
    # CFF font. Copies are kept in Matplotlib's cache folder. A copy whose
    # name the font's license reserves gets another name; ``font_family``
    # still names the original.
    convert_cff: bool = False

    def __post_init__(self):
        files = self.font_files
        if isinstance(files, (str, os.PathLike)):
            files = (files,)
        object.__setattr__(self, "font_files", tuple(os.fspath(path) for path in files))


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


# Text sized for a journal column: titles, labels and ticks about as large as
# a journal's own captions (7-9 pt) at size="single-column".
JOURNAL = Theme(
    name="journal",
    palette=_OKABE_ITO,
    background="white",
    grid_color="#E5E5E5",
    font_family="DejaVu Sans",
    title_size=9,
    label_size=8,
    tick_size=7,
    spines=("left", "bottom"),
    smart_ticks=True,
    legend_size=7,
    text_size=8,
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
    JOURNAL.name: JOURNAL,
    NONE.name: NONE,
}

# Module-level current theme. Defaulted to PUBLICATION so a fresh
# `import plotify` immediately produces the polished output.
_CURRENT: Theme = PUBLICATION
# Whether the current theme wins over settings the user changed (set(override=True)).
_OVERRIDE: bool = False


def register(theme: Theme) -> None:
    """Register a custom theme so it can be selected by name."""
    _REGISTRY[theme.name] = theme


def get_current() -> Theme:
    """Return the currently active theme."""
    return _CURRENT


def set(name_or_theme, override=False) -> Theme:  # noqa: A001  (deliberately shadows builtin `set`)
    """Switch the active theme.

    Parameters
    ----------
    name_or_theme : str or Theme
        Either the registered name of a theme (``"publication"`` /
        ``"journal"`` / ``"none"`` / any name passed to :func:`register`) or
        a :class:`Theme` instance.
    override : bool, default False
        Whether the theme wins over settings you changed yourself inside
        Plotify charts, such as ``sns.set_theme()``, ``plt.rcParams``, a style
        sheet or ``plotly.io.templates.default``. By default your settings win
        and the theme fills in the rest. Either way, your own figures keep
        their look. Lasts until the next call to :func:`set`.

    Returns
    -------
    Theme
        The newly active theme.

    Raises
    ------
    ValueError
        If the name is not registered, a font file can't be read or (with
        ``convert_cff``) converted, a folder in ``font_files`` has no fonts,
        or ``font_family`` isn't found with ``font_files`` given. The active
        theme is left as it was.
    FileNotFoundError
        If a path in ``font_files`` doesn't exist.

    Notes
    -----
    The theme's ``font_files`` are added to Matplotlib's list of fonts for the
    rest of the session, each file once, in place of fonts Matplotlib already
    has with the same name and style. With ``convert_cff``, a font with CFF
    outlines is added as a TrueType copy instead. If Matplotlib can't find the
    theme's ``font_family`` and there are no ``font_files``, a warning says
    so: the charts would use Matplotlib's default font instead.
    """
    global _CURRENT, _OVERRIDE
    if isinstance(name_or_theme, Theme):
        chosen = name_or_theme
    else:
        if name_or_theme not in _REGISTRY:
            raise ValueError(
                f"Unknown theme {name_or_theme!r}. Registered: {list(_REGISTRY)}"
            )
        chosen = _REGISTRY[name_or_theme]
    _load_fonts(chosen)
    _CURRENT = chosen
    _OVERRIDE = bool(override)
    return _CURRENT


# ---- apply --------------------------------------------------------------

def apply_globally() -> None:
    """Give figures you make yourself, with Matplotlib or Plotly, the current theme.

    Plotify charts get the theme without it changing Matplotlib's or Plotly's
    global settings. This writes the theme into ``matplotlib.rcParams`` and
    makes it Plotly's default template, so your own figures match Plotify's
    charts. Settings you changed yourself are kept, as they are in Plotify
    charts, unless the theme was set with ``override=True``. Call it again
    after :func:`set` to switch your figures to another theme.
    ``matplotlib.rc_file_defaults()`` puts Matplotlib's settings back, and
    ``plotly.io.templates.default = "plotly"`` Plotly's.
    """
    apply_current("seaborn")
    apply_current("plotly")


def apply_current(backend: str) -> None:
    """Apply the current theme to one backend's global settings.

    ``backend`` is ``"seaborn"`` (Matplotlib's ``rcParams``) or ``"plotly"``
    (Plotly's default template). :func:`apply_globally` does both. Plotify
    charts don't need it: they get the theme while they are drawn.
    """
    if _CURRENT.name == "none":
        return
    if backend == "seaborn":
        _apply_matplotlib(_CURRENT)
    else:
        _apply_plotly(_CURRENT)


# Gridlines are drawn as ``grid_color`` at this opacity over the background.
_GRID_OPACITY = 0.6
# Matplotlib's own text size, in points, for themes that leave it alone.
_MATPLOTLIB_TEXT_SIZE = 10
# Plotly lays charts out at this many pixels per inch (see plotify.base).
_PLOTLY_PX_PER_INCH = 100
# Plotly's margins, in pixels, before titles, labels and legends widen them.
_PLOTLY_MARGIN = 10
# Pixels a one-row Plotly legend takes beyond its text: the symbol's minimum
# height and the padding (measured: 32 px for 13.9 px text, 29 px for 9.7 px).
_PLOTLY_LEGEND_ROW = 20
# Space between tick labels and axis title, in points (Matplotlib's labelpad).
_AXIS_TITLE_GAP = 6
# Plotly traces whose labels sit outside their drawing area, where Plotly's
# automargin doesn't make room for them: their margins come from text sizes.
_PLOTLY_OUTER_LABEL_TRACES = {"parcoords", "sankey", "scatterpolar", "barpolar"}
# Average width of a character, as a share of the font size, for estimating
# how far a label sticks out.
_TEXT_WIDTH_PER_PX = 0.55
# rcParams values written by apply_current/apply_globally, which are the
# theme's, not the user's.
_APPLIED_GLOBALLY: dict = {}
# Plotly's own default template, and the name Plotify registers its own under.
_PLOTLY_DEFAULT_TEMPLATES = ("plotly", "plotify")
# CSS generic font families, which every browser can render.
_GENERIC_FONT_FAMILIES = ("serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui")
# Files loaded from folders in ``font_files``.
_FONT_SUFFIXES = (".ttf", ".otf", ".ttc")
# Font files given in ``font_files`` this session, and the family of each.
_LOADED_FONTS: dict = {}
# TrueType copies made this session: (font file, family name) -> copy.
_TRUETYPE_COPIES: dict = {}
# Families, in lower case, whose TrueType copies have another name, and that name.
_COPY_FAMILIES: dict = {}
# Font families, in lower case, that Matplotlib only has from ``font_files``.
_FAMILIES_FROM_FILES = builtins.set()
# Those families that Plotly charts have been warned about.
_WARNED_PLOTLY_FONTS = builtins.set()


# ---- fonts --------------------------------------------------------------

def _font_families(font_family: str) -> list:
    """The families in ``font_family``, which may list several, as Matplotlib reads it."""
    return [family.strip() for family in font_family.split(",") if family.strip()]


def _font_found(family: str) -> bool:
    """Whether Matplotlib has a font for ``family``, without its fallback to its default font."""
    try:
        # A lone string would be read as a fontconfig pattern, where "-" has a meaning.
        font_manager.findfont(font_manager.FontProperties(family=[family]), fallback_to_default=False)
    except ValueError:
        return False
    return True


def _font_paths(entry: str) -> list:
    """The font files at ``entry``: the file itself, or the font files in a folder and its subfolders."""
    path = Path(entry).expanduser()
    if path.is_dir():
        files = sorted(
            item for item in path.rglob("*") if item.suffix.lower() in _FONT_SUFFIXES and item.is_file()
        )
        if not files:
            raise ValueError(f"No font files ({', '.join(_FONT_SUFFIXES)}) in {path}")
        return files
    if not path.exists():
        raise FileNotFoundError(f"Font file not found: {path}")
    return [path]


def _matplotlib_font_family(theme: Theme) -> str:
    """``theme``'s ``font_family`` with the names Matplotlib knows its fonts by."""
    if not theme.convert_cff:
        return theme.font_family
    return ", ".join(_COPY_FAMILIES.get(family.lower(), family) for family in _font_families(theme.font_family))


def _load_fonts(theme: Theme) -> None:
    """Load ``theme``'s font files into Matplotlib, and check that its fonts can be found.

    Every file is read, and with ``convert_cff`` converted, before any is
    loaded, so a bad one loads none. Each file is loaded once per session,
    unless another theme's file took its place.
    """
    wanted = _font_families(theme.font_family)
    found_before = {family.lower() for family in wanted if _font_found(family)}

    families = {}
    for entry in theme.font_files:
        for path in _font_paths(entry):
            key = str(path.resolve())
            if key in _LOADED_FONTS:
                families[key] = _LOADED_FONTS[key]
                continue
            try:
                families[key] = font_manager.get_font(key).family_name
            except (RuntimeError, OSError) as error:
                raise ValueError(f"{path} is not a font file Matplotlib can read: {error}") from None
    files = _truetype_files(families) if theme.convert_cff else {key: key for key in families}
    for key, family in families.items():
        _use_font_file(files[key])
        _LOADED_FONTS[key] = family

    missing = [
        family for family, name in zip(wanted, _font_families(_matplotlib_font_family(theme)))
        if not _font_found(name)
    ]
    if missing and theme.font_files:
        in_files = ", ".join(repr(name) for name in sorted(builtins.set(families.values())))
        raise ValueError(
            f"Theme {theme.name!r} uses the font {missing[0]!r}, which is not in its "
            f"font_files. The fonts in them are: {in_files}."
        )
    if missing:
        warnings.warn(
            f"Matplotlib can't find the font {missing[0]!r} of theme {theme.name!r}, so "
            "its charts would use Matplotlib's default font instead. If the font isn't "
            "installed, give its files with Theme(font_files=...).",
            UserWarning,
            stacklevel=3,
        )
    _FAMILIES_FROM_FILES.update(
        family.lower() for family in wanted if family.lower() not in found_before and family not in missing
    )


def _truetype_files(families: dict) -> dict:
    """The file Matplotlib reads each font in ``families`` (file -> family) from: a TrueType copy of each CFF font.

    A family gets another name in all its copies if the license of any of its
    files reserves a name the family holds.
    """
    cff, reserved = [], {}
    for key, family in families.items():
        try:
            if _truetype.has_cff_outlines(key):
                cff.append(key)
                reserved.setdefault(family, builtins.set()).update(_truetype.reserved_font_names(key))
        except Exception as error:
            raise ValueError(f"{key} can't be read to convert it to TrueType: {error}") from error
    renamed = {family: _truetype.free_family_name(family, names) for family, names in reserved.items()}

    files = {key: key for key in families}
    for key in cff:
        name = renamed[families[key]]
        if (key, name) not in _TRUETYPE_COPIES:
            try:
                _TRUETYPE_COPIES[key, name] = _truetype.truetype_copy(key, name)
            except Exception as error:
                raise ValueError(f"{key} can't be converted to TrueType: {error}") from error
        files[key] = _TRUETYPE_COPIES[key, name]
    for family, name in renamed.items():
        if name:
            _COPY_FAMILIES[family.lower()] = name
        else:
            _COPY_FAMILIES.pop(family.lower(), None)
    return files


def _face(entry) -> tuple:
    return (entry.name.lower(), entry.style, entry.variant, entry.weight, entry.stretch)


def _use_font_file(path: str) -> None:
    """Have Matplotlib draw the fonts in the file at ``path`` from it.

    They take the place of any font Matplotlib has with the same name and
    style, so that this file, and not an installed copy or another file loaded
    earlier, is the one used.
    """
    fonts = font_manager.fontManager.ttflist
    if any(entry.fname == path for entry in fonts):
        return
    before = len(fonts)
    font_manager.fontManager.addfont(path)
    added = fonts[before:]
    faces = {_face(entry) for entry in added}
    fonts[:] = [entry for entry in fonts[:before] if _face(entry) not in faces] + added


def _warn_if_plotly_lacks_fonts() -> None:
    """Warn, once per font, that a Plotly chart can't use a font the theme loaded from a file."""
    for family in _font_families(_CURRENT.font_family):
        key = family.lower()
        if key in _FAMILIES_FROM_FILES and key not in _WARNED_PLOTLY_FONTS:
            _WARNED_PLOTLY_FONTS.add(key)
            warnings.warn(
                f"Plotly charts can't use the font {family!r} from font_files: Plotly "
                "draws text in a browser, which only has the fonts installed on your "
                "system, so it uses another font. Install the font to use it in Plotly charts.",
                UserWarning,
                stacklevel=4,
            )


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


def _text_sizes(theme: Theme) -> dict:
    """Point sizes for text, legend entries and legend titles under ``theme``."""
    text = theme.text_size or _MATPLOTLIB_TEXT_SIZE
    legend = theme.legend_size or text
    return {
        "text": text,
        "legend": legend,
        "legend_title": theme.label_size if theme.legend_size else legend,
    }


def _matplotlib_rc(theme: Theme) -> dict:
    """Every Matplotlib setting ``theme`` controls, as ``rcParams`` values.

    Text and legend sizes the theme leaves as ``None`` get Matplotlib's own
    defaults. The ``"none"`` theme controls nothing.
    """
    if theme.name == "none":
        return {}
    spines_visible = {s: (s in theme.spines) for s in ("top", "right", "left", "bottom")}
    default = mpl.rcParamsDefault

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
        "font.family": _matplotlib_font_family(theme),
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
        "font.size": theme.text_size or default["font.size"],
        "legend.fontsize": theme.legend_size or default["legend.fontsize"],
        "legend.title_fontsize": (
            theme.label_size if theme.legend_size else default["legend.title_fontsize"]
        ),
    }
    if theme.palette:
        rc["axes.prop_cycle"] = mpl.cycler(color=list(theme.palette))
    return rc


def _set_by_user(key: str) -> bool:
    """Whether ``rcParams[key]`` was changed from Matplotlib's default by the user.

    That includes ``plt.rcParams``, style sheets, ``rc_context`` and
    ``matplotlibrc`` files, but not the theme's own values written by
    :func:`apply_globally`.
    """
    value = mpl.rcParams[key]
    if key in _APPLIED_GLOBALLY and value == _APPLIED_GLOBALLY[key]:
        return False
    return value != mpl.rcParamsDefault[key]


def _chart_rc(theme: Theme | None = None) -> dict:
    """The ``rcParams`` a chart is drawn with under ``theme`` (the current one).

    The theme's settings, minus those the user changed, which win, unless the
    theme was set with ``override=True``.
    """
    rc = _matplotlib_rc(theme or _CURRENT)
    if _OVERRIDE:
        return rc
    return {key: value for key, value in rc.items() if not _set_by_user(key)}


def _apply_matplotlib(theme: Theme) -> None:
    """Write ``theme`` into ``rcParams``, keeping settings the user changed."""
    rc = _chart_rc(theme)
    mpl.rcParams.update(rc)
    _APPLIED_GLOBALLY.update({key: mpl.rcParams[key] for key in rc})


def _style_axes(ax, rc: dict) -> None:
    """Give axes made before a chart drew into them the look ``rc`` gives new axes.

    Matplotlib reads spines, gridlines, background, colour cycle and tick
    settings when it creates axes, so axes the caller made outside the
    chart's settings don't have them. Runs under ``rc``, before the chart
    draws, so the chart's own changes still win. Only settings in ``rc`` are
    changed.
    """
    if not rc:
        return
    for side, spine in ax.spines.items():
        if f"axes.spines.{side}" in rc:
            spine.set_visible(rc[f"axes.spines.{side}"])
    if "axes.facecolor" in rc:
        ax.set_facecolor(rc["axes.facecolor"])
    if "axes.axisbelow" in rc:
        ax.set_axisbelow(rc["axes.axisbelow"])
    if "axes.prop_cycle" in rc and not ax.has_data():
        ax.set_prop_cycle(rc["axes.prop_cycle"])
    if "axes.grid" in rc or "axes.grid.axis" in rc:
        ax.grid(False)
        ax.grid(
            mpl.rcParams["axes.grid"],
            which=mpl.rcParams["axes.grid.which"],
            axis=mpl.rcParams["axes.grid.axis"],
        )
    for axis in (ax.xaxis, ax.yaxis):
        axis.reset_ticks()
        axis.get_major_ticks()
        axis.get_minor_ticks()
        if "axes.labelsize" in rc:
            axis.label.set_fontsize(rc["axes.labelsize"])
        if "axes.labelpad" in rc:
            axis.labelpad = rc["axes.labelpad"]
    if "font.family" in rc:
        for text in (ax.title, ax.xaxis.label, ax.yaxis.label):
            text.set_fontfamily(rc["font.family"])


def _plotly_px(points: float) -> float:
    """Theme sizes are points, as in Matplotlib; Plotly sizes are pixels."""
    return points * _PLOTLY_PX_PER_INCH / 72


def _fit_plotly_margins(fig) -> dict | None:
    """Give a Plotly figure room for labels that Plotly's automargin ignores.

    Parallel coordinates, Sankey and polar charts draw labels outside their
    own area (axis names, range values, angular labels) or put the title over
    it, and labels above points that aren't clipped at the plot area, such as
    a network's node labels, reach past it. Their margins are set from the
    current theme's text sizes. Other figures keep the theme's small margins,
    which Plotly widens as needed. Does nothing under ``theme.set("none")``.

    Returns the margins set, in pixels per side, or ``None`` if none were.
    """
    if _CURRENT.name == "none":
        return None
    types = {trace.type for trace in fig.data}
    labelled = [trace for trace in fig.data if _labels_above_points(trace)]
    if not types & _PLOTLY_OUTER_LABEL_TRACES and not labelled:
        return None
    tick, label, title = (
        _plotly_px(size) for size in (_CURRENT.tick_size, _CURRENT.label_size, _CURRENT.title_size)
    )
    top = _PLOTLY_MARGIN + (1.6 * title if fig.layout.title.text else 0)
    left = right = bottom = _PLOTLY_MARGIN
    if "parcoords" in types:
        top += 2.5 * label
        left += 6 * tick
        right += 6 * tick
        bottom += 2 * tick
    if types & {"scatterpolar", "barpolar"}:
        sides = _polar_label_room(fig, _plotly_px(_text_sizes(_CURRENT)["text"]))
        left += sides["left"]
        right += sides["right"]
        top += sides["top"]
        bottom += sides["bottom"]
    if labelled:
        room = _point_label_room(labelled, _plotly_px(_text_sizes(_CURRENT)["text"]))
        top += room["top"]
        left += room["sides"]
        right += room["sides"]
    fig.update_layout(margin=dict(l=left, r=right, t=top, b=bottom))
    return {"left": left, "right": right, "top": top, "bottom": bottom}


def _labels_above_points(trace) -> bool:
    """Whether a scatter trace writes text above its points and lets it reach past the plot area."""
    return (
        trace.type == "scatter"
        and "text" in (trace.mode or "")
        and str(trace.textposition or "").startswith("top")
        and trace.cliponaxis is False
    )


def _point_label_room(traces, font_px: float) -> dict:
    """Pixels that labels above points reach past the plot area: above it, and on each side.

    Plotly keeps whole markers inside the plot area, so a label centred over a
    point at the edge sticks out by half its width less the marker's radius,
    and one over a point at the top by its height plus the radius.
    """
    top = sides = 0.0
    for trace in traces:
        size = trace.marker.size
        radius = (max(size) if isinstance(size, (list, tuple)) else size or 6) / 2
        text_px = trace.textfont.size or font_px
        widest = max((len(str(text)) for text in trace.text or ()), default=0) * _TEXT_WIDTH_PER_PX * text_px
        top = max(top, 1.4 * text_px + radius)
        sides = max(sides, widest / 2 - radius)
    return {"top": top, "sides": max(sides, 0.0)}


def _polar_label_room(fig, font_px: float) -> dict:
    """Pixels the angular labels of a polar chart stick out on each side.

    Labels on the right start at the circle and run right, labels on the
    left run left, and labels near the top or bottom take one line. The
    labels need room on both sides, so a legend goes in a row at the bottom
    of the figure instead of beside the chart, and its height is added there.
    """
    polar = [trace for trace in fig.data if trace.type in {"scatterpolar", "barpolar"}]
    labels = list(dict.fromkeys(str(value) for trace in polar for value in (trace.theta or ())))
    axis = fig.layout.polar.angularaxis
    start = axis.rotation if axis.rotation is not None else 0
    turn = -1 if axis.direction == "clockwise" else 1
    room = {"left": 0.0, "right": 0.0, "top": 0.0, "bottom": 0.0}
    line = 1.5 * font_px
    for index, text in enumerate(labels):
        angle = math.radians(start + turn * 360 * index / max(len(labels), 1))
        width = _TEXT_WIDTH_PER_PX * font_px * len(text) + font_px
        if math.cos(angle) > 0.2:
            room["right"] = max(room["right"], width)
        elif math.cos(angle) < -0.2:
            room["left"] = max(room["left"], width)
        if math.sin(angle) > 0.2:
            room["top"] = line
        elif math.sin(angle) < -0.2:
            room["bottom"] = line
    named = [trace.name for trace in polar if trace.name]
    if fig.layout.showlegend is not False and len(named) > 1:
        room["bottom"] += _plotly_px(_text_sizes(_CURRENT)["legend"]) + _PLOTLY_LEGEND_ROW
        fig.update_layout(
            legend=dict(
                orientation="h",
                xref="container",
                yref="container",
                x=0.5,
                xanchor="center",
                y=0,
                yanchor="bottom",
            )
        )
    return room


def _plotly_default_wins() -> bool:
    """Whether Plotly's default template goes over the theme's.

    It does if the user chose it, unless the theme was set with
    ``override=True``.
    """
    default = pio.templates.default
    chosen_by_user = default is not None and not (
        isinstance(default, str) and default in _PLOTLY_DEFAULT_TEMPLATES
    )
    return chosen_by_user and not _OVERRIDE


def _apply_plotly(theme: Theme) -> None:
    """Register ``theme`` as the ``"plotify"`` template and make it the default.

    A default template the user chose is kept, unless the theme was set with
    ``override=True``.
    """
    pio.templates["plotify"] = _plotly_template(theme)
    if not _plotly_default_wins():
        pio.templates.default = "plotify"


@contextmanager
def _plotly_chart_template():
    """Make the current theme Plotly's default template while a chart is built.

    Plotly gives a figure its template when the figure is created, so the
    default only needs changing until then, and is put back afterwards. A
    default template the user chose goes over the theme's, unless the theme
    was set with ``override=True``.
    """
    previous = pio.templates.default
    if _CURRENT.name != "none":
        template = _plotly_template(_CURRENT)
        if _plotly_default_wins():
            template = pio.templates.merge_templates(template, previous)
        pio.templates.default = template
    try:
        yield
    finally:
        pio.templates.default = previous


def _plotly_template(theme: Theme) -> go.layout.Template:
    """A Plotly template that mirrors ``theme``.

    Notes
    -----
    We deliberately do **not** set ``tickformat`` on the axes. Setting a
    numeric format such as ``"~s"`` here would apply globally and break
    date axes (they would render as ``"~s"`` literals). Plotly already
    auto-detects axis types and formats accordingly; users who want SI
    suffixes on a specific numeric axis can opt in per-plot via
    ``fig.update_yaxes(tickformat="~s")``.
    """
    sizes = _text_sizes(theme)
    family = _css_font_family(theme.font_family)

    px = _plotly_px
    # An explicit standoff places the axis title under the tick labels, so
    # automargin measures it; without one Plotly pins it to the margin's edge.
    axis_text = dict(
        title=dict(font=dict(size=px(theme.label_size)), standoff=px(_AXIS_TITLE_GAP)),
        tickfont=dict(size=px(theme.tick_size)),
        automargin=True,
    )
    template = go.layout.Template()
    template.layout = go.Layout(
        colorway=list(theme.palette),
        plot_bgcolor=theme.background,
        paper_bgcolor=theme.background,
        font=dict(family=family, size=px(sizes["text"])),
        title=dict(
            font=dict(family=family, size=px(theme.title_size)),
            automargin=True,
            pad=dict(t=_PLOTLY_MARGIN),
        ),
        margin=dict(l=_PLOTLY_MARGIN, r=_PLOTLY_MARGIN, t=_PLOTLY_MARGIN, b=_PLOTLY_MARGIN),
        legend=dict(
            font=dict(size=px(sizes["legend"])),
            title=dict(font=dict(size=px(sizes["legend_title"]))),
        ),
        xaxis=dict(
            gridcolor=theme.grid_color,
            zeroline=False,
            showline="bottom" in theme.spines,
            linecolor="#444444",
            **axis_text,
        ),
        yaxis=dict(
            gridcolor=theme.grid_color,
            zeroline=False,
            showline="left" in theme.spines,
            linecolor="#444444",
            **axis_text,
        ),
    )
    return template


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
    "JOURNAL",
    "NONE",
    "register",
    "get_current",
    "set",
    "apply_globally",
    "apply_current",
    "apply_smart_ticks",
    "apply_smart_ticks_to_current_axes",
    "smart_formatter",
]
