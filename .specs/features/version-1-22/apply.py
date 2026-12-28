"""Move the citations of a checkout from version 1.19 to 1.22. Usage: apply.py <root> [--write]."""

import json
from pathlib import Path
import re
import sys


DATA = json.loads(Path(__file__).with_name("map.json").read_text(encoding="utf-8"))
MAP = {row["old"]: row for row in DATA["items"]}
NEVER_MOVED = DATA["never_moved"]
OLD_URL = (
    "https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/"
    "CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf"
)
NEW_URL = (
    "https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/"
    "CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf"
)
CHAPTERS = {"3": (32, 33)}
LINK = re.compile(rf"\[([^\]]*)\]\(\s*{re.escape(OLD_URL)}(?:#page=(\d+))?\)")
LABEL = re.compile(r"^Fórmulas, seção ([\d.]+)((?: [a-z])(?: e [a-z])*)?, p\. (\d+)(?:-(\d+))?$")


def move_items(rows: list[dict], *, first: int, has_range: bool) -> tuple[str, int]:
    """Return the 1.22 label of a citation of one or more items, and the page it opens.

    Parameters
    ----------
    rows : list[dict]
        Map rows of the cited items, in the order cited.
    first : int
        First page cited in 1.19.
    has_range : bool
        Whether the citation gives a range of pages.

    Returns
    -------
    tuple[str, int]
        The label and the page.
    """
    start, last_page = rows[0]["new_pages"]
    if has_range:
        end = rows[-1]["new_pages"][1]
        pages = str(start) if start == end else f"{start}-{end}"
    else:
        start = min(start + first - rows[0]["old_pages"][0], last_page)
        pages = str(start)
    section = rows[0]["new"].split()[0]
    names = " e ".join(row["new"].split()[1] for row in rows)
    return f"Fórmulas, seção {section} {names}, p. {pages}", start


def move_label(label: str) -> tuple[str, int] | None:
    """Return the 1.22 label and page of a 1.19 label, or None when it never moves.

    Parameters
    ----------
    label : str
        Link text, possibly broken over lines.

    Returns
    -------
    tuple[str, int] | None
        The new label and page.

    Raises
    ------
    SystemExit
        If the label is not one the map knows.
    """
    flat = " ".join(label.replace("\n>", "\n").split())
    if flat in NEVER_MOVED:
        return None
    match = LABEL.match(flat)
    if match is None:
        raise SystemExit(f"unknown label: {flat!r}")
    section, letters, first, last = match.groups()
    if letters is None:
        old_first, new_first = CHAPTERS[section]
        page = new_first + int(first) - old_first
        return f"Fórmulas, seção {section}, p. {page}", page
    items = [f"{section} {letter}" for letter in letters.split()[::2]]
    if set(items) & set(NEVER_MOVED):
        return None
    return move_items([MAP[item] for item in items], first=int(first), has_range=last is not None)


def move_link(match: re.Match) -> str:
    """Return one markdown link moved to 1.22, or labelled as 1.19 when it stays there.

    Parameters
    ----------
    match : re.Match
        A link to the 1.19 document.

    Returns
    -------
    str
        The link to write.
    """
    label, page = match.group(1), match.group(2)
    if label.startswith("CORE"):
        return f"[{label}]({NEW_URL}" + (f"#page={page})" if page else ")")
    moved = move_label(label)
    if moved is None:
        return match.group(0).replace("[Fórmulas, seção", "[Fórmulas 1.19, seção")
    text, new_page = moved
    if "\n" in label:
        head, _, pages = text.rpartition(", p. ")
        separator = "\n> " if "\n>" in label else "\n"
        text = f"{head},{separator}p. {pages}"
    return f"[{text}]({NEW_URL}#page={new_page})"


PHRASES = [
    (
        r"(\*CORE – Fórmulas e Mapeamentos\*, )v1\.19, March 2025"
        r"(\. Risk formulas(?: 1 \(p\. 4\)|, p\.))",
        r"\1v1.22, December 2026\2",
    ),
    (
        r"8(\s+)\(p\. 10\) and 10 \(p\. 11\); pricing formulas, p\. 32-36\.",
        r"8\1(p. 11) and 10 (p. 12); pricing formulas, p. 33-37.",
    ),
    (
        r"Risk formulas, p\. 4-14; pricing(\s+)formulas, p\. 32-37\.",
        r"Risk formulas, p. 4-15; pricing\1formulas, p. 33-38.",
    ),
    (re.escape(OLD_URL) + r"#page=4(?=\n)", NEW_URL + "#page=4"),
    (r"capítulos 2 e 3 \| 1\.19, março de 2025", "capítulos 2 e 3 | 1.22, dezembro de 2026"),
    (r"taxa de juro( |\n>? ?)– (DI1|OC1)", r"taxa de juros\1– \2"),
    (r"(#page=33\)) a 68\b", r"\1 a 69"),
]


def move_text(text: str) -> str:
    """Return the text of one file moved to 1.22.

    Parameters
    ----------
    text : str
        Content of the file.

    Returns
    -------
    str
        The new content.
    """
    moved = LINK.sub(move_link, text)
    for pattern, replacement in PHRASES:
        moved = re.sub(pattern, replacement, moved)
    return moved


def main() -> None:
    """Move every file of the checkout and list what still cites 1.19."""
    root, write = Path(sys.argv[1]), "--write" in sys.argv
    files = [root / "README.md", *root.glob("docs/**/*.md"), *root.glob("src/**/*.py")]
    changed, left = 0, []
    for file in sorted(files):
        text = file.read_text(encoding="utf-8")
        new = move_text(text)
        changed += new != text
        if write and new != text:
            file.write_text(new, encoding="utf-8")
        left += [
            f"  {file.relative_to(root)}:{number}: {line.strip()[:160]}"
            for number, line in enumerate(new.splitlines(), 1)
            if "1.19" in line
        ]
    print(f"files changed: {changed}" + ("" if write else " (dry run)"))
    print(f"lines that still cite 1.19, for a person to read: {len(left)}")
    print("\n".join(left))


if __name__ == "__main__":
    main()
