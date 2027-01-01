"""Margin of a customer's portfolio by CORE0.

Covers listed futures of risk formulas 1 to 12, 15 to 17 and 20 to 22, with independent risk
factors and sets, and stocks and fixed income ETF shares in the spot and forward markets and in
securities lending, with cash collateral and one group of positions eligible for the liquidity
resource, which is not covered together with an independent set. A position that needs another
rule raises :class:`~purecore_b3.errors.UncoveredPositionError`.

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

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_DOWN, Context, Decimal

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.independent import (
    check_same_statements,
    fix_scenarios,
    pick_set_paths,
)
from purecore_b3._internal.closeout.losses import (
    find_worst_scenario,
    measure_losses,
    settle_next_day,
)
from purecore_b3._internal.closeout.market_risk import (
    check_coverage,
    check_source_levels,
    daily_adjustments,
)
from purecore_b3._internal.closeout.strategy import check_common_first_day, open_quantities
from purecore_b3._internal.utils.typing import TypeChecker, type_checker
from purecore_b3._internal.validation import require, require_amount
from purecore_b3.core0.assets import (
    AssetPosition,
    Forward,
    SpotTrade,
    _close_assets,
    _require_usable_loans,
)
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
    asset_positions: Sequence[AssetPosition] = (),
) -> RiskResult:
    """Calculate the margin of a customer's portfolio, before any collateral and resource.

    It is what B3's simulator calls ``riskWithoutCollateral``. :func:`calculate_balance` takes
    the collateral and the liquidity resource.

    Positions are taken as already marked at today's settlement price: today's adjustment is not
    part of the result.

    Parameters
    ----------
    positions : Sequence[Position]
        The futures, with each contract at most once.
    scenarios : Scenarios
        The path of every risk factor the positions use.
    asset_positions : Sequence[AssetPosition]
        Spot trades, forwards and loans. Leave out the spot trades whose collateral the broker
        posts.

    Returns
    -------
    RiskResult
        The margin and the scenario that gives it. It is the worst of up to four portfolios: the
        whole one, without the contracts near maturity, without what settles on D+1, and without
        both.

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
        asset_positions=asset_positions,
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
    asset_positions: Sequence[AssetPosition] = (),
) -> CollateralBalance:
    """Calculate the collateral balance of a customer's portfolio, and the margin call.

    Only cash in reais is covered as collateral. Positions are taken as already marked at today's
    settlement price.

    Parameters
    ----------
    positions : Sequence[Position]
        The futures, with each contract at most once.
    scenarios : Scenarios
        The path of every risk factor the positions use.
    collateral : Decimal
        Cash in reais the customer has deposited.
    liquidity : LiquidityResource | None
        The liquidity resource, when some position is eligible for it.
    asset_positions : Sequence[AssetPosition]
        Spot trades, forwards and loans.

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
        positions,
        cls_scenarios=scenarios,
        decimal_collateral=collateral,
        cls_liquidity=liquidity,
        asset_positions=asset_positions,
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
    asset_positions: Sequence[AssetPosition],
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
    asset_positions : Sequence[AssetPosition]
        Spot trades, forwards and loans.

    Returns
    -------
    _WorstCase
        The losses, not truncated yet.
    """
    tuple_positions = tuple(positions)
    tuple_assets = tuple(asset_positions)
    require(len(tuple_positions) + len(tuple_assets) > 0, message="the portfolio has no position")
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
    set_assets = _find_symbols(tuple_assets, set_futures=frozenset(set_symbols))
    tuple_live = tuple(p for p in tuple_assets if not (isinstance(p, SpotTrade) and p.settled))
    _require_same_factors(
        tuple_positions,
        asset_positions=tuple_live,
        set_interest=_find_interest_factors(tuple_live, horizon=cls_scenarios.horizon),
    )
    _require_usable_loans(tuple_assets, horizon=cls_scenarios.horizon)
    set_eligible, decimal_limit = _read_liquidity(
        cls_liquidity,
        list_sets=[p.future.independent_set for p in tuple_positions]
        + [p.asset.independent_set for p in tuple_live],
    )
    set_all = set_assets | set_symbols
    require(
        set_eligible <= set_all,
        message=f"eligible symbols with no position: {sorted(set_eligible - set_all)}",
    )
    list_cases = [
        _find_worst_case(
            [p for p in tuple_positions if p.future.symbol not in tuple_out],
            asset_positions=[
                cls_position
                for int_place, cls_position in enumerate(tuple_assets)
                if int_place not in tuple_dropped
            ],
            cls_scenarios=cls_scenarios,
            tuple_left_out=tuple_out,
            decimal_collateral=decimal_collateral,
            set_eligible=set_eligible,
            decimal_limit=decimal_limit,
        )
        for tuple_out, tuple_dropped in _portfolios_to_measure(
            tuple_positions, asset_positions=tuple_assets
        )
    ]
    return max(list_cases, key=_rank_case)


@type_checker
def _find_symbols(
    asset_positions: Sequence[AssetPosition], *, set_futures: frozenset[str]
) -> frozenset[str]:
    """Return the symbols of the assets, one asset for each.

    Parameters
    ----------
    asset_positions : Sequence[AssetPosition]
        Spot trades, forwards and loans.
    set_futures : frozenset[str]
        Symbols of the futures.

    Returns
    -------
    frozenset[str]
        The symbols.
    """
    set_assets = {cls_position.asset for cls_position in asset_positions}
    set_symbols = frozenset(cls_asset.symbol for cls_asset in set_assets)
    require(
        len(set_symbols) == len(set_assets) and not set_symbols & set_futures,
        message="a symbol stands for two different contracts or assets",
    )
    return set_symbols


@type_checker
def _require_same_factors(
    positions: Sequence[Position],
    *,
    asset_positions: Sequence[AssetPosition],
    set_interest: frozenset[str],
) -> None:
    """Refuse a factor that futures and assets state differently, or net as one independent.

    Parameters
    ----------
    positions : Sequence[Position]
        The futures.
    asset_positions : Sequence[AssetPosition]
        The positions in assets.
    set_interest : frozenset[str]
        Interest factors the forward sales use.

    Raises
    ------
    UncoveredPositionError
        If a factor is declared in two ways, or an independent factor has futures and assets.
    """
    dict_futures = {
        str_factor: (int_qualifier in p.future.independent_factors, p.future.independent_set)
        for p in positions
        for int_qualifier, str_factor in p.future.risk_factors.items()
    }
    set_statements = {
        (p.asset.risk_factor, p.asset.independent, p.asset.independent_set)
        for p in asset_positions
    }
    set_statements |= {
        (str_factor, *tuple_said) for str_factor, tuple_said in dict_futures.items()
    }
    set_statements |= {(str_factor, False, None) for str_factor in set_interest}
    dict_count = Counter(str_factor for str_factor, _, _ in set_statements)
    list_found = sorted(str_factor for str_factor, count in dict_count.items() if count > 1)
    if list_found:
        raise UncoveredPositionError(
            "contracts disagree on whether these factors are independent or in a set: "
            f"{', '.join(list_found)}"
        )
    _require_one_side(
        {str_factor for str_factor, independent, _ in set_statements if independent},
        set_futures=frozenset(dict_futures),
        set_assets=frozenset(p.asset.risk_factor for p in asset_positions),
    )


@type_checker
def _find_interest_factors(
    asset_positions: Sequence[AssetPosition], *, horizon: int
) -> frozenset[str]:
    """Return the interest factors of the forward sales that a forward purchase closes.

    Parameters
    ----------
    asset_positions : Sequence[AssetPosition]
        The positions in assets.
    horizon : int
        Last day of the closeout.

    Returns
    -------
    frozenset[str]
        Names of the factors. A forward cannot declare them independent or in a set.
    """
    return frozenset(
        p.interest_factor
        for p in asset_positions
        if isinstance(p, Forward)
        and p.quantity < 0
        and not p.covered
        and p.maturity > horizon
        and p.interest_factor is not None
    )


@type_checker
def _require_one_side(
    set_independent: set[str], *, set_futures: frozenset[str], set_assets: frozenset[str]
) -> None:
    """Refuse an independent factor that both futures and assets use.

    Parameters
    ----------
    set_independent : set[str]
        The independent factors.
    set_futures : frozenset[str]
        Factors of the futures.
    set_assets : frozenset[str]
        Factors of the assets.

    Raises
    ------
    UncoveredPositionError
        If one is in both: contracts and units of an asset are not one quantity.
    """
    list_found = sorted(set_independent & set_futures & set_assets)
    if list_found:
        raise UncoveredPositionError(
            f"a future and an asset on one independent factor are not covered: {list_found[0]}"
        )


@type_checker
def _read_liquidity(
    cls_liquidity: LiquidityResource | None, *, list_sets: Sequence[str | None]
) -> tuple[frozenset[str], Decimal]:
    """Return the eligible symbols and the resource available.

    Parameters
    ----------
    cls_liquidity : LiquidityResource | None
        The liquidity resource.
    list_sets : Sequence[str | None]
        The independent set of every position, or ``None``.

    Returns
    -------
    tuple[frozenset[str], Decimal]
        No symbol and no resource when there is none.
    """
    if cls_liquidity is None:
        return frozenset(), _DECIMAL_ZERO
    _require_no_set(list_sets)
    return cls_liquidity.eligible, cls_liquidity.limit


@type_checker
def _require_no_set(list_sets: Sequence[str | None]) -> None:
    """Refuse a liquidity resource in a portfolio with an independent set of factors.

    A set has its own measures, and no page says how the resource is split between the set and
    the rest.

    Parameters
    ----------
    list_sets : Sequence[str | None]
        The independent set of every position, or ``None``.

    Raises
    ------
    UncoveredPositionError
        If some position is in a set.
    """
    if any(str_set is not None for str_set in list_sets):
        raise UncoveredPositionError(
            "a liquidity resource together with an independent set of factors is not covered"
        )


@type_checker
def _portfolios_to_measure(
    positions: Sequence[Position], *, asset_positions: Sequence[AssetPosition]
) -> list[tuple[tuple[str, ...], tuple[int, ...]]]:
    """Return what each calculation leaves out, equations 7.18 and 7.19.

    Parameters
    ----------
    positions : Sequence[Position]
        Every future.
    asset_positions : Sequence[AssetPosition]
        Every position in an asset.

    Returns
    -------
    list[tuple[tuple[str, ...], tuple[int, ...]]]
        For each portfolio, the symbols it leaves out and the places of the asset positions it
        leaves out. The whole portfolio comes first, and an empty one is not measured.
    """
    tuple_near = tuple(
        cls_position.future.symbol for cls_position in positions if _is_near_maturity(cls_position)
    )
    tuple_first = tuple(
        int_place
        for int_place, cls_position in enumerate(asset_positions)
        if cls_position.settles_first_day
    )
    dict_portfolios = dict.fromkeys(
        (tuple_futures, tuple_places)
        for tuple_places in ((), tuple_first)
        for tuple_futures in ((), tuple_near)
    )
    int_whole = len(positions) + len(asset_positions)
    return [
        _name_left_out(tuple_futures, tuple_places=tuple_places, asset_positions=asset_positions)
        for tuple_futures, tuple_places in dict_portfolios
        if len(tuple_futures) + len(tuple_places) < int_whole
    ]


@type_checker
def _name_left_out(
    tuple_futures: tuple[str, ...],
    *,
    tuple_places: tuple[int, ...],
    asset_positions: Sequence[AssetPosition],
) -> tuple[tuple[str, ...], tuple[int, ...]]:
    """Add the symbols of the asset positions left out to those of the futures.

    Parameters
    ----------
    tuple_futures : tuple[str, ...]
        Futures left out.
    tuple_places : tuple[int, ...]
        Places of the asset positions left out.
    asset_positions : Sequence[AssetPosition]
        Every position in an asset.

    Returns
    -------
    tuple[tuple[str, ...], tuple[int, ...]]
        Symbols left out, and the same places.
    """
    tuple_symbols = tuple(
        dict.fromkeys(asset_positions[int_place].asset.symbol for int_place in tuple_places)
    )
    return tuple_futures + tuple_symbols, tuple_places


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

    Independent factors are fixed by the exposure of this portfolio, so a portfolio that leaves
    contracts out is calculated again.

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
    return [
        _cash_flows(cls_position, cls_scenarios=cls_own)
        for cls_position, cls_own in zip(positions, list_scenarios, strict=True)
    ]


@type_checker
def _cash_flows(cls_position: Position, *, cls_scenarios: Scenarios) -> NDArray[np.float64]:
    """Return what the closeout of one position pays or receives.

    An adjustment is settled on the next day, and each column is the day the money moves, as in
    the flows of the assets. Whatever is added to the same portfolio has to follow this calendar:
    the premium of an option (issue #8) is settled on the day after its trade.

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
    return settle_next_day(
        arr_open * daily_adjustments(cls_position.future, cls_scenarios=cls_scenarios)
    )


@type_checker
def _find_worst_case(
    positions: Sequence[Position],
    *,
    asset_positions: Sequence[AssetPosition],
    cls_scenarios: Scenarios,
    tuple_left_out: tuple[str, ...],
    decimal_collateral: Decimal,
    set_eligible: frozenset[str],
    decimal_limit: Decimal,
) -> _WorstCase:
    """Return the largest loss of one portfolio among the scenarios.

    The scenarios are ordered without the collateral: an amount equal in every row moves no
    row ahead of another, and as a float it would round the losses. The limit of the liquidity
    resource is a float only for that order, and is subtracted in ``Decimal``.

    Parameters
    ----------
    positions : Sequence[Position]
        The futures of this portfolio.
    asset_positions : Sequence[AssetPosition]
        Its positions in assets.
    cls_scenarios : Scenarios
        The scenarios.
    tuple_left_out : tuple[str, ...]
        Contracts this portfolio leaves out.
    decimal_collateral : Decimal
        Cash deposited.
    set_eligible : frozenset[str]
        Contracts eligible for the liquidity resource. Empty when some contract is in a set.
    decimal_limit : Decimal
        Largest liquidity resource available.

    Returns
    -------
    _WorstCase
        The losses, not truncated yet.
    """
    list_flows = _portfolio_flows(positions, cls_scenarios=cls_scenarios)
    dict_assets = _close_assets(asset_positions, scenarios=cls_scenarios)
    dict_sets = {p.asset.symbol: p.asset.independent_set for p in asset_positions}
    cls_losses = measure_losses(
        pick_set_paths(
            [p.future.independent_set for p in positions]
            + [dict_sets[str_symbol] for str_symbol in dict_assets],
            list_flows=[*list_flows, *dict_assets.values()],
        ),
        eligible=[
            list_flows[int_place]
            for int_place, cls_position in enumerate(positions)
            if cls_position.future.symbol in set_eligible
        ]
        + [arr_flows for symbol, arr_flows in dict_assets.items() if symbol in set_eligible],
        limit=float(decimal_limit),
    )
    int_worst = find_worst_scenario(cls_losses)
    float_permanent = cls_losses.permanent[int_worst]
    float_dip = cls_losses.worst_positions[int_worst] - float_permanent
    decimal_resource = min(Decimal(float(cls_losses.needed[int_worst])), decimal_limit)
    decimal_cover = _CLS_CONTEXT.add(decimal_collateral, decimal_resource)
    decimal_over = max(
        _CLS_CONTEXT.add(decimal_collateral, Decimal(float(float_permanent))), _DECIMAL_ZERO
    )
    decimal_balance = _CLS_CONTEXT.add(
        decimal_cover, Decimal(float(cls_losses.worst_positions[int_worst]))
    )
    return _WorstCase(
        permanent=_to_decimal(float_permanent, cover=decimal_collateral),
        transitory=_to_decimal(float_dip, cover=_CLS_CONTEXT.add(decimal_over, decimal_resource)),
        scenario=int_worst,
        left_out=tuple_left_out,
        balance=_read_amount(decimal_balance),
        loss=_to_decimal(float_permanent + float_dip, cover=decimal_cover),
    )


@type_checker
def _rank_case(cls_case: _WorstCase) -> tuple[Decimal, Decimal]:
    """Return how bad a portfolio is: its loss, and then its balance when the losses are equal.

    Parameters
    ----------
    cls_case : _WorstCase
        The worst case of the portfolio.

    Returns
    -------
    tuple[Decimal, Decimal]
        The larger the worse.
    """
    return cls_case.loss, _CLS_CONTEXT.minus(cls_case.balance)


@type_checker
def _to_decimal(float_loss: float, *, cover: Decimal = _DECIMAL_ZERO) -> Decimal:
    """Return what the collateral leaves of a loss, as a positive amount.

    Parameters
    ----------
    float_loss : float
        Reais, zero or negative.
    cover : Decimal
        Collateral and liquidity resource that pay it, never turned into a float.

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
