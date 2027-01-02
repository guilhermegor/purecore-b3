"""CORE2, section 7.9. The manual prints no worked example, so the oracle is equation 7.37.

A purchase at 10 with the price flat loses nothing but needs ``10 * quantity`` until the stock it
brought is sold: a transitory loss. A price of 9 turns one tenth of it into a permanent loss.
"""

from dataclasses import replace
from decimal import Decimal
from itertools import combinations

import numpy as np
import pytest

from purecore_b3 import (
    DiTerms,
    Option,
    OptionPosition,
    Scenarios,
    UncoveredPositionError,
)
from purecore_b3.core0 import calculate_risk as calculate_customer_risk
from purecore_b3.core2 import (
    Asset,
    Forward,
    LiquidityResource,
    Loan,
    SpotTrade,
    calculate_risk,
)


STOCK = Asset(
    symbol="PETR4",
    risk_factor="petr4",
    settlement_days=2,
    daily_liquidity_limit=Decimal(1000000),
    independent=False,
    independent_set=None,
)
OTHER = Asset(
    symbol="VALE3",
    risk_factor="vale3",
    settlement_days=2,
    daily_liquidity_limit=Decimal(1000000),
    independent=False,
    independent_set=None,
)


def _scenarios(*tuple_prices: tuple[int, int]) -> Scenarios:
    """Return one row for each pair of prices of the two stocks, from D+1 on.

    Parameters
    ----------
    *tuple_prices : tuple[int, int]
        Price of each stock in one scenario; today both are 10.

    Returns
    -------
    Scenarios
        The scenarios, up to D+10.
    """
    return Scenarios(
        {
            str_factor: np.array(
                [[10] + [tuple_row[int_stock]] * 10 for tuple_row in tuple_prices], dtype=float
            )
            for int_stock, str_factor in enumerate(("petr4", "vale3"))
        }
    )


def _trade(int_quantity: int, *, asset: Asset = STOCK, int_day: int = 2) -> SpotTrade:
    """Return a trade at 10 that is still to settle.

    Parameters
    ----------
    int_quantity : int
        Units, negative when sold.
    asset : Asset
        The stock.
    int_day : int
        Settlement day.

    Returns
    -------
    SpotTrade
        The trade.
    """
    return SpotTrade(
        asset=asset,
        quantity=int_quantity,
        settled=False,
        settlement_day=int_day,
        price=Decimal(10),
    )


def _each_customer(dict_customers: dict, *, tuple_row: tuple[int, int]) -> list:
    """Return the margin of each customer alone in one scenario, as CORE0 measures it.

    Parameters
    ----------
    dict_customers : dict
        Trades of each customer.
    tuple_row : tuple[int, int]
        Prices of the scenario.

    Returns
    -------
    list
        One result per customer.
    """
    return [
        calculate_customer_risk([], scenarios=_scenarios(tuple_row), asset_positions=list_own)
        for list_own in dict_customers.values()
    ]


FLAT = _scenarios((10, 10))


def test_adds_only_the_customers_that_lose_most() -> None:
    """Of three purchases, the two largest are added."""
    dict_customers = {"a": [_trade(30)], "b": [_trade(20)], "c": [_trade(10)]}
    cls_result = calculate_risk(dict_customers, scenarios=FLAT, defaulting_customers=2)
    assert (cls_result.risk, cls_result.permanent_loss, cls_result.transitory_loss) == (
        Decimal(500),
        Decimal(0),
        Decimal(500),
    )


def test_fewer_customers_than_n_are_all_added() -> None:
    """With N above the number of customers, the subset is all of them."""
    cls_result = calculate_risk({"a": [_trade(30)]}, scenarios=FLAT, defaulting_customers=5)
    assert cls_result.risk == Decimal(300)


def test_one_customers_gain_offsets_nothing_of_another() -> None:
    """A buyer and a seller of the same stock do not net: equation 7.36 adds losses."""
    cls_scenarios = _scenarios((8, 10))
    dict_customers = {"a": [_trade(10)], "b": [_trade(-10)]}
    cls_result = calculate_risk(dict_customers, scenarios=cls_scenarios, defaulting_customers=2)
    cls_buyer = calculate_customer_risk(
        [], scenarios=cls_scenarios, asset_positions=dict_customers["a"]
    )
    cls_seller = calculate_customer_risk(
        [], scenarios=cls_scenarios, asset_positions=dict_customers["b"]
    )
    assert cls_result.risk == cls_buyer.risk + cls_seller.risk


def test_the_subset_is_picked_in_each_scenario() -> None:
    """Customers that lose in different scenarios are never added together as if in one."""
    cls_scenarios = _scenarios((5, 10), (10, 5))
    dict_customers = {"a": [_trade(10)], "b": [_trade(10, asset=OTHER)]}
    cls_result = calculate_risk(dict_customers, scenarios=cls_scenarios, defaulting_customers=2)
    assert (cls_result.risk, cls_result.permanent_loss) == (Decimal(200), Decimal(50))


def test_resource_covers_the_transitory_losses_together() -> None:
    """One resource of 100 covers 100 of the 200 the two customers need, not 100 of each."""
    cls_result = calculate_risk(
        {"a": [_trade(10)], "b": [_trade(10)]},
        scenarios=FLAT,
        defaulting_customers=2,
        liquidity=LiquidityResource(limit=Decimal(100), eligible=frozenset({"PETR4"})),
    )
    assert (cls_result.risk, cls_result.transitory_loss) == (Decimal(100), Decimal(100))


@pytest.mark.parametrize("int_seed", range(20))
def test_practical_rule_gives_the_worst_subset(int_seed: int) -> None:
    """Equations 7.36.A, 7.36.B and 7.39 give the worst of every subset, equation 7.37."""
    cls_random = np.random.default_rng(int_seed)
    int_subset = int(cls_random.integers(2, 4))
    decimal_limit = Decimal(int(cls_random.integers(0, 400)))
    dict_customers = {
        str(int_customer): [
            _trade(int(cls_random.integers(1, 30)) * int(cls_random.choice((-1, 1))), asset=a)
            for a in (STOCK, OTHER)
        ]
        for int_customer in range(6)
    }
    list_prices = [tuple(int(v) for v in cls_random.integers(5, 16, 2)) for _ in range(4)]
    list_expected = [
        sum(c.permanent_loss for c in tuple_subset)
        + max(sum(c.transitory_loss for c in tuple_subset) - decimal_limit, Decimal(0))
        for tuple_row in list_prices
        for tuple_subset in combinations(
            _each_customer(dict_customers, tuple_row=tuple_row), int_subset
        )
    ]
    cls_result = calculate_risk(
        dict_customers,
        scenarios=_scenarios(*list_prices),
        defaulting_customers=int_subset,
        liquidity=LiquidityResource(limit=decimal_limit, eligible=frozenset({"PETR4", "VALE3"})),
    )
    assert cls_result.risk == max(list_expected)


def test_worse_without_what_settles_on_d1() -> None:
    """Section 7.9.4: without the D+1 purchase, its stock no longer covers the D+2 sale."""
    cls_result = calculate_risk(
        {"a": [_trade(10, int_day=1), _trade(-10)]},
        scenarios=_scenarios((30, 10)),
        defaulting_customers=2,
    )
    assert (cls_result.risk, cls_result.left_out) == (Decimal(200), ("PETR4",))


@pytest.mark.parametrize(
    "cls_position",
    [
        Forward(asset=STOCK, quantity=1, price=Decimal(10), maturity=5),
        Loan(asset=STOCK, quantity=1, maturity=5, grace=None),
    ],
)
def test_what_the_customer_must_collateralise_raises(cls_position: object) -> None:
    """Section 1.2.1: only the spot market can be collateralised by the participant."""
    with pytest.raises(UncoveredPositionError):
        calculate_risk({"a": [cls_position]}, scenarios=FLAT, defaulting_customers=2)


def test_resource_with_an_ineligible_position_raises() -> None:
    """Equation 7.36 does not say how the resource meets a loss that is not eligible."""
    with pytest.raises(UncoveredPositionError):
        calculate_risk(
            {"a": [_trade(1), _trade(1, asset=OTHER)]},
            scenarios=FLAT,
            defaulting_customers=2,
            liquidity=LiquidityResource(limit=Decimal(1), eligible=frozenset({"PETR4"})),
        )


@pytest.mark.parametrize(
    "tuple_case",
    [
        ({}, 2, "has to be a customer"),
        ({"a": []}, 2, "needs a position"),
        ({"a": [_trade(1)]}, 1, "2 or more"),
    ],
)
def test_bad_input_raises(tuple_case: tuple) -> None:
    """No customer, a customer with nothing, and an N below B3's smallest."""
    dict_customers, int_subset, str_message = tuple_case
    with pytest.raises(ValueError, match=str_message):
        calculate_risk(dict_customers, scenarios=FLAT, defaulting_customers=int_subset)


def test_an_independent_set_raises() -> None:
    """A set takes its own worst scenario, so a customer has no loss per scenario to add."""
    cls_trade = _trade(1, asset=replace(STOCK, independent_set="1"))
    with pytest.raises(UncoveredPositionError, match="independent set"):
        calculate_risk({"a": [cls_trade]}, scenarios=FLAT, defaulting_customers=2)


def test_a_settled_trade_takes_part_in_nothing() -> None:
    """Neither its set nor its eligibility is asked, and it adds no risk."""
    cls_settled = SpotTrade(asset=replace(OTHER, independent_set="1"), quantity=5, settled=True)
    cls_result = calculate_risk(
        {"a": [_trade(10), cls_settled], "b": [cls_settled]},
        scenarios=FLAT,
        defaulting_customers=2,
        liquidity=LiquidityResource(limit=Decimal(0), eligible=frozenset({"PETR4"})),
    )
    assert cls_result.risk == Decimal(100)


def test_n_has_no_default() -> None:
    """N is B3's parameter and is never guessed."""
    with pytest.raises(TypeError):
        calculate_risk({"a": [_trade(1)]}, scenarios=FLAT)  # type: ignore[call-arg]


@pytest.mark.parametrize("formula_id", [63, 69])
def test_option_of_a_new_formula_raises(formula_id: int) -> None:
    """Section 1.2.1: an option is the customer's to collateralise, whatever its formula.

    Parameters
    ----------
    formula_id : int
        B3's risk formula.
    """
    cls_terms = DiTerms(
        underlying_rate_factor="future",
        underlying_rate_business_days=(68, 67, 66, 65, 64),
        calendar_days=(14, 13, 12, 11, 10),
        underlying_calendar_days=(101, 100, 99, 98, 97),
    )
    cls_option = Option(
        symbol="OPTION",
        formula_id=formula_id,
        strike=Decimal("0.10"),
        is_call=True,
        risk_factors={1: "rate", 4: "vol"},
        multiplier=Decimal(1),
        trading_unit=Decimal(1),
        daily_liquidity_limit=Decimal(1000),
        minimum_closeout_day=2,
        days_to_maturity=25,
        near_maturity_days=0,
        rate_business_days=(8, 7, 6, 5, 4),
        optimized_closeout=False,
        liquidity_transition_day=None,
        independent_factors=frozenset(),
        independent_set=None,
        underlying_traded_spot=False,
        di_terms=cls_terms if formula_id == 63 else None,
    )
    with pytest.raises(UncoveredPositionError, match="OptionPosition: only spot trades"):
        calculate_risk(
            {"a": [OptionPosition(cls_option, -1)]}, scenarios=FLAT, defaulting_customers=2
        )
