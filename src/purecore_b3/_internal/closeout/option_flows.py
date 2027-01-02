"""Cash flows of listed options in the closeout, and their minimum margin.

Closing an option is one trade: a bought option is sold and a written one is bought back, and the
premium of the day of the trade settles on the next day. An option that matures before the closeout
can trade pays or receives its intrinsic value of the maturity day instead, one day later. An
option on a stock that matures up to that day, inclusive, is exercised too, and paid two days
later.

A bought binary option, of formula ``71``, pays and receives nothing in the closeout. A written
one is not covered.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.4.2.1 (b),
   p. 256-259, and section 7.7.4, p. 349-350.
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=256

.. [2] B3. *CORE – Fórmulas e Mapeamentos*, v1.22, December 2026, section 6.1, p. 85-91.
.. [3] B3. *Manual de Administração de Risco da Câmara B3*, 30/11/2026, section 7.10.1.1,
   p. 395-396.
   https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=395

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Generator, Sequence
from contextlib import contextmanager
from decimal import Decimal

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.losses import Losses, _drop_noise, settle_next_day
from purecore_b3._internal.closeout.options import (
    OptionLeg,
    OptionTerms,
    Underlying,
    di_option_premiums,
    minimum_margin_values,
    option_premiums,
)
from purecore_b3._internal.closeout.strategy import open_quantities
from purecore_b3._internal.utils.typing import type_checker
from purecore_b3._internal.validation import require
from purecore_b3.errors import UncoveredPositionError
from purecore_b3.portfolio import DiTerms, MinimumMargin, Option, OptionPosition, Scenarios


_INT_PRICE = 0
_INT_RATE = 1
_INT_CARRY = 2
_INT_EXCHANGE = 3
_INT_VOLATILITY = 4
_INT_BINARY = 71
_DICT_QUALIFIERS = {
    60: frozenset({0, 1, 2, 4}),
    61: frozenset({0, 1, 4}),
    62: frozenset({0, 1, 4}),
    63: frozenset({1, 4}),
    64: frozenset({0, 1, 2, 4}),
    65: frozenset({0, 1, 4}),
    69: frozenset({0, 1, 3, 4}),
    71: frozenset({1}),
}
_SET_NO_MINIMUM = frozenset({63, 69})


@type_checker
def check_options(
    positions: Sequence[OptionPosition], *, cls_scenarios: Scenarios, set_fixed: frozenset[str]
) -> None:
    """Refuse an option this version cannot close, or whose scenarios would give a wrong premium.

    Parameters
    ----------
    positions : Sequence[OptionPosition]
        The options.
    cls_scenarios : Scenarios
        The scenarios.
    set_fixed : frozenset[str]
        Factors other contracts declare independent or in a set.
    """
    for cls_position in positions:
        _require_bought_binary(cls_position)
        _check_coverage(cls_position.option, set_fixed=set_fixed)
        _check_levels(cls_position.option, cls_scenarios=cls_scenarios)
    _require_one_answer([cls_position.option for cls_position in positions])


@type_checker
def _require_bought_binary(cls_position: OptionPosition) -> None:
    """Refuse a written binary option.

    The manual gives its amount, and the Copom contract (B3, Ofício Circular 034/2025-VPC, annex
    7, p. 42) the day of the payment, the session after maturity. No document says whether the
    minimum margin applies to it, nor where ``dp`` of formula ``71`` is published.

    Parameters
    ----------
    cls_position : OptionPosition
        The position.

    Raises
    ------
    UncoveredPositionError
        If it is of formula ``71`` and written.
    """
    if cls_position.option.formula_id == _INT_BINARY and cls_position.quantity < 0:
        raise UncoveredPositionError(
            f"{cls_position.option.symbol}: a written option of formula 71 is not covered"
        )


@type_checker
def find_underlying(cls_option: Option) -> str:
    """Return the name that groups the options of one underlying.

    Parameters
    ----------
    cls_option : Option
        The option.

    Returns
    -------
    str
        The scenario of the underlying price or, on a DI1 future, of its rate factor.
    """
    if cls_option.di_terms is not None:
        return cls_option.di_terms.underlying_rate_factor
    int_qualifier = _INT_RATE if cls_option.formula_id == _INT_BINARY else _INT_PRICE
    return cls_option.risk_factors[int_qualifier]


@type_checker
def _takes_minimum_margin(positions: Sequence[OptionPosition]) -> bool:
    """Return whether a set has written options, refusing a rule that cannot be computed.

    Section 6.1 of the formulas compares the price of the underlying and payoffs with premiums:
    the strike of formula ``63`` is a rate, and formula ``69`` needs an exchange rate that it does
    not name.

    Parameters
    ----------
    positions : Sequence[OptionPosition]
        Options of one underlying and maturity.

    Returns
    -------
    bool
        Whether some option is written.

    Raises
    ------
    UncoveredPositionError
        If the set has a written option and one of formula ``63`` or ``69``.
    """
    bool_written = any(p.quantity < 0 for p in positions)
    if bool_written:
        _require_rule(positions)
    return bool_written


@type_checker
def _require_rule(positions: Sequence[OptionPosition]) -> None:
    """Refuse a set with a formula the minimum margin cannot be computed for.

    Parameters
    ----------
    positions : Sequence[OptionPosition]
        Options of one underlying and maturity, some written.

    Raises
    ------
    UncoveredPositionError
        If one of them is of formula ``63`` or ``69``.
    """
    list_found = [p.option for p in positions if p.option.formula_id in _SET_NO_MINIMUM]
    if list_found:
        raise UncoveredPositionError(
            f"{list_found[0].symbol}: the minimum margin of a set with written options and one "
            f"of formula {list_found[0].formula_id} is not covered"
        )


@type_checker
def _require_one_answer(options: Sequence[Option]) -> None:
    """Refuse two options that contradict each other about one underlying.

    What an underlying is does not depend on the maturity. An option that says nothing
    contradicts nothing.

    Parameters
    ----------
    options : Sequence[Option]
        Every option, its levels already checked.
    """
    dict_said: dict[str, bool] = {}
    for cls_option in (said for said in options if said.underlying_traded_spot is not None):
        str_underlying = find_underlying(cls_option)
        bool_spot = bool(cls_option.underlying_traded_spot)
        require(
            dict_said.setdefault(str_underlying, bool_spot) == bool_spot,
            message=f"{cls_option.symbol}: options on {str_underlying} disagree on "
            "underlying_traded_spot",
        )


@type_checker
def _check_coverage(cls_option: Option, *, set_fixed: frozenset[str]) -> None:
    """Refuse an option that needs a rule this version does not have.

    Parameters
    ----------
    cls_option : Option
        The option.
    set_fixed : frozenset[str]
        Factors other contracts declare independent or in a set.

    Raises
    ------
    UncoveredPositionError
        If the formula is not connected, or a factor is independent or in a set.
    """
    if cls_option.formula_id not in _DICT_QUALIFIERS:
        raise UncoveredPositionError(
            f"{cls_option.symbol}: risk formula {cls_option.formula_id} is not covered"
        )
    _check_netting(cls_option, set_fixed=set_fixed)


@type_checker
def _factors(cls_option: Option) -> set[str]:
    """Return the names of the scenarios an option reads.

    Parameters
    ----------
    cls_option : Option
        The option.

    Returns
    -------
    set[str]
        Those of ``risk_factors`` and, in formula ``63``, that of the underlying future.
    """
    cls_terms = cls_option.di_terms
    set_future = set() if cls_terms is None else {cls_terms.underlying_rate_factor}
    return set(cls_option.risk_factors.values()) | set_future


@type_checker
def _check_netting(cls_option: Option, *, set_fixed: frozenset[str]) -> None:
    """Refuse an option whose factors are netted apart from the scenarios.

    Parameters
    ----------
    cls_option : Option
        The option.
    set_fixed : frozenset[str]
        Factors other contracts declare independent or in a set.

    Raises
    ------
    UncoveredPositionError
        If a factor is independent or in a set.
    """
    bool_fixed = bool(set_fixed & _factors(cls_option))
    if cls_option.independent_factors or cls_option.independent_set is not None or bool_fixed:
        raise UncoveredPositionError(
            f"{cls_option.symbol}: an option with an independent factor or set is not covered"
        )


@type_checker
def _check_levels(cls_option: Option, *, cls_scenarios: Scenarios) -> None:
    """Refuse missing scenarios or terms.

    Parameters
    ----------
    cls_option : Option
        The option, of a connected formula.
    cls_scenarios : Scenarios
        The scenarios.
    """
    str_symbol = cls_option.symbol
    set_needed = _DICT_QUALIFIERS[cls_option.formula_id]
    require(
        set(cls_option.risk_factors) == set_needed,
        message=f"{str_symbol}: formula {cls_option.formula_id} needs qualifiers "
        f"{sorted(set_needed)}",
    )
    if cls_option.formula_id == _INT_BINARY:
        return
    set_missing = _factors(cls_option) - set(cls_scenarios.levels)
    require(not set_missing, message=f"{str_symbol}: no scenario for {sorted(set_missing)}")
    require(
        len(cls_option.rate_business_days) == cls_scenarios.horizon + 1,
        message=f"{str_symbol}: rate_business_days needs today and every day of the scenarios",
    )


@contextmanager
@type_checker
def naming(str_name: str) -> Generator[None]:
    """Put the name of an option or underlying in the errors of the pricing and the rule.

    Parameters
    ----------
    str_name : str
        What is being calculated.

    Yields
    ------
    None
        Nothing.

    Raises
    ------
    UncoveredPositionError
        The same, with the name.
    ValueError
        The same, with the name.
    """
    try:
        yield
    except (UncoveredPositionError, ValueError) as cls_error:
        raise type(cls_error)(f"{str_name}: {cls_error}") from cls_error


@type_checker
def _premiums(
    cls_option: Option, *, cls_scenarios: Scenarios, int_day: int
) -> NDArray[np.float64]:
    """Return the premium of one contract in every scenario on one day.

    Parameters
    ----------
    cls_option : Option
        The option, already checked.
    cls_scenarios : Scenarios
        The scenarios.
    int_day : int
        Day of the closeout; ``0`` is today.

    Returns
    -------
    NDArray[np.float64]
        Reais per contract.
    """
    dict_levels = {
        int_qualifier: cls_scenarios.levels[str_factor][:, int_day]
        for int_qualifier, str_factor in cls_option.risk_factors.items()
    }
    if cls_option.di_terms is not None:
        return _di_premiums(
            cls_option, cls_terms=cls_option.di_terms, cls_scenarios=cls_scenarios, int_day=int_day
        )
    int_days = cls_option.rate_business_days[int_day]
    with naming(cls_option.symbol):
        return option_premiums(
            cls_option.formula_id,
            cls_terms=OptionTerms(
                spot=dict_levels[_INT_PRICE],
                strike=float(cls_option.strike),
                rate=_annual_rate(dict_levels[_INT_RATE], int_days=int_days),
                carry=_annual_rate(
                    dict_levels.get(_INT_CARRY, np.ones_like(dict_levels[_INT_PRICE])),
                    int_days=int_days,
                ),
                volatility=dict_levels[_INT_VOLATILITY],
                business_days=int_days,
                is_call=cls_option.is_call,
                multiplier=float(cls_option.multiplier),
                trading_unit=float(cls_option.trading_unit),
                exchange_rate=dict_levels.get(_INT_EXCHANGE),
            ),
        )


@type_checker
def _di_premiums(
    cls_option: Option, *, cls_terms: DiTerms, cls_scenarios: Scenarios, int_day: int
) -> NDArray[np.float64]:
    """Return the premium of one option on a DI1 future in every scenario on one day.

    Parameters
    ----------
    cls_option : Option
        The option, of formula ``63``.
    cls_terms : DiTerms
        Its underlying future.
    cls_scenarios : Scenarios
        The scenarios.
    int_day : int
        Day of the closeout; ``0`` is today.

    Returns
    -------
    NDArray[np.float64]
        Reais per contract.
    """
    float_notional = float(cls_option.trading_unit)
    arr_option = cls_scenarios.levels[cls_option.risk_factors[_INT_RATE]][:, int_day]
    arr_future = cls_scenarios.levels[cls_terms.underlying_rate_factor][:, int_day]
    require(
        bool((arr_option > 0).all() and (arr_future > 0).all()),
        message=f"{cls_option.symbol}: a rate or carry factor is zero or negative",
    )
    with naming(cls_option.symbol):
        return di_option_premiums(
            long_future=float_notional / arr_future,
            short_future=float_notional / arr_option,
            strike_rate=float(cls_option.strike),
            volatility=cls_scenarios.levels[cls_option.risk_factors[_INT_VOLATILITY]][:, int_day],
            notional=float_notional,
            calendar_days=(
                cls_terms.calendar_days[int_day],
                cls_terms.underlying_calendar_days[int_day],
            ),
            business_days=(
                cls_option.rate_business_days[int_day],
                cls_terms.underlying_rate_business_days[int_day],
            ),
            is_call=cls_option.is_call,
        )


@type_checker
def _annual_rate(arr_factor: NDArray[np.float64], *, int_days: int) -> NDArray[np.float64]:
    """Turn the factor of the term left into an annual rate with continuous compounding.

    Parameters
    ----------
    arr_factor : NDArray[np.float64]
        Factors, such as ``1.0133``.
    int_days : int
        Business days of the term. With none left the premium is the intrinsic value and uses no
        rate.

    Returns
    -------
    NDArray[np.float64]
        Annual rates.
    """
    require(bool((arr_factor > 0).all()), message="a rate or carry factor is zero or negative")
    return np.log(arr_factor) * 252 / max(int_days, 1)


@type_checker
def _closed_each_day(cls_position: OptionPosition, *, int_horizon: int) -> NDArray[np.float64]:
    """Return the contracts closed or matured on each day, with the sign of the position.

    Parameters
    ----------
    cls_position : OptionPosition
        The position.
    int_horizon : int
        Last day of the closeout.

    Returns
    -------
    NDArray[np.float64]
        Contracts, for D+1 to D+T.

    References
    ----------
    .. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.4.2.1 (b),
       p. 258: an option that matures before it can be traded counts its intrinsic value.
       https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=258
    """
    if _is_exercised(cls_position.option, int_horizon=int_horizon):
        return _matured(cls_position, int_horizon=int_horizon)
    arr_open = open_quantities(cls_position, int_horizon=int_horizon)
    return arr_open - np.append(arr_open[1:], 0.0)


@type_checker
def _is_exercised(cls_option: Option, *, int_horizon: int) -> bool:
    """Return whether the option ends by its exercise instead of a trade.

    Parameters
    ----------
    cls_option : Option
        The option.
    int_horizon : int
        Last day of the closeout.

    Returns
    -------
    bool
        Whether it matures before it can be traded or, on a stock, up to that day.

    Raises
    ------
    UncoveredPositionError
        If it matures up to its minimum closeout day and does not say what its underlying is.

    References
    ----------
    .. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.4.2.4 (a),
       p. 282-283: on a stock, the exercise up to the minimum term, inclusive, is paid two days
       later. Section 7.4.2.1 (b), p. 258-259: other options, before the minimum term, one day.
       https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=282
    """
    int_maturity = cls_option.days_to_maturity
    if not 0 < int_maturity <= min(cls_option.minimum_closeout_day, int_horizon):
        return False
    bool_spot = _read_spot(cls_option)
    return bool_spot or int_maturity < cls_option.minimum_closeout_day


@type_checker
def _read_spot(cls_option: Option) -> bool:
    """Return whether the underlying is traded in the spot equity market, as stated.

    Parameters
    ----------
    cls_option : Option
        An option that matures up to its minimum closeout day.

    Returns
    -------
    bool
        What was stated.

    Raises
    ------
    UncoveredPositionError
        If nothing was.
    """
    if cls_option.underlying_traded_spot is None:
        raise UncoveredPositionError(
            f"{cls_option.symbol}: underlying_traded_spot is needed for an option that matures up "
            "to the minimum closeout day"
        )
    return cls_option.underlying_traded_spot


@type_checker
def _find_delay(cls_option: Option, *, int_horizon: int) -> int:
    """Return how many days after the trade or the maturity the option is paid.

    Parameters
    ----------
    cls_option : Option
        The option.
    int_horizon : int
        Last day of the closeout.

    Returns
    -------
    int
        Two for the exercise of an option on a stock, and one otherwise.
    """
    is_exercised = _is_exercised(cls_option, int_horizon=int_horizon)
    return 2 if is_exercised and cls_option.underlying_traded_spot else 1


@type_checker
def _settle(arr_flows: NDArray[np.float64], *, int_delay: int) -> NDArray[np.float64]:
    """Move some flows to the day they are paid.

    Parameters
    ----------
    arr_flows : NDArray[np.float64]
        On the day of the trade or of the maturity.
    int_delay : int
        Days until the payment, ``1`` or ``2``.

    Returns
    -------
    NDArray[np.float64]
        The same flows later. What would fall after the last day stays on it.
    """
    for _ in range(int_delay):
        arr_flows = settle_next_day(arr_flows)
    return arr_flows


@type_checker
def _matured(cls_position: OptionPosition, *, int_horizon: int) -> NDArray[np.float64]:
    """Return every contract on the maturity day, whatever the daily limit.

    Parameters
    ----------
    cls_position : OptionPosition
        The position of an option that matures before it can be traded.
    int_horizon : int
        Last day of the closeout.

    Returns
    -------
    NDArray[np.float64]
        Contracts, for D+1 to D+T.
    """
    arr_closed = np.zeros(int_horizon)
    arr_closed[cls_position.option.days_to_maturity - 1] = cls_position.quantity
    return arr_closed


@type_checker
def option_cash_flows(
    cls_position: OptionPosition, *, cls_scenarios: Scenarios
) -> NDArray[np.float64]:
    """Return what the closeout of one option pays or receives.

    Parameters
    ----------
    cls_position : OptionPosition
        The position.
    cls_scenarios : Scenarios
        The scenarios.

    Returns
    -------
    NDArray[np.float64]
        Reais: a row per scenario, and a column per day from D+1, on the day of the payment.
    """
    int_scenarios = len(next(iter(cls_scenarios.levels.values())))
    if cls_position.option.formula_id == _INT_BINARY:
        return np.zeros((int_scenarios, cls_scenarios.horizon))
    return _premium_flows(cls_position, cls_scenarios=cls_scenarios)


@type_checker
def _premium_flows(
    cls_position: OptionPosition, *, cls_scenarios: Scenarios
) -> NDArray[np.float64]:
    """Return the payments of an option closed by a premium or by its exercise.

    Parameters
    ----------
    cls_position : OptionPosition
        The position.
    cls_scenarios : Scenarios
        The scenarios.

    Returns
    -------
    NDArray[np.float64]
        Reais: a row per scenario, and a column per day from D+1, on the day of the payment.
    """
    int_scenarios = len(next(iter(cls_scenarios.levels.values())))
    arr_closed = _closed_each_day(cls_position, int_horizon=cls_scenarios.horizon)
    arr_flows = np.zeros((int_scenarios, arr_closed.size))
    for int_column in np.flatnonzero(arr_closed):
        arr_flows[:, int_column] = arr_closed[int_column] * _premiums(
            cls_position.option, cls_scenarios=cls_scenarios, int_day=int(int_column) + 1
        )
    int_delay = _find_delay(cls_position.option, int_horizon=cls_scenarios.horizon)
    return _settle(arr_flows, int_delay=int_delay)


@type_checker
def unpaid_flows(
    positions: Sequence[OptionPosition], *, cls_scenarios: Scenarios
) -> list[NDArray[np.float64]]:
    """Return the payment of the premiums still owed, on D+1 and in every scenario.

    Parameters
    ----------
    positions : Sequence[OptionPosition]
        The options.
    cls_scenarios : Scenarios
        The scenarios.

    Returns
    -------
    list[NDArray[np.float64]]
        One flow, in reais: a row per scenario, and a column per day. None when nothing is owed.

    References
    ----------
    .. [1] B3. *Manual de Administração de Risco da Câmara B3*, 30/11/2026, section 7.4.1,
       p. 275. A reading of this package, see ``docs/decisions.md``.
       https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=275
    """
    decimal_owed = sum((p.unpaid_premium for p in positions), Decimal(0))
    if not decimal_owed:
        return []
    int_scenarios = len(next(iter(cls_scenarios.levels.values())))
    arr_flows = np.zeros((int_scenarios, cls_scenarios.horizon))
    arr_flows[:, 0] = -float(decimal_owed)
    return [arr_flows]


@type_checker
def check_written(positions: Sequence[OptionPosition]) -> None:
    """Refuse a set whose minimum margin rule is missing, whichever portfolio loses the most.

    Parameters
    ----------
    positions : Sequence[OptionPosition]
        Every option, before the sub-portfolios.
    """
    for list_positions in _group_sets(positions).values():
        _takes_minimum_margin(list_positions)


@type_checker
def _group_sets(
    positions: Sequence[OptionPosition],
) -> dict[tuple[str, int], list[OptionPosition]]:
    """Group options by underlying and maturity, B3's sets.

    Parameters
    ----------
    positions : Sequence[OptionPosition]
        The options.

    Returns
    -------
    dict[tuple[str, int], list[OptionPosition]]
        The positions of each set.
    """
    dict_groups: dict[tuple[str, int], list[OptionPosition]] = {}
    for cls_position in (p for p in positions if p.option.formula_id != _INT_BINARY):
        tuple_key = (find_underlying(cls_position.option), cls_position.option.days_to_maturity)
        dict_groups.setdefault(tuple_key, []).append(cls_position)
    return dict_groups


@type_checker
def find_minimum_flows(
    positions: Sequence[OptionPosition],
    *,
    cls_scenarios: Scenarios,
    minimum_margins: Sequence[MinimumMargin],
    int_rows: Sequence[int],
) -> list[tuple[frozenset[str], NDArray[np.float64]]]:
    """Return the payments the minimum margin adds to the worst scenario.

    Written options are grouped by underlying and maturity, B3's sets.

    Parameters
    ----------
    positions : Sequence[OptionPosition]
        The options of one portfolio.
    cls_scenarios : Scenarios
        The scenarios.
    minimum_margins : Sequence[MinimumMargin]
        One per underlying with written options.
    int_rows : Sequence[int]
        The worst scenario, and every one tied with it: each row gets its own payment.

    Returns
    -------
    list[tuple[frozenset[str], NDArray[np.float64]]]
        For each set, the symbols of its written options, and reais: zero in every other
        scenario.
    """
    dict_data = index_margins(minimum_margins)
    return [
        (
            frozenset(p.option.symbol for p in list_positions if p.quantity < 0),
            _group_flows(
                list_positions,
                cls_scenarios=cls_scenarios,
                cls_data=find_data(dict_data, str_underlying=str_underlying),
                int_rows=int_rows,
            ),
        )
        for (str_underlying, _), list_positions in _group_sets(positions).items()
        if _takes_minimum_margin(list_positions)
    ]


@type_checker
def index_margins(minimum_margins: Sequence[MinimumMargin]) -> dict[str, MinimumMargin]:
    """Return the minimum margin data by underlying.

    Parameters
    ----------
    minimum_margins : Sequence[MinimumMargin]
        What was supplied.

    Returns
    -------
    dict[str, MinimumMargin]
        By underlying.
    """
    dict_data = {cls_data.underlying: cls_data for cls_data in minimum_margins}
    require(len(dict_data) == len(minimum_margins), message="one MinimumMargin per underlying")
    return dict_data


@type_checker
def find_data(dict_data: dict[str, MinimumMargin], *, str_underlying: str) -> MinimumMargin:
    """Return the minimum margin data of an underlying with written options.

    Parameters
    ----------
    dict_data : dict[str, MinimumMargin]
        By underlying.
    str_underlying : str
        The underlying.

    Returns
    -------
    MinimumMargin
        Its data.

    Raises
    ------
    UncoveredPositionError
        If it was not given: the margin could be understated.
    """
    if str_underlying not in dict_data:
        raise UncoveredPositionError(
            f"{str_underlying}: a written option needs the minimum margin data (MinimumMargin) "
            "of its underlying"
        )
    return dict_data[str_underlying]


@type_checker
def _find_unit(positions: Sequence[OptionPosition], *, str_underlying: str) -> float:
    """Return the trading unit of the options of one group.

    Parameters
    ----------
    positions : Sequence[OptionPosition]
        The options of the group.
    str_underlying : str
        Their underlying.

    Returns
    -------
    float
        The unit.

    Raises
    ------
    UncoveredPositionError
        If they differ: the strikes are then on different scales.
    """
    set_units = {p.option.trading_unit for p in positions}
    if len(set_units) > 1:
        raise UncoveredPositionError(
            f"{str_underlying}: minimum margin of options with more than one trading unit is not "
            "covered"
        )
    return float(next(iter(set_units)))


@type_checker
def _drop_reductions(
    arr_added: NDArray[np.float64], *, str_underlying: str
) -> NDArray[np.float64]:
    """Return nothing to add for a group that closes over several days, or refuse it.

    A reduction left out never lowers the margin; a payment left out would.

    Parameters
    ----------
    arr_added : NDArray[np.float64]
        The largest change of any day, one per scenario asked for.
    str_underlying : str
        The underlying.

    Returns
    -------
    NDArray[np.float64]
        Zeros.

    Raises
    ------
    UncoveredPositionError
        If the rule adds a payment in some scenario.
    """
    if (arr_added > 0).any():
        raise UncoveredPositionError(
            f"{str_underlying}: minimum margin of options that do not all close on one day "
            "is not covered"
        )
    return np.zeros_like(arr_added)


@type_checker
def _find_set_delay(
    positions: Sequence[OptionPosition],
    *,
    arr_added: NDArray[np.float64],
    int_day: int,
    int_horizon: int,
) -> int:
    """Return when what the minimum margin changes in a set is paid.

    Parameters
    ----------
    positions : Sequence[OptionPosition]
        Options of one underlying and maturity.
    arr_added : NDArray[np.float64]
        What the rule changes, per scenario asked for.
    int_day : int
        Day on which the set closes.
    int_horizon : int
        Last day of the closeout. What would be paid after it is paid on it.

    Returns
    -------
    int
        Days after the close, leading to the day every option is paid on whenever there is
        something to pay.

    Raises
    ------
    UncoveredPositionError
        If the rule changes a set whose options are paid on different days.
    """
    set_delays = {_find_delay(p.option, int_horizon=int_horizon) for p in positions}
    set_days = {min(int_day + int_delay, int_horizon) for int_delay in set_delays}
    if len(set_days) > 1 and _drop_noise(arr_added, int_decimals=8).any():
        raise UncoveredPositionError(
            f"{positions[0].option.symbol}: minimum margin of a set whose options are paid on "
            "different days is not covered"
        )
    return min(set_delays)


@type_checker
def _group_flows(
    positions: Sequence[OptionPosition],
    *,
    cls_scenarios: Scenarios,
    cls_data: MinimumMargin,
    int_rows: Sequence[int],
) -> NDArray[np.float64]:
    """Return what the minimum margin adds for one underlying and maturity.

    No page says which day's premium the rule takes when the group closes over several days. It
    is refused only if some of those days would add a payment.

    Parameters
    ----------
    positions : Sequence[OptionPosition]
        The options of the group, with at least one written.
    cls_scenarios : Scenarios
        The scenarios.
    cls_data : MinimumMargin
        The underlying's data.
    int_rows : Sequence[int]
        The scenarios to add to.

    Returns
    -------
    NDArray[np.float64]
        Reais: zero in every other scenario.

    Raises
    ------
    UncoveredPositionError
        If the rule adds a payment and the group does not close on a single day.
    """
    int_horizon = cls_scenarios.horizon
    float_unit = _find_unit(positions, str_underlying=cls_data.underlying)
    arr_closed = np.array([_closed_each_day(p, int_horizon=int_horizon) != 0 for p in positions])
    list_columns = np.flatnonzero(arr_closed.any(axis=0))
    with naming(cls_data.underlying):
        arr_added = np.max(
            [
                _added_on_day(
                    positions,
                    cls_scenarios=cls_scenarios,
                    cls_data=cls_data,
                    float_unit=float_unit,
                    int_day=int(int_column) + 1,
                    int_rows=int_rows,
                )
                for int_column in list_columns
            ],
            axis=0,
        )
    if list_columns.size > 1:
        arr_added = _drop_reductions(arr_added, str_underlying=cls_data.underlying)
    arr_flows = np.zeros((len(cls_scenarios.levels[cls_data.underlying]), int_horizon))
    arr_flows[list(int_rows), int(list_columns[0])] = -arr_added
    int_delay = _find_set_delay(
        positions, arr_added=arr_added, int_day=int(list_columns[0]) + 1, int_horizon=int_horizon
    )
    return _settle(arr_flows, int_delay=int_delay)


@type_checker
def _added_on_day(
    positions: Sequence[OptionPosition],
    *,
    cls_scenarios: Scenarios,
    cls_data: MinimumMargin,
    float_unit: float,
    int_day: int,
    int_rows: Sequence[int],
) -> NDArray[np.float64]:
    """Return what the rule adds in each scenario asked for, with the premiums of one day.

    Parameters
    ----------
    positions : Sequence[OptionPosition]
        The options of the group.
    cls_scenarios : Scenarios
        The scenarios.
    cls_data : MinimumMargin
        The underlying's data.
    float_unit : float
        Trading unit of the underlying.
    int_day : int
        Day whose premium is taken as the scenario premium.
    int_rows : Sequence[int]
        The scenarios.

    Returns
    -------
    NDArray[np.float64]
        Reais, one per scenario asked for, negative when the sets pay less.
    """
    list_day = [
        _premiums(p.option, cls_scenarios=cls_scenarios, int_day=int_day) for p in positions
    ]
    list_today = [_premiums(p.option, cls_scenarios=cls_scenarios, int_day=0) for p in positions]
    arr_prices = cls_scenarios.levels[cls_data.underlying][:, 0]
    return np.array(
        [
            added_payment(
                [
                    _make_leg(
                        p,
                        float_premium=float(arr_day[int_row]),
                        float_today=float(arr_today[int_row]),
                    )
                    for p, arr_day, arr_today in zip(positions, list_day, list_today, strict=True)
                ],
                cls_underlying=make_underlying(
                    cls_data, float_price=float(arr_prices[int_row]) * float_unit
                ),
            )
            for int_row in int_rows
        ]
    )


@type_checker
def make_underlying(cls_data: MinimumMargin, *, float_price: float) -> Underlying:
    """Return one underlying as the minimum margin reads it.

    Parameters
    ----------
    cls_data : MinimumMargin
        The underlying's data.
    float_price : float
        Its price today, on the scale of the strikes.

    Returns
    -------
    Underlying
        The same numbers in float.
    """
    return Underlying(
        price=float_price,
        neutral_price=float(cls_data.neutral_price),
        envelope_down=float(cls_data.envelope_down),
        envelope_up=float(cls_data.envelope_up),
        minimum_delta=float(cls_data.minimum_delta),
    )


@type_checker
def added_payment(legs: Sequence[OptionLeg], *, cls_underlying: Underlying) -> float:
    """Return what B3's ``M*`` adds to the premiums of the written options, in one scenario.

    ``M*`` takes the place of the value of the written options of a set in the worst scenario, so
    it can also be below them: capped at ``Pay_min``, a set pays less than its premiums. The
    portfolio with every set replaced is then compared with the one without the rule, equation
    7.21.

    Parameters
    ----------
    legs : Sequence[OptionLeg]
        The options of one underlying and maturity.
    cls_underlying : Underlying
        The underlying in this scenario.

    Returns
    -------
    float
        Reais, negative when the sets pay less.
    """
    dict_values = minimum_margin_values(legs, cls_underlying=cls_underlying)
    return float(
        sum(
            _value_written(legs, is_call=is_call) - float_value
            for is_call, float_value in dict_values.items()
        )
    )


@type_checker
def _make_leg(
    cls_position: OptionPosition, *, float_premium: float, float_today: float
) -> OptionLeg:
    """Return one position as the minimum margin reads it.

    Parameters
    ----------
    cls_position : OptionPosition
        The position.
    float_premium : float
        Its premium in the scenario.
    float_today : float
        Its premium today.

    Returns
    -------
    OptionLeg
        The position.
    """
    cls_option = cls_position.option
    return OptionLeg(
        strike=float(cls_option.strike),
        is_call=cls_option.is_call,
        quantity=cls_position.quantity,
        multiplier=float(cls_option.multiplier),
        scenario_premium=float_premium,
        market_premium=float_today,
    )


@type_checker
def _value_written(legs: Sequence[OptionLeg], *, is_call: bool) -> float:
    """Return what the written calls, or puts, of a group are worth in one scenario.

    Parameters
    ----------
    legs : Sequence[OptionLeg]
        The group.
    is_call : bool
        Calls or puts.

    Returns
    -------
    float
        Reais, negative.
    """
    return float(
        sum(
            cls_leg.quantity * cls_leg.scenario_premium
            for cls_leg in legs
            if cls_leg.quantity < 0 and cls_leg.is_call == is_call
        )
    )


@type_checker
def find_tied(cls_losses: Losses, *, int_worst: int) -> tuple[int, ...]:
    """Return the scenarios that :func:`find_worst_scenario` cannot tell from the worst one.

    Parameters
    ----------
    cls_losses : Losses
        The losses per scenario.
    int_worst : int
        The worst scenario.

    Returns
    -------
    tuple[int, ...]
        Rows with its loss to 8 decimals and its balance to 10.
    """
    arr_aggregate = _drop_noise(cls_losses.permanent + cls_losses.transitory, int_decimals=8)
    arr_balance = _drop_noise(cls_losses.balance, int_decimals=10)
    arr_same = (arr_aggregate == arr_aggregate[int_worst]) & (
        arr_balance == arr_balance[int_worst]
    )
    return tuple(int(int_row) for int_row in np.flatnonzero(arr_same))
