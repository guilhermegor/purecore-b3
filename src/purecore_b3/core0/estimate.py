"""CORE0 margin under the optimised closeout, as an **estimate**.

B3's manual leaves rules of the optimised closeout open. A caller asks for the estimate by calling
:func:`estimate_risk`; :func:`~purecore_b3.core0.calculate_risk` and
:func:`~purecore_b3.core0.calculate_balance` still refuse a position that needs the strategy.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.4.2.7,
   p. 317-332.
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=317

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.losses import (
    find_worst_scenario,
    measure_losses,
    settle_next_day,
)
from purecore_b3._internal.closeout.market_risk import (
    check_coverage,
    check_source_levels,
    daily_adjustments,
    scale_adjustments,
)
from purecore_b3._internal.closeout.optimised import Instrument, estimate_open_quantities
from purecore_b3._internal.closeout.strategy import (
    _daily_limits,
    check_common_first_day,
    open_quantities,
)
from purecore_b3._internal.utils.typing import TypeChecker, type_checker, validate_type
from purecore_b3._internal.validation import require, store_fields, validate_fields
from purecore_b3.core0.assets import AssetPosition
from purecore_b3.core0.bonds import BondTrade
from purecore_b3.core0.risk import _CLS_CONTEXT, _DECIMAL_ZERO, _to_decimal, _truncate_to_cents
from purecore_b3.errors import UncoveredPositionError
from purecore_b3.operations import Rolling, Structured, _copy_series
from purecore_b3.portfolio import Future, Position, Scenarios


_STR_NOTICE = (
    "Estimate, not B3's margin. Do not use it for DOLH27, nor for DOLG27 with the manual's "
    "reading of the liquidity transition. Measured on 2026-12-23 against B3's margin simulator, "
    "one contract per position: DOLH27 is above B3 by R$ 5804.31 long (15.8%) and R$ 7368.34 "
    "short (19.5%). DOLG27, with no limit on the first maturity after the transition (the "
    "manual's example), is above B3 by R$ 5165.20 long (14.4%) and R$ 8408.51 short (23.4%); "
    "with that limit kept, below B3 by R$ 1.72 long and R$ 421.90 short (1.2%). WDOG27 is "
    "within R$ 0.40, and long DOLG27 with short DOLH27 is R$ 0.37 below. "
    "https://github.com/guilhermegor/purecore-b3/issues/46"
)


@type_checker
def _copy_names(seq_names: Sequence[object]) -> tuple[object, ...]:
    """Return a copy of the immunisation instruments, with every day checked.

    Parameters
    ----------
    seq_names : Sequence[object]
        One symbol, or ``None``, per day.

    Returns
    -------
    tuple[object, ...]
        The copy.
    """
    tuple_names = tuple(seq_names)
    for obj_name in tuple_names:
        validate_type(obj_name, expected_type=str | None, param_name="immunisation")
    return tuple_names


@dataclass(frozen=True, kw_only=True)
class OptimisedCloseout(metaclass=TypeChecker):
    """The parameters of the optimised closeout of one principal risk factor (PFR).

    Attributes
    ----------
    unit_exposures : Mapping[str, Decimal]
        Signed exposure of one contract to the PFR, B3's ``ExpUnit``, by symbol: one entry for
        each position closed with the strategy and for each hedge. No formula is published.
    immunisation : Sequence[str | None]
        The immunisation instrument of each day, D+1 to D+T; ``None`` when there is none.
    hedges : Sequence[Future]
        Instruments of the operations that the portfolio does not hold.
    structured : Sequence[Structured]
        The structured operations.
    rolling : Sequence[Rolling]
        The rolling operations.
    """

    unit_exposures: Mapping[str, Decimal]
    immunisation: Sequence[str | None]
    hedges: Sequence[Future] = ()
    structured: Sequence[Structured] = ()
    rolling: Sequence[Rolling] = ()

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type, and keep read-only copies."""
        validate_fields(self)
        store_fields(
            self,
            dict_values={
                "unit_exposures": MappingProxyType(dict(self.unit_exposures)),
                "immunisation": _copy_names(self.immunisation),
                "hedges": _copy_series(self.hedges, type_=Future, name="hedges"),
                "structured": _copy_series(self.structured, type_=Structured, name="structured"),
                "rolling": _copy_series(self.rolling, type_=Rolling, name="rolling"),
            },
        )


@dataclass(frozen=True, kw_only=True)
class RiskEstimate(metaclass=TypeChecker):
    """An **estimate** of the margin, in reais. It is not B3's margin.

    It is deliberately not a :class:`~purecore_b3.RiskResult`, so that it never passes as one.

    Attributes
    ----------
    risk : Decimal
        Estimated residual risk, before any collateral.
    permanent_loss : Decimal
        Part of the risk still lost when the closeout ends.
    transitory_loss : Decimal
        Part of the risk that is only a temporary need of cash during the closeout.
    worst_scenario : int
        Row of the summed cash flows that gives this risk.
    left_out : tuple[str, ...]
        Contracts near maturity that the worst portfolio leaves out.
    estimated_symbols : tuple[str, ...]
        Positions closed with the estimated strategy.
    planned_quantities : Mapping[str, tuple[int, ...]]
        For each instrument of the strategy, the contracts open for D+1 to D+T.
    notice : str
        Why it is an estimate, with the known differences against B3's simulator.
    """

    risk: Decimal
    permanent_loss: Decimal
    transitory_loss: Decimal
    worst_scenario: int
    left_out: tuple[str, ...]
    estimated_symbols: tuple[str, ...]
    planned_quantities: Mapping[str, tuple[int, ...]]
    notice: str

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type."""
        validate_fields(self)


@type_checker
def estimate_risk(
    positions: Sequence[Position],
    *,
    scenarios: Scenarios,
    closeout: OptimisedCloseout,
    asset_positions: Sequence[AssetPosition | BondTrade] = (),
    option_positions: Sequence[object] = (),
    otc_positions: Sequence[object] = (),
) -> RiskEstimate:
    """**Estimate** the margin of futures closed with the optimised strategy.

    This is not B3's margin. **Do not use it for** ``DOLH27``, nor for ``DOLG27`` with the
    manual's reading of the liquidity transition. The manual leaves rules of the strategy open,
    see ``docs/decisions.md``, and the result depends on the parameters given. Measured on
    2026-12-23 against B3's margin simulator, one contract per position:

    - ``DOLH27``: above B3 by R$ 5804.31 long (15.8%) and R$ 7368.34 short (19.5%);
    - ``DOLG27``, with no limit on the first maturity after the transition (the manual's
      example): above B3 by R$ 5165.20 long (14.4%) and R$ 8408.51 short (23.4%);
    - ``DOLG27``, with that limit kept: below B3 by R$ 1.72 long and R$ 421.90 short (1.2%);
    - ``WDOG27``: within R$ 0.40; long ``DOLG27`` with short ``DOLH27``: R$ 0.37 below.

    https://github.com/guilhermegor/purecore-b3/issues/46

    The positions named in ``closeout.unit_exposures`` are closed with the strategy. The others
    are closed as :func:`~purecore_b3.core0.calculate_risk` closes them.

    Parameters
    ----------
    positions : Sequence[Position]
        Futures, with each contract at most once.
    scenarios : Scenarios
        The path of every risk factor of the positions and hedges.
    closeout : OptimisedCloseout
        The parameters of the strategy.
    asset_positions : Sequence[AssetPosition | BondTrade]
        Must be empty: stocks, loans and bonds are not covered together with an estimate.
    option_positions : Sequence[object]
        Must be empty: options are not covered together with an estimate.
    otc_positions : Sequence[object]
        Must be empty: contracts over the counter are not covered with an estimate.

    Returns
    -------
    RiskEstimate
        The worse of the whole portfolio and the one without the contracts near maturity.

    Raises
    ------
    ValueError
        If the portfolio or the parameters are inconsistent.
    UncoveredPositionError
        If there are assets or options, an independent factor or set, or a position needs a rule
        this version does not have.
    """
    tuple_positions = tuple(positions)
    _check_scope(
        tuple_positions,
        cls_closeout=closeout,
        int_others=len(asset_positions) + len(option_positions) + len(otc_positions),
    )
    _check_plan(tuple_positions, cls_closeout=closeout, cls_scenarios=scenarios)
    tuple_near = tuple(
        p.future.symbol
        for p in tuple_positions
        if p.future.days_to_maturity <= p.future.near_maturity_days
    )
    _check_left_out(
        tuple_near if len(tuple_near) < len(tuple_positions) else (), cls_closeout=closeout
    )
    list_cases = [
        _measure(
            tuple(p for p in tuple_positions if p.future.symbol not in tuple_out),
            cls_closeout=closeout,
            cls_scenarios=scenarios,
            tuple_left_out=tuple_out,
        )
        for tuple_out in dict.fromkeys(((), tuple_near))
        if len(tuple_out) < len(tuple_positions)
    ]
    return max(list_cases, key=lambda tuple_case: tuple_case[0])[1]


@type_checker
def _check_scope(
    positions: tuple[Position, ...], *, cls_closeout: OptimisedCloseout, int_others: int
) -> None:
    """Refuse what the estimate does not cover.

    Parameters
    ----------
    positions : tuple[Position, ...]
        The futures.
    cls_closeout : OptimisedCloseout
        The parameters.
    int_others : int
        Asset and option positions given.

    Raises
    ------
    UncoveredPositionError
        If there is a position that is not a future, or an independent factor or set.
    """
    list_futures = [p.future for p in positions] + list(cls_closeout.hedges)
    dict_problems = {
        "stocks, loans, bonds, options and OTC contracts "
        "with an estimate are not covered": int_others > 0,
        "independent factors and sets are not covered by the estimate": any(
            cls_future.independent_factors or cls_future.independent_set
            for cls_future in list_futures
        ),
    }
    list_found = [str_problem for str_problem, bool_found in dict_problems.items() if bool_found]
    if list_found:
        raise UncoveredPositionError("; ".join(list_found))


@type_checker
def _check_plan(
    positions: tuple[Position, ...],
    *,
    cls_closeout: OptimisedCloseout,
    cls_scenarios: Scenarios,
) -> None:
    """Refuse parameters that do not fit the portfolio.

    Parameters
    ----------
    positions : tuple[Position, ...]
        The futures.
    cls_closeout : OptimisedCloseout
        The parameters.
    cls_scenarios : Scenarios
        The scenarios.
    """
    set_held = {p.future.symbol for p in positions}
    set_hedges = {cls_future.symbol for cls_future in cls_closeout.hedges}
    set_named = set(cls_closeout.unit_exposures)
    list_planned = [p.future for p in positions if p.future.symbol in set_named]
    set_groups = {cls_future.closeout_group for cls_future in list_planned}
    dict_valid = {
        "the portfolio has no position": bool(positions),
        "a contract appears twice": len(set_held) == len(positions),
        "a hedge is listed twice, or is a contract the portfolio holds": (
            len(set_hedges) == len(cls_closeout.hedges) and not set_hedges & set_held
        ),
        "unit_exposures needs every hedge, and only held contracts besides": (
            set_hedges <= set_named <= set_held | set_hedges
        ),
        "no position is closed with the optimised strategy": bool(list_planned),
        "the strategy is only for contracts with optimized_closeout": all(
            cls_future.optimized_closeout for cls_future in list_planned
        ),
        "one principal risk factor per call": (
            len(set_groups) <= 1
            and len({f.closeout_group for f in [*list_planned, *cls_closeout.hedges]} - {None})
            <= 1
        ),
        "a position of the same group has no unit exposure": not any(
            p.future.optimized_closeout
            and p.future.symbol not in set_named
            and (
                None in set_groups | {p.future.closeout_group}
                or p.future.closeout_group in set_groups
            )
            for p in positions
        ),
        "immunisation needs one entry per day of the scenarios": (
            len(cls_closeout.immunisation) == cls_scenarios.horizon
        ),
    }
    for str_message, bool_valid in dict_valid.items():
        require(bool_valid, message=str_message)
    check_common_first_day(positions)
    _check_futures(
        [p.future for p in positions] + list(cls_closeout.hedges), cls_scenarios=cls_scenarios
    )


@type_checker
def _check_futures(list_futures: list[Future], *, cls_scenarios: Scenarios) -> None:
    """Refuse a future or a scenario that the cash flows cannot use.

    Parameters
    ----------
    list_futures : list[Future]
        Positions and hedges.
    cls_scenarios : Scenarios
        The scenarios.
    """
    for cls_future in list_futures:
        check_coverage(cls_future)
        check_source_levels(cls_future, cls_scenarios=cls_scenarios)


@type_checker
def _check_left_out(tuple_out: tuple[str, ...], *, cls_closeout: OptimisedCloseout) -> None:
    """Refuse to leave out a contract that an operation of the strategy uses.

    The second calculation leaves out the positions near maturity. The manual does not say
    whether the strategy may still trade such a contract then.

    Parameters
    ----------
    tuple_out : tuple[str, ...]
        Contracts left out of the second calculation.
    cls_closeout : OptimisedCloseout
        The parameters.

    Raises
    ------
    UncoveredPositionError
        If the immunisation, a structured or a rolling operation names one of them.
    """
    set_used = _find_traded(cls_closeout)
    list_found = [str_symbol for str_symbol in tuple_out if str_symbol in set_used]
    if list_found:
        raise UncoveredPositionError(
            f"{', '.join(list_found)} is near maturity and an operation of the strategy uses it"
        )


@type_checker
def _find_traded(cls_closeout: OptimisedCloseout) -> set[str | None]:
    """Return the instruments that an operation of the strategy names.

    Parameters
    ----------
    cls_closeout : OptimisedCloseout
        The parameters.

    Returns
    -------
    set[str | None]
        The symbols, and ``None`` when a day has no immunisation instrument.
    """
    set_used = set(cls_closeout.immunisation)
    set_used.update(cls_item.long_leg for cls_item in cls_closeout.structured)
    set_used.update(name for item in cls_closeout.structured for name in item.short_legs)
    set_used.update(cls_item.short_leg for cls_item in cls_closeout.rolling)
    set_used.update(cls_item.long_leg for cls_item in cls_closeout.rolling)
    return set_used


@type_checker
def _check_limits_read(
    dict_planned: dict[str, NDArray[np.float64]],
    *,
    dict_futures: dict[str, Future],
    cls_closeout: OptimisedCloseout,
) -> None:
    """Refuse a plan that depends on an unknown limit after a liquidity transition.

    The plan counts that limit as zero. It changes nothing only when no operation names the
    contract and nothing of it is open from the transition on.

    Parameters
    ----------
    dict_planned : dict[str, NDArray[np.float64]]
        Contracts open for D+1 to D+T, by symbol.
    dict_futures : dict[str, Future]
        Positions and hedges.
    cls_closeout : OptimisedCloseout
        The parameters.

    Raises
    ------
    UncoveredPositionError
        If a contract can still need the limit.
    """
    set_traded = _find_traded(cls_closeout)
    list_found = [
        str_symbol
        for str_symbol, arr_open in dict_planned.items()
        if dict_futures[str_symbol].daily_liquidity_limit_after_transition is None
        and (int_day := dict_futures[str_symbol].liquidity_transition_day) is not None
        and int_day <= len(arr_open)
        and (str_symbol in set_traded or bool(arr_open[int_day - 1 :].any()))
    ]
    if list_found:
        raise UncoveredPositionError(
            f"{', '.join(list_found)}: the limit after the liquidity transition is unknown"
        )


@type_checker
def _plan_quantities(
    positions: tuple[Position, ...],
    *,
    cls_closeout: OptimisedCloseout,
    int_horizon: int,
) -> dict[str, NDArray[np.float64]]:
    """Return the contracts open on each day for the instruments of the strategy.

    Parameters
    ----------
    positions : tuple[Position, ...]
        The futures of this portfolio.
    cls_closeout : OptimisedCloseout
        The parameters.
    int_horizon : int
        Last day of the closeout.

    Returns
    -------
    dict[str, NDArray[np.float64]]
        Signed contracts for D+1 to D+T, by symbol.
    """
    dict_futures = {p.future.symbol: p.future for p in positions}
    dict_futures.update({cls_future.symbol: cls_future for cls_future in cls_closeout.hedges})
    set_absent = set(cls_closeout.unit_exposures) - set(dict_futures)
    dict_instruments = {
        str_symbol: Instrument(
            unit_exposure=float(decimal_exposure),
            days_to_maturity=dict_futures[str_symbol].days_to_maturity,
            daily_limits=[
                int(frac_limit)
                for frac_limit in _daily_limits(dict_futures[str_symbol], int_horizon=int_horizon)
            ],
        )
        for str_symbol, decimal_exposure in cls_closeout.unit_exposures.items()
        if str_symbol not in set_absent
    }
    return estimate_open_quantities(
        {
            p.future.symbol: p.quantity
            for p in positions
            if p.future.symbol in cls_closeout.unit_exposures
        },
        instruments=dict_instruments,
        immunisation=cls_closeout.immunisation,
        structured=cls_closeout.structured,
        rolling=cls_closeout.rolling,
    )


@type_checker
def _measure(
    positions: tuple[Position, ...],
    *,
    cls_closeout: OptimisedCloseout,
    cls_scenarios: Scenarios,
    tuple_left_out: tuple[str, ...],
) -> tuple[Decimal, RiskEstimate]:
    """Return the estimate of one portfolio.

    Parameters
    ----------
    positions : tuple[Position, ...]
        The futures of this portfolio.
    cls_closeout : OptimisedCloseout
        The parameters.
    cls_scenarios : Scenarios
        The scenarios.
    tuple_left_out : tuple[str, ...]
        Contracts left out of it.

    Returns
    -------
    tuple[Decimal, RiskEstimate]
        The loss before truncating, which ranks the portfolios, and the estimate.
    """
    dict_planned = _plan_quantities(
        positions, cls_closeout=cls_closeout, int_horizon=cls_scenarios.horizon
    )
    dict_open = {
        p.future.symbol: open_quantities(p, int_horizon=cls_scenarios.horizon)
        for p in positions
        if p.future.symbol not in cls_closeout.unit_exposures
    }
    dict_open.update(dict_planned)
    dict_futures = {p.future.symbol: p.future for p in positions}
    dict_futures.update({cls_future.symbol: cls_future for cls_future in cls_closeout.hedges})
    _check_limits_read(dict_planned, dict_futures=dict_futures, cls_closeout=cls_closeout)
    cls_losses = measure_losses(
        [
            settle_next_day(
                scale_adjustments(
                    daily_adjustments(dict_futures[str_symbol], cls_scenarios=cls_scenarios),
                    arr_open=arr_open,
                )
            )
            for str_symbol, arr_open in dict_open.items()
            if str_symbol in dict_futures
        ]
    )
    int_worst = find_worst_scenario(cls_losses)
    float_permanent = cls_losses.permanent[int_worst]
    float_dip = cls_losses.worst_positions[int_worst] - float_permanent
    decimal_over = max(Decimal(float(float_permanent)), _DECIMAL_ZERO)
    decimal_loss = _to_decimal(float_permanent + float_dip)
    return decimal_loss, RiskEstimate(
        risk=_truncate_to_cents(decimal_loss),
        permanent_loss=_truncate_to_cents(_to_decimal(float_permanent)),
        transitory_loss=_truncate_to_cents(
            _to_decimal(float_dip, cover=_CLS_CONTEXT.plus(decimal_over))
        ),
        worst_scenario=int_worst,
        left_out=tuple_left_out,
        estimated_symbols=tuple(
            p.future.symbol for p in positions if p.future.symbol in cls_closeout.unit_exposures
        ),
        planned_quantities=MappingProxyType(
            {
                str_symbol: tuple(int(float_open) for float_open in arr_open)
                for str_symbol, arr_open in dict_planned.items()
            }
        ),
        notice=_STR_NOTICE,
    )
