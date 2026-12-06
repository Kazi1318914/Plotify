"""Tests that save_plot writes the chart the user sees, at the requested size.

The Seaborn/Matplotlib backend must save the figure as drawn, including edits
made through ``plot.fig`` and Plotify's tick formatting, and leave the figure
itself unchanged.
"""

import re
import xml.etree.ElementTree as ET

import matplotlib
import matplotlib.pyplot as plt
import pandas as pd
import pytest
from PIL import Image

from plotify import ScatterPlot, theme

MILLIONS = pd.DataFrame(
    {"x": [1, 2, 3, 4], "y": [1_000_000, 2_500_000, 1_800_000, 4_000_000]}
)


def _scatter():
    return ScatterPlot(MILLIONS, x="x", y="y")


def _save_svg(plot, tmp_path, size=(10, 6)):
    # Write text as <text> elements instead of paths so it can be searched.
    with matplotlib.rc_context({"svg.fonttype": "none"}):
        return plot.save_plot("chart.svg", folder=str(tmp_path), size=size)


def _svg_texts(path):
    root = ET.parse(path).getroot()
    return {
        "".join(el.itertext()).strip()
        for el in root.iter("{http://www.w3.org/2000/svg}text")
    }


def _png_inches(path):
    with Image.open(path) as img:
        dpi_x, dpi_y = img.info["dpi"]
        return img.width / dpi_x, img.height / dpi_y


def _png_is_blank(path):
    with Image.open(path) as img:
        rgba = img.convert("RGBA")
    on_white = Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba)
    darkest, _ = on_white.convert("L").getextrema()
    return darkest >= 250


def test_save_keeps_edits_made_through_fig(tmp_path):
    plot = _scatter()
    ax = plot.fig.axes[0]
    ax.set_ylabel("Edited y label")
    ax.annotate("Peak", xy=(4, 4_000_000))
    assert {"Edited y label", "Peak"} <= _svg_texts(_save_svg(plot, tmp_path))


def test_save_keeps_smart_tick_labels(tmp_path):
    plot = _scatter()
    saved = _svg_texts(_save_svg(plot, tmp_path, size=(10, 6)))

    plot.fig.set_size_inches(10, 6)
    plot.fig.canvas.draw()
    ax = plot.fig.axes[0]
    low, high = sorted(ax.get_ylim())
    on_screen = {
        label.get_text()
        for tick, label in zip(ax.get_yticks(), ax.get_yticklabels())
        if low <= tick <= high  # ticks outside the limits are not drawn
    } - {""}

    assert any(label.endswith("M") for label in on_screen)
    assert on_screen <= saved


def test_save_leaves_the_figure_size_unchanged(tmp_path):
    plot = _scatter()
    before = tuple(plot.fig.get_size_inches())
    plot.save_plot("chart.png", folder=str(tmp_path), size=(4, 3))
    assert tuple(plot.fig.get_size_inches()) == pytest.approx(before)


def test_repeated_saves_use_each_requested_size(tmp_path):
    plot = _scatter()
    for size in [(4, 3), (8, 5)]:
        out = plot.save_plot(f"chart_{size[0]}x{size[1]}.png", folder=str(tmp_path), size=size)
        assert _png_inches(out) == pytest.approx(size, abs=0.02)


def test_save_works_after_pyplot_figures_are_closed(tmp_path):
    """Jupyter's inline backend closes figures after each cell is shown."""
    plot = _scatter()
    plt.close("all")
    out = plot.save_plot("chart.png", folder=str(tmp_path))
    assert not _png_is_blank(out)


def _page_size(path):
    """Page size of a saved SVG (width, height attributes) or PDF (MediaBox)."""
    if path.endswith(".svg"):
        root = ET.parse(path).getroot()
        return root.get("width"), root.get("height")
    return re.findall(rb"/MediaBox\s*\[([^\]]+)\]", open(path, "rb").read())[0]


@pytest.mark.parametrize("backend", ["seaborn", "plotly"])
@pytest.mark.parametrize("ext", ["png", "jpg"])
def test_dpi_sets_pixels_and_recorded_resolution(backend, ext, tmp_path, request):
    if backend == "plotly":
        request.getfixturevalue("kaleido_server")
    plot = ScatterPlot(MILLIONS, x="x", y="y", backend=backend)
    out = plot.save_plot(f"chart.{ext}", folder=str(tmp_path), size=(4, 3), dpi=150)
    with Image.open(out) as img:
        img.load()
        assert img.size == (600, 450)
        # PNG stores whole pixels per metre, so 150 dpi reads back as 150.012.
        assert img.info["dpi"] == pytest.approx((150, 150), abs=0.05)


@pytest.mark.parametrize("backend", ["seaborn", "plotly"])
@pytest.mark.parametrize("ext", ["svg", "pdf"])
def test_dpi_leaves_vector_page_size_alone(backend, ext, tmp_path, request):
    if backend == "plotly":
        request.getfixturevalue("kaleido_server")
    plot = ScatterPlot(MILLIONS, x="x", y="y", backend=backend)
    low = plot.save_plot(f"low.{ext}", folder=str(tmp_path), size=(4, 3), dpi=100)
    high = plot.save_plot(f"high.{ext}", folder=str(tmp_path), size=(4, 3), dpi=300)
    assert _page_size(low) == _page_size(high)


@pytest.mark.parametrize("dpi", [0, -72, float("nan"), float("inf"), "300", True, None])
def test_rejects_an_invalid_dpi(dpi, tmp_path):
    plot = ScatterPlot(MILLIONS, x="x", y="y")
    with pytest.raises(ValueError, match="dpi"):
        plot.save_plot("chart.png", folder=str(tmp_path / "out"), dpi=dpi)
    assert not (tmp_path / "out").exists()


def test_png_resolution_is_replaced_not_duplicated(tmp_path):
    from plotify.base import _png_with_dpi

    path = tmp_path / "chart.png"
    plt.figure(figsize=(2, 1)).savefig(path, dpi=100)
    path.write_bytes(_png_with_dpi(path.read_bytes(), 250))

    assert path.read_bytes().count(b"pHYs") == 1
    with Image.open(path) as img:
        img.load()
        assert img.info["dpi"] == pytest.approx((250, 250), abs=0.05)


@pytest.mark.filterwarnings("ignore:The PostScript backend does not support transparency")
def test_eps_text_uses_truetype_fonts(tmp_path):
    """Each font's type is the first ``/FontType`` in its definition.

    Matplotlib 3.7 also puts a Type 3 fallback inside each Type 42 font, for
    printers without a TrueType rasterizer, so the whole file can't simply be
    searched for ``/FontType 3``.
    """
    out = ScatterPlot(MILLIONS, x="x", y="y", title="A title").save_plot("chart.eps", folder=str(tmp_path))
    definitions = open(out, "rb").read().split(b"definefont")
    font_types = [
        re.search(rb"/FontType\s+(\d+)", definition).group(1)
        for definition in definitions
        if b"/FontName" in definition
    ]
    assert font_types
    assert set(font_types) == {b"42"}


@pytest.mark.parametrize("theme_name", ["publication", "none"])
def test_pdf_fonts_leave_global_settings_alone(theme_name, tmp_path):
    theme.set(theme_name)
    try:
        plot = ScatterPlot(MILLIONS, x="x", y="y", title="A title")
        before = matplotlib.rcParams.copy()
        out = plot.save_plot("chart.pdf", folder=str(tmp_path))
        changed = sorted(key for key in before if matplotlib.rcParams[key] != before[key])
    finally:
        theme.set("publication")
    assert changed == []
    assert not re.search(rb"/Subtype\s*/Type3", open(out, "rb").read())
