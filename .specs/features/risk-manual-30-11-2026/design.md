Working note for #78: move from the risk manual of 06/07/2026 to the one of 30/11/2026, and from
the futures pricing manual V59 to V65. The differences between the versions are in the issue.

## Files

| File | What it is |
|------|------------|
| `page-map.md` | first map, by shared text, for a person to read; the script aligns the words itself |
| `apply.py` | moves links, pages, equation numbers and dates; lists what it cannot decide |
| `choices.json` | the pages a person read, which the script follows |
| `check_versions.py` | prototype: compares B3's listing pages with the links the docs use |

`apply.py <repo>` is a dry run, `--write` changes the files. It downloads the PDFs into a temporary
folder and needs `pdftotext` and `git`. It runs **once** (a second run would shift the equations
again), after the open pull requests on the shared pages are on `main`. `apply.py` and `page-map.md`
`choices.json` and `page-map.md` leave the repository in the commit that applies them.

## What the script decides, and what a person reads

- A quote found in the new PDF sets the page of its citation.
- Without a quote, `choices.json` sets it: the pages a person read. A row is keyed by the file and
  words of the sentence around the citation, never by a line number. `keep` marks a page of another
  document.
- Otherwise the alignment sets it, when at least 80% of the old page's words are on one new page.
- Equation numbers of chapter 7 from the old 7.12 on go up by 5.
- The minimum margin of options (7.6.9) is a changed rule, not a moved citation: it waits for #66.

## Open after the readings

| Place | What a person does |
|-------|--------------------|
| `docs/decisions.md`, "A equação citada como (7.33)" | rewrite by hand: B3 fixed that reference, the new p. 391 and 392 cite 7.41 |
| `docs/method.md`, "continua na p. 353" | rewrite by hand: the quote no longer runs into a second page (new p. 386) |
| `tests/unit/test_core0.py` "7.58", `test_options.py` 7.74 | nothing: test data, not equations |

**A limit of the alignment.** A citation with no quote and no row, on an old page that has 80% to 96%
of its words on one new page, takes that page. A sentence from the smaller part would be one page
off. The pages: 12, 13, 264, 265, 271, 279, 283, 285, 293, 294, 298, 300, 304, 305, 311, 312, 313,
316, 317, 324, 325, 326, 334, 336, 341, 344, 354, 355, 356, 357 and 363. Not checked one by one.

## How to notice a new version

A new version of a B3 document gets a new address. `check_versions.py` reads the three listing pages
and reports the addresses that the docs do not use. Move it to `bin/` with #78 and run it by hand.
No scheduled workflow, and never a required check: a B3 page that is down must not
stop a merge.
