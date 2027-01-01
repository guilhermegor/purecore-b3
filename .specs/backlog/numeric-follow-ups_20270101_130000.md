# Numeric follow-ups of the reviews

Issue #18, the part in the numeric files of `_internal/closeout`.

- [x] Strict `np.errstate` in `losses.py`, and the positions added one at a time
- [x] A subclass of `AccrualStarted` or `AccrualPending`, and the citations of version 1.22
- [x] A negative volatility of an option is replaced, as Fórmulas 1.22, p. 38, says
- [x] Missing tests of `unit_margin`, the helper of the option tests and the FAQ link
- [x] Ranking the scenarios raises nothing under strict NumPy settings (`_drop_noise`)
- [x] `strategy.py` names the contracts in the first-day error
- [x] `independent.py` adds the contracts of a set one at a time
- [x] The `1e-7` floor of the delta stays: the replacement of p. 38 is of the premium formula

## Next, to resume from

- [ ] Waiting for a decision: integer vertex days in `interpolation.py` change a number
- [ ] Second PR, after #60 and #9: strict overflow in `core0/risk.py`, the line on the delta's
      floor in `docs/decisions.md`, and the rest of #18 in `core0`, `portfolio.py`,
      `assets.py`, `otc.py` and `docs/`
- [ ] After the word to push: open the PR with `Refs #18`
