"""Tests for themes that bring their own font files (``Theme(font_files=...)``).

A paper's body font often isn't installed: it comes with a LaTeX template or
a TeX distribution. Matplotlib only finds installed fonts, and falls back to
DejaVu Sans for any other. The fonts here are copies of Matplotlib's own
DejaVu Serif under a new name each test, so Matplotlib doesn't know them until
the theme loads them.
"""

import re
import warnings
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import pandas as pd
import pytest
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.ttLib import TTFont
from matplotlib import font_manager
from matplotlib.text import Text

from plotify import theme
from plotify.categorical import BarPlot
from plotify.timeseries import LineChart

MATPLOTLIB_FONTS = Path(matplotlib.get_data_path()) / "fonts" / "ttf"


@pytest.fixture(autouse=True)
def _restore_theme(monkeypatch):
    monkeypatch.setattr(theme, "_WARNED_PLOTLY_FONTS", set(), raising=False)
    yield
    theme.set("publication")


@pytest.fixture
def family(request):
    """A font family name no other test uses, so fonts loaded by one test don't help another."""
    return "Plotify Test " + re.sub(r"[^A-Za-z]", "", request.node.name.title())[:40]


def renamed_font(source, path, family, style):
    """A copy of the TrueType font ``source`` under the name ``family``, saved to ``path``."""
    font = TTFont(source)
    names = {1: family, 2: style, 4: f"{family} {style}", 6: family.replace(" ", "") + "-" + style, 16: family, 17: style}
    for record in font["name"].names:
        if record.nameID in names:
            record.string = names[record.nameID]
    path.parent.mkdir(parents=True, exist_ok=True)
    font.save(path)
    return path


def cff_font(source, path, family):
    """A font with CFF (PostScript) outlines, as most OpenType fonts from TeX have, built from ``source``."""
    original = TTFont(source)
    glyphs = original.getGlyphSet()
    cmap = {code: name for code, name in original.getBestCmap().items() if 32 <= code < 127 or code == 0x2212}
    order = [".notdef"] + sorted(set(cmap.values()) - {".notdef"})
    charstrings = {}
    for name in order:
        pen = T2CharStringPen(glyphs[name].width, glyphs)
        glyphs[name].draw(pen)
        charstrings[name] = pen.getCharString()
    builder = FontBuilder(original["head"].unitsPerEm, isTTF=False)
    builder.setupGlyphOrder(order)
    builder.setupCharacterMap(cmap)
    builder.setupCFF(family.replace(" ", "") + "-Regular", {"FullName": f"{family} Regular"}, charstrings, {})
    builder.setupHorizontalMetrics({name: original["hmtx"][name] for name in order})
    builder.setupHorizontalHeader(ascent=original["hhea"].ascent, descent=original["hhea"].descent)
    builder.setupNameTable({"familyName": family, "styleName": "Regular", "psName": family.replace(" ", "") + "-Regular"})
    builder.setupOS2(
        sTypoAscender=original["OS/2"].sTypoAscender,
        sTypoDescender=original["OS/2"].sTypoDescender,
        usWinAscent=original["OS/2"].usWinAscent,
        usWinDescent=original["OS/2"].usWinDescent,
    )
    builder.setupPost()
    path.parent.mkdir(parents=True, exist_ok=True)
    builder.save(path)
    return path


@pytest.fixture
def regular(tmp_path, family):
    return renamed_font(MATPLOTLIB_FONTS / "DejaVuSerif.ttf", tmp_path / "fonts" / "Regular.ttf", family, "Regular")


@pytest.fixture
def bold(tmp_path, family):
    return renamed_font(MATPLOTLIB_FONTS / "DejaVuSerif-Bold.ttf", tmp_path / "fonts" / "Bold.ttf", family, "Bold")


def paper_theme(family, font_files, **kwargs):
    return theme.Theme(name="paper", palette=("#0072B2",), font_family=family, font_files=font_files, **kwargs)


def chart(**kwargs):
    data = pd.DataFrame({"month": pd.date_range("2024-01-01", periods=6, freq="MS"), "rate": [0.1, 0.4, 0.3, 0.6, 0.5, 0.8]})
    return LineChart(data, x="month", y="rate", title="Error rate", **kwargs)


def font_files_used(fig):
    """The font file each piece of text in ``fig`` is drawn with."""
    return {
        text.get_text(): Path(font_manager.findfont(text.get_fontproperties(), fallback_to_default=False))
        for text in fig.findobj(Text)
        if text.get_text() and text.get_visible()
    }


def embedded_fonts(pdf):
    data = Path(pdf).read_bytes()
    return data, sorted({name.decode() for name in re.findall(rb"/BaseFont\s*/(?:[A-Z]{6}\+)?([^\s/>\]]+)", data)})


def _found(family):
    try:
        font_manager.findfont(font_manager.FontProperties(family=[family]), fallback_to_default=False)
        return True
    except ValueError:
        return False


def test_matplotlib_does_not_know_the_test_font_until_the_theme_loads_it(family, regular):
    assert not _found(family)
    theme.set(paper_theme(family, (regular,)))
    assert _found(family)


def test_charts_draw_every_text_in_the_font_from_the_file(family, regular, bold):
    theme.set(paper_theme(family, (regular, bold)))
    used = font_files_used(chart().fig)
    assert used, "the chart has no text"
    assert used.pop("Error rate") == bold
    assert set(used.values()) == {regular}


def test_a_folder_of_font_files_loads_every_font_in_it(family, regular, bold):
    theme.set(paper_theme(family, (regular.parent,)))
    used = font_files_used(chart().fig)
    assert used["Error rate"] == bold
    assert regular in used.values()


@pytest.mark.parametrize("kind", ["truetype", "cff"])
def test_pdf_embeds_the_font_as_truetype_not_type3(kind, family, regular, tmp_path):
    font = regular if kind == "truetype" else cff_font(MATPLOTLIB_FONTS / "DejaVuSerif.ttf", tmp_path / "cff" / "Regular.otf", family)
    theme.set(paper_theme(family, (font,)))
    data, names = embedded_fonts(chart().save_plot("chart.pdf", folder=str(tmp_path)))
    assert names == [family.replace(" ", "") + "-Regular"]
    assert not re.search(rb"/Subtype\s*/Type3", data)
    assert re.search(rb"/Subtype\s*/(TrueType|CIDFontType2)", data)


def test_a_single_path_is_one_font_file(family, regular):
    paper = paper_theme(family, regular)
    assert paper.font_files == (str(regular),)
    assert paper_theme(family, str(regular)).font_files == (str(regular),)


def test_each_font_file_is_loaded_once(family, regular, bold, monkeypatch):
    loaded = []
    real = font_manager.fontManager.addfont
    monkeypatch.setattr(font_manager.fontManager, "addfont", lambda path: (loaded.append(Path(path)), real(path)))
    paper = paper_theme(family, (regular, bold))
    theme.set(paper)
    theme.set("publication")
    theme.set(paper)
    chart()
    assert sorted(loaded) == sorted([regular.resolve(), bold.resolve()])


def test_a_missing_font_file_raises_and_keeps_the_theme(family, tmp_path):
    theme.set("journal")
    with pytest.raises(FileNotFoundError, match="nowhere.ttf"):
        theme.set(paper_theme(family, (tmp_path / "nowhere.ttf",)))
    assert theme.get_current().name == "journal"


def test_a_file_that_is_not_a_font_raises(family, tmp_path):
    broken = tmp_path / "Broken.ttf"
    broken.write_text("not a font")
    with pytest.raises(ValueError, match="Broken.ttf"):
        theme.set(paper_theme(family, (broken,)))
    assert theme.get_current().name == "publication"


def test_a_folder_without_font_files_raises(family, tmp_path):
    (tmp_path / "notes.txt").write_text("no fonts here")
    with pytest.raises(ValueError, match="No font files"):
        theme.set(paper_theme(family, (tmp_path,)))


def test_a_font_family_not_in_the_files_raises_and_names_the_files_fonts(family, regular):
    with pytest.raises(ValueError, match=rf"'Wrong Name'.*'{family}'"):
        theme.set(paper_theme("Wrong Name", (regular,)))
    assert theme.get_current().name == "publication"


def test_a_font_matplotlib_cannot_find_warns_when_the_theme_is_set(family):
    with pytest.warns(UserWarning, match=rf"can't find the font '{family}'.*font_files"):
        theme.set(theme.Theme(name="missing", palette=("#0072B2",), font_family=family))


def test_installed_and_generic_fonts_do_not_warn():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        theme.set(theme.Theme(name="generic", palette=("#0072B2",), font_family="serif"))
        theme.set(theme.Theme(name="bundled", palette=("#0072B2",), font_family="DejaVu Serif, sans-serif"))
        theme.set("journal")


def test_loading_fonts_leaves_matplotlib_settings_alone(family, regular, tmp_path):
    before = dict(matplotlib.rcParams)
    theme.set(paper_theme(family, (regular,)))
    chart().save_plot("chart.png", folder=str(tmp_path))
    assert dict(matplotlib.rcParams) == before


def test_plotly_charts_warn_once_that_the_font_needs_installing(family, regular):
    theme.set(paper_theme(family, (regular,)))
    data = pd.DataFrame({"cat": list("ABC"), "val": [3, 5, 2]})
    with pytest.warns(UserWarning, match=rf"'{family}'.*install"):
        BarPlot(data, x="cat", y="val", backend="plotly")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        BarPlot(data, x="cat", y="val", backend="plotly")
        chart()
        plt.close("all")
