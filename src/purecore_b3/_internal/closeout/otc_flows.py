"""What the closeout of the over-the-counter contracts of a portfolio pays or receives.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.4.2.1 (c),
   p. 259-263. ``docs/method.md`` has the literal quote of each rule.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import fields, is_dataclass
from decimal import Decimal
from functools import singledispatch

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout import otc
from purecore_b3._internal.closeout.option_flows import (
    added_payment,
    find_data,
    find_underlying,
    index_margins,
    make_underlying,
    naming,
)
from purecore_b3._internal.closeout.options import OptionLeg
from purecore_b3._internal.utils.typing import type_checker
from purecore_b3._internal.validation import require
from purecore_b3.errors import UncoveredPositionError
from purecore_b3.portfolio import (
    ExchangeLeg,
    FixedLeg,
    FlexibleOption,
    FloatingLeg,
    IndexLeg,
    KnockBarrier,
    MinimumMargin,
    Option,
    OtcForward,
    OtcPosition,
    Scenarios,
    Swap,
)


_INT_CALENDAR_BASE = 360
_INT_EXCHANGE_FORWARD = 152
_INT_INVERSE_FORWARD = 154
_SET_COMPOSED_FORWARDS = frozenset({153, 154})
_SET_WRITABLE_OPTIONS = frozenset({181, 182, 183})


@type_checker
def check_otc(
    positions: Sequence[OtcPosition],
    *,
    cls_scenarios: Scenarios,
    set_fixed: frozenset[str],
    set_eligible: frozenset[str],
    listed: Sequence[Option],
) -> None:
    """Refuse a contract whose factors are missing or netted apart, or that is eligible.

    Parameters
    ----------
    positions : Sequence[OtcPosition]
        The contracts.
    cls_scenarios : Scenarios
        The scenarios.
    set_fixed : frozenset[str]
        Factors other contracts declare independent or in a set.
    set_eligible : frozenset[str]
        Symbols eligible for the liquidity resource.
    listed : Sequence[Option]
        The listed options of the portfolio.
    """
    _require_coverable_written(positions, listed=listed)
    for cls_position in positions:
        _check_contract(
            cls_position.contract,
            cls_scenarios=cls_scenarios,
            set_fixed=set_fixed,
            set_eligible=set_eligible,
        )


@type_checker
def _list_written(positions: Sequence[OtcPosition]) -> list[tuple[FlexibleOption, int]]:
    """Return the written flexible options.

    Parameters
    ----------
    positions : Sequence[OtcPosition]
        The contracts.

    Returns
    -------
    list[tuple[FlexibleOption, int]]
        Each one sold, with its negative quantity.
    """
    return [
        (p.contract, p.quantity)
        for p in positions
        if p.quantity < 0 and isinstance(p.contract, FlexibleOption)
    ]


@type_checker
def _require_coverable_written(
    positions: Sequence[OtcPosition], *, listed: Sequence[Option]
) -> None:
    """Refuse a written flexible option whose minimum margin the documents do not settle.

    Parameters
    ----------
    positions : Sequence[OtcPosition]
        The contracts.
    listed : Sequence[Option]
        The listed options.
    """
    list_keys = [
        (p.contract.spot_factor, p.contract.days_to_maturity)
        for p in positions
        if isinstance(p.contract, FlexibleOption)
    ] + [(find_underlying(cls_option), cls_option.days_to_maturity) for cls_option in listed]
    dict_count = Counter(list_keys)
    for cls_option, _ in _list_written(positions):
        _require_plain(cls_option)
        _require_alone(
            cls_option, int_options=dict_count[cls_option.spot_factor, cls_option.days_to_maturity]
        )


@type_checker
def _require_plain(cls_option: FlexibleOption) -> None:
    """Refuse a written option whose payoff is not the intrinsic value of step 3c.

    Parameters
    ----------
    cls_option : FlexibleOption
        The contract.

    Raises
    ------
    UncoveredPositionError
        If it is not of formulas 181 to 183, has a barrier still active or pays a rebate.

    References
    ----------
    .. [1] B3. *CORE – Fórmulas e Mapeamentos*, v1.22, December 2026, section 6.1, p. 87.
    """
    cls_in = cls_option.knock_in
    tuple_plain = (
        cls_option.formula_id in _SET_WRITABLE_OPTIONS,
        cls_option.limit_barrier is None,
        cls_option.knock_out is None,
        cls_in is None or cls_in.was_breached,
        cls_option.rebate == 0,
    )
    if not all(tuple_plain):
        raise UncoveredPositionError(
            f"{cls_option.symbol}: the minimum margin of a written flexible option is covered "
            "only for formulas 181 to 183 with no barrier still active and no rebate"
        )


@type_checker
def _require_alone(cls_option: FlexibleOption, *, int_options: int) -> None:
    """Refuse a written option that shares its underlying and maturity.

    Parameters
    ----------
    cls_option : FlexibleOption
        The contract.
    int_options : int
        Options of the portfolio with that underlying and maturity, this one included.

    Raises
    ------
    UncoveredPositionError
        If there are others: p. 86 and 89 also group by market, p. 86 step 3a and p. 88 do not.
    """
    if int_options > 1:
        raise UncoveredPositionError(
            f"{cls_option.symbol}: a written flexible option that shares its underlying and "
            "maturity with another option is not covered"
        )


@type_checker
def find_otc_minimum_flows(
    positions: Sequence[OtcPosition],
    *,
    cls_scenarios: Scenarios,
    minimum_margins: Sequence[MinimumMargin],
    int_rows: Sequence[int],
) -> list[tuple[frozenset[str], NDArray[np.float64]]]:
    """Return the payments the minimum margin adds for the written flexible options.

    Each one is alone in its underlying and maturity, so it is a set of its own.

    Parameters
    ----------
    positions : Sequence[OtcPosition]
        The contracts of one portfolio, already checked.
    cls_scenarios : Scenarios
        The scenarios.
    minimum_margins : Sequence[MinimumMargin]
        One per underlying with written options.
    int_rows : Sequence[int]
        The worst scenario, and every one tied with it.

    Returns
    -------
    list[tuple[frozenset[str], NDArray[np.float64]]]
        The symbol of each written option, and reais: zero in every other scenario.
    """
    dict_data = index_margins(minimum_margins)
    return [
        (
            frozenset({cls_option.symbol}),
            _written_flows(
                cls_option,
                int_quantity=int_quantity,
                cls_scenarios=cls_scenarios,
                cls_data=find_data(dict_data, str_underlying=cls_option.spot_factor),
                int_rows=int_rows,
            ),
        )
        for cls_option, int_quantity in _list_written(positions)
    ]


@type_checker
def _written_flows(
    cls_option: FlexibleOption,
    *,
    int_quantity: int,
    cls_scenarios: Scenarios,
    cls_data: MinimumMargin,
    int_rows: Sequence[int],
) -> NDArray[np.float64]:
    """Return what the minimum margin adds for one written flexible option.

    Parameters
    ----------
    cls_option : FlexibleOption
        The contract written.
    int_quantity : int
        Contracts, negative.
    cls_scenarios : Scenarios
        The scenarios.
    cls_data : MinimumMargin
        The underlying's data.
    int_rows : Sequence[int]
        The scenarios to add to.

    Returns
    -------
    NDArray[np.float64]
        Reais, on the day the option is paid: zero in every other scenario.
    """
    levels = cls_scenarios.levels
    int_priced, int_paid = otc.find_closing_days(
        cls_option.days_to_maturity,
        horizon=cls_scenarios.horizon,
        minimum_closeout_day=cls_option.minimum_closeout_day,
        settlement_days=cls_option.settlement_days,
        is_option=True,
    )
    arr_flows = np.zeros((len(levels[cls_option.spot_factor]), cls_scenarios.horizon))
    with naming(cls_option.symbol):
        arr_values = otc.flexible_option_values(
            cls_option.formula_id, cls_option=_flex_terms(cls_option, levels=levels)
        )
        for int_row in int_rows:
            cls_leg = OptionLeg(
                strike=float(cls_option.strike),
                is_call=cls_option.is_call,
                quantity=int_quantity,
                multiplier=float(cls_option.notional),
                scenario_premium=float(arr_values[int_row, int_priced]),
                market_premium=float(arr_values[int_row, 0]),
            )
            cls_underlying = make_underlying(
                cls_data, float_price=float(levels[cls_option.spot_factor][int_row, 0])
            )
            arr_flows[int_row, int_paid - 1] = -added_payment(
                [cls_leg], cls_underlying=cls_underlying
            )
    return arr_flows


@type_checker
def find_paid_first_day(
    positions: Sequence[OtcPosition], *, cls_scenarios: Scenarios
) -> tuple[str, ...]:
    """Return the contracts that settle on D+1 by their own terms, section 7.6.7, p. 341.

    A swap or forward that matures on D+1, and an option knocked out at today's price, whose
    rebate is paid on the next day. A transfer of the closeout is not one.

    Parameters
    ----------
    positions : Sequence[OtcPosition]
        The contracts.
    cls_scenarios : Scenarios
        The scenarios.

    Returns
    -------
    tuple[str, ...]
        Their symbols.
    """
    return tuple(
        cls_position.contract.symbol
        for cls_position in positions
        if _is_paid_first_day(cls_position.contract, levels=cls_scenarios.levels)
    )


@type_checker
def _is_paid_first_day(
    cls_contract: OtcForward | FlexibleOption | Swap,
    *,
    levels: Mapping[str, NDArray[np.float64]],
) -> bool:
    """Return whether one contract settles on D+1.

    Parameters
    ----------
    cls_contract : OtcForward | FlexibleOption | Swap
        The contract.
    levels : Mapping[str, NDArray[np.float64]]
        The scenarios.

    Returns
    -------
    bool
        It does.
    """
    if isinstance(cls_contract, FlexibleOption):
        return _is_knocked_out_today(cls_contract, levels=levels)
    return cls_contract.days_to_maturity == 1


@type_checker
def _read_agreed(arr_reached: NDArray[np.bool_], *, str_symbol: str) -> bool:
    """Return what every row says of today.

    Parameters
    ----------
    arr_reached : NDArray[np.bool_]
        Whether today's price of each row reaches the knock-out.
    str_symbol : str
        The contract, for the message.

    Returns
    -------
    bool
        It does.

    Raises
    ------
    UncoveredPositionError
        If it does in some rows only: today is one day, and the sub-portfolio is one for all.
    """
    bool_reached = bool(arr_reached.any())
    if bool_reached != bool(arr_reached.all()):
        raise UncoveredPositionError(
            f"{str_symbol}: today's price reaches the knock-out in some scenarios only"
        )
    return bool_reached


@type_checker
def _is_knocked_out_today(
    cls_option: FlexibleOption, *, levels: Mapping[str, NDArray[np.float64]]
) -> bool:
    """Return whether today's price reaches the knock-out of an option.

    Parameters
    ----------
    cls_option : FlexibleOption
        The option.
    levels : Mapping[str, NDArray[np.float64]]
        The scenarios; column 0 is today.

    Returns
    -------
    bool
        It does.
    """
    cls_barrier = cls_option.knock_out
    if cls_barrier is None:
        return False
    arr_today = levels[cls_option.spot_factor][:, 0]
    arr_helper = _find_optional(
        {185: cls_option.exchange_factor}.get(cls_option.formula_id), levels=levels
    )
    arr_price = arr_today * otc._or_ones(arr_helper, like=levels[cls_option.spot_factor])[:, 0]
    arr_reached = otc.reaches_barrier(
        arr_price, level=float(cls_barrier.level), is_down=cls_barrier.is_down
    )
    return _read_agreed(arr_reached, str_symbol=cls_option.symbol)


@type_checker
def _check_contract(
    cls_contract: OtcForward | FlexibleOption | Swap,
    *,
    cls_scenarios: Scenarios,
    set_fixed: frozenset[str],
    set_eligible: frozenset[str],
) -> None:
    """Refuse one contract, naming it.

    Parameters
    ----------
    cls_contract : OtcForward | FlexibleOption | Swap
        The contract.
    cls_scenarios : Scenarios
        The scenarios.
    set_fixed : frozenset[str]
        Factors netted apart.
    set_eligible : frozenset[str]
        Eligible symbols.

    Raises
    ------
    UncoveredPositionError
        If a factor is independent or in a set, or the contract is eligible.
    """
    _require_guarantee(cls_contract)
    set_factors = set(_list_factors(cls_contract))
    set_missing = set_factors - set(cls_scenarios.levels)
    require(
        not set_missing,
        message=f"{cls_contract.symbol}: no scenarios for {sorted(set_missing)}",
    )
    if set_factors & set_fixed or cls_contract.symbol in set_eligible:
        raise UncoveredPositionError(
            f"{cls_contract.symbol}: a contract over the counter with an independent factor or "
            "set, or eligible for the liquidity resource, is not covered"
        )


@type_checker
def _require_guarantee(cls_contract: OtcForward | FlexibleOption | Swap) -> None:
    """Refuse a contract whose gains B3 does not answer for.

    Parameters
    ----------
    cls_contract : OtcForward | FlexibleOption | Swap
        The contract.

    Raises
    ------
    UncoveredPositionError
        If it is not fully guaranteed.
    """
    if not cls_contract.full_guarantee:
        raise UncoveredPositionError(
            f"{cls_contract.symbol}: a contract without full guarantee is not covered"
        )


@type_checker
def _list_factors(cls_item: object) -> Iterator[str]:
    """Yield the factors a contract and its legs name.

    Parameters
    ----------
    cls_item : object
        A contract or a leg.

    Yields
    ------
    str
        Each name.
    """
    for cls_field in fields(cls_item):  # type: ignore[arg-type]
        obj_value = getattr(cls_item, cls_field.name)
        yield from _read_factor(cls_field.name, obj_value=obj_value)


@type_checker
def _read_factor(str_name: str, *, obj_value: object) -> Iterator[str]:
    """Return the factors one field names.

    Parameters
    ----------
    str_name : str
        Name of the field.
    obj_value : object
        Its value.

    Returns
    -------
    Iterator[str]
        The name held, those of a leg, or none.
    """
    if is_dataclass(obj_value):
        return _list_factors(obj_value)
    return iter([str(obj_value)] * (str_name.endswith("_factor") and obj_value is not None))


@type_checker
def otc_cash_flows(cls_position: OtcPosition, *, cls_scenarios: Scenarios) -> NDArray[np.float64]:
    """Return what the closeout of one position pays or receives.

    Parameters
    ----------
    cls_position : OtcPosition
        The position.
    cls_scenarios : Scenarios
        The scenarios.

    Returns
    -------
    NDArray[np.float64]
        Reais: a row per scenario, and a column per day from D+1.

    Raises
    ------
    ValueError
        If the contract or its scenarios make no sense.
    UncoveredPositionError
        If it needs a rule this version does not have.
    """
    cls_contract = cls_position.contract
    try:
        arr_flows = _contract_flows(cls_contract, levels=cls_scenarios.levels)
    except (ValueError, UncoveredPositionError) as err:
        raise type(err)(f"{cls_contract.symbol}: {err}") from err
    return cls_position.quantity * arr_flows


@singledispatch
@type_checker
def _contract_flows(
    cls_contract: object, *, levels: Mapping[str, NDArray[np.float64]]
) -> NDArray[np.float64]:
    """Return the flows of one contract, by its kind.

    Parameters
    ----------
    cls_contract : object
        The contract.
    levels : Mapping[str, NDArray[np.float64]]
        The scenarios.

    Returns
    -------
    NDArray[np.float64]
        The flows of one contract.

    Raises
    ------
    UncoveredPositionError
        If it is of no known kind.
    """
    raise UncoveredPositionError(f"{type(cls_contract).__name__} is not covered")


@type_checker
def _transfer(
    cls_contract: OtcForward | Swap, *, values: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Return the one flow of a forward or a swap.

    Parameters
    ----------
    cls_contract : OtcForward | Swap
        The contract.
    values : NDArray[np.float64]
        Its value on each scenario and day.

    Returns
    -------
    NDArray[np.float64]
        The flows.
    """
    return otc.transfer_flows(
        values,
        days_to_maturity=cls_contract.days_to_maturity,
        rate_business_days=cls_contract.rate_business_days,
        minimum_closeout_day=cls_contract.minimum_closeout_day,
        settlement_days=cls_contract.settlement_days,
        is_option=False,
    )


@type_checker
def _forward_values(
    cls_forward: OtcForward, *, levels: Mapping[str, NDArray[np.float64]]
) -> NDArray[np.float64]:
    """Return the value of a forward of formula 151 or 152.

    Parameters
    ----------
    cls_forward : OtcForward
        The contract.
    levels : Mapping[str, NDArray[np.float64]]
        The scenarios.

    Returns
    -------
    NDArray[np.float64]
        A row per scenario and a column per day.
    """
    arr_spot = levels[cls_forward.spot_factor]
    if cls_forward.formula_id == _INT_EXCHANGE_FORWARD:
        return otc.fx_forward_values(
            spot=arr_spot,
            rate=levels[str(cls_forward.rate_factor)],
            carry=levels[str(cls_forward.carry_factor)],
            notional=float(cls_forward.notional),
            start_price=float(cls_forward.start_price),
            rate_business_days=cls_forward.rate_business_days,
        )
    return otc.metal_forward_values(
        spot=arr_spot,
        rate=levels[str(cls_forward.rate_factor)],
        helper=levels[str(cls_forward.helper_factor)],
        notional=float(cls_forward.notional),
        start_price=float(cls_forward.start_price),
        rate_business_days=cls_forward.rate_business_days,
    )


@type_checker
def _composed_values(
    cls_forward: OtcForward, *, levels: Mapping[str, NDArray[np.float64]]
) -> NDArray[np.float64]:
    """Return the value of a forward of formula 153 or 154.

    Parameters
    ----------
    cls_forward : OtcForward
        The contract.
    levels : Mapping[str, NDArray[np.float64]]
        The scenarios.

    Returns
    -------
    NDArray[np.float64]
        A row per scenario and a column per day.
    """
    return otc.composed_forward_values(
        spot=levels[cls_forward.spot_factor],
        helper=levels[str(cls_forward.helper_factor)],
        carry=levels[str(cls_forward.carry_factor)],
        spread=levels[str(cls_forward.spread_factor)],
        notional=float(cls_forward.notional),
        start_price=float(cls_forward.start_price),
        rate_business_days=cls_forward.rate_business_days,
        is_inverse=cls_forward.formula_id == _INT_INVERSE_FORWARD,
    )


@_contract_flows.register(OtcForward)
@type_checker
def _forward_flows(
    cls_forward: OtcForward, *, levels: Mapping[str, NDArray[np.float64]]
) -> NDArray[np.float64]:
    """Return the flows of a forward.

    Parameters
    ----------
    cls_forward : OtcForward
        The contract.
    levels : Mapping[str, NDArray[np.float64]]
        The scenarios.

    Returns
    -------
    NDArray[np.float64]
        The flows.

    Raises
    ------
    UncoveredPositionError
        If the formula is not 151 to 154.
    """
    if cls_forward.formula_id not in {151, 152, *_SET_COMPOSED_FORWARDS}:
        raise UncoveredPositionError(f"forward formula {cls_forward.formula_id} is not covered")
    fn_values = (
        _composed_values if cls_forward.formula_id in _SET_COMPOSED_FORWARDS else _forward_values
    )
    arr_values = fn_values(cls_forward, levels=levels)
    return _transfer(cls_forward, values=arr_values)


@_contract_flows.register(FlexibleOption)
@type_checker
def _option_flows(
    cls_option: FlexibleOption, *, levels: Mapping[str, NDArray[np.float64]]
) -> NDArray[np.float64]:
    """Return the flows of a flexible option.

    Parameters
    ----------
    cls_option : FlexibleOption
        The contract.
    levels : Mapping[str, NDArray[np.float64]]
        The scenarios.

    Returns
    -------
    NDArray[np.float64]
        The flows.
    """
    return otc.flexible_option_flows(
        cls_option.formula_id,
        cls_option=_flex_terms(cls_option, levels=levels),
        minimum_closeout_day=cls_option.minimum_closeout_day,
        settlement_days=cls_option.settlement_days,
    )


@type_checker
def _flex_terms(
    cls_option: FlexibleOption, *, levels: Mapping[str, NDArray[np.float64]]
) -> otc.FlexOption:
    """Return a flexible option as the pricing takes it.

    Parameters
    ----------
    cls_option : FlexibleOption
        The contract.
    levels : Mapping[str, NDArray[np.float64]]
        The scenarios.

    Returns
    -------
    otc.FlexOption
        Its terms and scenarios.
    """
    arr_spot = levels[cls_option.spot_factor]
    return otc.FlexOption(
        spot=arr_spot,
        rate=levels[cls_option.rate_factor],
        carry=_read_carry(cls_option.carry_factor, levels=levels, arr_spot=arr_spot),
        volatility=levels[cls_option.volatility_factor],
        strike=float(cls_option.strike),
        notional=float(cls_option.notional),
        days_to_maturity=cls_option.days_to_maturity,
        rate_business_days=cls_option.rate_business_days,
        is_call=cls_option.is_call,
        exchange_rate=_find_optional(cls_option.exchange_factor, levels=levels),
        spread=_find_optional(cls_option.spread_factor, levels=levels),
        limit_barrier=_read_level(cls_option.limit_barrier),
        knock_in=_read_barrier(cls_option.knock_in),
        knock_out=_read_barrier(cls_option.knock_out),
        rebate=float(cls_option.rebate),
    )


@type_checker
def _find_optional(
    str_factor: str | None, *, levels: Mapping[str, NDArray[np.float64]]
) -> NDArray[np.float64] | None:
    """Return the scenarios of an input a contract may not have.

    Parameters
    ----------
    str_factor : str | None
        Name of the factor, ``None`` when the contract has none.
    levels : Mapping[str, NDArray[np.float64]]
        The scenarios.

    Returns
    -------
    NDArray[np.float64] | None
        The matrix of that name, never the one of an empty name for an absent input.
    """
    if str_factor is None:
        return None
    return levels[str_factor]


@type_checker
def _read_carry(
    str_factor: str | None,
    *,
    levels: Mapping[str, NDArray[np.float64]],
    arr_spot: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Return the cost of carry of an option, zero when its formula has none.

    Parameters
    ----------
    str_factor : str | None
        Name of the factor.
    levels : Mapping[str, NDArray[np.float64]]
        The scenarios.
    arr_spot : NDArray[np.float64]
        Matrix of the wanted shape.

    Returns
    -------
    NDArray[np.float64]
        A row per scenario and a column per day.
    """
    if str_factor is None:
        return np.zeros_like(arr_spot)
    return levels[str_factor]


@type_checker
def _read_level(decimal_level: Decimal | None) -> float | None:
    """Return the limit barrier as the pricing takes it.

    Parameters
    ----------
    decimal_level : Decimal | None
        The barrier of the contract.

    Returns
    -------
    float | None
        The same level.
    """
    if decimal_level is None:
        return None
    return float(decimal_level)


@type_checker
def _read_barrier(cls_barrier: KnockBarrier | None) -> otc.Barrier | None:
    """Return a barrier as the pricing takes it.

    Parameters
    ----------
    cls_barrier : KnockBarrier | None
        The barrier of the contract.

    Returns
    -------
    otc.Barrier | None
        The same barrier.
    """
    if cls_barrier is None:
        return None
    return otc.Barrier(
        level=float(cls_barrier.level),
        is_down=cls_barrier.is_down,
        was_breached=cls_barrier.was_breached,
    )


@_contract_flows.register(Swap)
@type_checker
def _swap_flows(
    cls_swap: Swap, *, levels: Mapping[str, NDArray[np.float64]]
) -> NDArray[np.float64]:
    """Return the flows of a swap, the active leg less the passive one.

    Parameters
    ----------
    cls_swap : Swap
        The contract.
    levels : Mapping[str, NDArray[np.float64]]
        The scenarios.

    Returns
    -------
    NDArray[np.float64]
        The flows.
    """
    arr_active, arr_passive = (
        _leg_values(cls_leg, cls_swap=cls_swap, levels=levels)
        for cls_leg in (cls_swap.active, cls_swap.passive)
    )
    return _transfer(cls_swap, values=arr_active - arr_passive)


@singledispatch
@type_checker
def _leg_values(
    cls_leg: object, *, cls_swap: Swap, levels: Mapping[str, NDArray[np.float64]]
) -> NDArray[np.float64]:
    """Return the value of a swap leg, by its kind.

    Parameters
    ----------
    cls_leg : object
        The leg.
    cls_swap : Swap
        Its swap.
    levels : Mapping[str, NDArray[np.float64]]
        The scenarios.

    Returns
    -------
    NDArray[np.float64]
        A row per scenario and a column per day.

    Raises
    ------
    UncoveredPositionError
        If it is of no known kind.
    """
    raise UncoveredPositionError(f"{type(cls_leg).__name__} is not covered")


@_leg_values.register(FixedLeg)
@type_checker
def _fixed_values(
    cls_leg: FixedLeg, *, cls_swap: Swap, levels: Mapping[str, NDArray[np.float64]]
) -> NDArray[np.float64]:
    """Return the value of a fixed leg.

    Parameters
    ----------
    cls_leg : FixedLeg
        The leg.
    cls_swap : Swap
        Its swap.
    levels : Mapping[str, NDArray[np.float64]]
        The scenarios.

    Returns
    -------
    NDArray[np.float64]
        A row per scenario and a column per day.
    """
    return otc.prefixed_leg_values(
        rate=levels[cls_leg.rate_factor],
        value=float(cls_leg.value),
        contract_rate=float(cls_leg.contract_rate),
        rate_business_days=cls_swap.rate_business_days,
        days_to_base=cls_leg.days_to_base,
    )


@_leg_values.register(FloatingLeg)
@type_checker
def _floating_values(
    cls_leg: FloatingLeg, *, cls_swap: Swap, levels: Mapping[str, NDArray[np.float64]]
) -> NDArray[np.float64]:
    """Return the value of a floating leg.

    Parameters
    ----------
    cls_leg : FloatingLeg
        The leg.
    cls_swap : Swap
        Its swap.
    levels : Mapping[str, NDArray[np.float64]]
        The scenarios.

    Returns
    -------
    NDArray[np.float64]
        A row per scenario and a column per day.
    """
    return otc.rate_leg_values(
        rate=levels[cls_leg.rate_factor],
        index=levels[cls_leg.index_factor],
        value=float(cls_leg.value),
        contract_rate=float(cls_leg.contract_rate),
        percentage=float(cls_leg.percentage),
        rate_business_days=cls_swap.rate_business_days,
        base=_read_base(cls_leg, levels=levels),
    )


@type_checker
def _read_base(
    cls_leg: FloatingLeg, *, levels: Mapping[str, NDArray[np.float64]]
) -> otc.BaseAhead | None:
    """Return the base date still ahead of a floating leg.

    Parameters
    ----------
    cls_leg : FloatingLeg
        The leg.
    levels : Mapping[str, NDArray[np.float64]]
        The scenarios.

    Returns
    -------
    otc.BaseAhead | None
        ``None`` once it has passed.
    """
    if cls_leg.base_rate_factor is None:
        return None
    return otc.BaseAhead(days=cls_leg.days_to_base, rate=levels[cls_leg.base_rate_factor])


@type_checker
def _read_terms(
    cls_leg: IndexLeg | ExchangeLeg,
    *,
    cls_swap: Swap,
    levels: Mapping[str, NDArray[np.float64]],
    day_base: int,
) -> otc.SwapLeg:
    """Return what index and exchange rate legs share, with the days of the leg's unit.

    Parameters
    ----------
    cls_leg : IndexLeg | ExchangeLeg
        The leg.
    cls_swap : Swap
        Its swap.
    levels : Mapping[str, NDArray[np.float64]]
        The scenarios.
    day_base : int
        ``252`` counts days of saque, ``360`` calendar days.

    Returns
    -------
    otc.SwapLeg
        The leg as the pricing takes it.

    Raises
    ------
    ValueError
        If a leg on 360 days has no calendar days.
    """
    dict_days = {_INT_CALENDAR_BASE: cls_swap.calendar_days}
    tuple_left = dict_days.get(day_base, cls_swap.rate_business_days)
    if tuple_left is None:
        raise ValueError("a leg on 360 days needs calendar_days")
    return otc.SwapLeg(
        value=float(cls_leg.value),
        contract_rate=float(cls_leg.contract_rate),
        start_level=float(cls_leg.start_level),
        elapsed_days=tuple(
            tuple_left[0] - left + max(day - cls_swap.days_to_maturity, 0)
            for day, left in enumerate(tuple_left)
        ),
        days_to_maturity=tuple_left[0],
        days_to_base=cls_leg.days_to_base,
        calendar_days_since_base=cls_leg.calendar_days_since_base,
        carry=levels[cls_leg.carry_factor],
        base_carry=levels[cls_leg.base_carry_factor],
        base_rate=levels[cls_leg.base_rate_factor],
    )


@_leg_values.register(IndexLeg)
@type_checker
def _index_values(
    cls_leg: IndexLeg, *, cls_swap: Swap, levels: Mapping[str, NDArray[np.float64]]
) -> NDArray[np.float64]:
    """Return the value of a leg on an index.

    Parameters
    ----------
    cls_leg : IndexLeg
        The leg.
    cls_swap : Swap
        Its swap.
    levels : Mapping[str, NDArray[np.float64]]
        The scenarios.

    Returns
    -------
    NDArray[np.float64]
        A row per scenario and a column per day.
    """
    return otc.index_leg_values(
        cls_leg=_read_terms(cls_leg, cls_swap=cls_swap, levels=levels, day_base=cls_leg.day_base),
        index=levels[cls_leg.index_factor],
        day_base=cls_leg.day_base,
        is_linear=cls_leg.is_linear,
        accrual=_find_optional(cls_leg.accrual_factor, levels=levels),
    )


@_leg_values.register(ExchangeLeg)
@type_checker
def _exchange_values(
    cls_leg: ExchangeLeg, *, cls_swap: Swap, levels: Mapping[str, NDArray[np.float64]]
) -> NDArray[np.float64]:
    """Return the value of a leg on a composed exchange rate.

    Parameters
    ----------
    cls_leg : ExchangeLeg
        The leg.
    cls_swap : Swap
        Its swap.
    levels : Mapping[str, NDArray[np.float64]]
        The scenarios.

    Returns
    -------
    NDArray[np.float64]
        A row per scenario and a column per day.
    """
    return otc.fx_leg_values(
        cls_leg=_read_terms(
            cls_leg, cls_swap=cls_swap, levels=levels, day_base=_INT_CALENDAR_BASE
        ),
        spot=levels[cls_leg.spot_factor],
        helper=levels[cls_leg.helper_factor],
        spread=levels[cls_leg.spread_factor],
        base_spread=levels[cls_leg.base_spread_factor],
        is_inverse=cls_leg.is_inverse,
    )
