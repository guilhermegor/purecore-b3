"""Margin of a customer's portfolio by CORE0.

Covers listed futures of risk formulas 1 to 12, 15 to 17 and 20 to 22, with independent risk
factors and sets, with cash collateral and one group of positions eligible for the liquidity
resource, which is not covered together with an independent set. Every other position raises
:class:`~purecore_b3.errors.UncoveredPositionError`.

The number is an estimate: this package is independent of B3, and B3's own calculation is the
one that counts.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.7.1, p. 344
   (residual risk), and section 7.6.8, p. 341-342 (contracts near maturity).
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=344

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_DOWN, Context, Decimal

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.independent import (
    check_same_statements,
    fix_scenarios,
    fix_set_flows,
)
from purecore_b3._internal.closeout.losses import Losses, find_worst_scenario, measure_losses
from purecore_b3._internal.closeout.market_risk import (
    check_coverage,
    check_source_levels,
    daily_adjustments,
    scale_adjustments,
)
from purecore_b3._internal.closeout.strategy import check_common_first_day, open_quantities
from purecore_b3._internal.utils.typing import TypeChecker, type_checker
from purecore_b3._internal.validation import require, require_amount
from purecore_b3.errors import UncoveredPositionError
from purecore_b3.portfolio import (
    CollateralBalance,
    LiquidityResource,
    Position,
    RiskResult,
    Scenarios,
)


_DECIMAL_CENT = Decimal("0.01")
_DECIMAL_ZERO = Decimal(0)
_DECIMAL_NOISE = Decimal("0.00000001")
_CLS_CONTEXT = Context(prec=400)


@dataclass(frozen=True)
class _WorstCase(metaclass=TypeChecker):
    """Losses of one portfolio in its worst scenario, as positive amounts.

    Attributes
    ----------
    permanent : Decimal
        Permanent loss.
    transitory : Decimal
        Transitory loss.
    scenario : int
        Row of the scenario, counted from 0.
    left_out : tuple[str, ...]
        Contracts the portfolio leaves out.
    balance : Decimal
        Collateral balance, negative for a deficit.
    loss : Decimal
        Aggregate loss, not truncated.
    """

    permanent: Decimal
    transitory: Decimal
    scenario: int
    left_out: tuple[str, ...]
    balance: Decimal
    loss: Decimal


@type_checker
def calculate_risk(
    positions: Sequence[Position],
    *,
    scenarios: Scenarios,
) -> RiskResult:
    """Calculate the margin of a customer's futures, before any collateral and resource.

    It is what B3's simulator calls ``riskWithoutCollateral``. :func:`calculate_balance` takes
    the collateral and the liquidity resource.

    Positions are taken as already marked at today's settlement price: today's adjustment is not
    part of the result.

    Parameters
    ----------
    positions : Sequence[Position]
        The portfolio, with each contract at most once.
    scenarios : Scenarios
        The path of every risk factor the contracts use.

    Returns
    -------
    RiskResult
        The margin and the scenario that gives it. When some contract is near maturity, it is
        the worse of two portfolios: the whole one, and the one without those contracts.

    Raises
    ------
    ValueError
        If the portfolio is empty or repeats a contract, a risk factor is missing, a rate or
        carry factor is not positive, or an amount is too large to calculate.
    UncoveredPositionError
        If some position needs a rule this version does not have.
    """
    cls_worst = _find_worst_portfolio(
        positions,
        cls_scenarios=scenarios,
        decimal_collateral=_DECIMAL_ZERO,
        cls_liquidity=None,
    )
    return RiskResult(
        risk=_truncate_to_cents(cls_worst.loss),
        permanent_loss=_truncate_to_cents(cls_worst.permanent),
        transitory_loss=_truncate_to_cents(cls_worst.transitory),
        worst_scenario=cls_worst.scenario,
        left_out=cls_worst.left_out,
    )


@type_checker
def calculate_balance(
    positions: Sequence[Position],
    *,
    scenarios: Scenarios,
    collateral: Decimal,
    liquidity: LiquidityResource | None = None,
) -> CollateralBalance:
    """Calculate the collateral balance of a customer's futures, and the margin call.

    Only cash in reais is covered as collateral. Positions are taken as already marked at today's
    settlement price.

    Parameters
    ----------
    positions : Sequence[Position]
        The portfolio, with each contract at most once.
    scenarios : Scenarios
        The path of every risk factor the contracts use.
    collateral : Decimal
        Cash in reais the customer has deposited.
    liquidity : LiquidityResource | None
        The liquidity resource, when some position is eligible for it.

    Returns
    -------
    CollateralBalance
        The balance and the margin call, under the worst scenario and the worse portfolio. The
        balance is B3's ``totalDeficitSurplus``: negative for a deficit, after the collateral
        and the liquidity resource.

    Raises
    ------
    ValueError
        If the collateral is negative or not finite, an eligible symbol has no position, or for
        the reasons of :func:`calculate_risk`.
    UncoveredPositionError
        If some position needs a rule this version does not have.
    """
    require_amount(collateral, name="collateral")
    cls_worst = _find_worst_portfolio(
        positions, cls_scenarios=scenarios, decimal_collateral=collateral, cls_liquidity=liquidity
    )
    decimal_balance = _truncate_to_cents(cls_worst.balance)
    return CollateralBalance(
        balance=decimal_balance,
        margin_call=max(_CLS_CONTEXT.minus(decimal_balance), _DECIMAL_ZERO),
        permanent_loss=_truncate_to_cents(cls_worst.permanent),
        transitory_loss=_truncate_to_cents(cls_worst.transitory),
        worst_scenario=cls_worst.scenario,
        left_out=cls_worst.left_out,
    )


@type_checker
def _find_worst_portfolio(
    positions: Sequence[Position],
    *,
    cls_scenarios: Scenarios,
    decimal_collateral: Decimal,
    cls_liquidity: LiquidityResource | None,
) -> _WorstCase:
    """Return the worst case among the portfolios to measure, equations 7.18 to 7.20.

    Parameters
    ----------
    positions : Sequence[Position]
        The portfolio.
    cls_scenarios : Scenarios
        The scenarios.
    decimal_collateral : Decimal
        Cash deposited.
    cls_liquidity : LiquidityResource | None
        The liquidity resource.

    Returns
    -------
    _WorstCase
        The losses, not truncated yet.
    """
    tuple_positions = tuple(positions)
    require(len(tuple_positions) > 0, message="the portfolio has no position")
    check_common_first_day(tuple_positions)
    for cls_position in tuple_positions:
        check_coverage(cls_position.future)
        check_source_levels(cls_position.future, cls_scenarios=cls_scenarios)
    check_same_statements(tuple_positions)
    set_symbols = {p.future.symbol for p in tuple_positions}
    require(
        len(set_symbols) == len(tuple_positions),
        message="a contract appears twice: add its quantities first",
    )
    set_eligible, float_limit = _read_liquidity(cls_liquidity, positions=tuple_positions)
    require(
        set_eligible <= set_symbols,
        message=f"eligible symbols with no position: {sorted(set_eligible - set_symbols)}",
    )
    list_cases = [
        _find_worst_case(
            [p for p in tuple_positions if p.future.symbol not in tuple_out],
            cls_scenarios=cls_scenarios,
            tuple_left_out=tuple_out,
            decimal_collateral=decimal_collateral,
            set_eligible=set_eligible,
            float_limit=float_limit,
        )
        for tuple_out in _portfolios_to_measure(tuple_positions)
    ]
    return max(list_cases, key=_rank_case)


@type_checker
def _read_liquidity(
    cls_liquidity: LiquidityResource | None, *, positions: Sequence[Position]
) -> tuple[frozenset[str], float]:
    """Return the eligible symbols and the resource available.

    Parameters
    ----------
    cls_liquidity : LiquidityResource | None
        The liquidity resource.
    positions : Sequence[Position]
        The whole portfolio.

    Returns
    -------
    tuple[frozenset[str], float]
        No symbol and no resource when there is none.
    """
    if cls_liquidity is None:
        return frozenset(), 0.0
    _require_no_set(positions)
    return cls_liquidity.eligible, float(cls_liquidity.limit)


@type_checker
def _require_no_set(positions: Sequence[Position]) -> None:
    """Refuse a liquidity resource in a portfolio with an independent set of factors.

    A set has its own measures, and no page says how the resource is split between the set and
    the rest.

    Parameters
    ----------
    positions : Sequence[Position]
        The whole portfolio.

    Raises
    ------
    UncoveredPositionError
        If some contract is in a set.
    """
    if any(p.future.independent_set is not None for p in positions):
        raise UncoveredPositionError(
            "a liquidity resource together with an independent set of factors is not covered"
        )


@type_checker
def _portfolios_to_measure(positions: Sequence[Position]) -> list[tuple[str, ...]]:
    """Return the contracts each calculation leaves out.

    Parameters
    ----------
    positions : Sequence[Position]
        The whole portfolio.

    Returns
    -------
    list[tuple[str, ...]]
        No contract, for the whole portfolio, and then the contracts near maturity, when there
        are some and they are not all of it.
    """
    tuple_near = tuple(
        cls_position.future.symbol for cls_position in positions if _is_near_maturity(cls_position)
    )
    if 0 < len(tuple_near) < len(positions):
        return [(), tuple_near]
    return [()]


@type_checker
def _is_near_maturity(cls_position: Position) -> bool:
    """Return whether the contract is also left out in a second calculation.

    Parameters
    ----------
    cls_position : Position
        The position.

    Returns
    -------
    bool
        Whether it is near maturity.
    """
    return cls_position.future.days_to_maturity <= cls_position.future.near_maturity_days


@type_checker
def _portfolio_flows(
    positions: Sequence[Position], *, cls_scenarios: Scenarios
) -> list[NDArray[np.float64]]:
    """Return the cash flow of each position of one portfolio.

    Independent factors are fixed by the exposure of this portfolio, and independent sets pick
    their worst scenario among its contracts, so a portfolio that leaves contracts out is
    calculated again.

    Parameters
    ----------
    positions : Sequence[Position]
        The portfolio.
    cls_scenarios : Scenarios
        The scenarios.

    Returns
    -------
    list[NDArray[np.float64]]
        Reais: a row per scenario, and a column per day from D+1, for each position.
    """
    list_scenarios = fix_scenarios(positions, cls_scenarios=cls_scenarios)
    list_flows = [
        _cash_flows(cls_position, cls_scenarios=cls_own)
        for cls_position, cls_own in zip(positions, list_scenarios, strict=True)
    ]
    return fix_set_flows(positions, list_flows=list_flows)


@type_checker
def _cash_flows(cls_position: Position, *, cls_scenarios: Scenarios) -> NDArray[np.float64]:
    """Return what the closeout of one position pays or receives.

    Each adjustment is settled on the next day. All futures share that delay, so the columns stay
    on the day of the adjustment: moving them together changes no loss.

    Parameters
    ----------
    cls_position : Position
        The position.
    cls_scenarios : Scenarios
        The scenarios.

    Returns
    -------
    NDArray[np.float64]
        Reais: a row per scenario, and a column per day from D+1.
    """
    arr_open = open_quantities(cls_position, int_horizon=cls_scenarios.horizon)
    arr_adjustments = daily_adjustments(cls_position.future, cls_scenarios=cls_scenarios)
    return scale_adjustments(arr_adjustments, arr_open=arr_open)


@type_checker
def _find_worst_case(
    positions: Sequence[Position],
    *,
    cls_scenarios: Scenarios,
    tuple_left_out: tuple[str, ...],
    decimal_collateral: Decimal,
    set_eligible: frozenset[str],
    float_limit: float,
) -> _WorstCase:
    """Return the largest loss of one portfolio among the scenarios.

    The scenarios are ordered without the collateral: an amount equal in every row moves no
    row ahead of another, and as a float it would round the losses.

    Parameters
    ----------
    positions : Sequence[Position]
        The positions of this portfolio.
    cls_scenarios : Scenarios
        The scenarios.
    tuple_left_out : tuple[str, ...]
        Contracts this portfolio leaves out.
    decimal_collateral : Decimal
        Cash deposited.
    set_eligible : frozenset[str]
        Contracts eligible for the liquidity resource. Empty when some contract is in a set.
    float_limit : float
        Largest liquidity resource available.

    Returns
    -------
    _WorstCase
        The losses, not truncated yet.
    """
    list_flows = _portfolio_flows(positions, cls_scenarios=cls_scenarios)
    cls_losses = measure_losses(
        list_flows,
        eligible=[
            list_flows[int_place]
            for int_place, cls_position in enumerate(positions)
            if cls_position.future.symbol in set_eligible
        ],
        limit=float_limit,
    )
    int_worst = find_worst_scenario(cls_losses)
    float_permanent = cls_losses.permanent[int_worst]
    decimal_over = max(
        _CLS_CONTEXT.add(decimal_collateral, Decimal(float(float_permanent))), _DECIMAL_ZERO
    )
    decimal_balance = _CLS_CONTEXT.add(
        decimal_collateral,
        Decimal(float(cls_losses.worst_positions[int_worst] + cls_losses.resource[int_worst])),
    )
    return _WorstCase(
        permanent=_to_decimal(float_permanent, cover=decimal_collateral),
        transitory=_to_decimal(cls_losses.transitory[int_worst], cover=decimal_over),
        scenario=int_worst,
        left_out=tuple_left_out,
        balance=_read_amount(decimal_balance),
        loss=_add_once(cls_losses, int_scenario=int_worst, cover=decimal_collateral),
    )


@type_checker
def _rank_case(cls_case: _WorstCase) -> tuple[Decimal, Decimal]:
    """Return how bad a portfolio is: its loss, and then its balance when there is no loss.

    Parameters
    ----------
    cls_case : _WorstCase
        The worst case of the portfolio.

    Returns
    -------
    tuple[Decimal, Decimal]
        The larger the worse.
    """
    decimal_loss = cls_case.loss
    decimal_tie = _DECIMAL_ZERO
    if decimal_loss == 0:
        decimal_tie = _CLS_CONTEXT.minus(cls_case.balance)
    return decimal_loss, decimal_tie


@type_checker
def _add_once(cls_losses: Losses, *, int_scenario: int, cover: Decimal = _DECIMAL_ZERO) -> Decimal:
    """Return the aggregate loss of one scenario, read as a decimal after the two are added.

    Parameters
    ----------
    cls_losses : Losses
        The losses per scenario.
    int_scenario : int
        The row.
    cover : Decimal
        Collateral that pays it.

    Returns
    -------
    Decimal
        Reais, zero or positive.
    """
    float_loss = cls_losses.permanent[int_scenario] + cls_losses.transitory[int_scenario]
    return _to_decimal(float_loss, cover=cover)


@type_checker
def _to_decimal(float_loss: float, *, cover: Decimal = _DECIMAL_ZERO) -> Decimal:
    """Return what the collateral leaves of a loss, as a positive amount.

    Parameters
    ----------
    float_loss : float
        Reais, zero or negative.
    cover : Decimal
        Collateral that pays it, never turned into a float.

    Returns
    -------
    Decimal
        The amount, read after the collateral is subtracted.
    """
    decimal_left = _CLS_CONTEXT.subtract(Decimal(float(float_loss)).copy_negate(), cover)
    return _read_amount(max(decimal_left, _DECIMAL_ZERO)).copy_abs()


@type_checker
def _read_amount(decimal_amount: Decimal) -> Decimal:
    """Return an amount with 8 decimals, without the noise of binary fractions.

    Parameters
    ----------
    decimal_amount : Decimal
        Reais, with the exact digits of a float.

    Returns
    -------
    Decimal
        ``0.29`` stored as ``0.28999999999999998`` is ``0.29`` again, and ``0.0099996`` stays
        below a cent.
    """
    return decimal_amount.quantize(_DECIMAL_NOISE, context=_CLS_CONTEXT)


@type_checker
def _truncate_to_cents(decimal_amount: Decimal) -> Decimal:
    """Return an amount with two decimals, never rounded up.

    Parameters
    ----------
    decimal_amount : Decimal
        Reais.

    Returns
    -------
    Decimal
        The amount in cents, never ``-0.00``.
    """
    decimal_cents = decimal_amount.quantize(
        _DECIMAL_CENT, rounding=ROUND_DOWN, context=_CLS_CONTEXT
    )
    return _CLS_CONTEXT.plus(decimal_cents)
