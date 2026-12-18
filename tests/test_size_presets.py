"""Journal size presets for save_plot: ``size="single-column"`` and friends."""

import math

import matplotlib.pyplot as plt
import pandas as pd
import pytest
from PIL import Image

import plotify
from plotify import BarPlot, Boxplot, ScatterPlot
from tests.test_contract import _page_inches

DF = pd.DataFrame({"cat": list("AABBCC"), "val": [1, 2, 3, 4, 5, 6]})


def _bar(backend):
    return BarPlot(DF, x="cat", y="val", backend=backend)


def test_presets_are_one_and_two_journal_columns_wide():
    assert plotify.SIZE_PRESETS == {
        "single-column": (3.5, 2.625),
        "double-column": (7.2, 5.4),
    }


@pytest.mark.parametrize("preset", ["single-column", "double-column"])
@pytest.mark.parametrize("backend", ["seaborn", "plotly"])
def test_png_has_the_preset_size(backend, preset, tmp_path, request):
    if backend == "plotly":
        request.getfixturevalue("kaleido_server")
    out = _bar(backend).save_plot("chart.png", folder=str(tmp_path), size=preset, dpi=200)
    width, height = plotify.SIZE_PRESETS[preset]
    with Image.open(out) as img:
        assert img.size == (round(width * 200), round(height * 200))


@pytest.mark.parametrize("preset", ["single-column", "double-column"])
@pytest.mark.parametrize("backend", ["seaborn", "plotly"])
def test_pdf_page_has_the_preset_size(backend, preset, tmp_path, request):
    if backend == "plotly":
        request.getfixturevalue("kaleido_server")
    out = _bar(backend).save_plot("chart.pdf", folder=str(tmp_path), size=preset)
    assert _page_inches(out) == pytest.approx(plotify.SIZE_PRESETS[preset], abs=0.01)


@pytest.mark.parametrize("backend", ["seaborn", "plotly"])
def test_preset_width_with_your_own_height(backend, tmp_path, request):
    if backend == "plotly":
        request.getfixturevalue("kaleido_server")
    out = _bar(backend).save_plot("chart.png", folder=str(tmp_path), size=("double-column", 3), dpi=200)
    with Image.open(out) as img:
        assert img.size == (1440, 600)


def test_saving_with_a_preset_keeps_the_figure_size(tmp_path):
    plot = _bar("seaborn")
    before = tuple(plot.fig.get_size_inches())
    plot.save_plot("chart.png", folder=str(tmp_path), size="single-column")
    assert tuple(plot.fig.get_size_inches()) == pytest.approx(before)


def test_presets_size_your_own_multi_panel_figure(tmp_path):
    fig, (left, right) = plt.subplots(
        1, 2, figsize=plotify.SIZE_PRESETS["double-column"], layout="constrained"
    )
    Boxplot(DF, x="cat", y="val", ax=left, title="(a)")
    plot = ScatterPlot(DF.assign(x=range(6)), x="x", y="val", ax=right, title="(b)")
    out = plot.save_plot("figure.pdf", folder=str(tmp_path), size=("double-column", 3))
    assert _page_inches(out) == pytest.approx((7.2, 3), abs=0.01)


@pytest.mark.parametrize(
    "size",
    [
        "triple-column",
        "Single-Column",
        ("single-column",),
        ("single-column", 2, 3),
        (0, 3),
        (4, -1),
        (math.nan, 3),
        (4, math.inf),
        ("single-column", "tall"),
        (True, 3),
        ("4", "3"),
        4,
        None,
    ],
    ids=repr,
)
def test_rejects_an_invalid_size(size, tmp_path):
    with pytest.raises(ValueError, match="size"):
        _bar("seaborn").save_plot("chart.png", folder=str(tmp_path / "out"), size=size)
    assert not (tmp_path / "out").exists()


def test_unknown_preset_error_names_the_presets(tmp_path):
    with pytest.raises(ValueError, match="'single-column'.*'double-column'"):
        _bar("seaborn").save_plot("chart.png", folder=str(tmp_path), size="triple-column")
