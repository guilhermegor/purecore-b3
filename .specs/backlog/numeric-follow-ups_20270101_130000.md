# Numeric follow-ups of the reviews

Issue #18, the part in the numeric files of `_internal/closeout`.

- [x] Strict `np.errstate` in `losses.py`, and the positions added one at a time
- [x] A subclass of `AccrualStarted` or `AccrualPending`, and the citations of version 1.22
- [x] A negative volatility of an option is replaced, as Fórmulas 1.22, p. 38, says
- [x] Missing tests of `unit_margin`, the helper of the option tests and the FAQ link
- [x] Ranking the scenarios raises nothing under strict NumPy settings (`_drop_noise`)

## Next, to resume from

- [ ] Waiting for a decision: the `1e-7` floor of `volatility._call_deltas` changes a calculated
      number
- [ ] Second PR, after #60 and #9: strict overflow in `core0/risk.py`, and the rest of #18 in
      `core0`, `portfolio.py`, `assets.py`, `otc.py` and `docs/`
- [ ] No owner yet: `strategy.py` (symbols in the first-day error), `interpolation.py` (integer
      vertex days) and `independent.py` (positions added one at a time)
- [ ] After the word that 0.2.4 is dispatched: push and open the PR with `Refs #18`
