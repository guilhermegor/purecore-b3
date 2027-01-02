"""Margin of a participant by CORE2.

Covers trades in the spot market allocated to customers. In each scenario the losses of the
``N`` customers that together lose most are added, and no customer's gain offsets another's loss.

The number is an estimate: this package is independent of B3, and B3's own calculation is the
one that counts.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.9, p. 355-360,
   and section 1.2.1, p. 12-15.
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=355

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from heapq import nsmallest
from math import isfinite

from purecore_b3._internal.closeout.losses import measure_losses
from purecore_b3._internal.utils.typing import TypeChecker, type_checker
from purecore_b3._internal.validation import require
from purecore_b3.core0.assets import SpotTrade, _close_assets
from purecore_b3.core0.bonds import _AssetOrBond
from purecore_b3.core0.risk import (
    _find_symbols,
    _require_same_factors,
    _to_decimal,
    _truncate_to_cents,
)
from purecore_b3.errors import UncoveredPositionError
from purecore_b3.portfolio import (
    LiquidityResource,
    OptionPosition,
    OtcPosition,
    Position,
    RiskResult,
    Scenarios,
)


_INT_SMALLEST_SUBSET = 2


@dataclass(frozen=True)
class _WorstCase(metaclass=TypeChecker):
    """Losses of the participant in the worst scenario of one set of positions.

    Attributes
    ----------
    permanent : Decimal
        Permanent loss, positive.
    transitory : Decimal
        Transitory loss after the liquidity resource, positive.
    loss : Decimal
        Aggregate loss, positive, not truncated.
    scenario : int
        Row of the scenario.
    left_out : tuple[str, ...]
        Symbols with a settlement on D+1 that this set leaves out.
    """

    permanent: Decimal
    transitory: Decimal
    loss: Decimal
    scenario: int
    left_out: tuple[str, ...]


@type_checker
def calculate_risk(
    customers: Mapping[str, Sequence[_AssetOrBond | Position | OptionPosition | OtcPosition]],
    *,
    scenarios: Scenarios,
    defaulting_customers: int,
    liquidity: LiquidityResource | None = None,
) -> RiskResult:
    """Calculate the risk of a participant, before any collateral.

    The collateral balance of equation 7.42 is the collateral minus ``risk``.

    Parameters
    ----------
    customers : Mapping[str, Sequence[_AssetOrBond | Position | OptionPosition | OtcPosition]]
        For each customer, the spot trades whose collateral this participant posts. Leave out
        trades from option exercise, delivery failure positions and buy-ins: the customer
        collateralises them.
    scenarios : Scenarios
        The path of every risk factor the positions use.
    defaulting_customers : int
        B3's ``N`` for this participant, ``2`` or more.
    liquidity : LiquidityResource | None
        ``limit`` is the participant's ``VRL`` of CORE2, and ``eligible`` has to hold every
        symbol.

    Returns
    -------
    RiskResult
        The worst of the whole set of positions and the set without what settles on D+1.

    Raises
    ------
    ValueError
        If there is no customer, a customer has no position, ``N`` is below 2, or for the
        reasons of :func:`purecore_b3.core0.calculate_risk`.
    UncoveredPositionError
        If a position is not a spot trade, is in an independent set, or a liquidity resource is
        given with a symbol that is not eligible.
    """
    require(
        defaulting_customers >= _INT_SMALLEST_SUBSET,
        message="defaulting_customers is B3's N, 2 or more",
    )
    list_portfolios = [tuple(positions) for positions in customers.values()]
    require(
        bool(list_portfolios) and all(list_portfolios),
        message="there has to be a customer, and each customer needs a position",
    )
    list_trades = [
        [_read_trade(p, cls_liquidity=liquidity) for p in own] for own in list_portfolios
    ]
    tuple_all = tuple(cls_item for list_own in list_trades for cls_item in list_own)
    _find_symbols(tuple_all, set_futures=frozenset())
    _require_same_factors(
        (),
        asset_positions=tuple(p for p in tuple_all if not p.settled),
        set_interest=frozenset(),
    )
    decimal_limit = Decimal(0) if liquidity is None else liquidity.limit
    list_cases = [
        _find_worst_case(
            list_trades,
            cls_scenarios=scenarios,
            int_subset=defaulting_customers,
            decimal_limit=decimal_limit,
            tuple_left_out=(),
        )
    ]
    tuple_first = tuple(dict.fromkeys(p.asset.symbol for p in tuple_all if p.settles_first_day))
    list_later = [[p for p in own if not p.settles_first_day] for own in list_trades]
    if tuple_first and any(list_later):
        list_cases.append(
            _find_worst_case(
                [list_own for list_own in list_later if list_own],
                cls_scenarios=scenarios,
                int_subset=defaulting_customers,
                decimal_limit=decimal_limit,
                tuple_left_out=tuple_first,
            )
        )
    cls_worst = max(list_cases, key=lambda cls_case: cls_case.loss)
    return RiskResult(
        risk=_truncate_to_cents(cls_worst.loss),
        permanent_loss=_truncate_to_cents(cls_worst.permanent),
        transitory_loss=_truncate_to_cents(cls_worst.transitory),
        worst_scenario=cls_worst.scenario,
        left_out=cls_worst.left_out,
    )


@type_checker
def _read_trade(
    cls_position: _AssetOrBond | Position | OptionPosition | OtcPosition,
    *,
    cls_liquidity: LiquidityResource | None,
) -> SpotTrade:
    """Return a spot trade, refusing what section 7.9 does not cover.

    A settled trade takes part in nothing, so its set and eligibility are not asked, as in
    ``core0``.

    Parameters
    ----------
    cls_position : _AssetOrBond | Position | OptionPosition | OtcPosition
        One position of a customer.
    cls_liquidity : LiquidityResource | None
        The liquidity resource.

    Returns
    -------
    SpotTrade
        The same position.
    """
    cls_trade = _require_spot(cls_position)
    if not cls_trade.settled:
        _require_no_set(cls_trade)
        _require_eligible(cls_trade, cls_liquidity=cls_liquidity)
    return cls_trade


@type_checker
def _require_spot(
    cls_position: _AssetOrBond | Position | OptionPosition | OtcPosition,
) -> SpotTrade:
    """Refuse what only the customer can collateralise.

    Parameters
    ----------
    cls_position : _AssetOrBond | Position | OptionPosition | OtcPosition
        The position.

    Returns
    -------
    SpotTrade
        The same position.

    Raises
    ------
    UncoveredPositionError
        If it is not a spot trade.
    """
    if not isinstance(cls_position, SpotTrade):
        raise UncoveredPositionError(
            f"{type(cls_position).__name__}: only spot trades can be collateralised by "
            "the participant"
        )
    return cls_position


@type_checker
def _require_no_set(cls_trade: SpotTrade) -> None:
    """Refuse an independent set, whose losses do not belong to one scenario.

    Parameters
    ----------
    cls_trade : SpotTrade
        The trade.

    Raises
    ------
    UncoveredPositionError
        If its asset is in one.
    """
    if cls_trade.asset.independent_set is not None:
        raise UncoveredPositionError(
            f"{cls_trade.asset.symbol}: an independent set of factors is not covered in CORE2"
        )


@type_checker
def _require_eligible(cls_trade: SpotTrade, *, cls_liquidity: LiquidityResource | None) -> None:
    """Refuse a liquidity resource that not every position can use.

    Parameters
    ----------
    cls_trade : SpotTrade
        The trade.
    cls_liquidity : LiquidityResource | None
        The liquidity resource.

    Raises
    ------
    UncoveredPositionError
        If the symbol is not eligible.
    """
    if cls_liquidity is not None and cls_trade.asset.symbol not in cls_liquidity.eligible:
        raise UncoveredPositionError(
            f"{cls_trade.asset.symbol}: with a liquidity resource, every symbol must be eligible"
        )


@type_checker
def _find_worst_case(
    list_portfolios: Sequence[Sequence[SpotTrade]],
    *,
    cls_scenarios: Scenarios,
    int_subset: int,
    decimal_limit: Decimal,
    tuple_left_out: tuple[str, ...],
) -> _WorstCase:
    """Return the worst scenario of one set of positions, equation 7.38.

    Parameters
    ----------
    list_portfolios : Sequence[Sequence[SpotTrade]]
        The positions of each customer.
    cls_scenarios : Scenarios
        The scenarios.
    int_subset : int
        ``N``.
    decimal_limit : Decimal
        ``VRL``.
    tuple_left_out : tuple[str, ...]
        Symbols this set leaves out.

    Returns
    -------
    _WorstCase
        The losses, not truncated yet.
    """
    list_losses = [
        measure_losses(list(_close_assets(positions, scenarios=cls_scenarios)[0].values()))
        for positions in list_portfolios
    ]
    list_rows = [
        _pick_subset(
            list(zip(tuple_permanent, tuple_transitory, strict=True)),
            int_subset=int_subset,
            float_limit=float(decimal_limit),
        )
        for tuple_permanent, tuple_transitory in zip(
            zip(*(cls_losses.permanent.tolist() for cls_losses in list_losses), strict=True),
            zip(*(cls_losses.transitory.tolist() for cls_losses in list_losses), strict=True),
            strict=True,
        )
    ]
    int_worst = min(range(len(list_rows)), key=lambda int_row: round(list_rows[int_row][0], 8))
    _, float_permanent, float_dip = list_rows[int_worst]
    decimal_used = min(Decimal(-float_dip), decimal_limit)
    return _WorstCase(
        permanent=_to_decimal(float_permanent),
        transitory=_to_decimal(float_dip, cover=decimal_limit),
        loss=_to_decimal(float_permanent + float_dip, cover=decimal_used),
        scenario=int_worst,
        left_out=tuple_left_out,
    )


@type_checker
def _pick_subset(
    list_customers: list[tuple[float, float]], *, int_subset: int, float_limit: float
) -> tuple[float, float, float]:
    """Return the worst subset of one scenario, equations 7.36.A, 7.36.B and 7.39.

    Parameters
    ----------
    list_customers : list[tuple[float, float]]
        Permanent and transitory loss of each customer, zero or negative.
    int_subset : int
        ``N``.
    float_limit : float
        ``VRL``.

    Returns
    -------
    tuple[float, float, float]
        Aggregate loss with the resource, and the permanent and transitory losses before it.
    """
    list_worst_permanent = nsmallest(
        int_subset, list_customers, key=lambda pair: (pair[0], pair[0] + pair[1])
    )
    list_worst_total = nsmallest(
        int_subset, list_customers, key=lambda pair: (pair[0] + pair[1], pair[0])
    )
    return min(
        (
            _add_subset(list_chosen, float_limit=float_limit)
            for list_chosen in (list_worst_permanent, list_worst_total)
        ),
        key=lambda tuple_sum: tuple_sum[0],
    )


@type_checker
def _add_subset(
    list_chosen: list[tuple[float, float]], *, float_limit: float
) -> tuple[float, float, float]:
    """Return the losses of a subset of customers, equation 7.36.

    Parameters
    ----------
    list_chosen : list[tuple[float, float]]
        Permanent and transitory loss of each customer chosen.
    float_limit : float
        ``VRL``, which meets their transitory losses together.

    Returns
    -------
    tuple[float, float, float]
        Aggregate loss, permanent loss, and transitory loss before the resource.
    """
    float_permanent = sum(pair[0] for pair in list_chosen)
    float_transitory = sum(pair[1] for pair in list_chosen)
    require(
        isfinite(float_permanent + float_transitory),
        message="the participant's amounts are too large to add up",
    )
    float_aggregate = float_permanent + min(float_transitory + float_limit, 0.0)
    return float_aggregate, float_permanent, float_transitory
