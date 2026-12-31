"""Cash flows of listed options in the closeout, and their minimum margin.

Closing an option is one trade: a bought option is sold and a written one is bought back, and the
premium of the day of the trade settles on the next day.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.4.2.1 (b),
   p. 256-259, and section 7.7.4, p. 349-350.
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=256

.. [2] B3. *CORE – Fórmulas e Mapeamentos*, v1.22, December 2026, section 6.1, p. 85-91.
   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.losses import settle_next_day
from purecore_b3._internal.closeout.options import (
    OptionLeg,
    OptionTerms,
    Underlying,
    minimum_margin_values,
    option_premiums,
)
from purecore_b3._internal.closeout.strategy import open_quantities
from purecore_b3._internal.utils.typing import type_checker
from purecore_b3._internal.validation import require
from purecore_b3.errors import UncoveredPositionError
from purecore_b3.portfolio import MinimumMargin, Option, OptionPosition, Scenarios


_INT_PRICE = 0
_INT_RATE = 1
_INT_CARRY = 2
_INT_VOLATILITY = 4
_DICT_QUALIFIERS = {
    60: frozenset({0, 1, 2, 4}),
    61: frozenset({0, 1, 4}),
    62: frozenset({0, 1, 4}),
    64: frozenset({0, 1, 2, 4}),
    65: frozenset({0, 1, 4}),
}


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
        _check_coverage(cls_position.option, set_fixed=set_fixed)
        _check_levels(cls_position.option, cls_scenarios=cls_scenarios)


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
    bool_fixed = bool(set_fixed & set(cls_option.risk_factors.values()))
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
    set_missing = set(cls_option.risk_factors.values()) - set(cls_scenarios.levels)
    require(not set_missing, message=f"{str_symbol}: no scenario for {sorted(set_missing)}")
    require(
        len(cls_option.rate_business_days) == cls_scenarios.horizon + 1,
        message=f"{str_symbol}: rate_business_days needs today and every day of the scenarios",
    )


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
    require(
        bool((dict_levels[_INT_VOLATILITY] >= 0).all()),
        message=f"{cls_option.symbol}: a volatility is negative",
    )
    int_days = cls_option.rate_business_days[int_day]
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
        ),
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
    """Return the contracts closed on each day, with the sign of the position.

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
    """
    arr_open = open_quantities(cls_position, int_horizon=int_horizon)
    return arr_open - np.append(arr_open[1:], 0.0)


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
        Reais: a row per scenario, and a column per day from D+1, on the day the premium settles.
    """
    arr_closed = _closed_each_day(cls_position, int_horizon=cls_scenarios.horizon)
    arr_flows = np.zeros((len(next(iter(cls_scenarios.levels.values()))), arr_closed.size))
    for int_column in np.flatnonzero(arr_closed):
        arr_flows[:, int_column] = arr_closed[int_column] * _premiums(
            cls_position.option, cls_scenarios=cls_scenarios, int_day=int(int_column) + 1
        )
    return settle_next_day(arr_flows)


@type_checker
def find_minimum_flows(
    positions: Sequence[OptionPosition],
    *,
    cls_scenarios: Scenarios,
    minimum_margins: Sequence[MinimumMargin],
    int_row: int,
) -> list[NDArray[np.float64]]:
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
    int_row : int
        The worst scenario.

    Returns
    -------
    list[NDArray[np.float64]]
        Reais: zero in every other scenario.
    """
    dict_data = {cls_data.underlying: cls_data for cls_data in minimum_margins}
    require(len(dict_data) == len(minimum_margins), message="one MinimumMargin per underlying")
    dict_groups: dict[tuple[str, int], list[OptionPosition]] = {}
    for cls_position in positions:
        str_underlying = cls_position.option.risk_factors[_INT_PRICE]
        tuple_key = (str_underlying, cls_position.option.days_to_maturity)
        dict_groups.setdefault(tuple_key, []).append(cls_position)
    return [
        _group_flows(
            list_positions,
            cls_scenarios=cls_scenarios,
            cls_data=_find_data(dict_data, str_underlying=str_underlying),
            int_row=int_row,
        )
        for (str_underlying, _), list_positions in dict_groups.items()
        if any(p.quantity < 0 for p in list_positions)
    ]


@type_checker
def _find_data(dict_data: dict[str, MinimumMargin], *, str_underlying: str) -> MinimumMargin:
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
            f"{str_underlying}: written options need the MinimumMargin of their underlying"
        )
    return dict_data[str_underlying]


@type_checker
def _group_flows(
    positions: Sequence[OptionPosition],
    *,
    cls_scenarios: Scenarios,
    cls_data: MinimumMargin,
    int_row: int,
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
    int_row : int
        The worst scenario.

    Returns
    -------
    NDArray[np.float64]
        Reais: zero in every other scenario.

    Raises
    ------
    UncoveredPositionError
        If the rule adds a payment and the group does not close on a single day, or its options
        have different trading units.
    """
    int_horizon = cls_scenarios.horizon
    arr_closed = np.array([_closed_each_day(p, int_horizon=int_horizon) != 0 for p in positions])
    list_columns = np.flatnonzero(arr_closed.any(axis=0))
    set_units = {p.option.trading_unit for p in positions}
    list_added = [
        _added_payment(
            positions,
            cls_scenarios=cls_scenarios,
            cls_data=cls_data,
            float_unit=float(max(set_units)),
            int_day=int(int_column) + 1,
            int_row=int_row,
        )
        for int_column in list_columns
    ]
    if max(list_added) > 0 and (list_columns.size > 1 or len(set_units) > 1):
        raise UncoveredPositionError(
            f"{cls_data.underlying}: minimum margin of options that do not all close on one day "
            "with one trading unit is not covered"
        )
    arr_flows = np.zeros((len(cls_scenarios.levels[cls_data.underlying]), int_horizon))
    arr_flows[int_row, int(list_columns[0])] = -max(list_added)
    return settle_next_day(arr_flows)


@type_checker
def _added_payment(
    positions: Sequence[OptionPosition],
    *,
    cls_scenarios: Scenarios,
    cls_data: MinimumMargin,
    float_unit: float,
    int_day: int,
    int_row: int,
) -> float:
    """Return what B3's ``M*`` adds to the premiums of the written options, on one day.

    ``M*`` takes the place of the value of the written options of a set in the worst scenario.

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
    int_row : int
        The worst scenario.

    Returns
    -------
    float
        Reais, zero or positive.
    """
    dict_values = minimum_margin_values(
        [
            _make_leg(p, cls_scenarios=cls_scenarios, int_day=int_day, int_row=int_row)
            for p in positions
        ],
        cls_underlying=Underlying(
            price=float(cls_scenarios.levels[cls_data.underlying][int_row, 0]) * float_unit,
            neutral_price=float(cls_data.neutral_price),
            envelope_down=float(cls_data.envelope_down),
            envelope_up=float(cls_data.envelope_up),
            minimum_delta=float(cls_data.minimum_delta),
        ),
    )
    return float(
        sum(
            max(
                _value_written(
                    positions,
                    is_call=is_call,
                    cls_scenarios=cls_scenarios,
                    int_day=int_day,
                    int_row=int_row,
                )
                - float_value,
                0.0,
            )
            for is_call, float_value in dict_values.items()
        )
    )


@type_checker
def _make_leg(
    cls_position: OptionPosition, *, cls_scenarios: Scenarios, int_day: int, int_row: int
) -> OptionLeg:
    """Return one position as the minimum margin reads it.

    Parameters
    ----------
    cls_position : OptionPosition
        The position.
    cls_scenarios : Scenarios
        The scenarios.
    int_day : int
        Day on which the group closes.
    int_row : int
        The worst scenario.

    Returns
    -------
    OptionLeg
        Its premiums in the worst scenario and today.
    """
    cls_option = cls_position.option
    return OptionLeg(
        strike=float(cls_option.strike),
        is_call=cls_option.is_call,
        quantity=cls_position.quantity,
        multiplier=float(cls_option.multiplier),
        scenario_premium=float(
            _premiums(cls_option, cls_scenarios=cls_scenarios, int_day=int_day)[int_row]
        ),
        market_premium=float(
            _premiums(cls_option, cls_scenarios=cls_scenarios, int_day=0)[int_row]
        ),
    )


@type_checker
def _value_written(
    positions: Sequence[OptionPosition],
    *,
    is_call: bool,
    cls_scenarios: Scenarios,
    int_day: int,
    int_row: int,
) -> float:
    """Return what the written calls, or puts, of a group are worth in the worst scenario.

    Parameters
    ----------
    positions : Sequence[OptionPosition]
        The group.
    is_call : bool
        Calls or puts.
    cls_scenarios : Scenarios
        The scenarios.
    int_day : int
        Day on which the group closes.
    int_row : int
        The worst scenario.

    Returns
    -------
    float
        Reais, negative.
    """
    return float(
        sum(
            p.quantity * _premiums(p.option, cls_scenarios=cls_scenarios, int_day=int_day)[int_row]
            for p in positions
            if p.quantity < 0 and p.option.is_call == is_call
        )
    )
