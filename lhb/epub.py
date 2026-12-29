"""Write a book as EPUB 3. The same book gives the same bytes."""

import io
import uuid
import zipfile
from html import escape

from .book import Node, front

TYPES = {"xhtml": "application/xhtml+xml", "css": "text/css", "png": "image/png"}
VOID = {"br"}
CONTAINER = """<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="EPUB/package.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>
"""
CSS = """body { font-family: serif; line-height: 1.6; margin: 0 4%; }
h1, h2, h3 { line-height: 1.3; text-align: left; break-after: avoid; }
h1 { font-size: 1.5em; } h2 { font-size: 1.2em; } h3 { font-size: 1em; }
p.line { margin: 0.7em 0 0; } p.gloss { margin: 0; font-size: 0.8em; } p.meaning { margin: 0 0 0.7em; }
p.state { border: 1px solid; padding: 0.5em; }
p.form { font-size: 1.1em; }
span.word { font-style: italic; }
code { background: #e8e8e8; color: #000; padding: 0 0.2em; }
ruby { ruby-position: over; } rt { font-size: 0.5em; }
table { border-collapse: collapse; width: 100%; }
th, td { border-bottom: 1px solid; padding: 0.3em 0.6em 0.3em 0; text-align: left; vertical-align: top; }
tbody th { font-weight: normal; font-size: 1.1em; }
img.cover { max-width: 100%; max-height: 100%; }
"""


def html(book, node):
    if isinstance(node, str):
        return escape(node, quote=False)
    attrs = dict(node.attrs)
    if "lang" in attrs:
        attrs["lang"] = attrs["xml:lang"] = book.tag(attrs["lang"])
    if "kind" in attrs:
        attrs["class"] = attrs.pop("kind")
    head = node.tag + "".join(f' {k}="{escape(v)}"' for k, v in attrs.items())
    inside = "".join(html(book, x) for x in node.children)
    line = "\n" if node.tag in {"p", "div", "li", "tr", "h1", "h2", "h3", "ul", "ol", "table"} else ""
    return f"<{head}/>" if node.tag in VOID else f"<{head}>{inside}</{node.tag}>{line}"


def page(book, title, body, kind=""):
    tag = book.tag(book.language)
    return f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="{tag}" xml:lang="{tag}">
<head><title>{escape(title, quote=False)}</title><link rel="stylesheet" type="text/css" href="book.css"/></head>
<body{f' epub:type="{kind}"' if kind else ''}>
{body}</body>
</html>
"""


def plain(node):
    """The text of a node, without the readings."""
    if isinstance(node, str):
        return node
    return "".join(plain(x) for x in node.children if not (isinstance(x, Node) and x.tag == "rt"))


def write(book, path, cover=None):
    files = {"book.css": CSS}
    own = f"<p>{html(book, book.own_title)}</p>\n" if book.own_title else ""
    title = "".join(html(book, x) for x in front(book) if x)
    title = f"<h1>{escape(book.title, quote=False)}</h1>\n{own}{title}"
    files["title.xhtml"] = page(book, book.title, title, "titlepage")
    links = []
    for i, chapter in enumerate(book.chapters, 1):
        name, heading = f"c{i:03}.xhtml", chapter.children[0]
        files[name] = page(book, plain(heading), html(book, chapter) + "\n", "bodymatter")
        links.append(f'<li><a href="{name}">{"".join(html(book, x) for x in heading.children)}</a></li>\n')
    label = escape(book.labels["contents"], quote=False)
    first = html(book, plain(book.chapters[0].children[0]))
    files["nav.xhtml"] = page(book, book.labels["contents"], f"""<nav epub:type="toc" id="toc" role="doc-toc">
<h1>{label}</h1>
<ol>
{"".join(links)}</ol>
</nav>
<nav epub:type="landmarks" hidden="hidden">
<ol>
<li><a epub:type="toc" href="nav.xhtml">{label}</a></li>
<li><a epub:type="bodymatter" href="c001.xhtml">{first}</a></li>
</ol>
</nav>
""")
    order = ["title", "nav", *[f"c{i:03}" for i in range(1, len(book.chapters) + 1)]]
    items = "".join(
        f'<item id="{n.rsplit(".", 1)[0]}" href="{n}" media-type="{TYPES[n.rsplit(".", 1)[1]]}"'
        f'{" properties=" + chr(34) + "nav" + chr(34) if n == "nav.xhtml" else ""}/>\n' for n in files)
    if cover:
        items += '<item id="cover" href="cover.png" media-type="image/png" properties="cover-image"/>\n'
    features = ["structuralNavigation", "tableOfContents", *(["rubyAnnotations"] if "<ruby>" in str(files) else [])]
    number = uuid.uuid5(uuid.NAMESPACE_URL, f"language3/{book.name}/{book.language}")
    package = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id" xml:lang="{book.tag(book.language)}">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="id">urn:uuid:{number}</dc:identifier>
<dc:title>{escape(book.title, quote=False)}</dc:title>
<dc:language>{book.tag(book.language)}</dc:language>
<dc:creator>Language 3.0</dc:creator>
{f"<dc:rights>{escape(book.licence, quote=False)}</dc:rights>" if book.licence else ""}
<meta property="dcterms:modified">{book.date or "2000-01-01"}T00:00:00Z</meta>
<meta property="schema:accessMode">textual</meta>
<meta property="schema:accessModeSufficient">textual</meta>
{"".join(f'<meta property="schema:accessibilityFeature">{x}</meta>' for x in features)}
<meta property="schema:accessibilityHazard">none</meta>
</metadata>
<manifest>
{items}</manifest>
<spine>
{"".join(f'<itemref idref="{x}"/>' for x in order)}
</spine>
</package>
"""
    out = io.BytesIO()
    # The files are not compressed, because two versions of zlib can give different bytes for the same text.
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        parts = {"mimetype": "application/epub+zip", "META-INF/container.xml": CONTAINER, "EPUB/package.opf": package,
                 **{f"EPUB/{n}": x for n, x in sorted(files.items())}, **({"EPUB/cover.png": cover} if cover else {})}
        for name, data in parts.items():
            z.writestr(zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0)), data)
    path.write_bytes(out.getvalue())
