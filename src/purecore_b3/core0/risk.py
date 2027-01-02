"""Margin of a customer's portfolio by CORE0.

Covers listed futures of risk formulas 1 to 12, 15 to 17 and 20 to 22, with independent risk
factors and sets, listed options of formulas 60, 61, 62, 64 and 65 with their minimum margin and
bought options of formula 71,
and stocks and fixed income ETF shares in the spot and forward markets and in
securities lending, and private bonds traded to settle on D+1,
with cash collateral and one group of positions eligible for the liquidity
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
from functools import partial

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.assets import plan_sales, value_sales
from purecore_b3._internal.closeout.independent import (
    check_same_statements,
    fix_scenarios,
    pick_set_paths,
)
from purecore_b3._internal.closeout.losses import (
    Losses,
    cap_illiquid,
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
from purecore_b3._internal.closeout.option_flows import (
    check_options,
    check_written,
    find_minimum_flows,
    find_tied,
    option_cash_flows,
    unpaid_flows,
)
from purecore_b3._internal.closeout.otc_flows import (
    check_otc,
    find_otc_minimum_flows,
    find_paid_first_day,
    otc_cash_flows,
)
from purecore_b3._internal.closeout.strategy import check_common_first_day, open_quantities
from purecore_b3._internal.utils.typing import TypeChecker, type_checker
from purecore_b3._internal.validation import require
from purecore_b3.core0.assets import (
    Asset,
    AssetPosition,
    Forward,
    SpotTrade,
    _close_assets,
    _owed_after_the_first_day,
    _require_no_eligible_bond,
    _require_usable_loans,
)
from purecore_b3.core0.bonds import (
    BondTrade,
    PrivateBond,
    _close_bonds,
    _find_bond_symbols,
    _split_bonds,
)
from purecore_b3.core0.collateral import Collateral, CollateralAsset
from purecore_b3.errors import UncoveredPositionError
from purecore_b3.portfolio import (
    CollateralBalance,
    LiquidityLimit,
    MinimumMargin,
    OptionPosition,
    OtcPosition,
    Position,
    RiskResult,
    Scenarios,
)


_INT_BINARY_OPTION = 71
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
    tied : tuple[int, ...]
        Rows with the same loss and balance as ``scenario``, which is one of them.
    """

    permanent: Decimal
    transitory: Decimal
    scenario: int
    left_out: tuple[str, ...]
    balance: Decimal
    loss: Decimal
    tied: tuple[int, ...]


_Measure = tuple[partial[_WorstCase], list[OptionPosition], list[OtcPosition]]


@dataclass(frozen=True, eq=False)
class _Shared(metaclass=TypeChecker):
    """What every portfolio of one calculation shares.

    Attributes
    ----------
    scenarios : Scenarios
        The scenarios.
    collateral : Decimal
        Cash deposited.
    eligible : frozenset[str]
        Contracts eligible for the liquidity resource. Empty when some contract is in a set.
    limit : Decimal
        Largest liquidity resource available.
    minimum_margins : tuple[MinimumMargin, ...]
        The data of the minimum margin.
    deposits : dict[str, tuple[Asset, bool, NDArray[np.int64]]]
        By symbol, each asset deposited, whether it is liquid and the units sold on each day.
    owed : list[NDArray[np.float64]]
        The premiums still to pay, which every portfolio owes, also without the option.
    """

    scenarios: Scenarios
    collateral: Decimal
    eligible: frozenset[str]
    limit: Decimal
    minimum_margins: tuple[MinimumMargin, ...]
    deposits: dict[str, tuple[Asset, bool, NDArray[np.int64]]]
    owed: list[NDArray[np.float64]]


@type_checker
def calculate_risk(
    positions: Sequence[Position],
    *,
    scenarios: Scenarios,
    asset_positions: Sequence[AssetPosition | BondTrade] = (),
    option_positions: Sequence[OptionPosition] = (),
    minimum_margins: Sequence[MinimumMargin] = (),
    otc_positions: Sequence[OtcPosition] = (),
) -> RiskResult:
    """Calculate the margin of a customer's portfolio, before any collateral and resource.

    It is what B3's simulator calls ``riskWithoutCollateral``. :func:`calculate_balance` takes
    the collateral and the liquidity resource.

    Positions are taken as already marked at today's settlement price: today's adjustment is not
    part of the result.

    A borrowed asset owes the payments in ``Loan.payments``, empty by default. The package cannot
    know that one is missing, and then the margin is below B3's.

    Parameters
    ----------
    positions : Sequence[Position]
        The futures, with each contract at most once.
    scenarios : Scenarios
        The path of every risk factor the positions use.
    asset_positions : Sequence[AssetPosition | BondTrade]
        Spot trades, forwards and loans. Leave out the spot trades whose collateral the broker
        posts. A ``BondTrade`` settles on D+1; a failed delivery of a bond is not covered and
        must not be passed as one.
    option_positions : Sequence[OptionPosition]
        Listed options. A premium still to pay goes in ``unpaid_premium``, or the margin can be
        below B3's.
    minimum_margins : Sequence[MinimumMargin]
        One per underlying with written options.
    otc_positions : Sequence[OtcPosition]
        Swaps, forwards and flexible options with financial settlement.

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
        cls_collateral=Collateral(cash=_DECIMAL_ZERO, assets=()),
        cls_liquidity=None,
        asset_positions=asset_positions,
        option_positions=option_positions,
        minimum_margins=minimum_margins,
        otc_positions=otc_positions,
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
    collateral: Decimal | Collateral,
    liquidity: LiquidityLimit | None = None,
    asset_positions: Sequence[AssetPosition | BondTrade] = (),
    option_positions: Sequence[OptionPosition] = (),
    minimum_margins: Sequence[MinimumMargin] = (),
    otc_positions: Sequence[OtcPosition] = (),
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
    collateral : Decimal | Collateral
        Cash in reais the customer has deposited, or a ``Collateral`` with cash and assets.
    liquidity : LiquidityLimit | None
        The liquidity resource: a ``LiquidityResource`` when some position is eligible for it.
        Without one the resource is zero, and illiquid collateral is worth nothing.
    asset_positions : Sequence[AssetPosition | BondTrade]
        Spot trades, forwards and loans.
    option_positions : Sequence[OptionPosition]
        Listed options. A premium still to pay goes in ``unpaid_premium``, or the margin can be
        below B3's.
    minimum_margins : Sequence[MinimumMargin]
        One per underlying with written options.
    otc_positions : Sequence[OtcPosition]
        Swaps, forwards and flexible options with financial settlement.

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
    if isinstance(collateral, Decimal):
        collateral = Collateral(cash=collateral, assets=())
    cls_worst = _find_worst_portfolio(
        positions,
        cls_scenarios=scenarios,
        cls_collateral=collateral,
        cls_liquidity=liquidity,
        asset_positions=asset_positions,
        option_positions=option_positions,
        minimum_margins=minimum_margins,
        otc_positions=otc_positions,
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
    cls_collateral: Collateral,
    cls_liquidity: LiquidityLimit | None,
    asset_positions: Sequence[AssetPosition | BondTrade],
    option_positions: Sequence[OptionPosition],
    minimum_margins: Sequence[MinimumMargin],
    otc_positions: Sequence[OtcPosition],
) -> _WorstCase:
    """Return the worst case among the portfolios to measure, equations 7.18 to 7.21.

    Parameters
    ----------
    positions : Sequence[Position]
        The portfolio.
    cls_scenarios : Scenarios
        The scenarios.
    cls_collateral : Collateral
        Cash and assets deposited.
    cls_liquidity : LiquidityLimit | None
        The liquidity resource.
    asset_positions : Sequence[AssetPosition | BondTrade]
        Spot trades, forwards and loans.
    option_positions : Sequence[OptionPosition]
        The options.
    minimum_margins : Sequence[MinimumMargin]
        The data of the minimum margin.
    otc_positions : Sequence[OtcPosition]
        Swaps, forwards and flexible options with financial settlement.

    Returns
    -------
    _WorstCase
        The losses, not truncated yet.
    """
    tuple_otc, tuple_options = tuple(otc_positions), tuple(option_positions)
    tuple_positions = tuple(positions)
    tuple_assets, tuple_bonds = _split_bonds(asset_positions)
    tuple_live = tuple(p for p in tuple_assets if not (isinstance(p, SpotTrade) and p.settled))
    set_all = _check_portfolio(
        tuple_positions,
        option_positions=tuple_options,
        asset_positions=tuple_assets,
        live_positions=tuple_live,
        cls_scenarios=cls_scenarios,
        collateral_assets=tuple(cls_collateral.assets),
        otc_positions=tuple_otc,
        bond_trades=tuple_bonds,
    )
    set_eligible, decimal_limit = _read_liquidity(
        cls_liquidity,
        list_sets=[p.future.independent_set for p in tuple_positions]
        + [p.asset.independent_set for p in tuple_live],
        set_held=set_all,
    )
    check_otc(
        tuple_otc,
        cls_scenarios=cls_scenarios,
        set_fixed=_find_fixed_factors(
            tuple_positions,
            asset_positions=tuple_live,
            deposited=tuple(cls_deposit.asset for cls_deposit in cls_collateral.assets),
        ),
        set_eligible=set_eligible,
        listed=[p.option for p in tuple_options],
    )
    cls_shared = _Shared(
        cls_scenarios,
        cls_collateral.cash,
        set_eligible,
        decimal_limit,
        tuple(minimum_margins),
        _plan_deposits(cls_collateral.assets, int_horizon=cls_scenarios.horizon),
        unpaid_flows(tuple_options, cls_scenarios=cls_scenarios),
    )
    list_measures = _list_measures(
        tuple_positions,
        option_positions=tuple_options,
        asset_positions=tuple_assets,
        otc_positions=tuple_otc,
        bond_trades=tuple_bonds,
        cls_shared=cls_shared,
    )
    return _apply_minimum(list_measures, cls_shared=cls_shared)


@type_checker
def _list_measures(
    positions: tuple[Position, ...],
    *,
    option_positions: tuple[OptionPosition, ...],
    asset_positions: tuple[AssetPosition, ...],
    otc_positions: tuple[OtcPosition, ...],
    bond_trades: tuple[BondTrade, ...],
    cls_shared: _Shared,
) -> list[_Measure]:
    """Return how to measure each portfolio, equations 7.18 and 7.19.

    Parameters
    ----------
    positions : tuple[Position, ...]
        The futures.
    option_positions : tuple[OptionPosition, ...]
        The options.
    asset_positions : tuple[AssetPosition, ...]
        The positions in assets.
    otc_positions : tuple[OtcPosition, ...]
        The contracts over the counter.
    bond_trades : tuple[BondTrade, ...]
        The trades in private bonds.
    cls_shared : _Shared
        What every portfolio shares.

    Returns
    -------
    list[_Measure]
        How to measure each portfolio, its options and its contracts over the counter.
    """
    return [
        (
            partial(
                _find_worst_case,
                [p for p in positions if p.future.symbol not in tuple_out],
                option_positions=[p for p in option_positions if p.option.symbol not in tuple_out],
                asset_positions=[
                    cls_position
                    for int_place, cls_position in enumerate(asset_positions)
                    if int_place not in tuple_dropped
                ]
                + _owed_after_the_first_day([asset_positions[i] for i in tuple_dropped]),
                otc_positions=[p for p in otc_positions if p.contract.symbol not in tuple_out],
                bond_trades=[p for p in bond_trades if p.bond.symbol not in tuple_out],
                tuple_left_out=tuple_out,
                cls_shared=cls_shared,
            ),
            [p for p in option_positions if p.option.symbol not in tuple_out],
            [p for p in otc_positions if p.contract.symbol not in tuple_out],
        )
        for tuple_out, tuple_dropped in _portfolios_to_measure(
            (*positions, *option_positions, *otc_positions),
            asset_positions=asset_positions,
            paid_first_day=find_paid_first_day(otc_positions, cls_scenarios=cls_shared.scenarios),
            bond_symbols=tuple(dict.fromkeys(p.bond.symbol for p in bond_trades)),
        )
    ]


@type_checker
def _apply_minimum(
    list_measures: list[_Measure],
    *,
    cls_shared: _Shared,
) -> _WorstCase:
    """Return the worst portfolio, with the minimum margin applied to it, equation 7.21.

    The minimum margin comes after the sub-portfolios. Portfolios tied as the worst all take it,
    so that their order decides nothing.

    Parameters
    ----------
    list_measures : list[_Measure]
        How to measure each portfolio, its options and its contracts over the counter.
    cls_shared : _Shared
        What every portfolio shares.

    Returns
    -------
    _WorstCase
        The losses, not truncated yet.
    """
    list_cases = [fn_measure() for fn_measure, _, _ in list_measures]
    cls_worst = max(list_cases, key=_rank_case)
    list_with_minimum = [
        fn_measure(list_minimum=list_flows)
        for (fn_measure, list_options, list_otc), cls_case in zip(
            list_measures, list_cases, strict=True
        )
        if _rank_case(cls_case) == _rank_case(cls_worst)
        for list_flows in [
            find_minimum_flows(
                list_options,
                cls_scenarios=cls_shared.scenarios,
                minimum_margins=cls_shared.minimum_margins,
                int_rows=cls_case.tied,
            )
            + find_otc_minimum_flows(
                list_otc,
                cls_scenarios=cls_shared.scenarios,
                minimum_margins=cls_shared.minimum_margins,
                int_rows=cls_case.tied,
            )
        ]
        if list_flows
    ]
    return max([cls_worst, *list_with_minimum], key=_rank_case)


@type_checker
def _check_portfolio(
    positions: tuple[Position, ...],
    *,
    option_positions: tuple[OptionPosition, ...],
    asset_positions: tuple[AssetPosition, ...],
    live_positions: tuple[AssetPosition, ...],
    cls_scenarios: Scenarios,
    collateral_assets: tuple[CollateralAsset, ...],
    otc_positions: tuple[OtcPosition, ...],
    bond_trades: tuple[BondTrade, ...],
) -> frozenset[str]:
    """Refuse a portfolio this version cannot measure.

    Parameters
    ----------
    positions : tuple[Position, ...]
        The futures.
    option_positions : tuple[OptionPosition, ...]
        The options.
    asset_positions : tuple[AssetPosition, ...]
        The positions in assets.
    live_positions : tuple[AssetPosition, ...]
        The positions in assets without the settled spot trades.
    cls_scenarios : Scenarios
        The scenarios.
    collateral_assets : tuple[CollateralAsset, ...]
        Assets deposited.
    otc_positions : tuple[OtcPosition, ...]
        The contracts over the counter.
    bond_trades : tuple[BondTrade, ...]
        The trades in private bonds.

    Returns
    -------
    frozenset[str]
        Every symbol of a position.
    """
    require(
        len((*positions, *asset_positions, *option_positions, *otc_positions, *bond_trades)) > 0,
        message="the portfolio has no position",
    )
    check_common_first_day((*positions, *option_positions))
    for cls_position in positions:
        check_coverage(cls_position.future)
        check_source_levels(cls_position.future, cls_scenarios=cls_scenarios)
    check_same_statements(positions)
    tuple_contracts: tuple[Position | OptionPosition | OtcPosition, ...] = (
        *positions,
        *option_positions,
        *otc_positions,
    )
    set_symbols = {p.contract.symbol for p in tuple_contracts}
    require(
        len(set_symbols) == len(tuple_contracts),
        message="a contract appears twice: add its quantities first",
    )
    set_assets = _find_symbols(asset_positions, set_futures=frozenset(set_symbols))
    _find_symbols((*asset_positions, *collateral_assets), set_futures=frozenset(set_symbols))
    set_bonds = _find_bond_symbols(
        bond_trades,
        set_taken=frozenset(set_symbols)
        | set_assets
        | {cls_deposit.asset.symbol for cls_deposit in collateral_assets},
    )
    _require_no_deposit_set(collateral_assets)
    tuple_deposited = tuple(cls_deposit.asset for cls_deposit in collateral_assets)
    _require_same_factors(
        positions,
        asset_positions=live_positions,
        deposited=(*tuple_deposited, *(p.bond for p in bond_trades)),
        set_interest=_find_interest_factors(live_positions, horizon=cls_scenarios.horizon),
    )
    _require_usable_loans(asset_positions, horizon=cls_scenarios.horizon)
    check_options(
        option_positions,
        cls_scenarios=cls_scenarios,
        set_fixed=_find_fixed_factors(
            positions, asset_positions=live_positions, deposited=tuple_deposited
        ),
    )
    check_written(option_positions)
    return set_assets | set_symbols | set_bonds


@type_checker
def _find_symbols(
    asset_positions: Sequence[AssetPosition | CollateralAsset], *, set_futures: frozenset[str]
) -> frozenset[str]:
    """Return the symbols of the assets, one asset for each.

    Parameters
    ----------
    asset_positions : Sequence[AssetPosition | CollateralAsset]
        Spot trades, forwards, loans and assets deposited.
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
        sum(dict_units.values()) <= 10**15,
        message="the collateral quantities are too large to add up",
    )
    require(
        len({cls_asset for cls_asset, _ in dict_units}) == len(dict_units),
        message="an asset is deposited as liquid and as illiquid",
    )
    return dict_units


@type_checker
def _plan_deposits(
    collateral_assets: Sequence[CollateralAsset], *, int_horizon: int
) -> dict[str, tuple[Asset, bool, NDArray[np.int64]]]:
    """Plan the sale of the assets deposited, adding the deposits of one asset together.

    Parameters
    ----------
    collateral_assets : Sequence[CollateralAsset]
        Assets deposited.
    int_horizon : int
        Last day of the closeout.

    Returns
    -------
    dict[str, tuple[Asset, bool, NDArray[np.int64]]]
        By symbol, the asset, whether it is liquid and the units sold on each day.
    """
    return {
        cls_asset.symbol: (
            cls_asset,
            bool_liquid,
            plan_sales(
                horizon=int_horizon,
                quantity=int_units,
                lag=cls_asset.settlement_days,
                daily_limit=int(cls_asset.daily_liquidity_limit),
            ),
        )
        for (cls_asset, bool_liquid), int_units in _add_deposits(collateral_assets).items()
    }


@type_checker
def _require_no_deposit_set(collateral_assets: Sequence[CollateralAsset]) -> None:
    """Refuse collateral in an asset of an independent set of factors.

    No page says in which measure of a set the sale of a collateral enters.

    Parameters
    ----------
    collateral_assets : Sequence[CollateralAsset]
        Assets deposited.

    Raises
    ------
    UncoveredPositionError
        If one is in a set.
    """
    if any(cls_deposit.asset.independent_set is not None for cls_deposit in collateral_assets):
        raise UncoveredPositionError(
            "collateral of an asset in an independent set of factors is not covered"
        )


@type_checker
def _value_deposits(
    deposits: dict[str, tuple[Asset, bool, NDArray[np.int64]]],
    *,
    dict_prices: dict[str, NDArray[np.float64]],
) -> list[tuple[bool, NDArray[np.float64]]]:
    """Return what each asset deposited brings in one portfolio.

    Parameters
    ----------
    deposits : dict[str, tuple[Asset, bool, NDArray[np.int64]]]
        The assets deposited and their sales.
    dict_prices : dict[str, NDArray[np.float64]]
        Price of each asset in this portfolio.

    Returns
    -------
    list[tuple[bool, NDArray[np.float64]]]
        Whether each asset is liquid, and its value in every scenario.
    """
    return [
        (bool_liquid, value_sales(dict_prices[str_symbol], sold=arr_sold))
        for str_symbol, (_, bool_liquid, arr_sold) in deposits.items()
    ]


@type_checker
def _count_deposits(
    list_values: Sequence[tuple[bool, NDArray[np.float64]]],
    *,
    int_scenario: int,
    decimal_limit: Decimal,
) -> tuple[Decimal, Decimal]:
    """Return what the collateral in assets is worth in one scenario, and the resource left.

    Illiquid collateral counts only up to the liquidity resource, which it uses, equations 7.6,
    7.7 and 7.14.

    Parameters
    ----------
    list_values : Sequence[tuple[bool, NDArray[np.float64]]]
        Whether each asset is liquid, and its value in every scenario.
    int_scenario : int
        The row.
    decimal_limit : Decimal
        The liquidity resource of the customer.

    Returns
    -------
    tuple[Decimal, Decimal]
        Reais the collateral brings, and reais of resource left.
    """
    dict_sums = {True: _DECIMAL_ZERO, False: _DECIMAL_ZERO}
    for bool_liquid, arr_value in list_values:
        dict_sums[bool_liquid] = _CLS_CONTEXT.add(
            dict_sums[bool_liquid], Decimal(float(arr_value[int_scenario]))
        )
    decimal_used = min(dict_sums[False], decimal_limit)
    return (
        _CLS_CONTEXT.add(dict_sums[True], decimal_used),
        _CLS_CONTEXT.subtract(decimal_limit, decimal_used),
    )


@type_checker
def _require_same_factors(
    positions: Sequence[Position],
    *,
    asset_positions: Sequence[AssetPosition],
    set_interest: frozenset[str],
    deposited: Sequence[Asset | PrivateBond] = (),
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
    deposited : Sequence[Asset | PrivateBond]
        Assets deposited as collateral, and the bonds traded.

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
    list_assets = [p.asset for p in asset_positions] + list(deposited)
    set_statements = {
        (cls_asset.risk_factor, cls_asset.independent, cls_asset.independent_set)
        for cls_asset in list_assets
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
        set_assets=frozenset(cls_asset.risk_factor for cls_asset in list_assets),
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
    cls_liquidity: LiquidityLimit | None,
    *,
    list_sets: Sequence[str | None],
    set_held: frozenset[str],
) -> tuple[frozenset[str], Decimal]:
    """Return the eligible symbols and the resource available.

    Parameters
    ----------
    cls_liquidity : LiquidityLimit | None
        The liquidity resource.
    list_sets : Sequence[str | None]
        The independent set of every position, or ``None``.
    set_held : frozenset[str]
        Every symbol of a position.

    Returns
    -------
    tuple[frozenset[str], Decimal]
        No symbol and no resource when there is none.
    """
    if cls_liquidity is None:
        return frozenset(), _DECIMAL_ZERO
    _require_no_set(list_sets)
    set_eligible: frozenset[str] = getattr(cls_liquidity, "eligible", frozenset())
    require(
        set_eligible <= set_held,
        message=f"eligible symbols with no position: {sorted(set_eligible - set_held)}",
    )
    return set_eligible, cls_liquidity.limit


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
    positions: Sequence[Position | OptionPosition | OtcPosition],
    *,
    asset_positions: Sequence[AssetPosition],
    paid_first_day: tuple[str, ...],
    bond_symbols: tuple[str, ...] = (),
) -> list[tuple[tuple[str, ...], tuple[int, ...]]]:
    """Return what each calculation leaves out, equations 7.18 and 7.19.

    Parameters
    ----------
    positions : Sequence[Position | OptionPosition | OtcPosition]
        Every future, option and contract.
    asset_positions : Sequence[AssetPosition]
        Every position in an asset.
    paid_first_day : tuple[str, ...]
        Contracts over the counter that settle on D+1.
    bond_symbols : tuple[str, ...]
        Private bonds traded, which all settle on D+1.

    Returns
    -------
    list[tuple[tuple[str, ...], tuple[int, ...]]]
        For each portfolio, the symbols it leaves out and the places of the asset positions it
        leaves out. The whole portfolio comes first, and an empty one is not measured.
    """
    tuple_near = tuple(
        cls_position.contract.symbol
        for cls_position in positions
        if _is_near_maturity(cls_position)
    )
    tuple_first = tuple(
        int_place
        for int_place, cls_position in enumerate(asset_positions)
        if cls_position.settles_first_day
    )
    dict_portfolios = dict.fromkeys(
        (tuple_futures + tuple_paid, tuple_places)
        for tuple_paid, tuple_places in (((), ()), (paid_first_day + bond_symbols, tuple_first))
        for tuple_futures in ((), tuple_near)
    )
    int_whole = len(positions) + len(asset_positions) + len(bond_symbols)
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
def _is_near_maturity(cls_position: Position | OptionPosition | OtcPosition) -> bool:
    """Return whether the contract is also left out in a second calculation.

    Parameters
    ----------
    cls_position : Position | OptionPosition | OtcPosition
        The position.

    Returns
    -------
    bool
        Whether it is near maturity. Never for a contract over the counter: only listed
        derivatives are left out, section 7.6.8, p. 342. Never for an option whose flows do not
        depend on the scenarios, manual of 30/11/2026, section 7.6.8, p. 373.
    """
    return (
        not isinstance(cls_position, OtcPosition)
        and getattr(cls_position.contract, "formula_id", None) != _INT_BINARY_OPTION
        and cls_position.contract.days_to_maturity <= cls_position.contract.near_maturity_days
    )


@type_checker
def _find_fixed_factors(
    positions: Sequence[Position],
    *,
    asset_positions: Sequence[AssetPosition],
    deposited: Sequence[Asset],
) -> frozenset[str]:
    """Return the factors some future or asset declares independent or in a set.

    Parameters
    ----------
    positions : Sequence[Position]
        The futures.
    asset_positions : Sequence[AssetPosition]
        The positions in assets.
    deposited : Sequence[Asset]
        Assets deposited as collateral.

    Returns
    -------
    frozenset[str]
        Names of the factors.
    """
    set_futures = {
        str_factor
        for p in positions
        for int_qualifier, str_factor in p.future.risk_factors.items()
        if int_qualifier in p.future.independent_factors or p.future.independent_set is not None
    }
    set_assets = {
        cls_asset.risk_factor
        for cls_asset in [p.asset for p in asset_positions] + list(deposited)
        if cls_asset.independent or cls_asset.independent_set is not None
    }
    return frozenset(set_futures | set_assets)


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
    arr_adjustments = daily_adjustments(cls_position.future, cls_scenarios=cls_scenarios)
    return settle_next_day(scale_adjustments(arr_adjustments, arr_open=arr_open))


@type_checker
def _close_with_deposits(
    asset_positions: Sequence[AssetPosition], *, cls_shared: _Shared
) -> tuple[
    dict[str, NDArray[np.float64]],
    list[tuple[bool, NDArray[np.float64]]],
    NDArray[np.float64],
    NDArray[np.float64],
]:
    """Close the assets of one portfolio together with the assets deposited.

    Parameters
    ----------
    asset_positions : Sequence[AssetPosition]
        The positions in assets of this portfolio.
    cls_shared : _Shared
        What every portfolio shares.

    Returns
    -------
    tuple
        Flows by symbol, the value of each deposit with whether it is liquid, what the
        collateral brings in each scenario and the liquidity resource it leaves.
    """
    _require_no_eligible_bond(asset_positions, eligible=cls_shared.eligible)
    dict_assets, dict_prices = _close_assets(
        asset_positions,
        scenarios=cls_shared.scenarios,
        deposits={s: (a, sold) for s, (a, _, sold) in cls_shared.deposits.items()},
    )
    list_values = _value_deposits(cls_shared.deposits, dict_prices=dict_prices)
    arr_assets, arr_limit = cap_illiquid(
        list_liquid=[arr_value for bool_liquid, arr_value in list_values if bool_liquid],
        list_illiquid=[arr for bool_liquid, arr in list_values if not bool_liquid],
        scenarios=len(next(iter(cls_shared.scenarios.levels.values()))),
        limit=float(cls_shared.limit),
    )
    return dict_assets, list_values, arr_assets, arr_limit


@type_checker
def _find_worst_case(
    positions: Sequence[Position],
    *,
    option_positions: Sequence[OptionPosition],
    asset_positions: Sequence[AssetPosition],
    tuple_left_out: tuple[str, ...],
    cls_shared: _Shared,
    list_minimum: Sequence[tuple[frozenset[str], NDArray[np.float64]]] = (),
    otc_positions: Sequence[OtcPosition] = (),
    bond_trades: Sequence[BondTrade] = (),
) -> _WorstCase:
    """Return the largest loss of one portfolio among the scenarios.

    The scenarios are ordered without the cash: an amount equal in every row moves no row
    ahead of another, and as a float it would round the losses. The collateral in assets and
    the limit of the liquidity resource are floats only for that order: what is reported
    adds and subtracts them in ``Decimal``.

    Parameters
    ----------
    positions : Sequence[Position]
        The futures of this portfolio.
    option_positions : Sequence[OptionPosition]
        Its options.
    asset_positions : Sequence[AssetPosition]
        Its positions in assets.
    tuple_left_out : tuple[str, ...]
        Contracts this portfolio leaves out.
    cls_shared : _Shared
        What every portfolio shares.
    list_minimum : Sequence[tuple[frozenset[str], NDArray[np.float64]]]
        Payments of the minimum margin, with the written options of each set.
    otc_positions : Sequence[OtcPosition]
        Swaps, forwards and flexible options with financial settlement.
    bond_trades : Sequence[BondTrade]
        Spot trades in private bonds.

    Returns
    -------
    _WorstCase
        The losses, not truncated yet.
    """
    dict_options = {
        p.option.symbol: option_cash_flows(p, cls_scenarios=cls_shared.scenarios)
        for p in option_positions
    }
    list_extra = [*dict_options.values(), *(arr_flows for _, arr_flows in list_minimum)]
    list_extra += [otc_cash_flows(p, cls_scenarios=cls_shared.scenarios) for p in otc_positions]
    list_extra += cls_shared.owed
    list_extra += _close_bonds(
        bond_trades, scenarios=cls_shared.scenarios, eligible=cls_shared.eligible
    )
    list_flows = _portfolio_flows(positions, cls_scenarios=cls_shared.scenarios)
    dict_assets, list_values, arr_assets, arr_limit = _close_with_deposits(
        asset_positions, cls_shared=cls_shared
    )
    dict_sets = {p.asset.symbol: p.asset.independent_set for p in asset_positions}
    list_picked = pick_set_paths(
        [p.future.independent_set for p in positions]
        + [dict_sets[str_symbol] for str_symbol in dict_assets]
        + [None] * len(list_extra),
        list_flows=[*list_flows, *dict_assets.values(), *list_extra],
    )
    list_eligible = _select_eligible(
        {
            **{
                cls_position.future.symbol: arr_flows
                for cls_position, arr_flows in zip(positions, list_flows, strict=True)
            },
            **dict_assets,
            **dict_options,
        },
        list_minimum=list_minimum,
        set_eligible=cls_shared.eligible,
    )
    cls_losses = measure_losses(
        list_picked, collateral=arr_assets, eligible=list_eligible, limit=arr_limit
    )
    int_worst = find_worst_scenario(cls_losses)
    decimal_assets, decimal_left = _count_deposits(
        list_values, int_scenario=int_worst, decimal_limit=cls_shared.limit
    )
    return _report_case(
        measure_losses(list_picked, eligible=list_eligible),
        int_scenario=int_worst,
        decimal_collateral=cls_shared.collateral,
        decimal_assets=decimal_assets,
        decimal_left=decimal_left,
        tuple_left_out=tuple_left_out,
        tuple_tied=find_tied(cls_losses, int_worst=int_worst),
    )


@type_checker
def _report_case(
    cls_plain: Losses,
    *,
    int_scenario: int,
    decimal_collateral: Decimal,
    decimal_assets: Decimal,
    decimal_left: Decimal,
    tuple_left_out: tuple[str, ...],
    tuple_tied: tuple[int, ...],
) -> _WorstCase:
    """Return the amounts of the chosen scenario, added and subtracted in ``Decimal``.

    Parameters
    ----------
    cls_plain : Losses
        The losses of the positions alone, without any collateral.
    int_scenario : int
        The row.
    decimal_collateral : Decimal
        Cash deposited.
    decimal_assets : Decimal
        What the collateral in assets brings.
    decimal_left : Decimal
        Liquidity resource left for the positions.
    tuple_left_out : tuple[str, ...]
        Contracts the portfolio leaves out.
    tuple_tied : tuple[int, ...]
        Rows with the same loss and balance as the chosen one.

    Returns
    -------
    _WorstCase
        The losses, not truncated yet.
    """
    float_permanent = cls_plain.permanent[int_scenario]
    float_dip = cls_plain.worst_positions[int_scenario] - float_permanent
    decimal_resource = min(Decimal(float(cls_plain.needed[int_scenario])), decimal_left)
    decimal_held = _CLS_CONTEXT.add(decimal_collateral, decimal_assets)
    decimal_cover = _CLS_CONTEXT.add(decimal_held, decimal_resource)
    decimal_over = max(
        _CLS_CONTEXT.add(decimal_held, Decimal(float(float_permanent))), _DECIMAL_ZERO
    )
    decimal_balance = _CLS_CONTEXT.add(
        decimal_cover, Decimal(float(cls_plain.worst_positions[int_scenario]))
    )
    return _WorstCase(
        permanent=_to_decimal(float_permanent, cover=decimal_held),
        transitory=_to_decimal(float_dip, cover=_CLS_CONTEXT.add(decimal_over, decimal_resource)),
        scenario=int_scenario,
        left_out=tuple_left_out,
        balance=_read_amount(decimal_balance),
        loss=_to_decimal(float_permanent + float_dip, cover=decimal_cover),
        tied=tuple_tied,
    )


@type_checker
def _select_eligible(
    dict_flows: dict[str, NDArray[np.float64]],
    *,
    list_minimum: Sequence[tuple[frozenset[str], NDArray[np.float64]]],
    set_eligible: frozenset[str],
) -> list[NDArray[np.float64]]:
    """Return the flows of the positions eligible for the liquidity resource.

    Parameters
    ----------
    dict_flows : dict[str, NDArray[np.float64]]
        Flows of every future, asset and option, by symbol.
    list_minimum : Sequence[tuple[frozenset[str], NDArray[np.float64]]]
        Payments of the minimum margin, with the written options of each set.
    set_eligible : frozenset[str]
        Eligible symbols.

    Returns
    -------
    list[NDArray[np.float64]]
        The eligible flows.
    """
    return [arr_flows for symbol, arr_flows in dict_flows.items() if symbol in set_eligible] + [
        arr_flows
        for set_written, arr_flows in list_minimum
        if _is_eligible_set(set_written, arr_flows=arr_flows, set_eligible=set_eligible)
    ]


@type_checker
def _is_eligible_set(
    set_written: frozenset[str], *, arr_flows: NDArray[np.float64], set_eligible: frozenset[str]
) -> bool:
    """Return whether what the minimum margin changes in a set is eligible.

    ``M*`` takes the place of the value of the written options of the set, so the change is
    eligible when they all are.

    Parameters
    ----------
    set_written : frozenset[str]
        Written options of the set.
    arr_flows : NDArray[np.float64]
        What the rule changes.
    set_eligible : frozenset[str]
        Eligible symbols.

    Returns
    -------
    bool
        Whether every written option is eligible.

    Raises
    ------
    UncoveredPositionError
        If only some are, and the rule changes the set.
    """
    bool_whole = set_written <= set_eligible
    if not bool_whole and set_written & set_eligible and arr_flows.any():
        raise UncoveredPositionError(
            "minimum margin of a set with eligible and ineligible written options is not "
            f"covered: {', '.join(sorted(set_written))}"
        )
    return bool_whole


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
