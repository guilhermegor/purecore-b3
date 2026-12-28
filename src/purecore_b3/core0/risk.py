"""Margin of a customer's portfolio by CORE0.

Covers listed futures of risk formulas 1, 6, 8 and 10, stocks and fixed income ETF shares in the
spot and forward markets and in securities lending, with cash collateral and one group of
positions eligible for the liquidity resource. A position that needs another rule raises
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

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_DOWN, Context, Decimal

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.assets import sell_collateral
from purecore_b3._internal.closeout.losses import (
    Losses,
    cap_illiquid,
    find_worst_scenario,
    measure_losses,
    settle_next_day,
)
from purecore_b3._internal.closeout.market_risk import daily_adjustments
from purecore_b3._internal.closeout.strategy import check_common_first_day, open_quantities
from purecore_b3._internal.utils.typing import TypeChecker, type_checker
from purecore_b3._internal.validation import require, require_amount
from purecore_b3.core0.assets import (
    Asset,
    AssetPosition,
    _close_positions,
    _find_levels,
    _require_usable_loans,
)
from purecore_b3.core0.collateral import (
    CollateralAsset,
    CollateralBalance,
    LiquidityLimit,
    LiquidityResource,
)
from purecore_b3.portfolio import Position, RiskResult, Scenarios


_DECIMAL_CENT = Decimal("0.01")
_DECIMAL_ZERO = Decimal(0)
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
    liquidity: LiquidityResource | None = None,
    asset_positions: Sequence[AssetPosition] = (),
) -> RiskResult:
    """Calculate the margin of a customer's portfolio, before any collateral.

    Positions are taken as already marked at today's settlement price: today's adjustment is not
    part of the result.

    Parameters
    ----------
    positions : Sequence[Position]
        The futures, with each contract at most once.
    scenarios : Scenarios
        The path of every risk factor the positions use.
    liquidity : LiquidityResource | None
        The liquidity resource, when some position is eligible for it.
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
        carry factor is not positive, an eligible symbol has no position, or an amount is too
        large to calculate.
    UncoveredPositionError
        If some position needs a rule this version does not have.
    """
    cls_worst = _find_worst_portfolio(
        positions,
        cls_scenarios=scenarios,
        decimal_collateral=_DECIMAL_ZERO,
        cls_liquidity=liquidity,
        asset_positions=asset_positions,
        collateral_assets=(),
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
    liquidity: LiquidityLimit | None = None,
    asset_positions: Sequence[AssetPosition] = (),
    collateral_assets: Sequence[CollateralAsset] = (),
) -> CollateralBalance:
    """Calculate the collateral balance of a customer's portfolio, and the margin call.

    Collateral is cash in reais, stocks and fixed income ETF shares. Positions are taken as
    already marked at today's settlement price.

    Parameters
    ----------
    positions : Sequence[Position]
        The futures, with each contract at most once.
    scenarios : Scenarios
        The path of every risk factor the positions use.
    collateral : Decimal
        Cash in reais the customer has deposited.
    liquidity : LiquidityLimit | None
        The liquidity resource: a ``LiquidityResource`` when some position is eligible for it.
        Without one the resource is zero, and illiquid collateral is worth nothing.
    asset_positions : Sequence[AssetPosition]
        Spot trades, forwards and loans.
    collateral_assets : Sequence[CollateralAsset]
        Assets deposited. Their value comes from the scenarios, never from the caller.

    Returns
    -------
    CollateralBalance
        The balance and the margin call, under the worst scenario and the worse portfolio.

    Raises
    ------
    ValueError
        If the collateral is negative or not finite, or for the reasons of
        :func:`calculate_risk`.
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
        collateral_assets=collateral_assets,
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
    cls_liquidity: LiquidityLimit | None,
    asset_positions: Sequence[AssetPosition],
    collateral_assets: Sequence[CollateralAsset],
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
    cls_liquidity : LiquidityLimit | None
        The liquidity resource.
    asset_positions : Sequence[AssetPosition]
        Spot trades, forwards and loans.
    collateral_assets : Sequence[CollateralAsset]
        Assets deposited.

    Returns
    -------
    _WorstCase
        The losses, not truncated yet.
    """
    tuple_positions = tuple(positions)
    tuple_assets = tuple(asset_positions)
    require(len(tuple_positions) + len(tuple_assets) > 0, message="the portfolio has no position")
    check_common_first_day(tuple_positions)
    dict_flows = {
        cls_position.future.symbol: _cash_flows(cls_position, cls_scenarios=cls_scenarios)
        for cls_position in tuple_positions
    }
    require(
        len(dict_flows) == len(tuple_positions),
        message="a contract appears twice: add its quantities first",
    )
    set_symbols = _find_symbols(tuple_assets, set_futures=frozenset(dict_flows))
    _require_usable_loans(tuple_assets, horizon=cls_scenarios.horizon)
    set_eligible, dict_sold, arr_assets, arr_limit = _prepare_collateral(
        collateral_assets,
        cls_liquidity=cls_liquidity,
        asset_positions=tuple_assets,
        set_futures=frozenset(dict_flows),
        cls_scenarios=cls_scenarios,
    )
    set_all = set_symbols | dict_flows.keys()
    require(
        set_eligible <= set_all,
        message=f"eligible symbols with no position: {sorted(set_eligible - set_all)}",
    )
    list_cases = [
        _find_worst_case(
            _close_portfolio(
                dict_flows,
                asset_positions=tuple_assets,
                tuple_left_out=tuple_out,
                tuple_dropped=tuple_dropped,
                cls_scenarios=cls_scenarios,
                dict_sold=dict_sold,
            ),
            tuple_left_out=tuple_out,
            decimal_collateral=decimal_collateral,
            set_eligible=set_eligible,
            arr_assets=arr_assets,
            arr_limit=arr_limit,
        )
        for tuple_out, tuple_dropped in _portfolios_to_measure(
            tuple_positions, asset_positions=tuple_assets
        )
    ]
    return max(list_cases, key=_rank_case)


@type_checker
def _prepare_collateral(
    collateral_assets: Sequence[CollateralAsset],
    *,
    cls_liquidity: LiquidityLimit | None,
    asset_positions: Sequence[AssetPosition],
    set_futures: frozenset[str],
    cls_scenarios: Scenarios,
) -> tuple[
    frozenset[str],
    dict[str, NDArray[np.int64]],
    NDArray[np.float64],
    NDArray[np.float64],
]:
    """Return what the collateral and the liquidity resource bring to every portfolio.

    Parameters
    ----------
    collateral_assets : Sequence[CollateralAsset]
        Assets deposited.
    cls_liquidity : LiquidityLimit | None
        The liquidity resource.
    asset_positions : Sequence[AssetPosition]
        Spot trades, forwards and loans.
    set_futures : frozenset[str]
        Symbols of the futures.
    cls_scenarios : Scenarios
        The scenarios.

    Returns
    -------
    tuple[frozenset[str], dict[str, NDArray[np.int64]], NDArray[np.float64], NDArray[np.float64]]
        Eligible symbols, units sold on each day by symbol, and per scenario what the assets
        bring and the resource left.
    """
    set_eligible, float_limit = _read_liquidity(cls_liquidity)
    set_assets = {cls_position.asset for cls_position in asset_positions}
    set_assets |= {cls_deposit.asset for cls_deposit in collateral_assets}
    set_symbols = {cls_asset.symbol for cls_asset in set_assets}
    require(
        len(set_symbols) == len(set_assets) and not set_symbols & set_futures,
        message="a symbol stands for two different contracts or assets",
    )
    dict_sold, list_values = _sell_deposits(collateral_assets, cls_scenarios=cls_scenarios)
    arr_assets, arr_limit = cap_illiquid(
        list_liquid=[arr_value for bool_liquid, arr_value in list_values if bool_liquid],
        list_illiquid=[arr_value for bool_liquid, arr_value in list_values if not bool_liquid],
        scenarios=len(next(iter(cls_scenarios.levels.values()))),
        limit=float_limit,
    )
    return set_eligible, dict_sold, arr_assets, arr_limit


@type_checker
def _read_liquidity(cls_liquidity: LiquidityLimit | None) -> tuple[frozenset[str], float]:
    """Return the eligible symbols and the resource available.

    Parameters
    ----------
    cls_liquidity : LiquidityLimit | None
        The liquidity resource.

    Returns
    -------
    tuple[frozenset[str], float]
        No symbol and no resource when there is none.
    """
    set_eligible: frozenset[str] = getattr(cls_liquidity, "eligible", frozenset())
    decimal_limit: Decimal = getattr(cls_liquidity, "limit", _DECIMAL_ZERO)
    return set_eligible, float(decimal_limit)


@type_checker
def _add_deposits(
    collateral_assets: Sequence[CollateralAsset],
) -> dict[tuple[Asset, bool], int]:
    """Add up the deposits of each asset.

    Parameters
    ----------
    collateral_assets : Sequence[CollateralAsset]
        Assets deposited.

    Returns
    -------
    dict[tuple[Asset, bool], int]
        Units by asset and whether it is liquid.
    """
    dict_units: dict[tuple[Asset, bool], int] = {}
    for cls_deposit in collateral_assets:
        tuple_key = (cls_deposit.asset, cls_deposit.liquid)
        dict_units[tuple_key] = dict_units.get(tuple_key, 0) + cls_deposit.quantity
    require(
        len({cls_asset for cls_asset, _ in dict_units}) == len(dict_units),
        message="an asset is deposited as liquid and as illiquid",
    )
    return dict_units


@type_checker
def _sell_deposits(
    collateral_assets: Sequence[CollateralAsset], *, cls_scenarios: Scenarios
) -> tuple[dict[str, NDArray[np.int64]], list[tuple[bool, NDArray[np.float64]]]]:
    """Sell the assets deposited, adding the deposits of one asset together.

    Parameters
    ----------
    collateral_assets : Sequence[CollateralAsset]
        Assets deposited.
    cls_scenarios : Scenarios
        The scenarios.

    Returns
    -------
    tuple[dict[str, NDArray[np.int64]], list[tuple[bool, NDArray[np.float64]]]]
        Units sold on each day by symbol, and whether each asset is liquid with its value.
    """
    dict_units = _add_deposits(collateral_assets)
    dict_sold: dict[str, NDArray[np.int64]] = {}
    list_values = []
    for (cls_asset, bool_liquid), int_units in dict_units.items():
        arr_sold, arr_value = sell_collateral(
            prices=_find_levels(
                cls_asset.risk_factor, cls_scenarios=cls_scenarios, cls_asset=cls_asset
            ),
            quantity=int_units,
            lag=cls_asset.settlement_days,
            daily_limit=int(cls_asset.daily_liquidity_limit),
        )
        dict_sold[cls_asset.symbol] = arr_sold
        list_values.append((bool_liquid, arr_value))
    return dict_sold, list_values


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
def _close_portfolio(
    dict_futures: Mapping[str, NDArray[np.float64]],
    *,
    asset_positions: Sequence[AssetPosition],
    tuple_left_out: tuple[str, ...],
    tuple_dropped: tuple[int, ...],
    cls_scenarios: Scenarios,
    dict_sold: Mapping[str, NDArray[np.int64]],
) -> dict[str, NDArray[np.float64]]:
    """Return the flows of one portfolio, closing each asset again with what it keeps.

    Parameters
    ----------
    dict_futures : Mapping[str, NDArray[np.float64]]
        Flows of every future.
    asset_positions : Sequence[AssetPosition]
        Every position in an asset.
    tuple_left_out : tuple[str, ...]
        Symbols this portfolio leaves out in part or whole.
    tuple_dropped : tuple[int, ...]
        Places of the asset positions it leaves out.
    cls_scenarios : Scenarios
        The scenarios.
    dict_sold : Mapping[str, NDArray[np.int64]]
        Units of each asset that the collateral sells on each day.

    Returns
    -------
    dict[str, NDArray[np.float64]]
        Flows by symbol.
    """
    dict_kept: dict[str, list[AssetPosition]] = {}
    for int_place, cls_position in enumerate(asset_positions):
        dict_kept.setdefault(cls_position.asset.symbol, []).extend(
            [cls_position] * (int_place not in tuple_dropped)
        )
    dict_flows = {
        str_symbol: arr_flows
        for str_symbol, arr_flows in dict_futures.items()
        if str_symbol not in tuple_left_out
    }
    dict_flows.update(
        {
            str_symbol: _close_positions(
                list_kept, scenarios=cls_scenarios, sold=dict_sold.get(str_symbol)
            )
            for str_symbol, list_kept in dict_kept.items()
            if list_kept
        }
    )
    return dict_flows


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
    dict_flows: Mapping[str, NDArray[np.float64]],
    *,
    tuple_left_out: tuple[str, ...],
    decimal_collateral: Decimal,
    set_eligible: frozenset[str],
    arr_assets: NDArray[np.float64],
    arr_limit: NDArray[np.float64],
) -> _WorstCase:
    """Return the largest loss of one portfolio among the scenarios.

    Parameters
    ----------
    dict_flows : Mapping[str, NDArray[np.float64]]
        Cash flow of each contract: a row per scenario, and a column per day.
    tuple_left_out : tuple[str, ...]
        Contracts this portfolio leaves out.
    decimal_collateral : Decimal
        Cash deposited.
    set_eligible : frozenset[str]
        Contracts eligible for the liquidity resource.
    arr_assets : NDArray[np.float64]
        What the collateral in assets brings in each scenario.
    arr_limit : NDArray[np.float64]
        Liquidity resource left for the positions in each scenario.

    Returns
    -------
    _WorstCase
        The losses, not truncated yet.
    """
    cls_losses = measure_losses(
        list(dict_flows.values()),
        collateral=float(decimal_collateral) + arr_assets,
        eligible=[dict_flows[str_symbol] for str_symbol in set_eligible & dict_flows.keys()],
        limit=arr_limit,
    )
    int_worst = find_worst_scenario(cls_losses)
    float_assets_net = (
        arr_assets[int_worst]
        + cls_losses.worst_positions[int_worst]
        + cls_losses.resource[int_worst]
    )
    return _WorstCase(
        permanent=_to_decimal(cls_losses.permanent[int_worst]),
        transitory=_to_decimal(cls_losses.transitory[int_worst]),
        scenario=int_worst,
        left_out=tuple_left_out,
        balance=_CLS_CONTEXT.add(decimal_collateral, _read_amount(float_assets_net)),
        loss=_add_once(cls_losses, int_scenario=int_worst),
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
def _add_once(cls_losses: Losses, *, int_scenario: int) -> Decimal:
    """Return the aggregate loss of one scenario, read as a decimal after the two are added.

    Parameters
    ----------
    cls_losses : Losses
        The losses per scenario.
    int_scenario : int
        The row.

    Returns
    -------
    Decimal
        Reais, zero or positive.
    """
    return _to_decimal(cls_losses.permanent[int_scenario] + cls_losses.transitory[int_scenario])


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
    return _read_amount(float_loss).copy_abs()


@type_checker
def _read_amount(float_amount: float) -> Decimal:
    """Return an amount with its sign, without the noise of binary fractions.

    Parameters
    ----------
    float_amount : float
        Reais.

    Returns
    -------
    Decimal
        The amount with 8 decimals.
    """
    return Decimal(f"{float_amount:.8f}")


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
