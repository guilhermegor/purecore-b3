"""CORE0 for listed futures, against the numbers B3 prints in its own documents."""

from dataclasses import replace
from decimal import ROUND_DOWN, Decimal, localcontext

import numpy as np
from numpy.typing import NDArray
import pytest

from purecore_b3 import Future, Position, RiskResult, Scenarios, UncoveredPositionError
from purecore_b3._internal.closeout.losses import Losses, measure_losses
from purecore_b3._internal.closeout.market_risk import daily_adjustments
from purecore_b3._internal.closeout.strategy import open_quantities
from purecore_b3.core0 import LiquidityResource, calculate_balance, calculate_risk
from purecore_b3.core0.risk import _add_once


FORWARD = Future(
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
)
DOLLAR = replace(
    FORWARD,
    symbol="DOLG27",
    formula_id=1,
    risk_factors={0: "dollar", 1: "rate", 2: "coupon"},
    multiplier=Decimal(50),
    trading_unit=Decimal(1000),
)
DI1 = replace(
    FORWARD,
    symbol="DI1F29",
    formula_id=6,
    risk_factors={1: "rate", 9: "index"},
    multiplier=Decimal(1),
    trading_unit=Decimal(100000),
)


def _path(*floats: float) -> NDArray[np.float64]:
    """Return one scenario of a risk factor, from today on.

    Parameters
    ----------
    *floats : float
        Level on each day.

    Returns
    -------
    NDArray[np.float64]
        A matrix with a single row.
    """
    return np.array([floats], dtype=np.float64)


def _corn(*floats: float) -> Scenarios:
    """Return one scenario for the corn curve.

    Parameters
    ----------
    *floats : float
        Price on each day.

    Returns
    -------
    Scenarios
        The scenario.
    """
    return Scenarios({"corn": _path(*floats)})


@pytest.fixture
def corn_fall() -> RiskResult:
    """Return the margin of 10 long contracts when the price falls 1, 2 and then 4.

    Returns
    -------
    RiskResult
        With a limit of 5 contracts a day, 5 contracts are still open on D+3.
    """
    cls_future = replace(FORWARD, daily_liquidity_limit=Decimal(5))
    return calculate_risk([Position(cls_future, 10)], scenarios=_corn(70, 69, 67, 63, 0))


def test_dollar_future_of_the_manual() -> None:
    """The short dollar position of section 7.4.2.6 (b), p. 315, pays 109,651 and 113,009."""
    cls_scenarios = Scenarios(
        {
            "dollar": _path(5, 5.219302, 5.44532, 9),
            "rate": _path(1, 1, 1, 1),
            "coupon": _path(1, 1, 1, 1),
        }
    )
    cls_result = calculate_risk([Position(DOLLAR, -10)], scenarios=cls_scenarios)
    assert cls_result.risk == Decimal("222660.00")


def test_losses_of_the_manual() -> None:
    """Section 7.4.2.6 (b), p. 316-317, gives the flow, and 7.6.6, p. 340, its two losses."""
    arr_accumulated = _path(372856, -18135, -131144, -131144, -95844, 28766, -63066)
    cls_losses = measure_losses([np.diff(arr_accumulated, prepend=0)])
    assert [cls_losses.permanent.item(), cls_losses.transitory.item()] == pytest.approx(
        [-63066, -68078]
    )


def test_half_of_the_position_takes_the_third_adjustment(corn_fall: RiskResult) -> None:
    """Figure 7.4, p. 256: Q x A1 + Q x A2 + Q/2 x A3."""
    assert corn_fall.risk == Decimal(450) * (10 * 1 + 10 * 2 + 5 * 4)


def test_dollar_price_matches_the_settlement_of_b3() -> None:
    """The neutral levels of 2026-12-23 give the reference price of DOLG27, 5,687.41."""
    cls_scenarios = Scenarios(
        {
            "dollar": _path(0, 5.6478),
            "rate": _path(1, 1.1366 ** (26 / 252)),
            "coupon": _path(1, 1 + 0.0562 * 40 / 360),
        }
    )
    cls_future = replace(DOLLAR, multiplier=Decimal(1))
    arr_price = daily_adjustments(cls_future, cls_scenarios=cls_scenarios)
    assert arr_price.item() == pytest.approx(5687.41, abs=0.05)


def test_mini_index_is_a_fifth_of_the_full_contract() -> None:
    """The multiplier applies to formula 8, which B3 prints without it."""
    cls_scenarios = Scenarios(
        {
            "ibovespa": _path(170000, 160000, 150000, 1),
            "rate": _path(1, 1, 1, 1),
            "carry": _path(1, 1, 1, 1),
        }
    )
    cls_mini = replace(
        FORWARD,
        symbol="WING27",
        formula_id=8,
        risk_factors={0: "ibovespa", 1: "rate", 2: "carry"},
        multiplier=Decimal("0.2"),
    )
    cls_result = calculate_risk([Position(cls_mini, 1)], scenarios=cls_scenarios)
    assert cls_result.risk == Decimal("4000.00")


def test_di1_that_only_accrues_has_no_adjustment() -> None:
    """A unit price that grows as the spot index has nothing to settle."""
    float_day = 1.0005
    cls_scenarios = Scenarios(
        {
            "rate": _path(1.2, 1.2 / float_day),
            "index": _path(500000, 500000 * float_day),
        }
    )
    arr_adjustments = daily_adjustments(DI1, cls_scenarios=cls_scenarios)
    assert arr_adjustments.item() == pytest.approx(0, abs=1e-6)


def test_di1_replaces_a_zero_index_by_the_minimum() -> None:
    """B3 divides by 0.0000001 when yesterday's index is zero."""
    cls_scenarios = Scenarios({"rate": _path(1, 1), "index": _path(0, 1e-7)})
    arr_adjustments = daily_adjustments(DI1, cls_scenarios=cls_scenarios)
    assert arr_adjustments.item() == pytest.approx(0, abs=1e-6)


def test_early_gain_does_not_hide_a_later_loss() -> None:
    """The permanent loss is the balance at the end, not the sum of the losses."""
    cls_result = calculate_risk([Position(FORWARD, 1)], scenarios=_corn(70, 71, 68, 68))
    assert (cls_result.permanent_loss, cls_result.transitory_loss) == (900, 0)


def test_early_loss_that_comes_back_is_transitory() -> None:
    """Cash needed along the way is part of the margin."""
    cls_result = calculate_risk([Position(FORWARD, 1)], scenarios=_corn(70, 68, 70, 70))
    assert (cls_result.permanent_loss, cls_result.transitory_loss) == (0, 900)


def test_worst_scenario_is_the_one_with_the_largest_loss() -> None:
    """A long position is hurt by the scenario in which the price falls."""
    cls_scenarios = Scenarios({"corn": np.array([[70, 75, 80, 80], [70, 65, 60, 60.0]])})
    cls_result = calculate_risk([Position(FORWARD, 1)], scenarios=cls_scenarios)
    assert (cls_result.worst_scenario, cls_result.risk) == (1, 4500)


def test_opposite_positions_offset_each_other() -> None:
    """CORE0 nets gains and losses of the same scenario."""
    cls_other = replace(FORWARD, symbol="CCMK27")
    list_positions = [Position(FORWARD, 10), Position(cls_other, -10)]
    cls_result = calculate_risk(list_positions, scenarios=_corn(70, 60, 50, 50))
    assert cls_result.risk == 0


def test_hedge_near_maturity_is_not_counted_on() -> None:
    """The margin already covers the day on which the short contract is gone."""
    cls_near = replace(FORWARD, symbol="CCMF27", days_to_maturity=3)
    list_positions = [Position(FORWARD, 10), Position(cls_near, -10)]
    cls_result = calculate_risk(list_positions, scenarios=_corn(70, 60, 50, 50))
    assert (cls_result.left_out, cls_result.risk) == (("CCMF27",), 90000)


def test_worst_portfolio_is_chosen_before_truncation() -> None:
    """The whole portfolio loses 10.005 and the other one 10.009: both are 10.00 in cents."""
    cls_far = replace(FORWARD, multiplier=Decimal(1), risk_factors={7: "far"})
    cls_near = replace(cls_far, symbol="CCMF27", risk_factors={7: "near"}, days_to_maturity=3)
    cls_scenarios = Scenarios(
        {
            "far": _path(20, 9.991, 20, 20),
            "near": _path(20, 30.009, 9.995, 9.995),
        }
    )
    list_positions = [Position(cls_far, 1), Position(cls_near, 1)]
    cls_result = calculate_risk(list_positions, scenarios=cls_scenarios)
    assert (cls_result.left_out, cls_result.transitory_loss) == (("CCMF27",), 10)


def test_fractional_limit_closes_on_the_exact_day() -> None:
    """29 contracts at 0.58 a day take exactly 50 days."""
    cls_future = replace(
        FORWARD, daily_liquidity_limit=Decimal("0.58"), minimum_closeout_day=1, days_to_maturity=60
    )
    arr_open = open_quantities(Position(cls_future, 29), int_horizon=51)
    assert np.count_nonzero(arr_open) == 50


def test_whole_portfolio_wins_when_it_is_the_worse_one() -> None:
    """A contract near maturity still counts when it adds risk."""
    cls_near = replace(FORWARD, symbol="CCMF27", days_to_maturity=3)
    list_positions = [Position(FORWARD, 10), Position(cls_near, 10)]
    cls_result = calculate_risk(list_positions, scenarios=_corn(70, 60, 50, 50))
    assert (cls_result.left_out, cls_result.risk) == ((), 180000)


def test_portfolio_all_near_maturity_is_measured_whole() -> None:
    """With every contract near maturity there is no second portfolio to compare."""
    cls_near = replace(FORWARD, days_to_maturity=3)
    cls_result = calculate_risk([Position(cls_near, 1)], scenarios=_corn(70, 69, 68, 68))
    assert (cls_result.left_out, cls_result.risk) == ((), 900)


def test_amount_just_below_a_cent_is_not_rounded_up() -> None:
    """Both losses are 0.0099996, so each is zero cents and together they are one."""
    cls_future = replace(FORWARD, multiplier=Decimal(1))
    cls_scenarios = _corn(1, 0.9800008, 0.9900004, 0.9900004)
    cls_result = calculate_risk([Position(cls_future, 1)], scenarios=cls_scenarios)
    assert (cls_result.risk, cls_result.permanent_loss, cls_result.transitory_loss) == (
        Decimal("0.01"),
        0,
        0,
    )


def test_amount_stored_just_below_the_cent_keeps_it() -> None:
    """0.29 is 0.28999999999999998 as a float."""
    cls_future = replace(FORWARD, multiplier=Decimal(1))
    cls_result = calculate_risk([Position(cls_future, 1)], scenarios=_corn(0.29, 0, 0, 0))
    assert cls_result.risk == Decimal("0.29")


def test_adjustment_too_large_for_a_float_raises() -> None:
    """An infinite adjustment would end as a margin that is not a number."""
    cls_future = replace(FORWARD, multiplier=Decimal("1e200"), trading_unit=Decimal("1e200"))
    with pytest.raises(ValueError, match="amount is too large"):
        daily_adjustments(cls_future, cls_scenarios=_corn(70, 69, 68, 68))


def test_precision_of_the_caller_does_not_change_the_margin() -> None:
    """A program that works with 4 digits still gets the whole amount."""
    with localcontext() as cls_context:
        cls_context.prec = 4
        cls_result = calculate_risk([Position(FORWARD, 123)], scenarios=_corn(70, 69, 68.5, 68.5))
    assert cls_result.risk == Decimal("83025.00")


@pytest.mark.filterwarnings("ignore:overflow encountered")
def test_portfolio_too_large_for_a_float_raises() -> None:
    """Each adjustment is finite, and the quantity takes it past the limit."""
    cls_future = replace(FORWARD, multiplier=Decimal("1e308"))
    with pytest.raises(ValueError, match="too large to add up"):
        calculate_risk([Position(cls_future, 2)], scenarios=_corn(0, -1, 0, 0))


def test_amount_is_truncated_to_cents() -> None:
    """B3 truncates too: 7118.38088 is published as 7118.3808."""
    cls_result = calculate_risk([Position(FORWARD, 1)], scenarios=_corn(1, 0.99998, 0.99996, 1))
    assert cls_result.risk == Decimal("0.01")


@pytest.mark.parametrize(
    ("dict_change", "str_message"),
    [
        ({"formula_id": 2}, "risk formula 2 is not covered"),
        ({"daily_liquidity_limit": Decimal(0)}, "does not close and settle"),
        ({"daily_liquidity_limit": Decimal(5)}, "does not close and settle"),
        ({"days_to_maturity": 1}, "matures before the closeout ends"),
        (
            {"daily_liquidity_limit": Decimal(5), "optimized_closeout": True},
            "needs the optimised closeout",
        ),
    ],
)
def test_position_outside_the_scope_raises(
    *, dict_change: dict[str, object], str_message: str
) -> None:
    """A position the engine does not cover never counts as zero.

    Parameters
    ----------
    dict_change : dict[str, object]
        What takes the contract out of the scope.
    str_message : str
        Part of the error.
    """
    cls_future = replace(FORWARD, **dict_change)  # type: ignore[arg-type]
    with pytest.raises(UncoveredPositionError, match=str_message):
        calculate_risk([Position(cls_future, 10)], scenarios=_corn(70, 69, 67, 63))


def test_optimised_contracts_with_different_first_days_raise() -> None:
    """Section 7.4.2.7, item B.ii, p. 318, needs a day on which the whole group can close."""
    cls_first = replace(FORWARD, optimized_closeout=True)
    cls_later = replace(cls_first, symbol="CCMK27", minimum_closeout_day=3)
    with pytest.raises(UncoveredPositionError, match="different first days"):
        calculate_risk(
            [Position(cls_first, 1), Position(cls_later, 1)], scenarios=_corn(70, 69, 68, 68, 68)
        )


def test_optimised_contract_that_closes_on_the_first_day_is_covered() -> None:
    """Section 7.4.2.7, item B.ii, p. 318: the optimised strategy is not applied then."""
    cls_future = replace(FORWARD, optimized_closeout=True)
    cls_result = calculate_risk([Position(cls_future, 1)], scenarios=_corn(70, 69, 68, 68))
    assert cls_result.risk == 900


@pytest.mark.parametrize(
    ("list_positions", "dict_levels", "str_message"),
    [
        ([], {"corn": _path(70, 69, 68, 68)}, "no position"),
        ([Position(FORWARD, 1)] * 2, {"corn": _path(70, 69, 68, 68)}, "appears twice"),
        ([Position(FORWARD, 1)], {"cattle": _path(70, 69, 68, 68)}, "no scenario for risk factor"),
        (
            [Position(replace(FORWARD, risk_factors={0: "corn"}), 1)],
            {"corn": _path(70, 69, 68, 68)},
            "needs qualifier 7",
        ),
        (
            [Position(DI1, 1)],
            {"rate": _path(0, 1, 1, 1), "index": _path(1, 1, 1, 1)},
            "factor is zero",
        ),
        (
            [Position(DOLLAR, 1)],
            {"dollar": _path(5, 5, 5, 5), "rate": _path(0, 0, 0, 0), "coupon": _path(1, 1, 1, 1)},
            "rate: a rate or carry factor is zero",
        ),
        (
            [Position(DOLLAR, 1)],
            {"dollar": _path(5, 5, 5, 5), "rate": _path(1, 1, 1, 1), "coupon": _path(1, 1, -1, 1)},
            "coupon: a rate or carry factor is zero or negative",
        ),
    ],
)
def test_portfolio_that_cannot_be_calculated_raises(
    *,
    list_positions: list[Position],
    dict_levels: dict[str, NDArray[np.float64]],
    str_message: str,
) -> None:
    """A problem in the input is named, not turned into a number.

    Parameters
    ----------
    list_positions : list[Position]
        The portfolio.
    dict_levels : dict[str, NDArray[np.float64]]
        The scenarios.
    str_message : str
        Part of the error.
    """
    with pytest.raises(ValueError, match=str_message):
        calculate_risk(list_positions, scenarios=Scenarios(dict_levels))


@pytest.mark.parametrize(
    ("str_collateral", "str_balance", "str_call"),
    [("0", "-900.00", "900.00"), ("500", "-400.00", "400.00"), ("1000.005", "100.00", "0")],
)
def test_balance_is_the_collateral_less_the_loss(
    *, str_collateral: str, str_balance: str, str_call: str
) -> None:
    """Equations 1.5 and 7.15: the margin call is the balance only when it is negative.

    Parameters
    ----------
    str_collateral : str
        Cash deposited.
    str_balance : str
        Excess or deficit.
    str_call : str
        Margin call.
    """
    cls_result = calculate_balance(
        [Position(FORWARD, 1)], scenarios=_corn(70, 69, 68, 68), collateral=Decimal(str_collateral)
    )
    assert (cls_result.balance, cls_result.margin_call) == (
        Decimal(str_balance),
        Decimal(str_call),
    )


def test_resource_reduces_only_the_transitory_loss() -> None:
    """Section 7.6.5.1, p. 339: the permanent loss stays."""
    cls_result = calculate_risk(
        [Position(FORWARD, 1)],
        scenarios=_corn(70, 67, 69, 69),
        liquidity=LiquidityResource(limit=Decimal(500), eligible=frozenset({"CCMH27"})),
    )
    assert (cls_result.permanent_loss, cls_result.transitory_loss) == (450, 400)


def test_balance_counts_the_resource() -> None:
    """The margin call drops by the resource used."""
    cls_result = calculate_balance(
        [Position(FORWARD, 1)],
        scenarios=_corn(70, 67, 69, 69),
        collateral=Decimal(100),
        liquidity=LiquidityResource(limit=Decimal(500), eligible=frozenset({"CCMH27"})),
    )
    assert cls_result.margin_call == Decimal("750.00")


def test_resource_applies_to_the_portfolio_without_near_contracts() -> None:
    """Section 7.6.8: both portfolios follow the same rules, even with no eligible one left."""
    cls_near = replace(FORWARD, symbol="CCMF27", days_to_maturity=3, risk_factors={7: "near"})
    cls_scenarios = Scenarios({"corn": _path(70, 60, 60, 60), "near": _path(70, 80, 80, 80)})
    cls_result = calculate_balance(
        [Position(FORWARD, 1), Position(cls_near, 1)],
        scenarios=cls_scenarios,
        collateral=Decimal(1000),
        liquidity=LiquidityResource(limit=Decimal(500), eligible=frozenset({"CCMF27"})),
    )
    assert (cls_result.left_out, cls_result.balance) == (("CCMF27",), -3500)


def test_balance_with_no_loss_comes_from_the_portfolio_with_least_excess() -> None:
    """Both portfolios have no loss, and the one without the hedge leaves less collateral."""
    cls_near = replace(FORWARD, symbol="CCMF27", days_to_maturity=3)
    cls_result = calculate_balance(
        [Position(FORWARD, 1), Position(cls_near, -1)],
        scenarios=_corn(70, 68, 68, 68),
        collateral=Decimal(1000),
    )
    assert (cls_result.left_out, cls_result.balance) == (("CCMF27",), 100)


@pytest.mark.parametrize("str_collateral", ["-1", "NaN", "Infinity", "1e400"])
def test_impossible_collateral_raises(str_collateral: str) -> None:
    """A deposit is money that exists.

    Parameters
    ----------
    str_collateral : str
        The bad amount.
    """
    with pytest.raises(ValueError, match="collateral must be zero or more"):
        calculate_balance(
            [Position(FORWARD, 1)],
            scenarios=_corn(70, 69, 68, 68),
            collateral=Decimal(str_collateral),
        )


@pytest.mark.parametrize(
    ("str_limit", "set_eligible", "str_message"),
    [
        ("-1", frozenset({"CCMH27"}), "limit must be zero or more"),
        ("NaN", frozenset({"CCMH27"}), "limit must be zero or more"),
        ("1", frozenset(), "eligible cannot be empty"),
    ],
)
def test_impossible_resource_raises(
    *, str_limit: str, set_eligible: frozenset[str], str_message: str
) -> None:
    """A bad limit or group is named.

    Parameters
    ----------
    str_limit : str
        The limit.
    set_eligible : frozenset[str]
        The group.
    str_message : str
        Part of the error.
    """
    with pytest.raises(ValueError, match=str_message):
        LiquidityResource(limit=Decimal(str_limit), eligible=set_eligible)


def test_eligible_symbol_with_no_position_raises() -> None:
    """A mistyped symbol must not silently drop the resource."""
    with pytest.raises(ValueError, match="eligible symbols with no position"):
        calculate_risk(
            [Position(FORWARD, 1)],
            scenarios=_corn(70, 69, 68, 68),
            liquidity=LiquidityResource(limit=Decimal(1), eligible=frozenset({"CCMK27"})),
        )


@pytest.mark.parametrize("str_amount", ["-1e-1000", "-1e-400"])
def test_negative_amount_too_small_for_a_float_raises(str_amount: str) -> None:
    """As a float it is -0.0, which is not below zero.

    Parameters
    ----------
    str_amount : str
        The bad amount.
    """
    with pytest.raises(ValueError, match="collateral must be zero or more"):
        calculate_balance(
            [Position(FORWARD, 1)],
            scenarios=_corn(70, 69, 68, 68),
            collateral=Decimal(str_amount),
        )


def _two_losses() -> Scenarios:
    """Return a path that loses 0.009999996 for good and 0.999999998 along the way.

    Returns
    -------
    Scenarios
        The scenario.
    """
    return _corn(10, 8.990000006, 9.990000004, 9.990000004)


def test_losses_are_added_before_they_are_read() -> None:
    """The total is 1.009999994; each loss read on its own would add up to 1.01."""
    cls_future = replace(FORWARD, multiplier=Decimal(1))
    cls_result = calculate_risk([Position(cls_future, 1)], scenarios=_two_losses())
    assert (cls_result.risk, cls_result.permanent_loss, cls_result.transitory_loss) == (
        Decimal("1.00"),
        Decimal("0.01"),
        Decimal("1.00"),
    )


def test_margin_call_adds_before_it_reads() -> None:
    """With no collateral the margin call is the risk."""
    cls_future = replace(FORWARD, multiplier=Decimal(1))
    cls_result = calculate_balance(
        [Position(cls_future, 1)], scenarios=_two_losses(), collateral=Decimal(0)
    )
    assert cls_result.margin_call == Decimal("1.00")


@pytest.mark.parametrize(
    ("float_permanent", "float_transitory", "str_risk"),
    [
        (528750.9599056025, 175562.7700943926, "704313.73"),
        (66357.3048807474, 71.79511924693361, "66429.09"),
    ],
)
def test_real_scenarios_add_before_they_read(
    *, float_permanent: float, float_transitory: float, str_risk: str
) -> None:
    """Losses of DI1 portfolios in B3's scenarios of 2026-12-23, on the edge of a cent.

    Parameters
    ----------
    float_permanent : float
        Permanent loss.
    float_transitory : float
        Transitory loss.
    str_risk : str
        Cents of their sum.
    """
    arr_zero = np.zeros(1)
    cls_losses = Losses(
        permanent=np.array([-float_permanent]),
        transitory=np.array([-float_transitory]),
        worst_positions=arr_zero,
        resource=arr_zero,
        balance=arr_zero,
    )
    decimal_loss = _add_once(cls_losses, int_scenario=0)
    assert decimal_loss.quantize(Decimal("0.01"), rounding=ROUND_DOWN) == Decimal(str_risk)
