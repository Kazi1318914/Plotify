"""Tests for themes that bring their own font files (``Theme(font_files=...)``).

A paper's body font often isn't installed: it comes with a LaTeX template or
a TeX distribution. Matplotlib only finds installed fonts, and falls back to
DejaVu Sans for any other. The fonts here are copies of Matplotlib's own
DejaVu Serif under a new name each test, so Matplotlib doesn't know them until
the theme loads them.
"""

import io
import re
import warnings
import zlib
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


def cff_font(source, path, family, style="Regular", copyright=None):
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
    postscript = family.replace(" ", "") + "-" + style
    builder.setupCFF(postscript, {"FullName": f"{family} {style}"}, charstrings, {})
    builder.setupHorizontalMetrics({name: original["hmtx"][name] for name in order})
    builder.setupHorizontalHeader(ascent=original["hhea"].ascent, descent=original["hhea"].descent)
    names = {"familyName": family, "styleName": style, "psName": postscript}
    if copyright:
        names["copyright"] = copyright
    builder.setupNameTable(names)
    builder.setupOS2(
        usWeightClass=original["OS/2"].usWeightClass,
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


# ---- convert_cff ---------------------------------------------------------

@pytest.fixture(autouse=True)
def _copies_in_a_fresh_cache(monkeypatch, tmp_path):
    """TrueType copies go to a cache folder of the test's own, and none are remembered from other tests."""
    cache = tmp_path / "matplotlib-cache"
    monkeypatch.setattr(matplotlib, "get_cachedir", lambda: str(cache))
    monkeypatch.setattr(theme, "_TRUETYPE_COPIES", {})
    monkeypatch.setattr(theme, "_COPY_FAMILIES", {})
    return cache


@pytest.fixture
def cff_regular(tmp_path, family):
    return cff_font(MATPLOTLIB_FONTS / "DejaVuSerif.ttf", tmp_path / "cff" / "Regular.otf", family)


@pytest.fixture
def cff_bold(tmp_path, family):
    return cff_font(MATPLOTLIB_FONTS / "DejaVuSerif-Bold.ttf", tmp_path / "cff" / "Bold.otf", family, style="Bold")


def converting(family, font_files):
    return paper_theme(family, font_files, convert_cff=True)


def font_programs(pdf):
    """The outlines of each font program a PDF embeds as TrueType (``/FontFile2``): ``"glyf"`` or ``"CFF"``."""
    data = Path(pdf).read_bytes()
    kinds = []
    for number in re.findall(rb"/FontFile2\s+(\d+)\s+0\s+R", data):
        stream = re.search(rb"\n" + number + rb" 0 obj\s*<<(.*?)>>\s*stream\r?\n(.*?)\r?\nendstream", data, re.S)
        program = zlib.decompress(stream.group(2)) if b"/FlateDecode" in stream.group(1) else stream.group(2)
        font = TTFont(io.BytesIO(program))
        kinds.append("glyf" if "glyf" in font else "CFF" if "CFF " in font else sorted(font.keys()))
    return kinds


def eps_font_programs(eps):
    """What each Type 42 font in an EPS file starts with: ``"TrueType"`` or ``"CFF"`` (``OTTO``)."""
    starts = re.findall(rb"/sfnts\s*\[\s*<([0-9A-Fa-f]{8})", Path(eps).read_bytes())
    return [{b"00010000": "TrueType", b"4f54544f": "CFF"}.get(start.lower(), start) for start in starts]


def copies(cache):
    return sorted((cache / "plotify-truetype").glob("*.ttf"))


def test_premise_matplotlib_embeds_cff_outlines_as_a_truetype_font_program(family, cff_regular, tmp_path):
    theme.set(paper_theme(family, (cff_regular,)))
    assert font_programs(chart().save_plot("chart.pdf", folder=str(tmp_path))) == ["CFF"]


def test_with_convert_cff_pdfs_embed_truetype_outlines(family, cff_regular, cff_bold, tmp_path):
    theme.set(converting(family, (cff_regular, cff_bold)))
    pdf = chart().save_plot("chart.pdf", folder=str(tmp_path))
    assert font_programs(pdf) == ["glyf", "glyf"]
    prefix = family.replace(" ", "")
    assert embedded_fonts(pdf)[1] == [f"{prefix}-Bold", f"{prefix}-Regular"]


def test_premise_matplotlib_puts_cff_outlines_in_type42_fonts_in_eps_files(family, cff_regular, tmp_path):
    theme.set(paper_theme(family, (cff_regular,)))
    assert eps_font_programs(chart().save_plot("chart.eps", folder=str(tmp_path))) == ["CFF"]


def test_with_convert_cff_eps_files_hold_truetype_fonts(family, cff_regular, cff_bold, tmp_path):
    theme.set(converting(family, (cff_regular, cff_bold)))
    assert eps_font_programs(chart().save_plot("chart.eps", folder=str(tmp_path))) == ["TrueType", "TrueType"]


def test_charts_draw_text_from_copies_in_matplotlibs_cache_folder(family, cff_regular, cff_bold, _copies_in_a_fresh_cache):
    theme.set(converting(family, (cff_regular, cff_bold)))
    used = font_files_used(chart().fig)
    made = copies(_copies_in_a_fresh_cache)
    assert len(made) == 2
    assert set(used.values()) == set(made)
    assert TTFont(used["Error rate"])["name"].getDebugName(2) == "Bold"


def test_text_is_as_wide_with_the_copy_as_with_the_cff_font(family, cff_regular, cff_bold, tmp_path):
    def text_boxes(font_theme):
        theme.set(font_theme)
        fig = chart().fig
        fig.set_dpi(300)
        renderer = fig.canvas.get_renderer()
        return {text.get_text(): text.get_window_extent(renderer) for text in fig.findobj(Text) if text.get_text() and text.get_visible()}

    cff = text_boxes(paper_theme(family, (cff_regular, cff_bold)))
    truetype = text_boxes(converting(family, (cff_regular, cff_bold)))
    assert cff.keys() == truetype.keys()
    for text, box in cff.items():
        assert truetype[text].width == pytest.approx(box.width, abs=1), text
        assert truetype[text].height == pytest.approx(box.height, abs=1), text


def test_each_font_is_converted_once_across_sessions(family, cff_regular, monkeypatch, _copies_in_a_fresh_cache):
    from plotify import _truetype

    drawn = []
    real = _truetype._draw_as_truetype
    monkeypatch.setattr(_truetype, "_draw_as_truetype", lambda font: (drawn.append(font), real(font)))
    theme.set(converting(family, (cff_regular,)))
    theme.set("publication")
    theme._TRUETYPE_COPIES.clear()
    theme.set(converting(family, (cff_regular,)))
    assert len(drawn) == 1
    assert len(copies(_copies_in_a_fresh_cache)) == 1


def test_truetype_files_are_loaded_as_they_are(family, regular, _copies_in_a_fresh_cache):
    theme.set(converting(family, (regular,)))
    assert set(font_files_used(chart().fig).values()) == {regular}
    assert copies(_copies_in_a_fresh_cache) == []


def test_a_theme_without_convert_cff_uses_the_cff_file_again(family, cff_regular, _copies_in_a_fresh_cache):
    plain, converted = paper_theme(family, (cff_regular,)), converting(family, (cff_regular,))
    theme.set(converted)
    assert set(font_files_used(chart().fig).values()) == set(copies(_copies_in_a_fresh_cache))
    theme.set(plain)
    assert set(font_files_used(chart().fig).values()) == {cff_regular.resolve()}
    theme.set(converted)
    assert set(font_files_used(chart().fig).values()) == set(copies(_copies_in_a_fresh_cache))


def test_a_font_file_takes_the_place_of_a_font_matplotlib_already_has(family, regular, tmp_path):
    installed = renamed_font(MATPLOTLIB_FONTS / "DejaVuSerif.ttf", tmp_path / "installed" / "Regular.ttf", family, "Regular")
    font_manager.fontManager.addfont(str(installed))
    theme.set(paper_theme(family, (regular,)))
    assert set(font_files_used(chart().fig).values()) == {regular}


def test_a_family_name_the_license_reserves_is_not_used_by_the_copy(family, tmp_path):
    reserved = family.split()[0]
    font = cff_font(
        MATPLOTLIB_FONTS / "DejaVuSerif.ttf", tmp_path / "cff" / "Regular.otf", family,
        copyright=f"Copyright 2027 The Test Authors, with Reserved Font Name \u201c{reserved}\u201d.",
    )
    theme.set(converting(family, (font,)))
    used = set(font_files_used(chart().fig).values())
    assert len(used) == 1
    copy_family = font_manager.get_font(str(used.pop())).family_name
    assert reserved not in copy_family
    assert copy_family == family.replace(reserved, "").strip() + " TrueType"
    _, names = embedded_fonts(chart().save_plot("chart.pdf", folder=str(tmp_path)))
    assert names and not any(reserved in name for name in names)


def test_a_license_file_next_to_the_fonts_can_reserve_the_name(family, tmp_path):
    reserved = family.split()[0]
    font = cff_font(MATPLOTLIB_FONTS / "DejaVuSerif.ttf", tmp_path / "release" / "otf" / "Regular.otf", family)
    (tmp_path / "release" / "OFL.txt").write_text(
        f'Copyright 2027 The Test Authors,\nwith Reserved Font Name "{reserved}".\n\n'
        "This Font Software is licensed under the SIL Open Font License, Version 1.1.\n"
    )
    theme.set(converting(family, (font,)))
    used = set(font_files_used(chart().fig).values())
    assert reserved not in font_manager.get_font(str(used.pop())).family_name


def test_names_reserved_for_other_fonts_are_kept(family, tmp_path):
    font = cff_font(
        MATPLOTLIB_FONTS / "DejaVuSerif.ttf", tmp_path / "cff" / "Regular.otf", family,
        copyright='Copyright 2027 The Test Authors, with Reserved Font Name "Linux Libertine", "Biolinum".',
    )
    theme.set(converting(family, (font,)))
    _, names = embedded_fonts(chart().save_plot("chart.pdf", folder=str(tmp_path)))
    assert names == [family.replace(" ", "") + "-Regular"]


def test_every_copy_of_a_family_is_renamed_if_one_file_reserves_the_name(family, tmp_path):
    reserved = family.split()[0]
    regular = cff_font(
        MATPLOTLIB_FONTS / "DejaVuSerif.ttf", tmp_path / "cff" / "Regular.otf", family,
        copyright=f"Copyright 2027 The Test Authors, with Reserved Font Name {reserved}.",
    )
    bold = cff_font(MATPLOTLIB_FONTS / "DejaVuSerif-Bold.ttf", tmp_path / "cff" / "Bold.otf", family, style="Bold")
    theme.set(converting(family, (regular, bold)))
    used = font_files_used(chart().fig)
    families = {font_manager.get_font(str(path)).family_name for path in used.values()}
    assert len(families) == 1 and reserved not in families.pop()
    assert TTFont(used["Error rate"])["name"].getDebugName(2) == "Bold"


@pytest.mark.parametrize(
    "license_text, reserved",
    [
        ('Copyright 2024 The Libertinus Project Authors,\nwith Reserved Font Name "Linux Libertine", "Biolinum", "STIX Fonts".\n\nThis Font Software is licensed',
         {"Linux Libertine", "Biolinum", "STIX Fonts"}),
        ("Copyright 2014 - 2023 Adobe (http://www.adobe.com/), with Reserved Font Name \u2018Source\u2019.", {"Source"}),
        ("Copyright (c) 2011, Pablo Impallari, with Reserved Font Names Libre Baskerville.", {"Libre Baskerville"}),
        ("Digitized data copyright 2012, The Mozilla Foundation, with Reserved Font Name < Fira >", {"Fira"}),
        ("Copyright 2020 X, with Reserved Font Name Foo. This Font Software is licensed under the SIL Open Font License, Version 1.1.", {"Foo"}),
        ('"Reserved Font Name" refers to any names specified as such after the copyright statement(s).', set()),
        ("No Modified Version of the Font Software may use the Reserved Font Name(s) unless explicit", set()),
    ],
)
def test_reserved_font_names_are_read_from_the_license_text(license_text, reserved, tmp_path):
    from plotify import _truetype

    font = cff_font(MATPLOTLIB_FONTS / "DejaVuSerif.ttf", tmp_path / "fonts" / "Regular.otf", "Plotify License Test")
    (tmp_path / "fonts" / "LICENSE.txt").write_text(license_text)
    assert _truetype.reserved_font_names(str(font)) == reserved


@pytest.mark.parametrize(
    "family, reserved, renamed",
    [
        ("Source Serif 4", {"Source"}, "Serif 4 TrueType"),
        ("Libre Baskerville", {"Libre Baskerville"}, "LB TrueType"),
        ("Libertinus Serif", {"Linux Libertine", "Biolinum", "STIX Fonts"}, None),
        ("Sourcely", {"Source"}, None),
    ],
)
def test_a_reserved_name_is_left_out_of_the_copys_family_name(family, reserved, renamed):
    from plotify import _truetype

    assert _truetype.free_family_name(family, reserved) == renamed


def test_a_font_that_cannot_be_converted_raises_and_keeps_the_theme(family, cff_regular, monkeypatch):
    from plotify import _truetype

    def fail(font):
        raise KeyError("broken table")

    monkeypatch.setattr(_truetype, "_draw_as_truetype", fail)
    theme.set("journal")
    with pytest.raises(ValueError, match=r"Regular\.otf can't be converted to TrueType"):
        theme.set(converting(family, (cff_regular,)))
    assert theme.get_current().name == "journal"
