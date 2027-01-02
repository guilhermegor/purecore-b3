Working note for #78: move from the risk manual of 06/07/2026 to the one of 30/11/2026, and from
the futures pricing manual V59 to V65. The differences between the versions are in the issue.

## Files

| File | What it is |
|------|------------|
| `page-map.md` | first map, by shared text, for a person to read; the script aligns the words itself |
| `apply.py` | moves links, pages, equation numbers and dates; lists what it cannot decide |
| `check_versions.py` | prototype: compares B3's listing pages with the links the docs use |

`apply.py <repo>` is a dry run, `--write` changes the files. It downloads the PDFs into a temporary
folder and needs `pdftotext` and `git`. It runs **once** (a second run would shift the equations
again), after the open pull requests on the shared pages are on `main`. `apply.py` and `page-map.md`
leave the repository in the commit that applies them.

## What the script decides, and what a person reads

- A quote found in the new PDF sets the page of its citation.
- Without a quote, the alignment sets it, when at least 80% of the old page's words are on one page.
- Other pages are listed by old page, with the two candidates: read each once.
- A page number with no document named in its section is listed.
- Equation numbers of chapter 7 from the old 7.12 on go up by 5.
- The minimum margin of options (7.6.9) is a changed rule, not a moved citation: it waits for #66.

## Dry run on `main` 9926ba6

39 files change. 118 quotes were searched. 44 old pages (195 places) need a page chosen, and 130
other places need a reading: mostly page numbers with no document name, which in the tables of
`docs/decisions.md` are usually the formulas document. A copy with `--write` built with
`mkdocs build --strict` and passed `test_core0.py` and `test_market_risk.py`.

Quotes the script reports as not found, checked by hand:

| Quote | Where it is |
|-------|-------------|
| `docs/method.md`, "cujo valor é dado pela quantidade a ser liquidamente" | new risk manual p. 398 (symbols break the search) |
| `docs/method.md`, "uma posição comprada de tamanho" | new risk manual p. 387 (same) |
| `docs/validation.md`, "custo de carregamento implícito" | pricing manual V65, p. 76 and 79 |
| `docs/decisions.md`, "não geram recurso de liquidez" | a quote of the technical note, not of the manual |

The other quotes not set are found on more than one page; the run lists them.

## How to notice a new version

A new version of a B3 document gets a new address. `check_versions.py` reads the three listing pages
and reports the addresses that the docs do not use. Proposed: move it to `bin/` with #78 and run it
by hand, or weekly in a workflow of its own. Never a required check: a B3 page that is down must not
stop a merge.
