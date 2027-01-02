"""Private fixed income spot trades, manual section 7.4.2.3, p. 280-281."""

from collections.abc import Callable
from decimal import Decimal

import numpy as np
import pytest

from purecore_b3 import Future, Position, Scenarios, UncoveredPositionError
from purecore_b3.core0 import (
    Asset,
    BondTrade,
    LiquidityResource,
    OptimisedCloseout,
    PrivateBond,
    SpotTrade,
    calculate_balance,
    calculate_risk,
    estimate_risk,
)
from purecore_b3.core0.bonds import _close_bond
from purecore_b3.core1 import calculate_risk as calculate_unallocated
from purecore_b3.core2 import calculate_risk as calculate_participant


PRICES = np.array([[100.0, 90.0, 80.0], [100.0, 130.0, 70.0]])
CORN = Future(
    symbol="CCMH27",
    formula_id=10,
    risk_factors={7: "corn"},
    multiplier=Decimal(450),
    trading_unit=Decimal(1),
    daily_liquidity_limit=Decimal(2000),
    minimum_closeout_day=2,
    days_to_maturity=54,
    near_maturity_days=3,
    optimized_closeout=False,
    liquidity_transition_day=None,
    independent_factors=frozenset(),
    independent_set=None,
)


def _bond(**dict_change: object) -> PrivateBond:
    """Return a bond of which ten units a day can be traded.

    Parameters
    ----------
    **dict_change : object
        Fields to change.

    Returns
    -------
    PrivateBond
        The bond.
    """
    dict_fields: dict[str, object] = {
        "symbol": "DEBA11",
        "risk_factor": "deba11",
        "daily_liquidity_limit": Decimal(10),
        "independent": False,
        "independent_set": None,
        **dict_change,
    }
    return PrivateBond(**dict_fields)  # type: ignore[arg-type]


def _trade(**dict_change: object) -> BondTrade:
    """Return a purchase of ten units at 100 reais each.

    Parameters
    ----------
    **dict_change : object
        Fields to change.

    Returns
    -------
    BondTrade
        The trade.
    """
    dict_fields: dict[str, object] = {
        "bond": _bond(),
        "quantity": 10,
        "price": Decimal(100),
        **dict_change,
    }
    return BondTrade(**dict_fields)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("int_quantity", "list_flows"),
    [(10, [[-100.0, 0.0], [300.0, 0.0]]), (-10, [[100.0, 0.0], [-300.0, 0.0]])],
    ids=["buyer", "seller"],
)
def test_one_flow_on_the_first_day(*, int_quantity: int, list_flows: list) -> None:
    """The flow is ``Q x (P1 - PN)`` on D+1, and nothing later.

    Parameters
    ----------
    int_quantity : int
        Units, positive when bought.
    list_flows : list
        Reais per scenario and day.
    """
    arr_flows = _close_bond([_trade(quantity=int_quantity)], prices=PRICES)

    np.testing.assert_array_equal(arr_flows, list_flows)


def test_purchase_and_sale_of_one_bond_net() -> None:
    """The daily limit applies to what is left, and each trade keeps its price."""
    list_trades = [_trade(quantity=25), _trade(quantity=-20, price=Decimal(110))]

    arr_flows = _close_bond(list_trades, prices=PRICES)

    np.testing.assert_array_equal(arr_flows[:, 0], [150.0, 350.0])


def test_trade_settles_on_the_first_day() -> None:
    """So the second calculation of section 7.6.7, p. 341, leaves it out."""
    assert _trade().settles_first_day is True


@pytest.mark.parametrize(
    ("dict_change", "str_message"),
    [
        ({"quantity": 11}, "daily liquidity limit"),
        ({"quantity": -11}, "daily liquidity limit"),
        ({"bond": _bond(independent=True)}, "independent"),
        ({"bond": _bond(independent_set="a")}, "independent"),
    ],
    ids=["bought_above", "sold_above", "independent", "set"],
)
def test_uncovered_trade_raises(*, dict_change: dict, str_message: str) -> None:
    """What the section does not describe is refused, never approximated.

    Parameters
    ----------
    dict_change : dict
        Fields of the trade.
    str_message : str
        Part of the reason.
    """
    with pytest.raises(UncoveredPositionError, match=str_message):
        _close_bond([_trade(**dict_change)], prices=PRICES)


@pytest.mark.parametrize(
    "dict_change",
    [{"quantity": 0}, {"price": Decimal(-1)}, {"price": Decimal("NaN")}],
    ids=["no_units", "negative_price", "not_a_number"],
)
def test_impossible_trade_is_refused(*, dict_change: dict) -> None:
    """A field outside its range is an error of the caller.

    Parameters
    ----------
    dict_change : dict
        Fields of the trade.
    """
    with pytest.raises(ValueError, match="DEBA11"):
        _trade(**dict_change)


@pytest.mark.parametrize(
    "dict_change",
    [{"daily_liquidity_limit": Decimal(-1)}, {"independent_set": " a"}],
    ids=["negative_limit", "padded_set"],
)
def test_impossible_bond_is_refused(*, dict_change: dict) -> None:
    """A field outside its range is an error of the caller.

    Parameters
    ----------
    dict_change : dict
        Fields of the bond.
    """
    with pytest.raises(ValueError, match="DEBA11"):
        _bond(**dict_change)


def test_trades_of_two_bonds_are_not_closed_together() -> None:
    """One call takes one bond."""
    list_trades = [_trade(), _trade(bond=_bond(symbol="DEBB11"))]

    with pytest.raises(ValueError, match="one bond"):
        _close_bond(list_trades, prices=PRICES)


def _scenarios(float_first: float, *floats_corn: float) -> Scenarios:
    """Return one scenario: the bond goes from 100 to its price of D+1.

    Parameters
    ----------
    float_first : float
        Price of the bond on D+1.
    *floats_corn : float
        Price of corn on each day, from today; flat at 100 when not given.

    Returns
    -------
    Scenarios
        The scenario.
    """
    return Scenarios(
        {
            "deba11": np.array([[100.0, float_first, float_first, float_first]]),
            "corn": np.array([floats_corn or (100.0, 100.0, 100.0, 100.0)]),
        }
    )


@pytest.mark.parametrize(
    ("int_quantity", "float_first", "str_risk"),
    [(10, 90.0, "100.00"), (10, 110.0, "0"), (-10, 110.0, "100.00"), (-10, 90.0, "0")],
    ids=["buyer_loses", "buyer_gains", "seller_loses", "seller_gains"],
)
def test_margin_of_one_trade(*, int_quantity: int, float_first: float, str_risk: str) -> None:
    """The margin is the loss of the one flow.

    Parameters
    ----------
    int_quantity : int
        Units, positive when bought.
    float_first : float
        Price on D+1.
    str_risk : str
        Reais.
    """
    result = calculate_risk(
        [], scenarios=_scenarios(float_first), asset_positions=[_trade(quantity=int_quantity)]
    )

    assert result.risk == Decimal(str_risk)


@pytest.mark.parametrize(
    ("int_quantity", "tuple_corn", "str_risk", "tuple_out"),
    [
        (10, (100.0, 99.0, 99.0, 99.0), "550.00", ()),
        (10, (100.0, 100.0, 99.0, 99.0), "550.00", ()),
        (-10, (100.0, 99.0, 99.0, 99.0), "450.00", ("DEBA11",)),
        (-10, (100.0, 100.0, 99.0, 99.0), "450.00", ("DEBA11",)),
    ],
    ids=["buyer_paid_d2", "buyer_paid_d3", "seller_paid_d2", "seller_paid_d3"],
)
def test_bond_beside_a_future(
    *, int_quantity: int, tuple_corn: tuple[float, ...], str_risk: str, tuple_out: tuple[str, ...]
) -> None:
    """A loss adds to the future's debit; a gain is left out by section 7.6.7.

    The future pays the adjustment of D+1 on D+2, and that of D+2 on D+3.

    Parameters
    ----------
    int_quantity : int
        Units of the bond.
    tuple_corn : tuple[float, ...]
        Price of corn from today.
    str_risk : str
        Reais.
    tuple_out : tuple[str, ...]
        What the worst portfolio leaves out.
    """
    result = calculate_risk(
        [Position(CORN, 1)],
        scenarios=_scenarios(90.0, *tuple_corn),
        asset_positions=[_trade(quantity=int_quantity)],
    )

    assert (result.risk, result.left_out) == (Decimal(str_risk), tuple_out)


def test_two_trades_of_one_bond_keep_their_prices() -> None:
    """Ten bought at 100 and four sold at 80, at 90: 100 and 40 are lost."""
    list_trades = [_trade(), _trade(quantity=-4, price=Decimal(80))]

    result = calculate_risk([], scenarios=_scenarios(90.0), asset_positions=list_trades)

    assert result.risk == Decimal("140.00")


def test_balance_pays_the_loss_from_the_collateral() -> None:
    """Thirty reais of collateral leave a call of seventy."""
    balance = calculate_balance(
        [], scenarios=_scenarios(90.0), collateral=Decimal(30), asset_positions=[_trade()]
    )

    assert (balance.balance, balance.margin_call) == (Decimal("-70.00"), Decimal("70.00"))


@pytest.mark.parametrize(
    ("list_trades", "str_message"),
    [
        ([_trade(bond=_bond(symbol="CCMH27"))], "two different"),
        ([_trade(), _trade(bond=_bond(risk_factor="other"))], "two different"),
        ([_trade(bond=_bond(risk_factor="other"))], "no scenario"),
    ],
    ids=["symbol_of_a_future", "two_bonds_one_symbol", "missing_scenario"],
)
def test_inconsistent_portfolio_is_refused(*, list_trades: list, str_message: str) -> None:
    """A mistake of the caller is an error, not a number.

    Parameters
    ----------
    list_trades : list
        The trades.
    str_message : str
        Part of the reason.
    """
    with pytest.raises(ValueError, match=str_message):
        calculate_risk(
            [Position(CORN, 1)], scenarios=_scenarios(90.0), asset_positions=list_trades
        )


@pytest.mark.parametrize(
    "dict_change",
    [{"quantity": 11}, {"bond": _bond(independent=True)}, {"bond": _bond(independent_set="a")}],
    ids=["above_limit", "independent", "set"],
)
def test_margin_refuses_what_is_not_covered(*, dict_change: dict) -> None:
    """The public call raises, with no number.

    Parameters
    ----------
    dict_change : dict
        Fields of the trade.
    """
    with pytest.raises(UncoveredPositionError, match="DEBA11"):
        calculate_risk([], scenarios=_scenarios(90.0), asset_positions=[_trade(**dict_change)])


def test_bond_listed_as_eligible_is_refused() -> None:
    """The resource is not applied to a private bond, and the caller is told."""
    cls_liquidity = LiquidityResource(limit=Decimal(1000), eligible=frozenset({"DEBA11"}))

    with pytest.raises(UncoveredPositionError, match="DEBA11: a private bond is not eligible"):
        calculate_balance(
            [],
            scenarios=_scenarios(90.0),
            collateral=Decimal(0),
            liquidity=cls_liquidity,
            asset_positions=[_trade()],
        )


def test_factor_declared_independent_by_an_asset_is_refused() -> None:
    """One factor cannot be independent for a stock and not for a bond."""
    cls_stock = Asset(
        symbol="PETR4",
        risk_factor="deba11",
        settlement_days=2,
        daily_liquidity_limit=Decimal(100),
        independent=True,
        independent_set=None,
    )
    cls_sale = SpotTrade(
        asset=cls_stock, quantity=-1, settled=False, settlement_day=1, price=Decimal(10)
    )

    with pytest.raises(UncoveredPositionError, match="disagree"):
        calculate_risk([], scenarios=_scenarios(90.0), asset_positions=[cls_sale, _trade()])


@pytest.mark.parametrize(
    "fn_call",
    [
        lambda: calculate_unallocated([_trade()], scenarios=_scenarios(90.0), master_count=2),
        lambda: calculate_participant(
            {"a": [_trade()]}, scenarios=_scenarios(90.0), defaulting_customers=2
        ),
        lambda: estimate_risk(
            [Position(CORN, 1)],
            scenarios=_scenarios(90.0),
            closeout=OptimisedCloseout(
                unit_exposures={"CCMH27": Decimal(1)}, immunisation=[None] * 3
            ),
            asset_positions=[_trade()],
        ),
    ],
    ids=["core1", "core2", "estimate"],
)
def test_other_calculations_refuse_bonds(*, fn_call: Callable[[], object]) -> None:
    """Only ``core0.calculate_risk`` and ``calculate_balance`` take them.

    Parameters
    ----------
    fn_call : Callable[[], object]
        The call.
    """
    with pytest.raises(UncoveredPositionError):
        fn_call()
