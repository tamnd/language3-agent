"""Write a book as PDF with Typst. The same book and the same fonts give the same bytes."""

import hashlib
import json
import os
import pathlib
import re
import unicodedata
import urllib.request

from .book import FONTS, BookError, front, used
from .epub import plain as letters

PAGE = """#set page(width: 148mm, height: 210mm, margin: (x: 17mm, top: 17mm, bottom: 19mm))
#set text(size: 10pt)
#set par(leading: 0.75em, spacing: 1em)
#set table(stroke: none, inset: (x: 4pt, y: 5pt))
#show heading: set block(above: 1.5em, below: 0.8em, sticky: true)
#show heading.where(level: 1): set text(size: 17pt)
#show heading.where(level: 2): set text(size: 12.5pt)
#show heading.where(level: 3): set text(size: 10.5pt)
#show link: set text(fill: rgb("#1a4f8b"))
#let rb(base, reading) = context {
  let r = text(size: 0.5em, reading)
  let w = calc.max(measure(r).width, measure(base).width)
  box(width: w, inset: (top: 0.6em), { place(top + center, dy: -0.62em, r); align(center, base) })
}
"""
COLOUR = "#1a4f8b"


def cache():
    return pathlib.Path(os.environ.get("XDG_CACHE_HOME") or pathlib.Path.home() / ".cache") / "lhb/fonts"


def fonts(scripts, folder=None):
    """The folder with the fonts of these scripts. A font that is not there is downloaded and compared with its sum."""
    folder = folder or cache()
    for script in ["Latn", *scripts]:
        for name, sha256 in entry(script)["files"].items():
            path = folder / name.rsplit("/", 1)[1]
            if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == sha256:
                continue
            repository = entry(script)["from"]
            url = f"https://raw.githubusercontent.com/{repository}/{FONTS['commits'][repository]}/{name}"
            with urllib.request.urlopen(url, timeout=120) as r:
                data = r.read()
            if hashlib.sha256(data).hexdigest() != sha256:
                raise BookError(f"the font from {url} is not the font that fonts.json names")
            folder.mkdir(parents=True, exist_ok=True)
            part = path.with_suffix(f".{os.getpid()}")
            part.write_bytes(data)
            part.replace(path)
    return folder


LINE = 58       # about this number of Latin letters stands on one line of a page


def size(text):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def shares(columns):
    """The widths of the columns of a table: a short column takes what it needs, the others share the rest.

    Each of the others first gets the place for its longest word, because a word that cannot break goes over the edge.
    """
    longest = [max(map(size, column)) for column in columns]
    if max(longest) <= 14:      # all columns are short, so they share the full line
        return [f"{n + 4}fr" for n in longest]
    # A line can break between two wide letters, so such a text needs little place.
    words = [max((size(w) for x in column for w in re.split(r"[\s\-]+|(?<=[^\x00-\u2e7f])", x) if w), default=1)
             for column in columns]
    short = [n <= 14 for n in longest[:-1]] + [False]
    rest = LINE - 2 * len(columns) - sum(n for n, s in zip(longest, short, strict=True) if s)
    rest -= sum(w for w, s in zip(words, short, strict=True) if not s)
    more = [0 if s else min(n, LINE) - w for n, w, s in zip(longest, words, short, strict=True)]
    part = max(rest, 0) / (sum(more) or 1)
    return ["auto" if s else f"{w + 1 + part * m:.1f}fr" for w, m, s in zip(words, more, short, strict=True)]


def entry(script):
    if script not in FONTS["scripts"]:
        raise BookError(f"lhb/fonts.json has no font for the script `{script}`: add one to it")
    return FONTS["scripts"][script]


class Writer:
    def __init__(self, book, plain=False):
        self.book, self.plain, self.codes = book, plain, used(book)

    def look(self, code):
        """The settings for a text in a language: the letters of its script come from the font of the script."""
        x, first = entry(self.book.scripts.get(code, "Latn")), FONTS["scripts"]["Latn"]["family"]
        family = f'(name: "{first}", covers: "latin-in-cjk")' if x.get("region") else f'"{first}"'
        # The other fonts of the book come last, for a word of another language that has no mark in the text.
        others = [entry(self.book.scripts.get(c, "Latn"))["family"] for c in self.codes]
        others = [json.dumps(f) for f in dict.fromkeys([x["family"], *others]) if f != first]
        names = f'({", ".join([family, *others])},)'
        region = f', region: "{x["region"]}"' if x.get("region") else ""
        return f'lang: "{code.partition("-")[0]}"{region}' + ("" if self.plain else f", font: {names}")

    def inside(self, node):
        return "".join(self.one(x) for x in node.children)

    def one(self, node):
        """The code of one node. All texts are strings, so no letter in a text can be code."""
        if isinstance(node, str):
            return f"#{json.dumps(node, ensure_ascii=False)};"
        tag = node.tag
        if tag in ("ul", "ol"):
            return f"#{'list' if tag == 'ul' else 'enum'}({','.join(f'[{self.inside(i)}]' for i in node.children)});\n"
        if tag == "table":
            return self.table(node)
        if tag == "ruby":
            base = "".join(self.one(c) for c in node.children[:-1])
            return f"#rb([{base}], [{self.inside(node.children[-1])}]);"
        if tag == "code":
            text = json.dumps(node.children[0], ensure_ascii=False)
            return f'#highlight(fill: rgb("#e8e8e8"), extent: 1.5pt, radius: 1.5pt)[#raw({text});];'
        if tag == "br":
            return "#linebreak();"
        x = self.inside(node)
        if tag == "section":
            return f"{x}\n"
        if tag in ("h1", "h2", "h3"):
            new = "#pagebreak(weak: true);" if tag == "h1" else ""
            return f"{new}#heading(level: {tag[1]})[{x}];\n"
        if tag == "p":
            return self.paragraph(node, x)
        if tag == "div":
            return f"#block(breakable: false)[{x}];\n"
        if tag == "span":
            style = ', style: "italic"' if node.attrs.get("kind") == "word" else ""
            return f"#text({self.look(node.attrs['lang'])}{style})[{x}];"
        if tag == "a":
            return f"#link({json.dumps(node.attrs['href'])})[{x}];"
        return {"strong": "#strong", "em": "#emph", "blockquote": "#quote(block: true)"}[tag] + f"[{x}];"

    def table(self, node):
        head, body = (n.children for n in node.children)
        columns = len(head[0].children)
        cells = [f"[{self.inside(c)}]" for row in body for c in row.children]
        top = ",".join(f"strong[{self.inside(c)}]" for c in head[0].children)
        wide = ", ".join(shares([[letters(row.children[i]) for row in (head[0], *body)] for i in range(columns)]))
        line = "table.hline(stroke: 0.5pt)"
        rows = [",".join(cells[i:i + columns]) for i in range(0, len(cells), columns)]
        # A small table stays on one page. A long one can continue on the next page, with its first line again.
        long = "true" if len(rows) > 12 else "false"
        return (f"#block(breakable: {long})[#table(columns: ({wide}), table.header({top}), {line},"
                f"{f', {line}, '.join(rows)}, {line});];\n")

    def paragraph(self, node, x):
        kind = node.attrs.get("kind")
        if kind == "gloss":
            return f'#block(above: 0.6em)[#text(size: 0.85em, fill: rgb("#555555"))[{x}];];\n'
        if kind == "meaning":
            return f"#block(above: 0.6em)[{x}];\n"
        if kind == "state":
            return f"#block(stroke: 0.6pt, inset: 8pt, width: 100%)[{x}];\n"
        return f"#par[{x}];\n"

    def first(self):
        b = self.book
        own = f"#block(above: 2em)[#text(size: 15pt)[{self.one(b.own_title)}];];\n" if b.own_title else ""
        look = f'size: 25pt, weight: "bold", fill: rgb("{COLOUR}")'
        return f"#v(1fr);\n#text({look})[#par(leading: 0.5em)[{self.one(b.title)}];];\n{own}"

    def document(self):
        b = self.book
        date = "year: {}, month: {}, day: {}".format(*map(int, (b.date or "2000-01-01").split("-")))
        look = self.look(b.language)
        title = json.dumps(b.title, ensure_ascii=False)
        body = "".join(self.one(c) for c in b.chapters)
        front_page = "".join(self.one(x) for x in front(b) if x)
        return (f"{PAGE}#set text({look})\n#show raw: set text(size: 1.2em, {look})\n"
                f'#set document(title: {title}, author: "Language 3.0", date: datetime({date}))\n'
                f"{self.first()}#v(2fr);\n{front_page}#v(1fr);\n#pagebreak();\n"
                f'#set page(numbering: "1")\n#show outline.entry.where(level: 1): set block(above: 0.9em)\n'
                f"#outline(depth: 1, title: {json.dumps(b.labels['contents'], ensure_ascii=False)});\n{body}")

    def cover(self):
        return (f"{PAGE}#set text({self.look(self.book.language)})\n{self.first()}"
                f'#v(2fr);\n#text(size: 12pt)[#"Language 3.0";]\n')


def render(book, folder=None, plain=False):
    """The PDF and the picture of the cover. `plain` uses the fonts inside Typst, and tests use it."""
    import typst
    paths = [] if plain else [str(fonts({book.scripts.get(c, "Latn") for c in used(book)} - {"Latn"}, folder))]
    writer = Writer(book, plain)
    options = {"font_paths": paths, "ignore_system_fonts": True}
    try:
        # PDF/UA-1 is the standard for screen readers. Typst also stops when a font has no sign for a letter.
        pdf = typst.compile(writer.document().encode(), format="pdf", pdf_standards=["ua-1"], **options)
        cover = typst.compile(writer.cover().encode(), format="png", ppi=150, **options)
    except typst.TypstError as e:
        raise BookError(f"{book.name}: {e}") from e
    return pdf, cover
