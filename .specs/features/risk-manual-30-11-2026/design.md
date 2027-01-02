Working note for #78: move from the risk manual of 06/07/2026 to the one of 30/11/2026, and from
the futures pricing manual V59 to V65. The differences between the versions are in the issue.

## Files

| File | What it is |
|------|------------|
| `page-map.md` | each cited page of the old risk manual and the new page with most of its text |
| `apply.py` | moves links, pages, equation numbers and dates; lists what it cannot decide |
| `check_versions.py` | prototype: compares B3's listing pages with the links the docs use |

`apply.py <repo>` is a dry run, `--write` changes the files. It downloads the PDFs into a temporary
folder and needs `pdftotext`. It runs once, after the open pull requests on the shared pages are on
`main`. `apply.py` and `page-map.md` leave the repository in the commit that applies them.

## What the script decides, and what a person reads

- A quote found in the new PDF sets the page of its citation.
- Without a quote, the page map sets it, when at least 80% of the old page's text is on one new page.
- Everything else is listed, and so are the quotes it does not find.
- Equation numbers of chapter 7 from the old 7.12 on go up by 5.
- The minimum margin of options (7.6.9) is a changed rule, not a moved citation: it waits for #66.

## How to notice a new version

A new version of a B3 document gets a new address. `check_versions.py` reads the three listing pages
and reports the addresses that the docs do not use. Proposed: move it to `bin/` with #78 and run it
by hand, or weekly in a workflow of its own. Never a required check: a B3 page that is down must not
stop a merge.
