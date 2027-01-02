"""Private fixed income spot trades, manual section 7.4.2.3, p. 280-281."""

from decimal import Decimal

import numpy as np
import pytest

from purecore_b3 import UncoveredPositionError
from purecore_b3.core0.bonds import BondTrade, PrivateBond, _close_bond


PRICES = np.array([[100.0, 90.0, 80.0], [100.0, 130.0, 70.0]])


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
        ({"delivery_failure": True}, "delivery failure"),
    ],
    ids=["bought_above", "sold_above", "independent", "set", "failure"],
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
