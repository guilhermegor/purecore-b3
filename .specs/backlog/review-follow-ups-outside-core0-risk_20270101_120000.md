# Review follow-ups in files outside core0/risk.py

Issue #18, the part that does not touch the files of #55.

- [x] A late lender is compared with the day the asset is due; asset positions take NumPy integers
- [x] Only the margins of the instruments held are validated
- [x] The estimate accepts a limit it never reads, and checks every element of the closeout
- [x] A knock-out option needs no session at a maturity it never reaches
- [x] Wording of `docs/api/core1.md`, and `_each_customer` moved up in its test
