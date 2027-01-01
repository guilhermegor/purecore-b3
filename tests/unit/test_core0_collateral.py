"""Stocks deposited as collateral, against B3's manual, sections 7.4.2.5 and 7.6."""

from dataclasses import replace
from decimal import Decimal

import numpy as np
import pytest

from purecore_b3 import Scenarios, UncoveredPositionError
from purecore_b3.core0 import (
    Asset,
    Collateral,
    CollateralAsset,
    CollateralBalance,
    Forward,
    LiquidityLimit,
    LiquidityResource,
    Loan,
    SpotTrade,
    calculate_balance,
)


STOCK = Asset(
    symbol="PETR4",
    risk_factor="petr4",
    settlement_days=2,
    daily_liquidity_limit=Decimal(100),
    independent=False,
    independent_set=None,
)
OTHER = replace(STOCK, symbol="VALE3", risk_factor="vale3")
PRICES = Scenarios(
    {
        "petr4": np.array([[10.0, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20]]),
        "vale3": np.array([[5.0] * 11]),
    }
)


def _short(int_quantity: int = 10) -> SpotTrade:
    """Return a sale of the other stock at 1, which the closeout buys back at 5.

    Parameters
    ----------
    int_quantity : int
        Units sold.

    Returns
    -------
    SpotTrade
        A sale that costs 4 per unit on D+4.
    """
    return SpotTrade(
        asset=OTHER, quantity=-int_quantity, settled=False, settlement_day=2, price=Decimal(1)
    )


def _balance(
    *deposits: CollateralAsset, int_cash: int = 0, int_quantity: int = 10, **dict_more: object
) -> CollateralBalance:
    """Return the balance of the short sale with some collateral.

    Parameters
    ----------
    *deposits : CollateralAsset
        Assets deposited.
    int_cash : int
        Cash deposited.
    int_quantity : int
        Units sold short.
    **dict_more : object
        Other arguments of ``calculate_balance``.

    Returns
    -------
    CollateralBalance
        The balance.
    """
    return calculate_balance(
        [],
        scenarios=PRICES,
        collateral=Collateral(cash=Decimal(int_cash), assets=deposits),
        asset_positions=[_short(int_quantity)],
        **dict_more,  # type: ignore[arg-type]
    )


@pytest.mark.parametrize(
    ("int_quantity", "str_balance"),
    [(100, "1160.00"), (200, "2460.00"), (250, "3160.00")],
    ids=["one_day", "two_days", "three_days"],
)
def test_collateral_is_sold_from_d2_under_the_daily_limit(
    *, int_quantity: int, str_balance: str
) -> None:
    """Figure 7.63, p. 298: 100 at 12, then 100 at 13, then 50 at 14, less the 40 of the short.

    Parameters
    ----------
    int_quantity : int
        Units deposited.
    str_balance : str
        Excess of collateral.
    """
    cls_deposit = CollateralAsset(asset=STOCK, quantity=int_quantity, liquid=True)
    assert _balance(cls_deposit).balance == Decimal(str_balance)


def test_collateral_pays_on_the_first_day_what_is_due_later() -> None:
    """Section 7.4.2.5, p. 299: the sale value is booked on D+1."""
    cls_deposit = CollateralAsset(asset=STOCK, quantity=4, liquid=True)
    assert _balance(cls_deposit).margin_call == 0


@pytest.mark.parametrize(
    ("int_limit", "str_balance"),
    [(1201, "1160.00"), (1200, "1160.00"), (1199, "1159.00"), (0, "-40.00")],
    ids=["above_the_value", "the_value", "below_the_value", "none_counts"],
)
def test_illiquid_collateral_counts_up_to_the_resource(
    *, int_limit: int, str_balance: str
) -> None:
    """Equations 7.6 and 7.7: what exceeds the resource is debited on D+1.

    Parameters
    ----------
    int_limit : int
        Liquidity resource.
    str_balance : str
        Excess or deficit.
    """
    cls_deposit = CollateralAsset(asset=STOCK, quantity=100, liquid=False)
    cls_result = _balance(cls_deposit, liquidity=LiquidityLimit(limit=Decimal(int_limit)))
    assert cls_result.balance == Decimal(str_balance)


def test_illiquid_collateral_leaves_less_resource_for_the_positions() -> None:
    """Equation 7.14: VRL less what the collateral used."""
    cls_purchase = SpotTrade(
        asset=OTHER, quantity=100, settled=False, settlement_day=2, price=Decimal(5)
    )
    cls_result = calculate_balance(
        [],
        scenarios=PRICES,
        collateral=Collateral(
            cash=Decimal(0), assets=[CollateralAsset(asset=STOCK, quantity=10, liquid=False)]
        ),
        asset_positions=[cls_purchase],
        liquidity=LiquidityResource(limit=Decimal(400), eligible=frozenset({"VALE3"})),
    )
    assert cls_result.balance == Decimal("-100.00")


def test_collateral_takes_the_daily_limit_before_the_position() -> None:
    """Figure 7.65, p. 300: the position sells 20 on D+2 at 12 and 30 on D+3 at 13."""
    cls_purchase = SpotTrade(
        asset=STOCK, quantity=50, settled=False, settlement_day=2, price=Decimal(40)
    )
    cls_result = calculate_balance(
        [],
        scenarios=PRICES,
        collateral=Collateral(
            cash=Decimal(0), assets=[CollateralAsset(asset=STOCK, quantity=80, liquid=True)]
        ),
        asset_positions=[cls_purchase],
    )
    assert (cls_result.margin_call, cls_result.permanent_loss) == (1040, 410)


def test_two_deposits_of_one_asset_are_sold_together() -> None:
    """One daily limit, not one for each deposit."""
    cls_deposit = CollateralAsset(asset=STOCK, quantity=100, liquid=True)
    assert _balance(cls_deposit, cls_deposit).balance == Decimal("2460.00")


@pytest.mark.parametrize(
    "cls_position",
    [
        SpotTrade(asset=STOCK, quantity=-1, settled=False, settlement_day=2, price=Decimal(1)),
        Loan(asset=STOCK, quantity=-1, maturity=5, grace=None),
        Forward(asset=STOCK, quantity=-1, price=Decimal(1), maturity=30, interest_factor="vale3"),
    ],
    ids=["short", "borrowed", "forward_sold"],
)
def test_delivery_of_a_deposited_asset_raises(cls_position: SpotTrade) -> None:
    """No page says whether the collateral delivers or is sold.

    Parameters
    ----------
    cls_position : SpotTrade
        A position that has to deliver.
    """
    with pytest.raises(UncoveredPositionError, match="deposited as collateral"):
        calculate_balance(
            [],
            scenarios=PRICES,
            collateral=Collateral(
                cash=Decimal(0), assets=[CollateralAsset(asset=STOCK, quantity=10, liquid=True)]
            ),
            asset_positions=[cls_position],
        )


@pytest.mark.parametrize(("int_limit", "int_quantity"), [(0, 1), (10, 1000)])
def test_collateral_that_cannot_be_sold_in_time_raises(
    *, int_limit: int, int_quantity: int
) -> None:
    """What is not sold by D+T has no rule.

    Parameters
    ----------
    int_limit : int
        Daily limit.
    int_quantity : int
        Units deposited.
    """
    cls_deposit = CollateralAsset(
        asset=replace(STOCK, daily_liquidity_limit=Decimal(int_limit)),
        quantity=int_quantity,
        liquid=True,
    )
    with pytest.raises(UncoveredPositionError, match="does not close"):
        _balance(cls_deposit)


def test_illiquid_collateral_without_a_resource_gives_no_benefit() -> None:
    """With no resource, VRL is zero and the whole value is excess."""
    cls_result = _balance(CollateralAsset(asset=STOCK, quantity=100, liquid=False))
    assert cls_result.balance == _balance().balance


def test_collateral_takes_the_whole_resource_before_the_positions() -> None:
    """Equation 7.14: VRL of 400 against illiquid collateral of 1,200 leaves nothing."""
    cls_purchase = SpotTrade(
        asset=OTHER, quantity=100, settled=False, settlement_day=2, price=Decimal(5)
    )
    cls_result = calculate_balance(
        [],
        scenarios=PRICES,
        collateral=Collateral(
            cash=Decimal(0), assets=[CollateralAsset(asset=STOCK, quantity=100, liquid=False)]
        ),
        asset_positions=[cls_purchase],
        liquidity=LiquidityResource(limit=Decimal(400), eligible=frozenset({"VALE3"})),
    )
    assert (cls_result.margin_call, cls_result.transitory_loss) == (100, 100)


@pytest.mark.parametrize(
    "int_day", [1, 2], ids=["left_out_of_a_sub_portfolio", "in_every_portfolio"]
)
def test_delivery_raises_whatever_the_sub_portfolio(int_day: int) -> None:
    """The whole portfolio holds every delivery, so no sub-portfolio can hide one.

    Parameters
    ----------
    int_day : int
        Settlement day of the sale.
    """
    list_positions = [
        SpotTrade(
            asset=STOCK, quantity=-1, settled=False, settlement_day=int_day, price=Decimal(1)
        ),
        SpotTrade(asset=OTHER, quantity=1, settled=False, settlement_day=2, price=Decimal(1)),
    ]
    with pytest.raises(UncoveredPositionError, match="deposited as collateral"):
        calculate_balance(
            [],
            scenarios=PRICES,
            collateral=Collateral(
                cash=Decimal(0), assets=[CollateralAsset(asset=STOCK, quantity=10, liquid=True)]
            ),
            asset_positions=list_positions,
        )


@pytest.mark.parametrize(
    ("list_deposits", "str_message"),
    [
        (
            [
                CollateralAsset(asset=STOCK, quantity=1, liquid=True),
                CollateralAsset(asset=STOCK, quantity=1, liquid=False),
            ],
            "as liquid and as illiquid",
        ),
        (
            [
                CollateralAsset(asset=STOCK, quantity=1, liquid=True),
                CollateralAsset(
                    asset=replace(STOCK, risk_factor="vale3"), quantity=1, liquid=True
                ),
            ],
            "two different contracts or assets",
        ),
        (
            [CollateralAsset(asset=replace(STOCK, risk_factor="x"), quantity=1, liquid=True)],
            "no scenario for risk factor",
        ),
    ],
    ids=["liquid_and_not", "two_assets", "no_price"],
)
def test_impossible_deposits_raise(
    *, list_deposits: list[CollateralAsset], str_message: str
) -> None:
    """A bad input is named.

    Parameters
    ----------
    list_deposits : list[CollateralAsset]
        The deposits.
    str_message : str
        Part of the error.
    """
    with pytest.raises(ValueError, match=str_message):
        _balance(*list_deposits, liquidity=LiquidityLimit(limit=Decimal(1)))


@pytest.mark.parametrize("int_quantity", [0, -1, 10**16])
def test_impossible_collateral_quantity_raises(int_quantity: int) -> None:
    """A deposit has units.

    Parameters
    ----------
    int_quantity : int
        The bad quantity.
    """
    with pytest.raises(ValueError, match="collateral quantity"):
        CollateralAsset(asset=STOCK, quantity=int_quantity, liquid=True)


def test_deposit_that_does_not_say_whether_it_is_liquid_raises() -> None:
    """There is no default for liquid."""
    with pytest.raises(TypeError):
        CollateralAsset(asset=STOCK, quantity=1)  # type: ignore[call-arg]


def test_negative_limit_alone_raises() -> None:
    """The limit is money that exists."""
    with pytest.raises(ValueError, match="limit must be zero or more"):
        LiquidityLimit(limit=Decimal(-1))


def test_assets_and_positions_are_added_before_they_are_read() -> None:
    """1.009999994 less 0.000000004 is 1.00999999; each read on its own would give 1.01."""
    cls_scenarios = Scenarios(
        {
            "petr4": np.array([[1.0, 1.0, 0.000000004] + [1.0] * 8]),
            "vale3": np.array([[1.009999994] * 11]),
        }
    )
    cls_result = calculate_balance(
        [],
        scenarios=cls_scenarios,
        collateral=Collateral(
            cash=Decimal(0), assets=[CollateralAsset(asset=STOCK, quantity=1, liquid=True)]
        ),
        asset_positions=[
            SpotTrade(asset=OTHER, quantity=-1, settled=False, settlement_day=2, price=Decimal(0))
        ],
    )
    assert cls_result.margin_call == Decimal("1.00")


ALONE = replace(STOCK, independent=True)
FIXED = Scenarios(
    {"petr4": np.full((1, 11), 10.0), "vale3": np.full((1, 11), 5.0)},
    envelopes={"petr4": (np.full(10, 8.0), np.full(10, 12.0))},
)


def test_independent_collateral_is_sold_at_the_inferior_envelope() -> None:
    """Section 7.10.2.1, p. 363: a day with a sale takes the inferior envelope."""
    cls_result = calculate_balance(
        [],
        scenarios=FIXED,
        collateral=Collateral(
            cash=Decimal(0), assets=[CollateralAsset(asset=ALONE, quantity=100, liquid=True)]
        ),
        asset_positions=[_short()],
    )
    assert cls_result.balance == Decimal("760.00")


def test_collateral_and_a_position_net_their_trades_on_one_independent_factor() -> None:
    """Sold at 12 because 200 are bought back on two days: apart, it would be sold at 8."""
    cls_pair = replace(ALONE, symbol="PETR3")
    cls_short = SpotTrade(
        asset=cls_pair, quantity=-200, settled=False, settlement_day=2, price=Decimal(1)
    )
    cls_result = calculate_balance(
        [],
        scenarios=FIXED,
        collateral=Collateral(
            cash=Decimal(0), assets=[CollateralAsset(asset=ALONE, quantity=100, liquid=True)]
        ),
        asset_positions=[cls_short],
    )
    assert cls_result.balance == Decimal("-1000.00")


def test_collateral_of_an_asset_in_a_set_raises() -> None:
    """No page says in which measure of a set the sale of a collateral enters."""
    cls_in_set = replace(STOCK, independent_set="x")
    with pytest.raises(UncoveredPositionError, match="independent set"):
        _balance(CollateralAsset(asset=cls_in_set, quantity=1, liquid=True))


def test_position_waits_for_the_limit_the_collateral_takes_on_an_independent_factor() -> None:
    """The collateral takes D+2, so the purchase is sold on D+3 at 8: 400 stay lost."""
    cls_purchase = SpotTrade(
        asset=ALONE, quantity=100, settled=False, settlement_day=2, price=Decimal(20)
    )
    cls_result = calculate_balance(
        [],
        scenarios=FIXED,
        collateral=Collateral(
            cash=Decimal(0), assets=[CollateralAsset(asset=ALONE, quantity=100, liquid=True)]
        ),
        asset_positions=[cls_purchase],
    )
    assert cls_result.permanent_loss == Decimal("400.00")


_DEAR = Scenarios({"petr4": np.full((1, 11), 1e7), "vale3": np.full((1, 11), 1e7)})


def test_limit_on_illiquid_collateral_is_subtracted_before_the_loss_is_read() -> None:
    """The short costs 999,999,900 and the collateral counts one cent less."""
    cls_result = calculate_balance(
        [],
        scenarios=_DEAR,
        collateral=Collateral(
            cash=Decimal(0), assets=[CollateralAsset(asset=STOCK, quantity=100, liquid=False)]
        ),
        liquidity=LiquidityLimit(limit=Decimal("999999899.99")),
        asset_positions=[_short(100)],
    )
    assert (cls_result.balance, cls_result.permanent_loss) == (Decimal("-0.01"), Decimal("0.01"))


def test_resource_left_by_illiquid_collateral_is_exact() -> None:
    """A dip of 1,000,000,000, 100,000,000 of collateral and one cent less of resource."""
    cls_purchase = SpotTrade(
        asset=OTHER, quantity=100, settled=False, settlement_day=2, price=Decimal(10**7)
    )
    cls_result = calculate_balance(
        [],
        scenarios=_DEAR,
        collateral=Collateral(
            cash=Decimal(0), assets=[CollateralAsset(asset=STOCK, quantity=10, liquid=False)]
        ),
        liquidity=LiquidityResource(limit=Decimal("999999999.99"), eligible=frozenset({"VALE3"})),
        asset_positions=[cls_purchase],
    )
    assert (cls_result.balance, cls_result.transitory_loss) == (Decimal("-0.01"), Decimal("0.01"))


def test_numpy_integer_of_a_deposit_is_kept_as_int() -> None:
    """A quantity read from an array is a quantity."""
    cls_deposit = CollateralAsset(asset=STOCK, quantity=np.int64(5), liquid=True)
    assert type(cls_deposit.quantity) is int


def test_collateral_alone_does_not_make_a_symbol_eligible() -> None:
    """The resource is for the closeout of positions, equation 7.14."""
    with pytest.raises(ValueError, match="eligible symbols with no position"):
        calculate_balance(
            [],
            scenarios=PRICES,
            collateral=Collateral(
                cash=Decimal(0), assets=[CollateralAsset(asset=STOCK, quantity=1, liquid=True)]
            ),
            liquidity=LiquidityResource(limit=Decimal(1), eligible=frozenset({"PETR4"})),
            asset_positions=[_short()],
        )


@pytest.mark.parametrize("obj_asset", [Decimal(1), STOCK, None], ids=["amount", "asset", "none"])
def test_collateral_refuses_an_element_that_is_not_a_deposit(obj_asset: object) -> None:
    """Every element is checked, not one sampled.

    Parameters
    ----------
    obj_asset : object
        What is not a deposit.
    """
    cls_deposit = CollateralAsset(asset=STOCK, quantity=1, liquid=True)
    with pytest.raises(TypeError, match="Assets value"):
        Collateral(cash=Decimal(0), assets=[cls_deposit, obj_asset])  # type: ignore[list-item]


def test_collateral_keeps_its_own_copy_of_the_assets() -> None:
    """A later change to the caller's list changes nothing."""
    list_assets = [CollateralAsset(asset=STOCK, quantity=1, liquid=True)]
    cls_collateral = Collateral(cash=Decimal(0), assets=list_assets)
    list_assets.clear()
    assert len(cls_collateral.assets) == 1


@pytest.mark.parametrize("str_cash", ["-1", "NaN", "Infinity"])
def test_collateral_refuses_a_bad_amount_of_cash(str_cash: str) -> None:
    """The cash is checked as a ``Decimal`` collateral is.

    Parameters
    ----------
    str_cash : str
        The bad amount.
    """
    with pytest.raises(ValueError, match="collateral"):
        Collateral(cash=Decimal(str_cash), assets=[])


def test_liquid_collateral_can_move_the_balance_by_more_than_its_sale() -> None:
    """Sold for 800 at 8, and the short is then bought back at 8, not 12: -550 becomes 450."""
    cls_short = SpotTrade(
        asset=replace(ALONE, symbol="PETR3"),
        quantity=-50,
        settled=False,
        settlement_day=2,
        price=Decimal(1),
    )
    cls_result = calculate_balance(
        [],
        scenarios=FIXED,
        collateral=Collateral(
            cash=Decimal(0), assets=[CollateralAsset(asset=ALONE, quantity=100, liquid=True)]
        ),
        asset_positions=[cls_short],
    )
    assert cls_result.balance == Decimal("450.00")


@pytest.mark.parametrize(
    ("int_deposited", "str_call"), [(0, "550.00"), (100, "350.00")], ids=["without", "with"]
)
def test_illiquid_collateral_worth_nothing_still_moves_an_independent_factor(
    *, int_deposited: int, str_call: str
) -> None:
    """Section 7.10.2.1, p. 363: the exposure counts the guarantees the closeout sells.

    Parameters
    ----------
    int_deposited : int
        Units deposited, illiquid and with no resource, so they count as zero.
    str_call : str
        Margin call.
    """
    cls_short = SpotTrade(
        asset=replace(ALONE, symbol="PETR3"),
        quantity=-50,
        settled=False,
        settlement_day=2,
        price=Decimal(1),
    )
    list_assets = [
        CollateralAsset(asset=ALONE, quantity=int_units, liquid=False)
        for int_units in (int_deposited,)
        if int_units
    ]
    cls_result = calculate_balance(
        [],
        scenarios=FIXED,
        collateral=Collateral(cash=Decimal(0), assets=list_assets),
        asset_positions=[cls_short],
    )
    assert cls_result.margin_call == Decimal(str_call)


@pytest.mark.parametrize("bool_liquid", [True, False], ids=["liquid", "illiquid"])
def test_collateral_worth_more_than_a_float_holds_raises(*, bool_liquid: bool) -> None:
    """Ten units at 1e308 are no amount of reais.

    Parameters
    ----------
    bool_liquid : bool
        Whether the deposit is liquid.
    """
    cls_deposit = CollateralAsset(asset=STOCK, quantity=10, liquid=bool_liquid)
    with pytest.raises(ValueError, match="collateral is too large"):
        calculate_balance(
            [],
            scenarios=Scenarios(
                {"petr4": np.full((1, 11), 1e308), "vale3": np.full((1, 11), 5.0)}
            ),
            collateral=Collateral(cash=Decimal(0), assets=[cls_deposit]),
            asset_positions=[_short()],
        )


def test_liquid_and_used_illiquid_collateral_that_overflow_together_raise() -> None:
    """Each sum fits a float, and the two together do not."""
    dict_levels = {name: np.full((1, 11), 1e308) for name in ("petr4", "vale3")}
    cls_other = replace(OTHER, symbol="ITUB4", risk_factor="itub4")
    dict_levels["itub4"] = np.full((1, 11), 5.0)
    list_assets = [
        CollateralAsset(asset=STOCK, quantity=1, liquid=True),
        CollateralAsset(asset=OTHER, quantity=1, liquid=False),
    ]
    with pytest.raises(ValueError, match="collateral is too large"):
        calculate_balance(
            [],
            scenarios=Scenarios(dict_levels),
            collateral=Collateral(cash=Decimal(0), assets=list_assets),
            liquidity=LiquidityLimit(limit=Decimal("1.7e308")),
            asset_positions=[replace(_short(1), asset=cls_other)],
        )


def test_deposit_leaves_the_whole_of_a_daily_limit_above_the_largest_quantity() -> None:
    """With a limit of 10**20 the purchase of 10**15 is still sold whole on D+2, at 10."""
    cls_stock = replace(STOCK, daily_liquidity_limit=Decimal(10**20))
    cls_other = replace(OTHER, daily_liquidity_limit=Decimal(10**20))
    cls_purchase = SpotTrade(
        asset=cls_stock, quantity=10**15, settled=False, settlement_day=2, price=Decimal(10)
    )
    cls_short = SpotTrade(
        asset=cls_other, quantity=-(10**15), settled=False, settlement_day=2, price=Decimal(0)
    )
    cls_result = calculate_balance(
        [],
        scenarios=Scenarios(
            {
                "petr4": np.array([[10.0, 10, 10] + [7.0] * 8]),
                "vale3": np.full((1, 11), 10.0),
            }
        ),
        collateral=Collateral(
            cash=Decimal(0),
            assets=[CollateralAsset(asset=cls_stock, quantity=10**14, liquid=True)],
        ),
        asset_positions=[cls_purchase, cls_short],
    )
    assert cls_result.permanent_loss == Decimal(9 * 10**15)
