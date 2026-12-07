"""Build public HTML from the explicit release list and check local links."""
from pathlib import Path, PurePosixPath
import posixpath
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit
import shutil
import html
import json
import re
import subprocess
import hashlib
from sync_content import release_pages, figure_assets

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "_site"

# The course is served at /power-electronics/ on tinix84.github.io and carries
# the site's header. Its links leave the course for these site routes only,
# and the link check allows exactly this list.
SITE_NAV = (("/projects/", "Projects"), ("/work-experience/", "Work experience"), ("/topics/", "Topics"),
            ("/about/", "About"), ("/blog/", "Blog"), ("/power-electronics/", "Courses"), ("/contact/", "Contact"))
SITE_ROUTES = {"/", *(href for href, _ in SITE_NAV)}
# The site search (tinix84.github.io ADR 0005) adds its button to the header. The
# script loads its library and index from the site root, so it works only on the site.
SITE_SEARCH = "/editorial/site-search.js"
SITE_HEADER = ('<header class="site-header"><a class="wordmark" href="/">RT</a><nav class="primary-nav" aria-label="Primary">'
               + "".join(f'<a href="{href}"' + (' aria-current="page"' if label == "Courses" else "") + f'>{label}</a>' for href, label in SITE_NAV)
               + "</nav></header>")
FONTS = ("ClearSansBold.ttf", "ClearSansRegular.ttf", "LICENSE.txt", "OFL-SchibstedGrotesk.txt", "SchibstedGrotesk-Variable.ttf")


def editorial(text, relative, *stylesheets, scripts=()):
    """Link the site style and put the site header at the top of one page."""
    prefix = "../" * (len(Path(relative).parts) - 1)
    links = "".join(f'<link rel="stylesheet" href="{prefix}{name}">' for name in ("editorial.css", *stylesheets))
    links += "".join(f'<script defer src="{prefix}{name}"></script>' for name in scripts)
    links += f'<script defer src="{SITE_SEARCH}"></script>'
    if "</head>" not in text:
        raise ValueError(f"{relative}: no </head>")
    text = text.replace("</head>", links + "\n</head>", 1)
    text, count = re.subn(r"<body\b[^>]*>", lambda match: match.group(0) + SITE_HEADER, text, count=1)
    if count != 1:
        raise ValueError(f"{relative}: no <body>")
    return text


def light_only(text, relative):
    """Remove the book's dark mode: the site has light mode only."""
    if "quarto-color-scheme" not in text:
        return text
    text, sheets = re.subn(r'<link\b[^>]*\bquarto-color-alternate\b[^>]*>\n?', "", text)
    text = re.sub(r'<button\b[^>]*\bquarto-color-scheme-toggle\b[^>]*>.*?</button>', "", text, flags=re.S)
    # Without this, Quarto floats a new toggle into the page when none exists.
    float_toggle = "if (window.document.querySelector('.quarto-color-scheme-toggle') === null) {"
    floats = text.count(float_toggle)
    text = text.replace(float_toggle, "if (false) {")
    if sheets != 2 or floats != 1:
        raise ValueError(f"{relative}: unexpected dark-mode markup ({sheets} stylesheets, {floats} toggle scripts)")
    return text


def book_links(text, relative):
    """Point a link to a lesson's Markdown source at that lesson's page in the book.

    The offline reading copies keep the source link. The released book has the page;
    a source link that the book does not hold stays as it is and fails the link check."""
    page = PurePosixPath(relative).parent

    def replace(match):
        source, fragment = match.group(1), match.group(2) or ""
        resolved = posixpath.normpath((page / source).as_posix()) + ".html"
        if resolved.startswith("..") or not (ROOT / "content" / "quarto-book" / resolved).is_file():
            return match.group(0)
        return f'href="{"../" * len(page.parts)}quarto-book/{resolved}{fragment}"'

    return re.sub(r'href="([^"#:]+)\.md(#[^"]*)?"', replace, text)


class Reading(HTMLParser):
    """The search fields of one page: its heading, its first breadcrumb and the text of its main part."""

    SKIP = {"script", "style", "svg", "math", "nav", "header", "footer", "figcaption"}

    def __init__(self, text):
        super().__init__()
        self.title, self.crumb, self.parts = "", "", []
        self._stack, self._h1, self._crumb, self._main = [], False, 0, 0
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("br", "img", "hr", "input", "meta", "link", "wbr"):
            return
        classes = attrs.get("class") or ""
        self._stack.append(tag)
        if tag == "main":
            self._main = len(self._stack)
        if tag == "h1" and not self.title:
            self._h1 = True
        if "breadcrumb-item" in classes and not self.crumb:
            self._crumb = len(self._stack)
        if "katex-mathml" in classes:
            self._stack[-1] = "math"

    def handle_endtag(self, tag):
        if tag not in self._stack:
            return
        while self._stack:
            if self._crumb == len(self._stack):
                self._crumb = -1
            if self._main == len(self._stack):
                self._main = -1
            if self._stack.pop() == tag:
                break
        if tag == "h1":
            self._h1 = False

    def handle_data(self, data):
        if self._h1:
            self.title += data
        if self._crumb > 0:
            self.crumb += data
        if self._main > 0 and not self.SKIP & set(self._stack):
            self.parts.append(data)


# Pages left out of the course search index: the hidden beta exercises, the privacy
# page, and the foundation copies that the book also holds.
SEARCH_SKIP = {"exercises.html", "privacy.html", "power-electronics-foundations/foundations.html"}


def write_search_index():
    """Write the course's search index (tinix84.github.io ADR 0005). URLs are relative to the site root."""
    entries = []
    for path in sorted(OUTPUT.rglob("*.html")):
        relative = path.relative_to(OUTPUT).as_posix()
        if relative in SEARCH_SKIP or relative.startswith(OLD_FOUNDATIONS) or relative in MOVED or (relative.startswith("power-electronics-foundations/")
                                       and relative not in ("power-electronics-foundations/index.html",
                                                            "power-electronics-foundations/transformer-characterization.html")):
            continue
        page = Reading(path.read_text(encoding="utf-8"))
        text = " ".join(" ".join(page.parts).split())
        title = " ".join(page.title.split())
        if not title or not text:
            continue
        crumb = " ".join(page.crumb.split())
        url = "power-electronics/" + (relative[:-len("index.html")] if relative.endswith("index.html") else relative)
        entries.append({"url": url, "kind": "Course", "title": title,
                        "subtitle": crumb if crumb and crumb != title else "Power electronics course",
                        "tags": "", "text": text[:600].rsplit(" ", 1)[0] if len(text) > 600 else text})
    # A standalone reading copy that the book also holds would show twice; keep the book page.
    in_book = {entry["title"] for entry in entries if entry["url"].startswith("power-electronics/quarto-book/")}
    entries = [entry for entry in entries
               if entry["url"].startswith("power-electronics/quarto-book/") or entry["title"] not in in_book]
    (OUTPUT / "search-index.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    print(f"Search index: {len(entries)} course pages")


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.ids = set()
        self.links = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        for key in ("href", "src"):
            if key in attrs:
                self.links.append(attrs[key])


TITLE_SUFFIX = ' – Power Electronics</title>'
# Lessons whose short label would repeat another lesson's label.
TITLE_LABELS = {'lesson-control-methods': 'Control methods', 'lesson-control': 'Control models'}


def lesson_title(text, page, source):
    """Name the lesson in a chapter page title, so tabs and search results differ."""
    stem, separator, _ = page.stem.partition('--')
    entry = source / page.parent / f'{stem}.html'
    if not separator or not entry.is_file() or TITLE_SUFFIX not in text:
        return text
    label = TITLE_LABELS.get(stem)
    if not label:
        found = re.search(r'<title>(.*?)' + re.escape(TITLE_SUFFIX), entry.read_text(encoding='utf-8'), re.S)
        if not found:
            return text
        label = re.split(r' — |: | · ', found.group(1), maxsplit=1)[0].strip()
    return text.replace(TITLE_SUFFIX, f' · {label}{TITLE_SUFFIX}', 1)


OLD_FOUNDATIONS = "power-electronics-recap/"
NEW_FOUNDATIONS = "power-electronics-foundations/"


# Renamed pages: old URL -> new page. The ADR-0024 theory split replaced the Lesson 2 background page.
MOVED = {"lesson-02-boost/lesson-02-background.html": "lesson-02-boost/lesson-02-theory.html"}


def write_old_foundation_redirects(pages):
    """ADR-0032: each old foundations URL opens the renamed page. The script keeps the anchor."""
    written = []
    moved = dict(MOVED)
    for relative in pages:
        if relative.startswith(NEW_FOUNDATIONS):
            name = relative[len(NEW_FOUNDATIONS):]
            moved[OLD_FOUNDATIONS + ("recap.html" if name == "foundations.html" else name)] = relative
    for old, relative in moved.items():
        target = "../" + relative
        page = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="robots" content="noindex">'
                f'<title>Moved · Power electronics</title><link rel="canonical" href="{target}">'
                f'<script>location.replace({json.dumps(target)} + location.hash)</script>'
                f'<meta http-equiv="refresh" content="0; url={target}"></head>'
                f'<body><p>This page moved to <a href="{target}">its new address</a>.</p></body></html>')
        (OUTPUT / old).parent.mkdir(parents=True, exist_ok=True)
        (OUTPUT / old).write_text(page, encoding="utf-8")
        written.append(old)
    return written


def copy_quarto_release():
    """Copy only the hashed public book files named by its release manifest."""
    source = ROOT / 'content' / 'quarto-book'
    manifest = source / 'release-manifest.json'
    if not manifest.is_file():
        return set()
    release = json.loads(manifest.read_text(encoding='utf-8'))
    if release.get('edition') != 'public':
        raise ValueError('Only the public book can enter the website release')
    names = [entry['path'] for entry in release['files']]
    if not names or len(names) != len(set(names)):
        raise ValueError('Invalid public book file list')
    forbidden = {'.md', '.qmd', '.py', '.csv', '.ipynb', '.m', '.tex', '.tikz'}
    for entry in release['files']:
        relative = Path(entry['path'])
        if relative.is_absolute() or '..' in relative.parts or relative.suffix.lower() in forbidden:
            raise ValueError(f'Invalid public book path: {entry["path"]}')
        file = source / relative
        if not file.resolve().is_relative_to(source.resolve()):
            raise ValueError('Public book path escapes the release folder')
        if hashlib.sha256(file.read_bytes()).hexdigest() != entry['sha256']:
            raise ValueError(f'Public book hash mismatch: {entry["path"]}')
    for name in [*names, 'release-manifest.json']:
        destination = OUTPUT / 'quarto-book' / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        if name.endswith('.html'):
            # The manifest hashes the exported book; the website adds the site
            # header and style and removes dark mode on the way out.
            relative = 'quarto-book/' + name
            text = light_only((source / name).read_text(encoding='utf-8'), relative)
            text = lesson_title(text, Path(name), source)
            destination.write_text(editorial(text, relative, 'book.css', scripts=('book.js',)), encoding='utf-8')
        else:
            shutil.copyfile(source / name, destination)
    return {'quarto-book/' + name for name in [*names, 'release-manifest.json']}


def build():
    OUTPUT.mkdir(exist_ok=True)
    pages_to_build = release_pages()
    # Do not publish arbitrary directories or the solutions companion.
    for name in ("index.html", "exercises.html", "privacy.html", "analytics.js", "reading.js", "site.css", "editorial.css", "book.css", "book.js"):
        if name.endswith(".html"):
            (OUTPUT / name).write_text(editorial((ROOT / "site" / name).read_text(encoding="utf-8"), name), encoding="utf-8")
        else:
            shutil.copyfile(ROOT / "site" / name, OUTPUT / name)
    (OUTPUT / "fonts").mkdir(exist_ok=True)
    for name in FONTS:
        shutil.copyfile(ROOT / "site" / "fonts" / name, OUTPUT / "fonts" / name)
    (OUTPUT / ".nojekyll").write_text("", encoding="utf-8")
    manifest, assets = figure_assets()
    figures_output = OUTPUT / "circuit-figures"
    figures_output.mkdir(exist_ok=True)
    for name in assets:
        source = ROOT / "content" / "circuit-figures" / name
        shutil.copyfile(source, figures_output / name)
    if hashlib.sha256((figures_output / "combined.svg").read_bytes()).hexdigest() != manifest["combined_svg_sha256"]:
        raise ValueError("Combined SVG hash mismatch")
    cards = []
    for entry in manifest["figures"]:
        name = entry["stem"] + ".svg"
        source = figures_output / name
        if hashlib.sha256(source.read_bytes()).hexdigest() != entry["svg_sha256"]:
            raise ValueError(f"Circuit export hash mismatch: {name}")
        title = html.escape(entry["stem"].replace("_", " "))
        cards.append(f'<article class="figure-card" id="figure-{entry["stem"].split("_")[0]}"><h2>{title}</h2><a href="circuit-figures/{name}"><img src="circuit-figures/{name}" alt="{title}"></a><p><a href="circuit-figures/{name}" download>Download SVG</a> · {entry["components"]} components</p></article>')
    gallery = '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Circuit figure gallery · Power electronics</title><link rel="stylesheet" href="site.css"><script defer src="analytics.js"></script></head><body class="course-home"><main><p><a href="index.html">← Course home</a></p><h1>Circuit figure gallery</h1><p>26 regenerated circuit drawings, merged into one Designer JSON, exported once and split into separate SVGs.</p><aside class="figure-review"><strong>Regenerated layouts for review.</strong> These exports preserve the saved JSON geometry. Some labels overlap and need adjustment in Designer. The established lesson illustrations remain in place while these layouts are reviewed. Figures 14, 15 and 60 contain circuits only; their plots and placement illustration remain in the lesson.</aside><p><a href="circuit-figures/combined.json" download>Download combined Designer JSON</a> · <a href="circuit-figures/combined.svg" download>Download combined SVG</a> · <a href="circuit-figures/manifest.json">Export manifest</a></p><p>Each export retains its vector symbols and text outlines. The manifest records the original JSON hashes, component counts and SVG hashes. Exported with <a href="https://circuit2tikz.tf.fau.de/designer/">CircuiTikZ Designer</a>.</p><div class="figure-gallery">' + ''.join(cards) + '</div></main></body></html>'
    (OUTPUT / "figures.html").write_text(editorial(gallery, "figures.html"), encoding="utf-8")
    for relative in pages_to_build:
        text = book_links((ROOT / "content" / relative).read_text(encoding="utf-8"), relative)
        matches = list(re.finditer(r'<img class="math"[^>]*alt="([^"]*)"[^>]*>', text))
        items = []
        for match in matches:
            preceding = text[max(0, match.start() - 120):match.start()]
            display = preceding.rfind('<div class="equation') > preceding.rfind('</div>')
            tex = re.sub(r"\s*\\tag\{[^}]*\}", "", html.unescape(match.group(1)))
            items.append({"tex": tex, "display": display})
        if items:
            result = subprocess.run([shutil.which("node") or "node", str(ROOT / "scripts" / "render_math.cjs")],
                input=json.dumps(items), text=True, encoding="utf-8", capture_output=True)
            if result.returncode:
                raise ValueError(f"Math rendering failed in {relative}:\n{result.stderr}")
            math = json.loads(result.stdout)
            pieces = []
            cursor = 0
            for match, rendered in zip(matches, math["rendered"]):
                pieces.extend((text[cursor:match.start()], rendered))
                cursor = match.end()
            pieces.append(text[cursor:])
            text = ''.join(pieces)
            text = text.replace('</head>', '<style>' + math['css'] + '</style></head>')
            print(f"Rendered {len(items)} KaTeX expressions in {relative}")
        course_links = '<div class="course-links"><a href="../index.html">← Course home</a><a href="../power-electronics-foundations/foundations.html">Circuit foundations</a><a href="../quarto-book/lesson-01-buck/lesson-01.html">Buck-converter design</a><a href="../quarto-book/lesson-02-boost/lesson-02.html">Boost-converter design</a><a href="../quarto-book/lesson-03-buck-boost/lesson-03.html">Inverting buck–boost design</a><a href="../quarto-book/lesson-four-switch-buck-boost/lesson-four-switch.html">Four-switch non-inverting buck–boost</a><a href="../quarto-book/lesson-capacitors/lesson-capacitors.html">Capacitors</a><a href="../lesson-magnetics/appendix-area-product.html">Magnetics: area product by kind · draft</a><a href="../quarto-book/lesson-converter-tolerances/monte-carlo-example.html">Monte Carlo: worked example and plots</a><a href="../lesson-converter-tolerances/exercise.html">Assigned converter-tolerance exercise</a><a href="../lesson-control/lesson-control.html">Control: pole placement vs small-signal models · draft</a><a href="../power-electronics-foundations/transformer-characterization.html">Transformer guide</a><a href="../figures.html">Circuit figure gallery</a></div>'
        course_links = course_links.replace('power-electronics-foundations/foundations.html', 'power-electronics-foundations/index.html')
        text = text.replace('<nav aria-label="Chapter contents">', '<nav aria-label="Chapter contents">' + course_links)
        text = text.replace('<body>', '<body class="reading-page">')
        text = text.replace("</head>", '<link rel="stylesheet" href="../site.css">\n<script defer src="../reading.js"></script>\n<script defer src="../analytics.js"></script>\n</head>')
        text = editorial(text, relative)
        destination = OUTPUT / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(text, encoding="utf-8")
    redirects = write_old_foundation_redirects(pages_to_build)
    book_files = copy_quarto_release()
    write_search_index()
    expected = {"index.html", "search-index.json", "exercises.html", "privacy.html", "analytics.js", "reading.js", "site.css", "editorial.css", "book.css", "book.js", ".nojekyll", "figures.html", *("fonts/" + name for name in FONTS), *pages_to_build, *("circuit-figures/" + name for name in assets), *book_files, *redirects}
    actual = {p.relative_to(OUTPUT).as_posix() for p in OUTPUT.rglob("*") if p.is_file()}
    if actual != expected:
        raise ValueError(f"Unexpected release contents: {actual ^ expected}. Inspect before publishing.")
    pages = {p.resolve(): Page(p.read_text(encoding="utf-8")) for p in OUTPUT.rglob("*.html")}
    errors = []
    for path, page in pages.items():
        for link in page.links:
            parsed = urlsplit(link)
            if parsed.scheme or parsed.netloc:
                continue
            if parsed.path.startswith("/"):
                if parsed.path not in SITE_ROUTES | {SITE_SEARCH} or parsed.query or parsed.fragment:
                    errors.append(f"{path.name}: root link outside the site routes {link}")
                continue
            target = (path.parent / unquote(parsed.path)).resolve() if parsed.path else path
            if target.is_dir():
                target /= 'index.html'
            if not target.is_relative_to(OUTPUT.resolve()) or not target.is_file():
                errors.append(f"{path.name}: missing or escaped {link}")
            elif parsed.fragment and target in pages and unquote(parsed.fragment) not in pages[target].ids:
                errors.append(f"{path.name}: missing anchor {link}")
    if errors:
        raise ValueError("\n".join(errors))
    print(f"Validated {len(pages)} pages; release contains exactly {len(expected)} files.")


if __name__ == "__main__":
    build()
