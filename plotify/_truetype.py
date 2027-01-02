"""TrueType copies of fonts with CFF outlines, for ``Theme(convert_cff=True)``.

Plotify has Matplotlib embed fonts in PDF and EPS files as TrueType (Type 42).
A font with CFF (PostScript) outlines, as most ``.otf`` fonts from TeX have,
goes in unchanged under the TrueType label. Ghostscript can't read such EPS
files (``/invalidfont``). PDF viewers draw the text, but the PDF standard
doesn't allow it, and Poppler's ``pdffonts`` reports "Mismatch between font
type and embedded font file". A copy with the same glyphs drawn as TrueType
outlines embeds as what the files say it is.

Copies are kept in Matplotlib's cache folder, one per font file, so each font
is converted once.

The SIL Open Font License counts a font in another format as a Modified
Version, which may not use a Reserved Font Name. A copy whose family name
holds a name the license reserves gets a family name without it.
"""

import hashlib
import io
import os
import re
from pathlib import Path

import matplotlib as mpl
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables import ttProgram

# Changes whenever copies made before must be made again.
_COPY_FORMAT = b"plotify-truetype-1"
# Folder, in Matplotlib's cache folder, of the copies.
_CACHE_FOLDER = "plotify-truetype"
# Largest distance, in font units, between a CFF curve and its TrueType copy
# (fontTools' otf2ttf uses 1; CFF fonts are usually 1000 units to the em).
_MAX_ERROR = 1.0
# Name table entries that can say which names are reserved: copyright, license.
_LICENSE_NAME_IDS = (0, 13)
# License files next to a font, or in the folders above it, up to this many.
_LICENSE_FILE = re.compile(r"(ofl|licen[cs]e|copying)", re.IGNORECASE)
_LICENSE_FOLDERS = 3
# The OFL's "with Reserved Font Name(s) ..." after a copyright line, to the end
# of the sentence; the names are in quotes, or separated by commas or "and".
_RESERVED = re.compile(
    r"with\s+Reserved\s+Font\s+Names?\s*:?\s*(.+?)(?:\.(?=\s|$)|\n\s*\n|$)",
    re.IGNORECASE | re.DOTALL,
)
_QUOTED = re.compile(r"[\"'<«“‘]\s*([^\"'<>«»“”‘’]+?)\s*[\"'>»”’]")


def has_cff_outlines(path: str) -> bool:
    """Whether the font file at ``path`` is a single font (not a collection) with CFF outlines."""
    with open(path, "rb") as file:
        if file.read(4) == b"ttcf":
            return False
    font = TTFont(path, lazy=True)
    try:
        return "CFF " in font
    finally:
        font.close()


def reserved_font_names(path: str) -> set:
    """The names the license of the font at ``path`` reserves.

    Read from the font's copyright and license entries, and from license
    files (``OFL.txt``, ``LICENSE``, ...) next to it or in the folders above.
    """
    font = TTFont(path, lazy=True)
    try:
        texts = [
            record.toUnicode(errors="replace")
            for record in font["name"].names
            if record.nameID in _LICENSE_NAME_IDS
        ]
    finally:
        font.close()
    folder = Path(path).parent
    for _ in range(_LICENSE_FOLDERS):
        texts.extend(_license_texts(folder))
        folder = folder.parent
    names = set()
    for text in texts:
        for listed in _RESERVED.findall(text):
            quoted = _QUOTED.findall(listed)
            names.update(quoted or re.split(r",|\band\b", listed))
    return {" ".join(name.split()) for name in names if name.strip()}


def _license_texts(folder: Path) -> list:
    try:
        files = sorted(item for item in folder.iterdir() if _LICENSE_FILE.match(item.name) and item.is_file())
    except OSError:
        return []
    texts = []
    for file in files:
        try:
            texts.append(file.read_text(errors="replace"))
        except OSError:
            continue
    return texts


def free_family_name(family: str, reserved: set) -> str | None:
    """A family name for a converted copy of ``family`` without the names in ``reserved``.

    ``None`` if ``family`` holds none of them, so the copy keeps its name.
    """
    patterns = [rf"(?<!\w){re.escape(name)}(?!\w)" for name in reserved]
    held = [pattern for pattern in patterns if re.search(pattern, family, re.IGNORECASE)]
    if not held:
        return None
    rest = family
    for pattern in held:
        rest = re.sub(pattern, " ", rest, flags=re.IGNORECASE)
    rest = " ".join(rest.split())
    if not re.search(r"[^\W\d_]", rest):
        rest = "".join(word[0] for word in family.split()).upper()
    return f"{rest} TrueType"


def truetype_copy(path: str, family: str | None = None) -> str:
    """The path of a copy of the CFF font at ``path`` with TrueType outlines.

    With ``family``, the copy has that family name. Made once, then read from
    Matplotlib's cache folder.
    """
    source = Path(path).read_bytes()
    digest = hashlib.sha256(b"\0".join([_COPY_FORMAT, (family or "").encode(), source])).hexdigest()
    target = Path(mpl.get_cachedir()) / _CACHE_FOLDER / f"{digest[:32]}.ttf"
    if target.is_file():
        return str(target)
    font = TTFont(io.BytesIO(source))
    _draw_as_truetype(font)
    if family:
        _rename(font, family)
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(f"{target.stem}.{os.getpid()}.part")
    font.save(partial)
    os.replace(partial, target)
    return str(target)


def _draw_as_truetype(font: TTFont) -> None:
    """Replace ``font``'s CFF outlines with quadratic TrueType ones (fontTools' otf2ttf)."""
    order = font.getGlyphOrder()
    glyph_set = font.getGlyphSet()
    glyphs = {}
    for name in order:
        pen = TTGlyphPen(glyph_set)
        glyph_set[name].draw(Cu2QuPen(pen, _MAX_ERROR, reverse_direction=True))
        glyphs[name] = pen.glyph()

    font["loca"] = newTable("loca")
    font["glyf"] = glyf = newTable("glyf")
    glyf.glyphOrder = order
    glyf.glyphs = glyphs
    del font["CFF "]
    if "VORG" in font:
        del font["VORG"]
    glyf.compile(font)

    metrics = font["hmtx"]
    for name, glyph in glyphs.items():
        if hasattr(glyph, "xMin"):
            metrics[name] = (metrics[name][0], glyph.xMin)

    font["maxp"] = maxp = newTable("maxp")
    maxp.tableVersion = 0x00010000
    maxp.maxZones = 1
    maxp.maxTwilightPoints = 0
    maxp.maxStorage = 0
    maxp.maxFunctionDefs = 0
    maxp.maxInstructionDefs = 0
    maxp.maxStackElements = 0
    maxp.maxSizeOfInstructions = 0
    maxp.maxComponentElements = max(len(getattr(glyph, "components", [])) for glyph in glyphs.values())
    maxp.compile(font)

    # FreeType runs its auto-hinter on TrueType fonts without a font program,
    # which draws text in PNGs wider than the CFF font. With one, even one that
    # does nothing, it draws them as hinted TrueType, as wide as the CFF font.
    font["fpgm"] = fpgm = newTable("fpgm")
    fpgm.program = ttProgram.Program()
    fpgm.program.fromAssembly(["PUSHB[ ]", "0", "POP[ ]"])

    post = font["post"]
    post.formatType = 2.0
    post.extraNames = []
    post.mapping = {}
    post.glyphOrder = order
    try:
        post.compile(font)
    except OverflowError:
        post.formatType = 3.0

    font.sfntVersion = "\x00\x01\x00\x00"


def _rename(font: TTFont, family: str) -> None:
    """Give ``font`` the family name ``family``, keeping its style (Regular, Bold, ...)."""
    names = font["name"]
    style = names.getDebugName(17) or names.getDebugName(2) or "Regular"
    postscript = re.sub(r"[^A-Za-z0-9]", "", family) + "-" + re.sub(r"[^A-Za-z0-9]", "", style)
    full = f"{family} {style}"
    new = {1: family, 3: postscript, 4: full, 6: postscript, 16: family, 18: full, 21: family}
    for record in names.names:
        if record.nameID in new:
            record.string = new[record.nameID]
