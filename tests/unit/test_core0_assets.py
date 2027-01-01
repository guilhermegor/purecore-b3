"""Stocks, forwards and lending through ``core0``, with the examples of B3's manual.

``MANUAL`` is the portfolio of section 7.4.2.6 (a), p. 300-304, at 9.02 in the scenario.
"""

from dataclasses import replace
from decimal import Decimal

import numpy as np
import pytest

from purecore_b3 import Future, Position, Scenarios, UncoveredPositionError
from purecore_b3.core0 import (
    Asset,
    CorporatePayment,
    Forward,
    LiquidityResource,
    Loan,
    SpotTrade,
    calculate_balance,
    calculate_risk,
)
from purecore_b3.core0.assets import _close_assets


STOCK = Asset(
    symbol="PETR4",
    risk_factor="petr4",
    settlement_days=2,
    daily_liquidity_limit=Decimal("1000000.9"),
    independent=False,
    independent_set=None,
)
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
EVERYTHING = LiquidityResource(limit=Decimal("1e12"), eligible=frozenset({"PETR4"}))


def _scenarios(*floats_path: float, **dict_others: list[float]) -> Scenarios:
    """Return one scenario with the stock price up to D+10.

    Parameters
    ----------
    *floats_path : float
        Price from today on; the last one repeats.
    **dict_others : list[float]
        Other factors, in the same way.

    Returns
    -------
    Scenarios
        The scenario.
    """
    dict_paths = {"petr4": list(floats_path), **dict_others}
    return Scenarios(
        {
            str_name: np.array([list_path + list_path[-1:] * (11 - len(list_path))], dtype=float)
            for str_name, list_path in dict_paths.items()
        }
    )


def _purchase(int_quantity: int = 10, **dict_change: object) -> SpotTrade:
    """Return a purchase of the stock that settles on D+2 at 10.

    Parameters
    ----------
    int_quantity : int
        Units.
    **dict_change : object
        Fields to change.

    Returns
    -------
    SpotTrade
        The trade.
    """
    dict_fields: dict[str, object] = {
        "asset": STOCK,
        "quantity": int_quantity,
        "settled": False,
        "settlement_day": 2,
        "price": Decimal(10),
        **dict_change,
    }
    return SpotTrade(**dict_fields)  # type: ignore[arg-type]


def _fund(*floats_path: float, **dict_others: list[float]) -> Scenarios:
    """Return one scenario of the stock with an envelope from 8 to 12.

    Parameters
    ----------
    *floats_path : float
        Price from today on.
    **dict_others : list[float]
        Other factors.

    Returns
    -------
    Scenarios
        The scenario, with the envelope of ``petr4`` and of ``other``.
    """
    cls_plain = _scenarios(*floats_path, **dict_others)
    tuple_envelope = (np.full(10, 8.0), np.full(10, 12.0))
    return Scenarios(
        cls_plain.levels, envelopes={"petr4": tuple_envelope, "other": tuple_envelope}
    )


def _borrowed(*payments: CorporatePayment, **dict_change: object) -> Loan:
    """Return ten units borrowed that the lender cannot recall, due on D+30.

    Parameters
    ----------
    *payments : CorporatePayment
        What the asset pays.
    **dict_change : object
        Fields to change.

    Returns
    -------
    Loan
        The loan.
    """
    dict_fields: dict[str, object] = {
        "asset": STOCK,
        "quantity": -10,
        "maturity": 30,
        "grace": None,
        "payments": payments,
        **dict_change,
    }
    return Loan(**dict_fields)  # type: ignore[arg-type]


MANUAL = [
    Loan(asset=STOCK, quantity=31000, maturity=1, grace=None),
    _purchase(-18200, settlement_day=1, price=Decimal("12.80")),
    _purchase(18000, price=Decimal("15.63")),
    Forward(asset=STOCK, quantity=15200, price=Decimal("13.70"), maturity=14),
    Loan(asset=STOCK, quantity=-19000, maturity=15, grace=0),
    Loan(asset=STOCK, quantity=12000, maturity=161, grace=None),
]


def test_whole_portfolio_of_the_manual() -> None:
    """Figures 7.73 and 7.82: +232,960, then -48,380, then -13,080 from D+4."""
    arr_flows = _close_assets(MANUAL, scenarios=_scenarios(9.02))[0]["PETR4"]
    assert np.cumsum(arr_flows[0]).round(2).tolist() == [232960, -48380, -48380] + [-13080] * 7


def test_manual_portfolio_is_measured_without_what_settles_on_the_first_day() -> None:
    """Section 7.6.7: without the 31,000 lent and the sale, both purchases are paid: 361,496."""
    cls_result = calculate_balance(
        [],
        scenarios=_scenarios(9.02),
        collateral=Decimal(0),
        asset_positions=MANUAL,
        liquidity=EVERYTHING,
    )
    assert (cls_result.left_out, cls_result.margin_call) == (("PETR4",), 361496)


@pytest.mark.parametrize(
    ("float_price", "str_risk"), [(164.69, "29.64"), (170.0, "34.95"), (130.0, "0")]
)
def test_unsettled_purchase_of_the_owner(*, float_price: float, str_risk: str) -> None:
    """Issue #13: price paid less worst sale price, 135.0458, never below zero.

    Parameters
    ----------
    float_price : float
        Price paid.
    str_risk : str
        Margin of one unit.
    """
    cls_result = calculate_balance(
        [],
        scenarios=_scenarios(164.69, 135.0458),
        collateral=Decimal(0),
        asset_positions=[_purchase(1, price=Decimal(str(float_price)))],
        liquidity=EVERYTHING,
    )
    assert cls_result.margin_call == Decimal(str_risk)


def test_unsettled_purchase_without_liquidity_requires_the_principal() -> None:
    """The whole payment is due before the sale comes back."""
    cls_result = calculate_risk([], scenarios=_scenarios(10, 9), asset_positions=[_purchase()])
    assert cls_result.risk == 100


def test_settled_purchase_requires_no_margin() -> None:
    """A stock that is already paid takes part in nothing."""
    cls_result = calculate_risk(
        [],
        scenarios=_scenarios(10, 1),
        asset_positions=[SpotTrade(asset=STOCK, quantity=10, settled=True)],
    )
    assert cls_result.risk == 0


def test_settled_purchase_does_not_cover_a_sale() -> None:
    """Only a sale marked as covered has the asset set aside."""
    list_positions = [SpotTrade(asset=STOCK, quantity=10, settled=True), _purchase(-10)]
    cls_result = calculate_risk([], scenarios=_scenarios(10, 12), asset_positions=list_positions)
    assert cls_result.risk == 20


def test_covered_sale_requires_no_margin() -> None:
    """Figure 7.26: the money comes in, whatever the price does."""
    cls_result = calculate_balance(
        [],
        scenarios=_scenarios(10, 99),
        collateral=Decimal(0),
        asset_positions=[_purchase(-10, covered=True)],
    )
    assert cls_result.margin_call == 0


def test_margin_call_of_an_asset_counts_the_collateral() -> None:
    """A short sale that costs 20 more to buy back, with 15 deposited."""
    cls_result = calculate_balance(
        [], scenarios=_scenarios(10, 12), collateral=Decimal(15), asset_positions=[_purchase(-10)]
    )
    assert cls_result.margin_call == 5


@pytest.mark.parametrize("cls_trade", [{"settlement_day": None}, {"price": None}], ids=str)
def test_trade_not_settled_without_its_terms_raises(cls_trade: dict[str, object]) -> None:
    """No margin of zero appears by omission.

    Parameters
    ----------
    cls_trade : dict[str, object]
        What is missing.
    """
    with pytest.raises(ValueError, match="needs settlement_day and price"):
        _purchase(**cls_trade)


def test_purchase_that_does_not_say_whether_it_settled_raises() -> None:
    """There is no default for settled."""
    with pytest.raises(TypeError):
        SpotTrade(asset=STOCK, quantity=1)  # type: ignore[call-arg]


@pytest.mark.parametrize(
    ("dict_change", "str_message"),
    [
        ({"settlement_day": 0}, "settlement_day is from 1"),
        ({"settlement_day": 3}, "settlement_day is from 1"),
        ({"price": Decimal(-1)}, "price must be zero or more"),
        ({"price": Decimal("NaN")}, "price must be zero or more"),
        ({"quantity": 0}, "quantity cannot be zero"),
        ({"covered": True}, "only a sale can be covered"),
    ],
)
def test_impossible_trade_raises(*, dict_change: dict[str, object], str_message: str) -> None:
    """A bad field is named.

    Parameters
    ----------
    dict_change : dict[str, object]
        What is wrong.
    str_message : str
        Part of the error.
    """
    with pytest.raises(ValueError, match=str_message):
        _purchase(**dict_change)


@pytest.mark.parametrize(
    ("dict_change", "str_message"),
    [
        ({"settlement_days": 3}, "settlement_days must be 1 or 2"),
        ({"daily_liquidity_limit": Decimal(-1)}, "daily_liquidity_limit must be zero or more"),
        ({"daily_liquidity_limit": Decimal("NaN")}, "daily_liquidity_limit must be zero or more"),
    ],
)
def test_impossible_asset_raises(*, dict_change: dict[str, object], str_message: str) -> None:
    """A bad field is named.

    Parameters
    ----------
    dict_change : dict[str, object]
        What is wrong.
    str_message : str
        Part of the error.
    """
    with pytest.raises(ValueError, match=str_message):
        replace(STOCK, **dict_change)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("dict_change", "str_message"),
    [
        ({"maturity": 0}, "maturity must be positive"),
        ({"price": Decimal("Infinity")}, "price must be zero or more"),
        ({"covered": True}, "only a sale can be covered"),
    ],
)
def test_impossible_forward_raises(*, dict_change: dict[str, object], str_message: str) -> None:
    """A bad field is named.

    Parameters
    ----------
    dict_change : dict[str, object]
        What is wrong.
    str_message : str
        Part of the error.
    """
    cls_forward = Forward(asset=STOCK, quantity=10, price=Decimal(10), maturity=5)
    with pytest.raises(ValueError, match=str_message):
        replace(cls_forward, **dict_change)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("dict_change", "str_message"),
    [
        ({"maturity": 0}, "maturity must be positive"),
        ({"grace": -1}, "grace cannot be negative"),
        ({"covered": True}, "only a borrowed asset can be covered"),
        ({"quantity": -10, "to_collateral": True}, "only a lent asset"),
    ],
)
def test_impossible_loan_raises(*, dict_change: dict[str, object], str_message: str) -> None:
    """A bad field is named.

    Parameters
    ----------
    dict_change : dict[str, object]
        What is wrong.
    str_message : str
        Part of the error.
    """
    cls_loan = Loan(asset=STOCK, quantity=10, maturity=5, grace=0)
    with pytest.raises(ValueError, match=str_message):
        replace(cls_loan, **dict_change)  # type: ignore[arg-type]


def test_second_calculation_closes_the_asset_again() -> None:
    """Without the purchase on D+1 the sale needs a purchase of its own: 10 x (30 - 15)."""
    list_positions = [_purchase(settlement_day=1), _purchase(-10, price=Decimal(15))]
    cls_result = calculate_risk([], scenarios=_scenarios(10, 30), asset_positions=list_positions)
    assert (cls_result.left_out, cls_result.risk) == (("PETR4",), 150)


def test_positions_near_maturity_and_on_the_first_day_give_four_portfolios() -> None:
    """Section 7.7.3, p. 348: the worst one here leaves out both."""
    cls_near = replace(CORN, symbol="CCMF27", days_to_maturity=3)
    cls_scenarios = _scenarios(10, 20, corn=[70.0, 60.0, 50.0])
    cls_result = calculate_risk(
        [Position(CORN, 1), Position(cls_near, -1)],
        scenarios=cls_scenarios,
        asset_positions=[_purchase(settlement_day=1), _purchase(-10)],
    )
    assert cls_result.left_out == ("CCMF27", "PETR4")


def test_portfolio_that_settles_whole_on_the_first_day_is_measured_whole() -> None:
    """Leaving everything out is not a calculation."""
    cls_result = calculate_risk(
        [], scenarios=_scenarios(10, 9), asset_positions=[_purchase(settlement_day=1)]
    )
    assert (cls_result.left_out, cls_result.risk) == ((), 100)


def test_resource_of_a_future_and_an_asset_together() -> None:
    """The stock is eligible, and the future keeps its own loss."""
    cls_result = calculate_balance(
        [Position(CORN, 1)],
        scenarios=_scenarios(10, 9, corn=[70.0, 69.0]),
        collateral=Decimal(0),
        asset_positions=[_purchase()],
        liquidity=EVERYTHING,
    )
    assert cls_result.margin_call == 460


def test_long_forward_sale_provisions_the_deficit_with_interest() -> None:
    """Figure 7.47: 10 x (10 - 12 x 1.1) on D+T."""
    cls_forward = Forward(
        asset=STOCK, quantity=-10, price=Decimal(10), maturity=30, interest_factor="rate"
    )
    cls_result = calculate_risk(
        [],
        scenarios=_scenarios(10, 12, rate=[1.0, 1.0, 1.1]),
        asset_positions=[cls_forward],
    )
    assert cls_result.risk == 32


def test_long_forward_sale_without_its_interest_raises() -> None:
    """The factor cannot be taken as one."""
    cls_forward = Forward(asset=STOCK, quantity=-10, price=Decimal(10), maturity=30)
    with pytest.raises(ValueError, match="needs interest_factor"):
        calculate_risk([], scenarios=_scenarios(10, 12), asset_positions=[cls_forward])


def test_long_forward_sales_share_the_daily_limit() -> None:
    """Two sales of 6 do not fit a limit of 10."""
    cls_forward = Forward(
        asset=replace(STOCK, daily_liquidity_limit=Decimal(10)),
        quantity=-6,
        price=Decimal(10),
        maturity=30,
        interest_factor="rate",
    )
    with pytest.raises(UncoveredPositionError, match="above the daily liquidity limit"):
        calculate_risk(
            [],
            scenarios=_scenarios(10, 12, rate=[1.0]),
            asset_positions=[cls_forward, cls_forward],
        )


@pytest.mark.parametrize(("int_maturity", "int_risk"), [(5, 0), (30, 0)])
def test_covered_forward_sale_requires_no_margin(*, int_maturity: int, int_risk: int) -> None:
    """Figure 7.46: money in, or nothing when it matures after the closeout.

    Parameters
    ----------
    int_maturity : int
        Days to maturity.
    int_risk : int
        Margin.
    """
    cls_forward = Forward(
        asset=STOCK, quantity=-10, price=Decimal(10), maturity=int_maturity, covered=True
    )
    cls_result = calculate_risk([], scenarios=_scenarios(10, 99), asset_positions=[cls_forward])
    assert cls_result.risk == int_risk


def test_short_forward_sale_is_bought_in_the_spot_market() -> None:
    """Figure 7.48: paid 12, received 10."""
    cls_forward = Forward(asset=STOCK, quantity=-10, price=Decimal(10), maturity=2)
    cls_result = calculate_risk([], scenarios=_scenarios(10, 12), asset_positions=[cls_forward])
    assert cls_result.risk == 20


def test_covered_borrowed_asset_takes_part_in_nothing() -> None:
    """Its return is already set aside."""
    cls_loan = Loan(asset=STOCK, quantity=-10, maturity=30, grace=0, covered=True)
    cls_result = calculate_risk([], scenarios=_scenarios(10, 99), asset_positions=[cls_loan])
    assert cls_result.risk == 0


def test_loan_into_a_collateral_portfolio_raises() -> None:
    """Section 7.6.7, p. 341: the exception on D+1 is not covered."""
    cls_loan = Loan(asset=STOCK, quantity=10, maturity=1, grace=None, to_collateral=True)
    with pytest.raises(UncoveredPositionError, match="collateral portfolio"):
        calculate_risk([], scenarios=_scenarios(10), asset_positions=[cls_loan])


def test_lent_asset_that_only_helps_after_the_closeout_raises() -> None:
    """Section 7.4.2.6, p. 307, projects it at D+T, which is not covered."""
    list_positions = [
        Loan(asset=STOCK, quantity=10, maturity=30, grace=None),
        Loan(asset=STOCK, quantity=-10, maturity=40, grace=None),
    ]
    with pytest.raises(UncoveredPositionError, match="for a loan due after it"):
        calculate_risk([], scenarios=_scenarios(10), asset_positions=list_positions)


@pytest.mark.parametrize(
    ("dict_lent", "dict_borrowed", "int_risk"),
    [
        ({"maturity": 50}, {}, 120),
        ({}, {"grace": 0}, 120),
        ({}, {"covered": True}, 0),
        ({}, {"maturity": 8}, 120),
    ],
    ids=["lent_later", "recalled_early", "covered", "due_before_the_end"],
)
def test_lent_asset_of_no_use_is_ignored(
    *, dict_lent: dict[str, object], dict_borrowed: dict[str, object], int_risk: int
) -> None:
    """The lender changes nothing when it cannot help a loan due after the closeout.

    Parameters
    ----------
    dict_lent : dict[str, object]
        Change to the lent contract.
    dict_borrowed : dict[str, object]
        Change to the borrowed contract.
    int_risk : int
        Margin.
    """
    cls_lent = Loan(asset=STOCK, quantity=10, maturity=30, grace=None)
    cls_borrowed = Loan(asset=STOCK, quantity=-10, maturity=40, grace=None)
    list_positions = [replace(cls_lent, **dict_lent), replace(cls_borrowed, **dict_borrowed)]  # type: ignore[arg-type]
    cls_result = calculate_risk([], scenarios=_scenarios(10, 12), asset_positions=list_positions)
    assert cls_result.risk == int_risk


@pytest.mark.parametrize(
    "list_positions",
    [
        [_purchase(), _purchase(asset=replace(STOCK, risk_factor="other"))],
        [_purchase(asset=replace(STOCK, symbol="CCMH27"))],
    ],
    ids=["two_assets", "a_future_and_an_asset"],
)
def test_symbol_that_stands_for_two_things_raises(list_positions: list[SpotTrade]) -> None:
    """The flows of one would hide the other.

    Parameters
    ----------
    list_positions : list[SpotTrade]
        The positions.
    """
    with pytest.raises(ValueError, match="two different contracts or assets"):
        calculate_risk(
            [Position(CORN, 1)],
            scenarios=_scenarios(10, corn=[70.0]),
            asset_positions=list_positions,
        )


def test_asset_without_its_price_scenario_raises() -> None:
    """A missing price is not zero."""
    with pytest.raises(ValueError, match="no scenario for risk factor"):
        calculate_risk(
            [],
            scenarios=_scenarios(10),
            asset_positions=[_purchase(asset=replace(STOCK, risk_factor="vale3"))],
        )


def test_futures_gain_arrives_the_day_after_its_adjustment() -> None:
    """Section 7.4.2.1 (a), p. 255: the gain of D+2 is paid on D+3, after the purchase."""
    cls_result = calculate_risk(
        [Position(CORN, 10)],
        scenarios=_scenarios(10, corn=[70.0, 70.0, 71.0]),
        asset_positions=[_purchase(450)],
    )
    assert cls_result.risk == 4500


def test_futures_loss_is_paid_the_day_after_its_adjustment() -> None:
    """The loss of D+1 is paid on D+2, when the money of the covered sale is in."""
    cls_result = calculate_risk(
        [Position(CORN, 10)],
        scenarios=_scenarios(10, corn=[70.0, 69.0]),
        asset_positions=[_purchase(-450, covered=True)],
    )
    assert cls_result.risk == 0


ALONE = replace(STOCK, independent=True)


@pytest.mark.parametrize(
    ("int_quantity", "str_balance"), [(10, "-20.00"), (-10, "-20.00")], ids=["bought", "sold"]
)
def test_independent_asset_is_traded_at_the_end_of_its_envelope_that_loses(
    *, int_quantity: int, str_balance: str
) -> None:
    """Section 7.10.2.1, p. 363: a sale takes the inferior envelope, a purchase the superior.

    Parameters
    ----------
    int_quantity : int
        Units bought, negative when sold.
    str_balance : str
        Balance with the resource covering everything.
    """
    cls_result = calculate_balance(
        [],
        scenarios=_fund(10),
        collateral=Decimal(0),
        asset_positions=[_purchase(int_quantity, asset=ALONE)],
        liquidity=EVERYTHING,
    )
    assert cls_result.balance == Decimal(str_balance)


def test_purchase_and_sale_of_one_independent_asset_net_before_the_envelope() -> None:
    """The closeout trades nothing, so no envelope applies."""
    list_positions = [_purchase(asset=ALONE), _purchase(-10, asset=ALONE)]
    cls_result = calculate_risk([], scenarios=_fund(10), asset_positions=list_positions)
    assert cls_result.risk == 0


def test_two_independent_assets_do_not_net() -> None:
    """One is bought at 8 and the other sold at 12: each loses at its own end."""
    cls_other = replace(ALONE, symbol="VALE3", risk_factor="other")
    cls_result = calculate_balance(
        [],
        scenarios=_fund(10, other=[10.0]),
        collateral=Decimal(0),
        asset_positions=[_purchase(asset=ALONE), _purchase(-10, asset=cls_other)],
        liquidity=LiquidityResource(limit=Decimal("1e12"), eligible=frozenset({"PETR4", "VALE3"})),
    )
    assert cls_result.balance == Decimal("-40.00")


def test_two_assets_on_one_independent_factor_net_their_trades() -> None:
    """Section 7.10.2.1, p. 363: a sale and a purchase of the factor on D+2 take the superior.

    Apart, one would be sold at 8 and the other bought at 12, and 40 would stay lost.
    """
    cls_other = replace(ALONE, symbol="PETR3")
    list_positions = [_purchase(asset=ALONE), _purchase(-10, asset=cls_other)]
    cls_result = calculate_risk([], scenarios=_fund(10), asset_positions=list_positions)
    assert (cls_result.permanent_loss, cls_result.transitory_loss) == (0, 100)


def test_asset_in_an_independent_set_picks_its_own_worst_scenario() -> None:
    """Section 7.10.2.2, p. 364: the two fall in different scenarios, and both falls are kept.

    Together in one scenario only one of them would fall, and 20 would stay lost, not 40.
    """
    cls_in_set = replace(STOCK, independent_set="x")
    cls_other = replace(STOCK, symbol="VALE3", risk_factor="other")
    cls_scenarios = Scenarios(
        {
            "petr4": np.array([[10.0] * 11, [10.0] + [8.0] * 10]),
            "other": np.array([[10.0] + [8.0] * 10, [10.0] * 11]),
        }
    )
    cls_result = calculate_risk(
        [],
        scenarios=cls_scenarios,
        asset_positions=[_purchase(asset=cls_in_set), _purchase(asset=cls_other)],
    )
    assert cls_result.permanent_loss == 40


@pytest.mark.parametrize(
    "cls_asset", [ALONE, replace(STOCK, independent_set="x")], ids=["factor", "set"]
)
def test_factor_that_an_asset_and_a_future_declare_differently_raises(cls_asset: Asset) -> None:
    """The same factor cannot be independent for one and not for the other.

    Parameters
    ----------
    cls_asset : Asset
        The asset that declares it.
    """
    cls_future = replace(CORN, risk_factors={7: "petr4"})
    with pytest.raises(UncoveredPositionError, match="disagree"):
        calculate_risk(
            [Position(cls_future, 1)],
            scenarios=_fund(10),
            asset_positions=[_purchase(asset=cls_asset)],
        )


def test_future_and_asset_on_one_independent_factor_raise() -> None:
    """Contracts and units of an asset are not one quantity."""
    cls_future = replace(CORN, risk_factors={7: "petr4"}, independent_factors=frozenset({7}))
    with pytest.raises(UncoveredPositionError, match="a future and an asset"):
        calculate_risk(
            [Position(cls_future, 1)],
            scenarios=_fund(10),
            asset_positions=[_purchase(asset=ALONE)],
        )


def test_long_forward_sale_of_an_independent_asset_raises() -> None:
    """Section 7.10.2.1 does not say what a forward purchase does to the exposure."""
    cls_forward = Forward(
        asset=ALONE, quantity=-10, price=Decimal(10), maturity=30, interest_factor="rate"
    )
    with pytest.raises(UncoveredPositionError, match="forward purchase"):
        calculate_risk([], scenarios=_fund(10, rate=[1.0]), asset_positions=[cls_forward])


def test_resource_with_an_asset_in_a_set_raises() -> None:
    """No page says how the resource is split between a set and the rest."""
    cls_asset = replace(STOCK, independent_set="x")
    with pytest.raises(UncoveredPositionError, match="independent set"):
        calculate_balance(
            [],
            scenarios=_scenarios(10),
            collateral=Decimal(0),
            asset_positions=[_purchase(asset=cls_asset)],
            liquidity=EVERYTHING,
        )


def test_independent_asset_without_its_envelope_raises() -> None:
    """A missing envelope is not the scenarios' own range."""
    with pytest.raises(ValueError, match="needs a scenario and an envelope"):
        calculate_risk([], scenarios=_scenarios(10), asset_positions=[_purchase(asset=ALONE)])


@pytest.mark.parametrize("str_set", ["", " x"])
def test_blank_or_padded_set_of_an_asset_raises(str_set: str) -> None:
    """A label that differs by a space would be another set.

    Parameters
    ----------
    str_set : str
        The bad label.
    """
    with pytest.raises(ValueError, match="independent_set"):
        replace(STOCK, independent_set=str_set)


@pytest.mark.parametrize("str_field", ["independent", "independent_set"])
def test_asset_that_does_not_say_whether_it_is_independent_raises(str_field: str) -> None:
    """Neither field has a default.

    Parameters
    ----------
    str_field : str
        The field left out.
    """
    dict_fields = {
        "symbol": "PETR4",
        "risk_factor": "petr4",
        "settlement_days": 2,
        "daily_liquidity_limit": Decimal(1),
        "independent": False,
        "independent_set": None,
    }
    del dict_fields[str_field]
    with pytest.raises(TypeError):
        Asset(**dict_fields)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "dict_said",
    [{"independent_set": "S"}, {"independent_factors": frozenset({7})}],
    ids=["set", "independent"],
)
def test_interest_factor_that_a_future_declares_raises(*, dict_said: dict[str, object]) -> None:
    """A forward cannot say how its interest factor is measured, so it cannot disagree.

    Parameters
    ----------
    dict_said : dict[str, object]
        What the future states about the factor.
    """
    cls_forward = Forward(
        asset=STOCK, quantity=-10, price=Decimal(10), maturity=30, interest_factor="rate"
    )
    with pytest.raises(UncoveredPositionError, match="rate"):
        calculate_risk(
            [Position(replace(CORN, risk_factors={7: "rate"}, **dict_said), 1)],
            scenarios=Scenarios(
                _scenarios(10, rate=[1.0]).levels,
                envelopes={"rate": (np.full(10, 1.0), np.full(10, 1.0))},
            ),
            asset_positions=[cls_forward],
        )


def test_settled_trade_declares_nothing_to_the_calculation() -> None:
    """Its set does not stop the resource of another position."""
    cls_asset = replace(STOCK, independent_set="S")
    cls_settled = SpotTrade(asset=cls_asset, quantity=10, settled=True)
    cls_result = calculate_balance(
        [Position(CORN, 1)],
        scenarios=_scenarios(10, corn=[70.0, 69.0]),
        collateral=Decimal(0),
        liquidity=LiquidityResource(limit=Decimal(0), eligible=frozenset({"CCMH27"})),
        asset_positions=[cls_settled],
    )
    assert cls_result.margin_call == 450


def test_long_forward_sales_are_provisioned_one_by_one() -> None:
    """The gain of the sale at 20 does not pay the deficit of the sale at 10."""
    list_forwards = [
        Forward(
            asset=STOCK,
            quantity=-10,
            price=Decimal(int_price),
            maturity=30,
            interest_factor="rate",
        )
        for int_price in (10, 20)
    ]
    cls_result = calculate_risk(
        [], scenarios=_scenarios(10, 15, rate=[1.0]), asset_positions=list_forwards
    )
    assert cls_result.risk == 50


def test_settled_trade_with_a_day_to_settle_raises() -> None:
    """A wrong flag would take the whole margin away."""
    with pytest.raises(ValueError, match="has no settlement_day"):
        _purchase(settled=True)


def test_bought_forward_that_settles_past_the_horizon_raises() -> None:
    """Its purchase is brought to D+4, and these scenarios stop on D+3."""
    cls_forward = Forward(asset=STOCK, quantity=10, price=Decimal(10), maturity=20)
    cls_scenarios = Scenarios({"petr4": np.full((1, 4), 10.0)})
    with pytest.raises(UncoveredPositionError, match="after the last day"):
        calculate_risk([], scenarios=cls_scenarios, asset_positions=[cls_forward])


def test_lender_is_compared_with_the_day_the_asset_is_due() -> None:
    """Manual p. 293: recalled on D+12, before the delivery on D+23, though it matures later."""
    list_positions = [
        Loan(asset=STOCK, quantity=10, maturity=50, grace=8),
        Loan(asset=STOCK, quantity=-10, maturity=40, grace=20),
    ]
    with pytest.raises(UncoveredPositionError, match="for a loan due after it"):
        calculate_risk([], scenarios=_scenarios(10), asset_positions=list_positions)


def test_numpy_integers_are_accepted_in_asset_positions() -> None:
    """A quantity or a day read from an array is an integer, as ``Position`` takes it."""
    cls_asset = replace(STOCK, settlement_days=np.int64(2))
    list_positions = [
        _purchase(np.int64(10), asset=cls_asset, settlement_day=np.int64(2)),
        Forward(asset=cls_asset, quantity=np.int64(5), price=Decimal(10), maturity=np.int64(3)),
        Loan(asset=cls_asset, quantity=np.int64(5), maturity=np.int64(8), grace=np.int64(0)),
    ]
    cls_result = calculate_risk([], scenarios=_scenarios(10), asset_positions=list_positions)
    assert cls_result.risk >= 0


@pytest.mark.parametrize(
    ("int_day", "int_column"), [(3, 2), (10, 9), (25, 9)], ids=["before", "on", "after"]
)
def test_payment_of_a_borrowed_asset_is_debited_on_its_day_or_on_the_last(
    *, int_day: int, int_column: int
) -> None:
    """Section 7.4.2.4, p. 294: the payment date or D+T, whichever comes first.

    Parameters
    ----------
    int_day : int
        Days to the payment.
    int_column : int
        Column of the debit, from D+1 as 0.
    """
    cls_payment = CorporatePayment(amount=Decimal("0.50"), days_to_payment=int_day)
    arr_with = _close_assets([_borrowed(cls_payment)], scenarios=_scenarios(10))[0]["PETR4"]
    arr_without = _close_assets([_borrowed()], scenarios=_scenarios(10))[0]["PETR4"]
    assert (arr_with - arr_without)[0].tolist() == [0] * int_column + [-5] + [0] * (9 - int_column)


def test_payment_after_the_asset_is_returned_is_still_debited_on_its_day() -> None:
    """The closeout returns it on D+5, and the payment of D+7 stays on D+7."""
    cls_loan = _borrowed(CorporatePayment(amount=Decimal(1), days_to_payment=7), grace=0)
    cls_plain = _borrowed(grace=0)
    arr_with = _close_assets([cls_loan], scenarios=_scenarios(10))[0]["PETR4"]
    arr_without = _close_assets([cls_plain], scenarios=_scenarios(10))[0]["PETR4"]
    assert (arr_with - arr_without)[0].tolist() == [0] * 6 + [-10] + [0] * 3


def test_payments_of_one_loan_add_to_the_margin() -> None:
    """Two payments of 0.50 and 1 on ten units cost 15 more."""
    list_payments = [
        CorporatePayment(amount=Decimal("0.50"), days_to_payment=3),
        CorporatePayment(amount=Decimal(1), days_to_payment=5),
    ]
    cls_with = calculate_risk(
        [], scenarios=_scenarios(10), asset_positions=[_borrowed(*list_payments)]
    )
    cls_without = calculate_risk([], scenarios=_scenarios(10), asset_positions=[_borrowed()])
    assert cls_with.permanent_loss - cls_without.permanent_loss == 15


def test_covered_borrower_still_owes_the_payment() -> None:
    """The cover sets the asset aside, not the money."""
    cls_payment = CorporatePayment(amount=Decimal(2), days_to_payment=3)
    cls_result = calculate_risk(
        [], scenarios=_scenarios(10), asset_positions=[_borrowed(cls_payment, covered=True)]
    )
    assert cls_result.risk == 20


def test_payment_on_a_lent_asset_raises() -> None:
    """No page says when the lender's receipt enters the closeout."""
    cls_payment = CorporatePayment(amount=Decimal(1), days_to_payment=3)
    with pytest.raises(ValueError, match="only a borrowed asset owes a payment"):
        _borrowed(cls_payment, quantity=10)


@pytest.mark.parametrize(
    ("str_amount", "int_day", "str_message"),
    [
        ("-1", 3, "amount must be zero or more"),
        ("NaN", 3, "amount must be zero or more"),
        ("1", 0, "days_to_payment must be positive"),
    ],
)
def test_impossible_payment_raises(*, str_amount: str, int_day: int, str_message: str) -> None:
    """A bad field is named.

    Parameters
    ----------
    str_amount : str
        Reais per unit.
    int_day : int
        Days to the payment.
    str_message : str
        Part of the error.
    """
    with pytest.raises(ValueError, match=str_message):
        CorporatePayment(amount=Decimal(str_amount), days_to_payment=int_day)


def test_loan_refuses_a_payment_that_is_not_one() -> None:
    """Every element is checked."""
    with pytest.raises(TypeError):
        _borrowed(Decimal(1))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("int_maturity", "int_day", "str_risk"),
    [(1, 3, "160.00"), (30, 1, "160.00"), (1, 1, "150.00")],
    ids=["paid_after_the_return", "paid_on_d1_returned_later", "both_on_d1"],
)
def test_payment_in_the_calculation_without_what_settles_on_the_first_day(
    *, int_maturity: int, int_day: int, str_risk: str
) -> None:
    """Section 7.6.7, p. 341: it leaves out what settles on D+1, and no more.

    The other positions lose 150 there. The loan is covered, so only its payment of 10 counts.

    Parameters
    ----------
    int_maturity : int
        Days to the return of the loan.
    int_day : int
        Days to the payment.
    str_risk : str
        Margin.
    """
    cls_loan = _borrowed(
        CorporatePayment(amount=Decimal(1), days_to_payment=int_day),
        asset=replace(STOCK, symbol="VALE3", risk_factor="vale3"),
        maturity=int_maturity,
        covered=True,
    )
    list_positions = [_purchase(settlement_day=1), _purchase(-10, price=Decimal(15)), cls_loan]
    cls_result = calculate_risk(
        [], scenarios=_scenarios(10, 30, vale3=[10.0]), asset_positions=list_positions
    )
    assert cls_result.risk == Decimal(str_risk)
