"""Move the citations of B3's risk manual and futures pricing manual to the new versions.

Usage: apply.py <repo> [--write]. Without --write it changes nothing and only reports.
"""

from http.client import HTTPSConnection
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from urllib.parse import quote


HOST = "www.b3.com.br"
FILES = f"https://{HOST}/data/files/"


def address(folder: str, *, name: str) -> str:
    """Return the address of one file of B3."""
    return f"{FILES}{folder}/{quote(name)}"


RISK = "Manual de Administracao de Risco da Camara B3.pdf"
PRICING = "Manual de Aprecamento - Futuros - V{}.pdf"
MANUALS = {
    "risk": {
        "old": address("38/C7/92/BC/3508F910FC0436F9AC094EA8", name=RISK),
        "new": address("40/F5/17/4E/25C22A100E75222AAC094EA8", name=RISK),
        "date": ("06/07/2026", "30/11/2026"),
    },
    "pricing": {
        "old": address("82/03/D1/1D/12F6A9105B12E5A9AC094EA8", name=PRICING.format(59)),
        "new": address("61/77/F2/FC/59D32A100E75222AAC094EA8", name=PRICING.format(65)),
        "date": ("07/11/2025", "03/12/2026"),
    },
}
PRICING_SHIFT = 6
SURE_SHARE = 80
FIRST_SHIFTED_EQUATION, EQUATION_SHIFT = 12, 5
SHORTEST_QUOTE = 25
SHORTEST_PART = 8
HTTP_OK = 200

NAMES = {
    "other": (
        r"Manual de Procedimentos|MPO\b|\bOC \d|"
        r"Fórmulas|Formulas|[Nn]ota técnica|[Tt]echnical note|FAQ|Parâmetros|Circular"
    ),
    "pricing": r"Manual de Apreçamento|Pricing Manual|[Pp]ricing manual",
    "risk": r"Manual|manual",
}
NAME = re.compile("|".join(f"(?P<{key}>{value})" for key, value in NAMES.items()))
GAP = r"(?:[\s>#]|\"\"\")"
LINK = re.compile(r"\[(?P<label>[^\[\]]*)\]\((?P<url>https://[^)\s#]+)(?:#page=(?P<page>\d+))?\)")
PAGE = re.compile(rf"\bpp?\.{GAP}*(?P<first>\d+)(?:(?P<dash>-| a | to )(?P<last>\d+))?")
NUMBER = r"\(?\d\.\d+(?:\.[AB])?[ab]?\)?"
EQUATIONS = re.compile(
    rf"(?i:equaç(?:ão|ões)|equations?|eq\.){GAP}+{NUMBER}"
    rf"(?:{GAP}*(?:,|e|and|a|to|-){GAP}+{NUMBER})*"
)
LOOSE = re.compile(r"(?<![\d.§])7\.(1[2-9]|[2-9]\d)(?![\d.])")
MANUAL_HINT = re.compile(
    r"(?:[Ss]ections?|seção|[Ii]tems?|[Ff]igures?|(?i:equations?))\s+(?:[1-7]\.\d|II\b|B\.)[^\n]{0,70}$"
)
NOT_AN_EQUATION = re.compile(
    rf"(?:seção|seções|[Ss]ections?|[Tt]abelas?|[Tt]ables?|[Ff]iguras?|[Ff]igures?){GAP}+"
    rf"(?:{NUMBER}{GAP}*(?:,|e|and|a|to){GAP}+)*\(?$"
)
QUOTE = re.compile(rf"\"([^\"]{{{SHORTEST_QUOTE},}})\"")


def run(*command: str | Path, check: bool = True) -> str:
    """Run one of the two programs the script needs and return what it prints."""
    program = shutil.which(str(command[0]))
    if not program:
        raise SystemExit(f"{command[0]} is not installed")
    return subprocess.run(  # noqa: S603 - fixed program, paths made here
        [program, *command[1:]], capture_output=True, encoding="utf-8", check=check
    ).stdout


def normalise(text: str) -> str:
    """Return only the letters and digits, so line breaks and hyphens do not matter."""
    return "".join(c for c in unicodedata.normalize("NFKC", text).lower() if c.isalnum())


def download(url: str, *, path: Path) -> None:
    """Fetch one PDF of B3."""
    connection = HTTPSConnection(HOST, timeout=120)
    connection.request("GET", url.split(HOST, 1)[1], headers={"User-Agent": "Mozilla/5.0"})
    response = connection.getresponse()
    if response.status != HTTP_OK:
        raise SystemExit(f"{url}: HTTP {response.status}")
    path.write_bytes(response.read())
    connection.close()


def pages_of(kind: str, *, version: str) -> list[str]:
    """Return the normalised text of each page of a manual, without the footers."""
    folder = Path(tempfile.gettempdir()) / "purecore-b3-manuals"
    folder.mkdir(exist_ok=True)
    pdf = folder / f"{kind}-{version}.pdf"
    if not pdf.exists():
        download(MANUALS[kind][version], path=pdf)
    text = run("pdftotext", pdf, "-")
    footer = re.compile(r"^.*PUBLIC INFORMATION.*$|^\s*\d+/\d+\s*$", re.M)
    return [normalise(footer.sub("", page)) for page in text.split("\f")]


def words_of(kind: str, *, version: str) -> tuple[list[str], list[int]]:
    """Return the words of a manual and the page of each."""
    pdf = Path(tempfile.gettempdir()) / "purecore-b3-manuals" / f"{kind}-{version}.pdf"
    text = run("pdftotext", pdf, "-")
    words, pages = [], []
    for number, page in enumerate(text.split("\f"), 1):
        for line in page.splitlines():
            if "PUBLIC INFORMATION" not in line and not re.fullmatch(r"\s*\d+/\d+\s*", line):
                found = unicodedata.normalize("NFKC", line).split()
                words += found
                pages += [number] * len(found)
    return words, pages


def align(kind: str) -> dict[int, list[tuple[int, int]]]:
    """Return old page -> the new pages that hold its words, with the share in each, in percent."""
    folder = Path(tempfile.gettempdir()) / "purecore-b3-manuals"
    old_words, old_pages = words_of(kind, version="old")
    new_words, new_pages = words_of(kind, version="new")
    for name, words in (("old", old_words), ("new", new_words)):
        (folder / f"{kind}-{name}.words").write_text("\n".join(words) + "\n", encoding="utf-8")
    files = [folder / f"{kind}-old.words", folder / f"{kind}-new.words"]
    diff = run("git", "diff", "--no-index", "--histogram", "-U0", *files, check=False)
    pairs, old_at, new_at = [], 0, 0
    hunk = r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,(\d+))? @@"
    for first, old_count, new_count in re.findall(hunk, diff, re.M):
        a_len, b_len = int(old_count or 1), int(new_count or 1)
        start = int(first) - 1 if a_len else int(first)
        while old_at < start:
            pairs.append((old_pages[old_at], new_pages[new_at]))
            old_at, new_at = old_at + 1, new_at + 1
        old_at, new_at = old_at + a_len, new_at + b_len
    while old_at < len(old_words):
        pairs.append((old_pages[old_at], new_pages[new_at]))
        old_at, new_at = old_at + 1, new_at + 1
    counts: dict[int, dict[int, int]] = {}
    for old, new in pairs:
        counts.setdefault(old, {}).setdefault(new, 0)
        counts[old][new] += 1
    return {
        old: sorted(
            ((new, 100 * n // sum(found.values())) for new, n in found.items()),
            key=lambda item: -item[1],
        )
        for old, found in counts.items()
    }


def find_quote(text: str, *, pages: list[str]) -> list[int]:
    """Return the pages that hold every part of a quote, which may run into the next page."""
    split = re.split(r"\[?\.\.\.\]?|\[…\]|…", text.replace("\n>", " "))
    parts = [part for part in map(normalise, split) if len(part) >= SHORTEST_PART]
    if not parts:
        return []
    alone = [n for n, page in enumerate(pages, 1) if all(part in page for part in parts)]
    if alone:
        return alone
    pairs = zip(pages, pages[1:], strict=False)
    return [n for n, (a, b) in enumerate(pairs, 1) if all(part in a + b for part in parts)]


class Move:
    """The texts of the new versions, the page map and what is left for a person."""

    def __init__(self) -> None:
        self.new = {kind: pages_of(kind, version="new") for kind in MANUALS}
        self.old = {kind: pages_of(kind, version="old") for kind in MANUALS}
        self.map = align("risk")
        self.review: list[str] = []
        self.split: dict[str, list[str]] = {}
        choices = Path(__file__).with_name("choices.json").read_text(encoding="utf-8")
        self.choices: list[dict[str, str]] = json.loads(choices)
        self.quotes: list[str] = []

    def new_page(self, kind: str, *, page: int) -> tuple[int, str]:
        """Return the page in the new version, and why it is not sure, or an empty string."""
        if kind == "pricing":
            return page + PRICING_SHIFT, ""
        if page not in self.map:
            return page, "no text of that old page was found"
        new, share = self.map[page][0]
        if share >= SURE_SHARE:
            return new, ""
        return new, " or ".join(f"{n} ({part}%)" for n, part in sorted(self.map[page][:3]))

    def doubt(self, old: int, *, reason: str, where: str) -> None:
        """Keep a page a person has to choose, grouped by the old page."""
        self.split.setdefault(f"old p. {old}: {reason}", []).append(where)

    def choice(self, *, name: str, old: str, near: str) -> str:
        """Return what a person chose for this citation, or an empty string."""
        for row in self.choices:
            applies = row["file"] == "*" or name.endswith("/" + row["file"])
            if applies and old == row["old"] and row["near"] in near:
                return row["new"]
        return ""

    def page_by_quote(self, kind: str, *, before: str, where: str, cited: int) -> int | None:
        """Return the page of the quote that a citation follows, when there is one."""
        paragraph = re.split(r"\n\s*\n|\n>\s*\n>\s*(?=\")", before.rstrip(" \n>"))
        is_source = paragraph[-1].lstrip().startswith("> [")
        block = "\n".join(paragraph[-2:]) if is_source else paragraph[-1]
        found = QUOTE.findall(block)
        if not found or '"""' in block:
            return None
        pages = find_quote(found[-1], pages=self.new[kind])
        short = " ".join(found[-1].replace("\n>", " ").split())[:60]
        if len(pages) > 1 and cited:
            near = [n for n in pages if abs(n - self.new_page(kind, page=cited)[0]) <= 1]
            pages = near if len(near) == 1 else pages
        if len(pages) == 1:
            self.quotes.append(f"found     p.{pages[0]:<4} {where}  {short}")
            return pages[0]
        state = "NOT FOUND" if not pages else f"on {pages[:5]}"
        if not find_quote(found[-1], pages=self.old[kind]):
            state += " (nor in the old version)"
        self.quotes.append(f"{state:<10} {where}  {short}")
        return None


def token(match: re.Match) -> str:
    """Return a page or a range as the choices write it: ``253`` or ``263-280``."""
    return f"{match['first']}-{match['last']}" if match["last"] else match["first"]


def around(text: str, *, start: int, end: int) -> str:
    """Return the words around a citation, without addresses or quote marks."""
    near = text[max(start - 500, 0) : start] + text[start : end + 200]
    return " ".join(re.sub(r"https://[^)\s]+|^>", "", near, flags=re.M).split())


def kind_of(url: str) -> str | None:
    """Return which manual a link opens, if it is one of the two."""
    return next((kind for kind, data in MANUALS.items() if data["old"] == url), None)


def document_before(text: str) -> str:
    """Return the kind of the document named last, close enough before a page number."""
    section = re.split(r"\n#{2,4} ", text[-2000:])[-1]
    names = list(NAME.finditer(section))
    if not names:
        return ""
    kind = names[-1].lastgroup
    if kind is None:
        raise ValueError(f"{names[-1][0]!r} matched no kind of document")
    return kind


def is_of_new_version(before: str) -> bool:
    """Return whether the last date written before a page, in its paragraph, is a new version's.

    Dates inside links do not count: ``move_links`` has already moved the old ones.
    """
    paragraph = re.split(r"\n\s*\n", LINK.sub("", before)[-200:])[-1]
    dates = {date: data["date"].index(date) for data in MANUALS.values() for date in data["date"]}
    found = re.findall("|".join(dates), paragraph)
    return bool(found) and dates[found[-1]] == 1


def set_pages(
    chunk: str, *, move: Move, kind: str, first: int | None, where: str, near: str
) -> str:
    """Rewrite the page numbers of one citation."""

    def swap(match: re.Match) -> str:
        prefix = match[0][: match.start("first") - match.start()]
        chosen = move.choice(name=where.rsplit(":", 1)[0], old=token(match), near=near)
        if first and not match["last"]:
            chosen = ""
        if chosen == "keep":
            return match[0]
        if chosen:
            new, _, end = chosen.partition("-")
            return f"{prefix}{new}{match['dash']}{end}" if match["last"] else f"{prefix}{new}"
        old = int(match["first"])
        new_page, doubt = (first, "") if first else move.new_page(kind, page=old)
        if doubt:
            move.doubt(old, reason=doubt, where=where)
            return match[0]
        if not match["last"]:
            return f"{prefix}{new_page}"
        last = new_page + int(match["last"]) - old
        move.review.append(f"{where}  range {token(match)} -> {new_page}-{last}, check the end")
        return f"{prefix}{new_page}{match['dash']}{last}"

    return PAGE.sub(swap, chunk)


def move_links(text: str, *, move: Move, name: str) -> str:
    """Move every markdown link to one of the manuals: label, address and page."""

    def swap(match: re.Match) -> str:
        kind = kind_of(match["url"])
        if not kind:
            return match[0]
        where = f"{name}:{text.count(chr(10), 0, match.start()) + 1}"
        quoted = move.page_by_quote(
            kind, before=text[: match.start()], where=where, cited=int(match["page"] or 0)
        )
        label = match["label"].replace(*MANUALS[kind]["date"])
        url = MANUALS[kind]["new"]
        if not match["page"]:
            return f"[{label}]({url})"
        old = int(match["page"])
        near = around(text, start=match.start(), end=match.end())
        chosen = move.choice(name=name, old=match["page"], near=near)
        if quoted:
            new, doubt = quoted, ""
        elif chosen:
            new, doubt = int(chosen.partition("-")[0]), ""
        else:
            new, doubt = move.new_page(kind, page=old)
        if doubt:
            move.doubt(old, reason=doubt, where=where)
            return match[0]
        label = set_pages(label, move=move, kind=kind, first=new, where=where, near=near)
        return f"[{label}]({url}#page={new})"

    return LINK.sub(swap, text)


def move_plain(text: str, *, move: Move, name: str) -> str:
    """Move the page numbers, addresses and dates written outside a markdown link."""

    def line(position: int) -> str:
        return f"{name}:{text.count(chr(10), 0, position) + 1}"

    links = [match.span() for match in LINK.finditer(text)]

    def swap_page(match: re.Match) -> str:
        if any(start <= match.start() < end for start, end in links):
            return match[0]
        if is_of_new_version(text[: match.start()]):
            return match[0]
        kind = document_before(text[: match.start()])
        near = around(text, start=match.start(), end=match.end())
        chosen = move.choice(name=name, old=token(match), near=near)
        if chosen == "keep":
            return match[0]
        if chosen and not kind:
            kind = "risk"
        if not kind and MANUAL_HINT.search(text[max(match.start() - 90, 0) : match.start()]):
            kind = "risk"
        if kind == "other":
            return match[0]
        if not kind:
            move.review.append(f"{line(match.start())}  {match[0]!r}: which document?")
            return match[0]
        where = line(match.start())
        return set_pages(match[0], move=move, kind=kind, first=None, where=where, near=near)

    text = PAGE.sub(swap_page, text)
    for kind, data in MANUALS.items():

        def swap_url(
            match: re.Match, *, kind: str = kind, url: str = data["new"], full: str = text
        ) -> str:
            near = around(full, start=match.start(), end=match.end())
            chosen = move.choice(name=name, old=match[1], near=near)
            if chosen and chosen != "keep":
                return f"{url}#page={chosen.partition('-')[0]}"
            new, doubt = move.new_page(kind, page=int(match[1]))
            if doubt:
                move.doubt(int(match[1]), reason=doubt, where=f"{line(match.start())} (address)")
                return match[0]
            return f"{url}#page={new}"

        text = re.sub(re.escape(data["old"]) + r"#page=(\d+)", swap_url, text)
        old_date, new_date = data["date"]
        near = rf"(Manual[^\n]{{0,120}}(?:\n[ >]*[^\n]{{0,60}})?){old_date}"
        text = re.sub(near, rf"\g<1>{new_date}", text)
        for match in re.finditer(old_date, text):
            move.review.append(
                f"{line(match.start())}  date {old_date} far from the manual's name"
            )
    return text


def move_equations(text: str, *, move: Move, name: str) -> str:
    """Add the shift to the equations of chapter 7, and list the numbers it cannot tell."""

    def shift(match: re.Match) -> str:
        number = int(match[1])
        return f"7.{number + EQUATION_SHIFT if number >= FIRST_SHIFTED_EQUATION else number}"

    spans = [match.span() for match in EQUATIONS.finditer(text)]
    for match in LOOSE.finditer(text):
        inside = any(start <= match.start() < end for start, end in spans)
        if not inside and not NOT_AN_EQUATION.search(text[: match.start()]):
            line = text.count("\n", 0, match.start()) + 1
            context = " ".join(text[max(match.start() - 30, 0) : match.end() + 10].split())
            found = f"loose {match[0]}, equation or not?  ...{context}..."
            move.review.append(f"{name}:{line}  {found}")
    return EQUATIONS.sub(lambda m: re.sub(r"7\.(\d+)", shift, m[0]), text)


def main() -> None:
    """Move every file of the repository and report what is left."""
    root, write = Path(sys.argv[1]), "--write" in sys.argv
    move = Move()
    files = [root / "README.md", *root.glob("docs/**/*.md")]
    files += [*root.glob("src/**/*.py"), *root.glob("tests/**/*.py")]
    changed = 0
    for path in sorted(files):
        text = path.read_text(encoding="utf-8")
        name = str(path.relative_to(root))
        new = move_equations(text, move=move, name=name)
        new = move_links(new, move=move, name=name)
        new = move_plain(new, move=move, name=name)
        changed += new != text
        if write and new != text:
            path.write_text(new, encoding="utf-8")
    print(f"files changed: {changed}" + ("" if write else " (dry run)"))
    print(f"\n## Quotes ({len(move.quotes)})\n" + "\n".join(move.quotes))
    print(f"\n## For a person ({len(move.review)})\n" + "\n".join(move.review))
    places = sum(len(found) for found in move.split.values())
    print(f"\n## Pages to choose ({len(move.split)} old pages, {places} places)")
    for reason, found in sorted(move.split.items(), key=lambda item: int(item[0].split()[2][:-1])):
        print(f"{reason}\n    " + ", ".join(found))


if __name__ == "__main__":
    main()
