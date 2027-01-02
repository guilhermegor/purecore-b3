"""The repurchase position of a defaulting debtor, manual section 7.4.2.2 (e), p. 279-280."""

from dataclasses import replace
from decimal import Decimal

import numpy as np
import pytest

from purecore_b3 import Scenarios, UncoveredPositionError
from purecore_b3._internal.closeout.assets import measure_repurchases
from purecore_b3.core0 import Asset, Repurchase, SpotTrade, calculate_risk


STOCK = Asset(
    symbol="PETR4",
    risk_factor="petr4",
    settlement_days=2,
    daily_liquidity_limit=Decimal(100),
    independent=False,
    independent_set=None,
)
PRICES = Scenarios({"petr4": np.array([[10.0, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20]])})


def _repurchase(**dict_change: object) -> Repurchase:
    """Return ten units to be paid on D+4, both average prices 10.

    Parameters
    ----------
    **dict_change : object
        Fields to change.

    Returns
    -------
    Repurchase
        The position.
    """
    dict_fields: dict[str, object] = {
        "asset": STOCK,
        "quantity": 10,
        "debtor_price": Decimal(10),
        "creditor_price": Decimal(10),
        "settlement_day": 4,
        **dict_change,
    }
    return Repurchase(**dict_fields)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("int_day", "str_debtor", "str_creditor", "str_risk"),
    [
        (4, "10", "10", "30.00"),
        (1, "8", "8", "20.00"),
        (4, "10", "18", "80.00"),
        (4, "20", "15", "0"),
    ],
    ids=["price_of_the_day_before", "today_close", "creditor_paid_more", "never_negative"],
)
def test_debtor_pays_the_rise_of_the_price_or_of_the_creditor(
    *, int_day: int, str_debtor: str, str_creditor: str, str_risk: str
) -> None:
    """Equation 3.4: Q x max(P - P debtor, P creditor - P debtor, 0), P of the day before.

    Parameters
    ----------
    int_day : int
        Day the reversal settles.
    str_debtor : str
        Average price of the debtor.
    str_creditor : str
        Average price of the creditor.
    str_risk : str
        Margin.
    """
    cls_position = _repurchase(
        settlement_day=int_day,
        debtor_price=Decimal(str_debtor),
        creditor_price=Decimal(str_creditor),
    )
    cls_result = calculate_risk([], scenarios=PRICES, asset_positions=[cls_position])
    assert cls_result.risk == Decimal(str_risk)


def test_repurchase_trades_nothing_and_adds_to_a_sale() -> None:
    """A short sale of the same asset costs 30 of its own, the repurchase 30 more."""
    cls_short = SpotTrade(
        asset=STOCK, quantity=-10, settled=False, settlement_day=2, price=Decimal(10)
    )
    cls_alone = calculate_risk([], scenarios=PRICES, asset_positions=[cls_short])
    cls_both = calculate_risk([], scenarios=PRICES, asset_positions=[cls_short, _repurchase()])
    assert cls_both.permanent_loss - cls_alone.permanent_loss == 30


def test_repurchase_of_d1_is_left_out_of_the_second_calculation() -> None:
    """Sections 7.6.7, p. 341, and 7.7.3, p. 348: it leaves with the purchase of D+1.

    The sale is then bought at 30. Kept in, the debit of 20 would add to those 150.
    """
    cls_purchase = SpotTrade(
        asset=STOCK, quantity=10, settled=False, settlement_day=1, price=Decimal(10)
    )
    cls_sale = SpotTrade(
        asset=STOCK, quantity=-10, settled=False, settlement_day=2, price=Decimal(15)
    )
    cls_other = replace(STOCK, symbol="VALE3", risk_factor="vale3")
    cls_repurchase = _repurchase(asset=cls_other, settlement_day=1, debtor_price=Decimal(8))
    cls_result = calculate_risk(
        [],
        scenarios=Scenarios(
            {"petr4": np.array([[10.0] + [30.0] * 10]), "vale3": np.full((1, 11), 10.0)}
        ),
        asset_positions=[cls_purchase, cls_sale, cls_repurchase],
    )
    assert (cls_result.left_out, cls_result.risk) == (("PETR4", "VALE3"), Decimal(150))


def test_independent_asset_raises() -> None:
    """No trade gives an exposure that would pick an end of the envelope."""
    cls_position = _repurchase(asset=replace(STOCK, independent=True))
    with pytest.raises(UncoveredPositionError, match="independent"):
        calculate_risk([], scenarios=PRICES, asset_positions=[cls_position])


def test_settlement_past_the_scenarios_raises() -> None:
    """The day it settles has no column of cash flows."""
    with pytest.raises(UncoveredPositionError, match="after the last day"):
        calculate_risk([], scenarios=PRICES, asset_positions=[_repurchase(settlement_day=11)])


@pytest.mark.parametrize(
    ("dict_change", "str_message"),
    [
        ({"quantity": 0}, "quantity cannot be zero"),
        ({"quantity": -10}, "quantity of a repurchase must be positive"),
        ({"settlement_day": 0}, "settlement_day must be positive"),
        ({"debtor_price": Decimal(-1)}, "debtor_price must be zero or more"),
        ({"creditor_price": Decimal("NaN")}, "creditor_price must be zero or more"),
        ({"debtor_price": Decimal(0)}, "prices of a repurchase must be positive"),
        ({"creditor_price": Decimal(0)}, "prices of a repurchase must be positive"),
    ],
)
def test_impossible_repurchase_raises(*, dict_change: dict[str, object], str_message: str) -> None:
    """A bad field is named.

    Parameters
    ----------
    dict_change : dict[str, object]
        What is wrong.
    str_message : str
        Part of the error.
    """
    with pytest.raises(ValueError, match=str_message):
        _repurchase(**dict_change)


def test_two_repurchases_of_one_asset_are_added_in_every_scenario() -> None:
    """The creditor's price counts where the scenario stays below it: 40 and 100, twice each."""
    cls_position = _repurchase(creditor_price=Decimal(14))
    cls_scenarios = Scenarios({"petr4": np.array([[12.0] * 11, [20.0] * 11])})
    cls_result = calculate_risk(
        [], scenarios=cls_scenarios, asset_positions=[cls_position, cls_position]
    )
    assert (cls_result.risk, cls_result.worst_scenario) == (Decimal(200), 1)


def test_repurchase_settling_on_the_last_day_is_calculated() -> None:
    """Ten days of prices: the debit of D+10 uses the price of D+9, 19."""
    cls_result = calculate_risk(
        [], scenarios=PRICES, asset_positions=[_repurchase(settlement_day=10)]
    )
    assert cls_result.risk == 90


@pytest.mark.parametrize(
    ("str_set", "str_risk"), [("x", "200.00"), (None, "100.00")], ids=["in_a_set", "no_set"]
)
def test_repurchase_of_an_asset_in_a_set_takes_the_set_worst_scenario(
    *, str_set: str | None, str_risk: str
) -> None:
    """Section 7.10.2.2, p. 364: the two assets rise in different scenarios, and both are kept.

    Parameters
    ----------
    str_set : str | None
        Independent set of the first asset.
    str_risk : str
        Margin.
    """
    cls_other = replace(STOCK, symbol="VALE3", risk_factor="vale3")
    cls_scenarios = Scenarios(
        {
            "petr4": np.array([[20.0] * 11, [10.0] * 11]),
            "vale3": np.array([[10.0] * 11, [20.0] * 11]),
        }
    )
    list_positions = [
        _repurchase(asset=replace(STOCK, independent_set=str_set)),
        _repurchase(asset=cls_other),
    ]
    cls_result = calculate_risk([], scenarios=cls_scenarios, asset_positions=list_positions)
    assert cls_result.risk == Decimal(str_risk)


def test_repurchases_debit_each_scenario_its_own_amount() -> None:
    """At 12 the creditor's 14 counts, 40 each; at 20 the price does, 100 each."""
    arr_prices = np.array([[12.0] * 11, [20.0] * 11])
    arr_flows = measure_repurchases([(4, 10, 10.0, 14.0)] * 2, prices=arr_prices)
    assert arr_flows.sum(axis=1).tolist() == [-80.0, -200.0]
