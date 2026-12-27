"""Margin of a customer's portfolio by CORE0.

Covers listed futures of risk formulas 1, 6, 8 and 10, with no collateral. Every other position
raises :class:`~purecore_b3.errors.UncoveredPositionError`.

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
from decimal import ROUND_DOWN, Context, Decimal

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.losses import find_worst_scenario, measure_losses
from purecore_b3._internal.closeout.market_risk import daily_adjustments
from purecore_b3._internal.closeout.strategy import open_quantities
from purecore_b3._internal.utils.typing import type_checker
from purecore_b3._internal.validation import require
from purecore_b3.portfolio import Position, RiskResult, Scenarios


_DECIMAL_CENT = Decimal("0.01")
_CLS_CONTEXT = Context(prec=400)


@type_checker
def calculate_risk(positions: Sequence[Position], *, scenarios: Scenarios) -> RiskResult:
    """Calculate the margin of a customer's futures, before any collateral.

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
        If the portfolio is empty or repeats a contract, a risk factor is missing, or an amount is
        too large to calculate.
    UncoveredPositionError
        If some position needs a rule this version does not have.
    """
    require(len(positions) > 0, message="the portfolio has no position")
    list_symbols = [cls_position.future.symbol for cls_position in positions]
    require(
        len(set(list_symbols)) == len(list_symbols),
        message="a contract appears twice: add its quantities first",
    )
    dict_flows = {
        cls_position.future.symbol: _cash_flows(cls_position, cls_scenarios=scenarios)
        for cls_position in positions
    }
    list_results = [
        _worst_result(
            [
                arr_flows
                for str_symbol, arr_flows in dict_flows.items()
                if str_symbol not in tuple_out
            ],
            tuple_left_out=tuple_out,
        )
        for tuple_out in _portfolios_to_measure(positions)
    ]
    return max(list_results, key=lambda cls_result: cls_result.risk)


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
    return arr_open * daily_adjustments(cls_position.future, cls_scenarios=cls_scenarios)


@type_checker
def _worst_result(
    list_flows: Sequence[NDArray[np.float64]], *, tuple_left_out: tuple[str, ...]
) -> RiskResult:
    """Return the largest loss among the scenarios.

    Parameters
    ----------
    list_flows : Sequence[NDArray[np.float64]]
        Cash flow of each position: a row per scenario, and a column per day.
    tuple_left_out : tuple[str, ...]
        Contracts this portfolio leaves out.

    Returns
    -------
    RiskResult
        The margin of this portfolio.
    """
    cls_losses = measure_losses(list_flows)
    int_worst = find_worst_scenario(cls_losses)
    decimal_permanent = _to_decimal(cls_losses.permanent[int_worst])
    decimal_transitory = _to_decimal(cls_losses.transitory[int_worst])
    return RiskResult(
        risk=_truncate_to_cents(_CLS_CONTEXT.add(decimal_permanent, decimal_transitory)),
        permanent_loss=_truncate_to_cents(decimal_permanent),
        transitory_loss=_truncate_to_cents(decimal_transitory),
        worst_scenario=int_worst,
        left_out=tuple_left_out,
    )


@type_checker
def _to_decimal(float_loss: float) -> Decimal:
    """Return a loss as a positive amount, without the noise of binary fractions.

    Parameters
    ----------
    float_loss : float
        Reais, zero or negative.

    Returns
    -------
    Decimal
        The amount with 8 decimals: ``0.29`` stored as ``0.28999999999999998`` is ``0.29`` again,
        and ``0.0099996`` stays below a cent.
    """
    return Decimal(f"{float_loss:.8f}").copy_abs()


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
        The amount in cents.
    """
    return decimal_amount.quantize(_DECIMAL_CENT, rounding=ROUND_DOWN, context=_CLS_CONTEXT)
