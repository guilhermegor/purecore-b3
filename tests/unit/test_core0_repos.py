"""Pre-fixed repos of public bonds, manual of 30/11/2026, section 7.4.2.4 (f), p. 324-325."""

from decimal import Decimal

import numpy as np
import pytest

from purecore_b3 import Scenarios, UncoveredPositionError
from purecore_b3.core0 import (
    CorporatePayment,
    LiquidityResource,
    Loan,
    PublicBond,
    Repo,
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


def _repo(**dict_change: object) -> Repo:
    """Return a repurchase side of ten bonds at 1,000 reais each, maturing long after.

    Parameters
    ----------
    **dict_change : object
        Fields to change.

    Returns
    -------
    Repo
        The position.
    """
    dict_fields: dict[str, object] = {
        "asset": _bond(),
        "quantity": 10,
        "price": Decimal(1000),
        "maturity": 100,
        **dict_change,
    }
    return Repo(**dict_fields)  # type: ignore[arg-type]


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


FALLING = _prices(1000, 1000, 1000, 1000, 1000, 990, 990)
RISING = _prices(1000, 1000, 1010, 1010, 1010, 1010, 1010)
EARLY = _prices(1000, 1000, 990, 990, 990, 990, 990)


@pytest.mark.parametrize(
    ("list_repos", "scenarios", "list_flows"),
    [
        ([_repo()], FALLING, [0, 0, 0, 0, 0, -100]),
        ([_repo(quantity=-10)], RISING, [0, 0, -10100, 0, 0, 10000]),
        ([_repo(maturity=1)], EARLY, [-10000, 0, 9900, 0, 0, 0]),
        (
            [_repo(quantity=-8, asset=_bond(daily_liquidity_limit=Decimal(2)))],
            RISING,
            [0, 0, -2020, -2020, -2020, 5980],
        ),
        ([_repo(price=Decimal(1005)), _repo(quantity=-10)], RISING, [0, 0, 0, 0, 0, -50]),
    ],
    ids=[
        "repurchase_side",
        "resale_side",
        "repurchase_maturing_first",
        "resale_in_four_buys",
        "both_sides_net_the_bond",
    ],
)
def test_flows_of_repos(*, list_repos: list, scenarios: Scenarios, list_flows: list) -> None:
    """Figures 7.61 and 7.62, by hand.

    Parameters
    ----------
    list_repos : list
        The positions.
    scenarios : Scenarios
        The price of the bond.
    list_flows : list
        Reais from D+1 to D+6.
    """
    dict_flows, _ = _close_assets(list_repos, scenarios=scenarios, deposits={})

    np.testing.assert_array_equal(dict_flows["LTN27"], [list_flows])


@pytest.mark.parametrize(
    ("dict_change", "scenarios", "str_risk"),
    [
        ({}, FALLING, "100.00"),
        ({"quantity": -10}, RISING, "10100.00"),
        ({"quantity": -10, "covered": True}, RISING, "0"),
        (
            {
                "quantity": -10,
                "covered": True,
                "payments": [CorporatePayment(amount=Decimal(5), days_to_payment=4)],
            },
            RISING,
            "50.00",
        ),
        (
            {
                "quantity": -10,
                "payments": [CorporatePayment(amount=Decimal(5), days_to_payment=4)],
            },
            RISING,
            "10150.00",
        ),
    ],
    ids=[
        "repurchase_side",
        "resale_side",
        "covered_resale",
        "covered_with_coupon",
        "coupon_of_the_resale_side",
    ],
)
def test_margin_of_one_repo(*, dict_change: dict, scenarios: Scenarios, str_risk: str) -> None:
    """The margin through the public call.

    Parameters
    ----------
    dict_change : dict
        Fields of the repo.
    scenarios : Scenarios
        The price of the bond.
    str_risk : str
        Reais.
    """
    result = calculate_risk([], scenarios=scenarios, asset_positions=[_repo(**dict_change)])

    assert result.risk == Decimal(str_risk)


@pytest.mark.parametrize(
    "dict_change",
    [
        {"quantity": -10, "asset": _bond(daily_liquidity_limit=Decimal(2))},
        {"quantity": -10, "maturity": 2},
    ],
    ids=["limit_too_low", "due_before_a_buy_settles"],
)
def test_resale_that_would_fail_to_deliver_raises(*, dict_change: dict) -> None:
    """The text gives no failure rule for a repo.

    Parameters
    ----------
    dict_change : dict
        Fields of the repo.
    """
    with pytest.raises(UncoveredPositionError, match="LTN27: a delivery failure of a repo"):
        calculate_risk([], scenarios=_prices(*[1000] * 9), asset_positions=[_repo(**dict_change)])


def test_repurchase_returns_the_bond_a_loan_owes() -> None:
    """Received on D+4 and returned on D+5: nothing is bought, and 10,000 are paid."""
    cls_loan = Loan(asset=_bond(), quantity=-10, maturity=100, grace=0)

    dict_flows, _ = _close_assets([_repo(maturity=4), cls_loan], scenarios=RISING, deposits={})

    np.testing.assert_array_equal(dict_flows["LTN27"], [[0, 0, 0, -10000, 0, 0]])


def test_late_resale_raises_even_if_a_smaller_portfolio_would_not_have_it() -> None:
    """The portfolio without what settles on D+1 leaves the resale out; the whole one raises."""
    list_repos = [_repo(quantity=-10, maturity=1), _repo(asset=_bond(symbol="LTN29"))]

    with pytest.raises(UncoveredPositionError, match="LTN27: a delivery failure of a repo"):
        calculate_risk([], scenarios=RISING, asset_positions=list_repos)


@pytest.mark.parametrize(
    "dict_change",
    [{"independent": True}, {"independent_set": "a"}],
    ids=["independent", "set"],
)
def test_repo_of_an_independent_bond_is_refused(*, dict_change: dict) -> None:
    """As for a loan.

    Parameters
    ----------
    dict_change : dict
        Fields of the bond.
    """
    with pytest.raises(UncoveredPositionError, match="independent"):
        calculate_risk([], scenarios=RISING, asset_positions=[_repo(asset=_bond(**dict_change))])


def test_repo_of_a_bond_listed_as_eligible_is_refused() -> None:
    """The resource is not applied to a public bond."""
    cls_liquidity = LiquidityResource(limit=Decimal(1000), eligible=frozenset({"LTN27"}))

    with pytest.raises(UncoveredPositionError, match="not eligible"):
        calculate_balance(
            [],
            scenarios=RISING,
            collateral=Decimal(0),
            liquidity=cls_liquidity,
            asset_positions=[_repo()],
        )


@pytest.mark.parametrize(
    "dict_change",
    [
        {"quantity": 0},
        {"price": Decimal(0)},
        {"maturity": 0},
        {"covered": True},
        {"payments": [CorporatePayment(amount=Decimal(5), days_to_payment=4)]},
    ],
    ids=["no_units", "no_price", "no_maturity", "covered_repurchase", "coupon_of_repurchase"],
)
def test_impossible_repo_is_refused(*, dict_change: dict) -> None:
    """A field outside its range is an error of the caller.

    Parameters
    ----------
    dict_change : dict
        Fields of the repo.
    """
    with pytest.raises(ValueError, match="LTN27"):
        _repo(**dict_change)
