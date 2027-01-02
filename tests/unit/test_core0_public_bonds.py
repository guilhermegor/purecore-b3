"""Securities lending of public bonds, manual of 30/11/2026, section 7.4.2.4 (e), p. 322-324."""

from decimal import Decimal

import numpy as np
import pytest

from purecore_b3 import Scenarios, UncoveredPositionError
from purecore_b3._internal.closeout.assets import (
    find_borrowed_return_day,
    find_lent_return_day,
)
from purecore_b3.core0 import (
    CorporatePayment,
    LiquidityResource,
    Loan,
    PublicBond,
    SpotTrade,
    calculate_balance,
    calculate_risk,
)
from purecore_b3.core0.assets import _close_assets


def _bond(**dict_change: object) -> PublicBond:
    """Return a bond of which a thousand units a day can be traded.

    Parameters
    ----------
    **dict_change : object
        Fields to change.

    Returns
    -------
    PublicBond
        The bond.
    """
    dict_fields: dict[str, object] = {
        "symbol": "LTN27",
        "risk_factor": "ltn27",
        "daily_liquidity_limit": Decimal(1000),
        "independent": False,
        "independent_set": None,
        **dict_change,
    }
    return PublicBond(**dict_fields)  # type: ignore[arg-type]


def _loan(**dict_change: object) -> Loan:
    """Return ten borrowed units that the lender may recall now.

    Parameters
    ----------
    **dict_change : object
        Fields to change.

    Returns
    -------
    Loan
        The loan.
    """
    dict_fields: dict[str, object] = {
        "asset": _bond(),
        "quantity": -10,
        "maturity": 100,
        "grace": 0,
        **dict_change,
    }
    return Loan(**dict_fields)  # type: ignore[arg-type]


def _prices(*floats: float) -> Scenarios:
    """Return one scenario of the price of the bond, from today.

    Parameters
    ----------
    *floats : float
        Reais per unit on each day.

    Returns
    -------
    Scenarios
        The scenario.
    """
    return Scenarios({"ltn27": np.array([floats], dtype=np.float64)})


BORROWED = _prices(1000, 1000, 1010, 1010, 1010, 1010, 1010)
FAILING = _prices(1000, 1000, 1000, 1010, 1020, 1030, 1030)
LENT = _prices(1000, 1000, 1000, 1000, 1000, 990, 990)


@pytest.mark.parametrize(
    ("fn_find", "int_recall", "int_day"),
    [
        (find_borrowed_return_day, _bond().borrower_recall_days, 5),
        (find_lent_return_day, _bond().lender_recall_days, 6),
    ],
    ids=["borrower_delivers_d5", "lender_receives_d6"],
)
def test_recall_of_a_public_bond(*, fn_find: object, int_recall: int, int_day: int) -> None:
    """Figures 7.58 and 7.60, with the grace period over.

    Parameters
    ----------
    fn_find : object
        The return day of one side.
    int_recall : int
        Days from the recall to the movement.
    int_day : int
        The day in the figure.
    """
    int_result = fn_find(  # type: ignore[operator]
        maturity=100, grace=0, recall_days=int_recall, horizon=10
    )

    assert int_result == int_day


@pytest.mark.parametrize(
    ("cls_loan", "scenarios", "list_flows"),
    [
        (_loan(), BORROWED, [0, 0, -10100, 0, 0, 0]),
        (_loan(quantity=10), LENT, [0, 0, 0, 0, 0, 9900]),
        (
            _loan(quantity=-40, asset=_bond(daily_liquidity_limit=Decimal(10))),
            FAILING,
            [0, 0, -10000, -10100, -20400, -100],
        ),
    ],
    ids=["borrower_pays_d3", "lender_receives_d6", "failure_of_figure_7_59"],
)
def test_flows_of_one_loan(*, cls_loan: Loan, scenarios: Scenarios, list_flows: list) -> None:
    """The flows of figures 7.58, 7.60 and 7.59, by hand.

    Parameters
    ----------
    cls_loan : Loan
        The loan.
    scenarios : Scenarios
        The price of the bond.
    list_flows : list
        Reais from D+1 to D+6.
    """
    dict_flows, _ = _close_assets([cls_loan], scenarios=scenarios, deposits={})

    np.testing.assert_array_equal(dict_flows["LTN27"], [list_flows])


@pytest.mark.parametrize(
    ("cls_loan", "scenarios", "str_risk"),
    [
        (_loan(), BORROWED, "10100.00"),
        (_loan(quantity=10), LENT, "0"),
        (
            _loan(quantity=-40, asset=_bond(daily_liquidity_limit=Decimal(10))),
            FAILING,
            "40600.00",
        ),
        (
            _loan(payments=[CorporatePayment(amount=Decimal(5), days_to_payment=4)]),
            BORROWED,
            "10150.00",
        ),
    ],
    ids=["borrower", "lender", "failure", "coupon_inside_the_closeout"],
)
def test_margin_of_one_loan(*, cls_loan: Loan, scenarios: Scenarios, str_risk: str) -> None:
    """The margin through the public call.

    Parameters
    ----------
    cls_loan : Loan
        The loan.
    scenarios : Scenarios
        The price of the bond.
    str_risk : str
        Reais.
    """
    result = calculate_risk([], scenarios=scenarios, asset_positions=[cls_loan])

    assert result.risk == Decimal(str_risk)


@pytest.mark.parametrize(
    "dict_change",
    [{"independent": True}, {"independent_set": "a"}],
    ids=["independent", "set"],
)
def test_independent_bond_is_refused(*, dict_change: dict) -> None:
    """Its own scenario search is not wired for a public bond.

    Parameters
    ----------
    dict_change : dict
        Fields of the bond.
    """
    with pytest.raises(UncoveredPositionError, match="LTN27: a public bond with an independent"):
        calculate_risk([], scenarios=BORROWED, asset_positions=[_loan(asset=_bond(**dict_change))])


def test_bond_listed_as_eligible_is_refused() -> None:
    """The resource is not applied to a public bond, and the caller is told."""
    cls_liquidity = LiquidityResource(limit=Decimal(1000), eligible=frozenset({"LTN27"}))

    with pytest.raises(UncoveredPositionError, match="LTN27: a public bond is not eligible"):
        calculate_balance(
            [],
            scenarios=BORROWED,
            collateral=Decimal(0),
            liquidity=cls_liquidity,
            asset_positions=[_loan()],
        )


def test_spot_trade_in_a_public_bond_is_refused() -> None:
    """Only a loan takes a public bond."""
    with pytest.raises(TypeError, match="asset"):
        SpotTrade(asset=_bond(), quantity=1, settled=True)  # type: ignore[arg-type]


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
    with pytest.raises(ValueError, match="LTN27"):
        _bond(**dict_change)
