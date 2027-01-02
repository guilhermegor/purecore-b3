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
again), after the open pull requests on the shared pages are on `main`.
`apply.py`, `choices.json` and `page-map.md` leave the repository in the commit that applies them.

## What the script decides, and what a person reads

- A quote found in the new PDF sets the page of its citation.
- Without a quote, `choices.json` sets it: the pages a person read. A row is keyed by the file and
  words of the sentence around the citation, never by a line number. `keep` marks a page of another
  document.
- Otherwise the alignment sets it, when at least 80% of the old page's words are on one new page.
- Equation numbers of chapter 7 from the old 7.12 on go up by 5.
- The minimum margin of options (7.6.9) is a changed rule, not a moved citation: it waits for #66.

## Open after the readings

No page is left to choose. `tests/unit/test_core0.py` "7.58" and `test_options.py` 7.74 are listed
by the script and are test data, not equations.

**Pages taken by alignment.** Every claim cited on a page that the new manual splits was looked
up by its own words in the new PDF and recorded in `choices.json`; the figures 7.63 and 7.65 were
also rendered. Two claims now run over a page break, and one page number cannot hold both halves:
`docs/method.md` cites old p. 354 for equations 7.33, 7.34 (new p. 387) and 7.39 (new p. 388), so
write "p. 387-388" by hand; the sentence "Na indisponibilidade de recursos de liquidez" of old p.
304 starts on p. 331 and ends on p. 332.

## Rules that changed, apart from 7.6.9

None can put our margin below B3's.

| Where (old / new page) | Change | The package |
|---|---|---|
| 7.6.8, subportfolio 2 (342 / 373) | keeps the options of 7.10.1.1, whose cash flows do not depend on the scenarios | leaves out every listed derivative near maturity; those options raise today (noted on #76) |
| 6, eligibility of collateral (155-162 / 170-178) | liquidity windows of closed months become business days | the caller says what is eligible |
| 6, publication of one list (188 / 206) | second business day becomes first Monday | not used |
| 6, one fund's name (154 / 169) | new name | not used |
| 2, declaring a customer's default (43-47 / 46-50) | by B3's list instead of a letter | not used |

Futures pricing manual: **only the cited sections were compared** (3.1.1, 3.1.3 and 3.1.4). They
have the same text and images in V65, 6 pages later.

## By hand on the day of the apply

- `docs/decisions.md`, "A equação citada como (7.33)": B3 fixed that reference to 7.41.
- `docs/validation.md`, "mais novo que a versão V59": V65 of 03/12/2026 exists.
- `docs/method.md`, "continua na p. 353": the quote fits on p. 386.
- `docs/method.md`, equations 7.33, 7.34 and 7.39: "p. 387-388".
- `docs/method.md`, "As outras seções ainda citam o Manual de 06/07/2026": delete the
  sentence. The script turns its date into 30/11/2026, which makes no sense.
- `docs/method.md`, document table: merge the rows "Manual" and "Manual 30/11/2026" into one.

- Exercise of the DI1 option (`docs/method.md` and `docs/decisions.md`, "p. 258, figura 7.8"): the
  rule is on new p. 282 and figure 7.8 on p. 283, so write "p. 282-283".
- `docs/index.md` (the row of public fixed income) and `docs/method.md` ("A taxa do empréstimo e o
  cupom entram em `Loan.payments`"): say that `Loan.payments` is what the borrower owes, and that
  what a lender is to receive is not modelled (comment on #78, from the review of #80).
- `src/purecore_b3/core0/assets.py`, docstring of `Repo`: cite the operations manual of
  10/11/2026, section 7.7.4, p. 206, for the meaning of `price`, besides the risk manual
  (comment on #78, from the review of #82).

Dry run on `main` f604d4c: 47 files, no page to choose, 3 places listed (the (7.33) sentence and two
numbers of test data).

## How to notice a new version

A new version of a B3 document gets a new address. `check_versions.py` reads the three listing pages
and reports the addresses that the docs do not use. Move it to `bin/` with #78 and run it by hand.
No scheduled workflow, and never a required check: a B3 page that is down must not
stop a merge.

## Rehearsals

With #77, #79 and #80 (`--write`), the suite, ruff, the docs code references and
`mkdocs --strict` passed. With `main` 7dca67d, a378bb9 and 0929d36 (`--write`), no line that
already named the new manual changed. A plain page is kept when the last date written before it
in its paragraph is 30/11/2026 or 03/12/2026. A page of the new manual cited with no date, or
with an old date after the new one, would still be moved: read the dry run before the real run.
