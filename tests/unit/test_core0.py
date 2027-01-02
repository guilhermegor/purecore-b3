"""CORE0 for listed futures, against the numbers B3 prints in its own documents."""

from dataclasses import replace
from decimal import ROUND_DOWN, Decimal, localcontext

import numpy as np
from numpy.typing import NDArray
import pytest

import purecore_b3
from purecore_b3 import Future, Position, RiskResult, Scenarios, UncoveredPositionError
from purecore_b3._internal.closeout.losses import measure_losses
from purecore_b3._internal.closeout.market_risk import daily_adjustments
from purecore_b3._internal.closeout.strategy import open_quantities
from purecore_b3.core0 import (
    CollateralBalance,
    LiquidityResource,
    calculate_balance,
    calculate_risk,
)
from purecore_b3.core0.risk import _to_decimal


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
    liquidity_transition_day=None,
    independent_factors=frozenset(),
    independent_set=None,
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


def _two_losses() -> Scenarios:
    """Return a path that loses 0.009999996 for good and 0.999999998 along the way.

    Returns
    -------
    Scenarios
        The scenario.
    """
    return _corn(10, 8.990000006, 9.990000004, 9.990000004)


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
            "dollar": _path(1e-12, 5.6478),
            "rate": _path(1, 1.1366 ** (26 / 252)),
            "coupon": _path(1, 1 + 0.0562 * 40 / 360),
        }
    )
    cls_future = replace(DOLLAR, multiplier=Decimal(1))
    arr_price = daily_adjustments(cls_future, cls_scenarios=cls_scenarios)
    assert arr_price.item() == pytest.approx(5687.41, abs=0.05)


def test_mini_index_is_a_fifth_of_the_full_contract() -> None:
    """Formula 8, p. 10, multiplies by the contract multiplier."""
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
    cls_future = replace(DOLLAR, multiplier=Decimal("1e200"), trading_unit=Decimal("1e200"))
    cls_scenarios = Scenarios(
        {
            "dollar": _path(70, 69, 68, 68),
            "rate": _path(1, 1, 1, 1),
            "coupon": _path(1, 1, 1, 1),
        }
    )
    with pytest.raises(ValueError, match="amount is too large"):
        daily_adjustments(cls_future, cls_scenarios=cls_scenarios)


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
        ({"formula_id": 13}, "risk formula 13 is not covered"),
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


XFIG = replace(
    FORWARD,
    symbol="XFIG27",
    risk_factors={7: "XFIG27"},
    multiplier=Decimal(10),
    daily_liquidity_limit=Decimal(999999999),
    days_to_maturity=36,
    independent_factors=frozenset({7}),
)
XFIJ = replace(XFIG, symbol="XFIJ27", risk_factors={7: "XFIJ27"}, days_to_maturity=75)
_XFI_ENVELOPES = {
    "XFIG27": (
        np.array([2716.5009677353, 2714.5081466457, 2712.5167874867]),
        np.array([4725.9674370189, 4722.5004743014, 4719.0360549427]),
    ),
    "XFIJ27": (np.full(3, 2720.491), np.full(3, 4732.909)),
}
_XFI = Scenarios(
    {name: np.full((1, 4), 3726.7) for name in _XFI_ENVELOPES}, envelopes=_XFI_ENVELOPES
)


@pytest.mark.parametrize(
    "tuple_case",
    [
        ([(XFIG, 1)], "10121.91"),
        ([(XFIG, -1)], "9992.67"),
        ([(XFIJ, 1)], "10062.09"),
        ([(XFIG, 1), (XFIJ, -1)], "20184.00"),
        ([(XFIG, 2), (XFIJ, -1)], "30305.92"),
    ],
)
def test_independent_factor_matches_the_simulator(*, tuple_case: tuple) -> None:
    """B3's simulator on 28/12/2026, with the envelopes of the curve files of 23/12/2026.

    The dependent scenarios are flat, as in B3's files for these factors. ``days_to_maturity``
    counts sessions, B3's ``WRKG_DAYS``: 36 for ``XFIG27`` and 75 for ``XFIJ27``, which have 38
    and 77 business days of a rate.

    Parameters
    ----------
    tuple_case : tuple
        Contracts with their quantities, and the simulator's margin truncated to cents.
    """
    list_positions, str_margin = tuple_case
    positions = [Position(cls_future, quantity) for cls_future, quantity in list_positions]
    assert calculate_risk(positions, scenarios=_XFI).risk == Decimal(str_margin)


INDEPENDENT = replace(FORWARD, independent_factors=frozenset({7}))


def _independent_corn(*floats: float) -> Scenarios:
    """Return one scenario of an independent factor that may lose 10 or gain 5 in a day."""
    return Scenarios(
        {"corn": _path(*floats)},
        envelopes={"corn": (np.full(3, 60.0), np.full(3, 75.0))},
    )


def test_contracts_on_the_same_independent_factor_net_their_exposure() -> None:
    """One exposure per factor chooses one end for both contracts, equation 7.45."""
    cls_other = replace(INDEPENDENT, symbol="CCMK27")
    positions = [Position(INDEPENDENT, 3), Position(cls_other, -1)]
    cls_result = calculate_risk(positions, scenarios=_independent_corn(70, 70, 70, 70))
    assert cls_result.risk == Decimal("9000.00")


@pytest.mark.parametrize(
    "tuple_case",
    [
        (INDEPENDENT, {"independent_factors": frozenset()}),
        (INDEPENDENT, {"independent_factors": frozenset(), "multiplier": Decimal(90)}),
        (FORWARD, {"independent_set": "one"}),
        (replace(FORWARD, independent_set="one"), {"independent_set": "two"}),
    ],
    ids=["independent-or-not", "and-another-size", "set-or-none", "two-sets"],
)
def test_contracts_that_disagree_on_a_shared_factor_raise(*, tuple_case: tuple) -> None:
    """One of the two statements may be a mistake of the caller.

    Parameters
    ----------
    tuple_case : tuple
        A contract, and what the other one states differently.
    """
    cls_first, dict_change = tuple_case
    cls_other = replace(cls_first, symbol="CCMK27", **dict_change)
    positions = [Position(cls_first, 1), Position(cls_other, 1)]
    with pytest.raises(UncoveredPositionError, match="contracts disagree"):
        calculate_risk(positions, scenarios=_independent_corn(70, 69, 69, 69))


def test_each_portfolio_chooses_the_end_by_its_own_exposure() -> None:
    """Without the near contract the net exposure changes side, p. 363."""
    cls_near = replace(INDEPENDENT, symbol="CCMF27", days_to_maturity=3)
    positions = [Position(INDEPENDENT, -3), Position(cls_near, 4)]
    cls_result = calculate_risk(positions, scenarios=_independent_corn(70, 70, 70, 70))
    assert cls_result.risk == Decimal("6750.00")


@pytest.mark.parametrize(
    "cls_scenarios",
    [_corn(70, 69, 69, 69), Scenarios({"corn": _path(70, 69, 69, 69)}, envelopes={})],
)
def test_declared_factor_without_envelope_raises(cls_scenarios: Scenarios) -> None:
    """The dependent scenarios are never taken as the envelope."""
    with pytest.raises(ValueError, match="needs a scenario and an envelope"):
        calculate_risk([Position(INDEPENDENT, 1)], scenarios=cls_scenarios)


def _set_contract(str_symbol: str, *, str_set: str | None) -> Future:
    """Return a forward contract of 450 per point on its own factor."""
    return replace(
        FORWARD, symbol=str_symbol, risk_factors={7: str_symbol}, independent_set=str_set
    )


def _two_rows(float_first: float, *, float_second: float) -> NDArray[np.float64]:
    """Return two scenarios that move from 70 on D+1 and stay there."""
    return np.vstack([_path(70, value, value, value) for value in (float_first, float_second)])


_SETS = Scenarios(
    {
        "A": _two_rows(69, float_second=72),
        "B": _two_rows(72, float_second=67),
        "C": _two_rows(68, float_second=71),
    }
)


@pytest.mark.parametrize(
    "tuple_case",
    [
        ([("A", "one", 1), ("B", "two", 1)], "1800.00"),
        ([("A", "one", 1), ("B", "one", 1)], "450.00"),
        ([("A", "one", 1), ("C", None, -1)], "900.00"),
        ([("A", "one", 1), ("B", "two", 1), ("C", None, 1)], "2700.00"),
    ],
)
def test_each_independent_set_picks_its_own_worst_scenario(*, tuple_case: tuple) -> None:
    """Sets lose apart from each other and from the rest, and net inside, p. 364.

    Parameters
    ----------
    tuple_case : tuple
        Symbol, set and quantity of each contract, and the margin.
    """
    list_contracts, str_margin = tuple_case
    positions = [
        Position(_set_contract(str_symbol, str_set=str_set), quantity)
        for str_symbol, str_set, quantity in list_contracts
    ]
    assert calculate_risk(positions, scenarios=_SETS).risk == Decimal(str_margin)


def test_an_independent_factor_inside_a_set_counts_with_the_set() -> None:
    """The set adds its own worst scenario to the independent loss, then meets the rest."""
    cls_independent = replace(INDEPENDENT, independent_set="one")
    positions = [
        Position(cls_independent, 1),
        Position(_set_contract("C", str_set="one"), 1),
        Position(_set_contract("B", str_set=None), 1),
    ]
    cls_scenarios = Scenarios(
        {
            **_SETS.levels,
            "C": _two_rows(71, float_second=72),
            "corn": _two_rows(70, float_second=70),
        },
        envelopes={"corn": (np.full(3, 60.0), np.full(3, 75.0))},
    )
    assert calculate_risk(positions, scenarios=cls_scenarios).risk == Decimal("5400.00")


def test_a_set_picks_again_without_the_contract_near_maturity() -> None:
    """With the near hedge the set loses nothing, and without it the set has its own worst."""
    cls_far = _set_contract("A", str_set="one")
    cls_near = replace(cls_far, symbol="A-near", days_to_maturity=3)
    positions = [
        Position(cls_far, 1),
        Position(cls_near, -1),
        Position(_set_contract("B", str_set=None), 1),
    ]
    cls_result = calculate_risk(positions, scenarios=_SETS)
    assert (cls_result.left_out, cls_result.risk) == (("A-near",), Decimal("1800.00"))


@pytest.mark.parametrize(
    "tuple_case",
    [(DI1, 1), (DI1, 9), (DOLLAR, 2)],
    ids=["di1-rate", "di1-index", "carry"],
)
def test_independent_factor_that_divides_the_price_raises(*, tuple_case: tuple) -> None:
    """The inferior end would be a gain for a long position.

    Parameters
    ----------
    tuple_case : tuple
        A contract, and the qualifier declared independent.
    """
    cls_base, int_qualifier = tuple_case
    cls_future = replace(cls_base, independent_factors=frozenset({int_qualifier}))
    arr_flat = _path(1, 1, 1, 1)
    cls_scenarios = Scenarios(
        {name: arr_flat for name in cls_future.risk_factors.values()},
        envelopes={name: (np.ones(3), np.ones(3)) for name in cls_future.risk_factors.values()},
    )
    with pytest.raises(UncoveredPositionError, match="does not multiply the price"):
        calculate_risk([Position(cls_future, 1)], scenarios=cls_scenarios)


def test_independent_rate_on_a_negative_underlying_raises() -> None:
    """The inferior end of the rate would be a gain for a long position."""
    cls_future = replace(DOLLAR, independent_factors=frozenset({1}))
    cls_scenarios = Scenarios(
        {
            "dollar": _path(-100, -100, -100, -100),
            "rate": _path(1, 1, 1, 1),
            "coupon": _path(1, 1, 1, 1),
        },
        envelopes={"rate": (np.full(3, 0.9), np.full(3, 1.1))},
    )
    with pytest.raises(ValueError, match="the level is zero or negative"):
        calculate_risk([Position(cls_future, 1)], scenarios=cls_scenarios)


def test_contracts_of_different_sizes_on_one_independent_factor_raise() -> None:
    """One long of 450 a point and two shorts of 90 count short and are long in money."""
    cls_small = replace(INDEPENDENT, symbol="CCMK27", multiplier=Decimal(90))
    positions = [Position(INDEPENDENT, 1), Position(cls_small, -2)]
    with pytest.raises(UncoveredPositionError, match="different sizes or terms"):
        calculate_risk(positions, scenarios=_independent_corn(70, 70, 70, 70))


@pytest.mark.parametrize(
    "tuple_case",
    [
        (0, 1, "25000.00"),
        (0, -1, "50000.00"),
        (1, 1, "25000.00"),
        (1, -1, "50000.00"),
    ],
    ids=["spot-long", "spot-short", "rate-long", "rate-short"],
)
def test_independent_spot_and_rate_of_a_carried_price(*, tuple_case: tuple) -> None:
    """50,000 per unit of price; each end of the envelope moves it by 0.5 down or 1 up.

    Parameters
    ----------
    tuple_case : tuple
        Independent qualifier, quantity and margin.
    """
    int_qualifier, quantity, str_margin = tuple_case
    cls_future = replace(DOLLAR, independent_factors=frozenset({int_qualifier}))
    tuple_ends = [(4.5, 6.0), (0.9, 1.2)][int_qualifier]
    str_factor = cls_future.risk_factors[int_qualifier]
    cls_scenarios = Scenarios(
        {"dollar": _path(5, 5, 5, 5), "rate": _path(1, 1, 1, 1), "coupon": _path(1, 1, 1, 1)},
        envelopes={str_factor: tuple(np.full(3, float_end) for float_end in tuple_ends)},
    )
    cls_result = calculate_risk([Position(cls_future, quantity)], scenarios=cls_scenarios)
    assert cls_result.risk == Decimal(str_margin)


@pytest.mark.parametrize(
    "tuple_case",
    [
        ([(70, 71, 71, 71), (70, 72, 72, 72)], "900.00"),
        ([(70, 72, 72, 72), (70, 71, 71, 71)], "900.00"),
        ([(70, 69, 70, 70), (70, 70, 69, 70)], "1350.00"),
        ([(70, 70, 69, 70), (70, 69, 70, 70)], "1350.00"),
    ],
    ids=["gains", "gains-swapped", "tie", "tie-swapped"],
)
def test_the_order_of_a_set_scenarios_does_not_change_the_margin(*, tuple_case: tuple) -> None:
    """A set that never loses pays for nothing, and tied losses count on every day.

    The other contract loses 900 on D+1 in both scenarios.

    Parameters
    ----------
    tuple_case : tuple
        The two paths of the set's factor, and the margin.
    """
    list_paths, str_margin = tuple_case
    positions = [
        Position(_set_contract("A", str_set="one"), 1),
        Position(_set_contract("B", str_set=None), 1),
    ]
    cls_scenarios = Scenarios(
        {
            "A": np.vstack([_path(*floats) for floats in list_paths]),
            "B": _two_rows(68, float_second=68),
        }
    )
    assert calculate_risk(positions, scenarios=cls_scenarios).risk == Decimal(str_margin)


def test_coverage_is_checked_before_the_envelope() -> None:
    """A term that is never covered does not ask for an envelope first."""
    cls_future = replace(DI1, independent_factors=frozenset({1}))
    cls_scenarios = Scenarios({"rate": _path(1, 1, 1, 1), "index": _path(1, 1, 1, 1)})
    with pytest.raises(UncoveredPositionError, match="does not multiply the price"):
        calculate_risk([Position(cls_future, 1)], scenarios=cls_scenarios)


@pytest.mark.parametrize(
    "tuple_case",
    [
        (
            [(70, 70, 69.6, 69.6), (70, 69.7, 69.7, 69.7)],
            [(70, 70, 69.8, 69.8), (70, 69.7, 69.7, 69.7)],
            (70, 68, 70, 70),
            "1170.00",
        ),
        (
            [(70, 70.1, 70.6, 70.6), (70, 70.2, 70.2, 70.2)],
            [(70, 69.9, 69.9, 69.9), (70, 70, 70, 70)],
            (70, 70, 68, 68),
            "900.00",
        ),
    ],
    ids=["equal-losses", "never-loses"],
)
def test_rounding_noise_does_not_lower_the_margin_of_a_set(*, tuple_case: tuple) -> None:
    """Losses equal on paper differ in binary fractions, and a gain of noise is not a loss.

    Parameters
    ----------
    tuple_case : tuple
        Paths of the two contracts of the set, path of the other contract, and the margin.
    """
    list_first, list_second, tuple_rest, str_margin = tuple_case
    positions = [
        Position(_set_contract("A", str_set="one"), 1),
        Position(_set_contract("C", str_set="one"), 1),
        Position(_set_contract("B", str_set=None), 1),
    ]
    cls_scenarios = Scenarios(
        {
            "A": np.vstack([_path(*floats) for floats in list_first]),
            "C": np.vstack([_path(*floats) for floats in list_second]),
            "B": np.vstack([_path(*tuple_rest)] * 2),
        }
    )
    assert calculate_risk(positions, scenarios=cls_scenarios).risk == Decimal(str_margin)


def _public_rows() -> Scenarios:
    """Return the rows of B3's curve and spot files of 23/12/2026 that give these margins.

    Days 0 to 3, at the term of each contract: rows 1 and 2 for BIT, rows 1 and 5234 for the
    index and its factors.
    """
    return Scenarios(
        {
            "BITF27": np.array(
                [
                    [269545.35, 403837.730631, 403597.797444, 470584.341277],
                    [269545.35, 134612.576877, 134532.599148, 67226.3344681],
                ]
            ),
            "BITG27": np.array(
                [
                    [268656.22, 403132.300815, 403206.306596, 470493.713623],
                    [268656.22, 134377.433605, 134402.102199, 67213.3876605],
                ]
            ),
            "IBOV": np.array(
                [
                    [166987.0, 177507.181, 182015.83, 185021.596],
                    [166987.0, 145946.638, 136929.34, 150292.463],
                ]
            ),
            "PRE": np.array(
                [
                    [1.01845993781, 1.0179855164, 1.01771193201, 1.01738943517],
                    [1.01845993781, 1.01757911855, 1.01724416734, 1.01643658764],
                ]
            ),
            "FCY": np.array(
                [
                    [1.00027120781, 1.00028473045, 1.00029149184, 1.00029825327],
                    [1.00027120781, 1.00122323431, 1.00158989453, 0.998991191626],
                ]
            ),
        }
    )


def _bit(str_symbol: str) -> Future:
    """Return a bitcoin future: 0.01 of the price, in the independent set."""
    return replace(
        FORWARD,
        symbol=str_symbol,
        risk_factors={7: str_symbol},
        multiplier=Decimal("0.01"),
        independent_set="BIT",
    )


WIN = replace(
    FORWARD,
    symbol="WING27",
    formula_id=8,
    risk_factors={0: "IBOV", 1: "PRE", 2: "FCY"},
    multiplier=Decimal("0.2"),
)


@pytest.mark.parametrize(
    "tuple_case",
    [
        ([(_bit("BITF27"), 1), (_bit("BITG27"), -1)], "7.58"),
        ([(WIN, 1), (_bit("BITF27"), -1)], "7531.32"),
    ],
    ids=["set-pair", "index-and-set"],
)
def test_independent_set_is_as_close_to_the_simulator_as_published_decimals_allow(
    *, tuple_case: tuple
) -> None:
    """On 28/12/2026 the simulator gave 7.5863 and 7531.4360; see docs/validation.md.

    The pair is equal, truncated to cents. With the index it is 0.12 below, because B3 publishes
    the index rates with 4 decimals. Both show the netting inside the set, and the second the
    day-by-day sum: it is below the two margins added.

    Parameters
    ----------
    tuple_case : tuple
        Contracts with their quantities, and the package's margin.
    """
    list_positions, str_margin = tuple_case
    positions = [Position(cls_future, quantity) for cls_future, quantity in list_positions]
    assert calculate_risk(positions, scenarios=_public_rows()).risk == Decimal(str_margin)


def test_a_set_that_loses_one_cent_counts_it() -> None:
    """The margin is in cents, so a cent is a loss."""
    cls_set = replace(_set_contract("A", str_set="one"), multiplier=Decimal(1))
    positions = [Position(cls_set, 1), Position(_set_contract("B", str_set=None), 1)]
    cls_scenarios = Scenarios({"A": _path(70, 69.99, 69.99, 69.99), "B": _path(70, 68, 68, 68)})
    assert calculate_risk(positions, scenarios=cls_scenarios).risk == Decimal("900.01")


_MULTIPLYING = {(1, 0), (1, 1), (8, 0), (8, 1), (10, 7)}


@pytest.mark.parametrize(
    "tuple_case",
    [
        (int_formula, int_qualifier)
        for int_formula in (1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 15, 16, 17, 20, 21, 22, 23, 24)
        for int_qualifier in (-1, 0, 1, 2, 3, 5, 6, 7, 8, 9, 10)
        if (int_formula, int_qualifier) not in _MULTIPLYING
    ],
    ids=str,
)
def test_every_other_term_of_every_formula_refuses_an_independent_factor(
    *, tuple_case: tuple
) -> None:
    """Nothing is calculated by equation 7.45 without its sign being known.

    Parameters
    ----------
    tuple_case : tuple
        A risk formula, and the qualifier declared independent.
    """
    int_formula, int_qualifier = tuple_case
    cls_future = replace(
        FORWARD,
        formula_id=int_formula,
        risk_factors={int_qualifier: "factor"},
        independent_factors=frozenset({int_qualifier}),
    )
    with pytest.raises(UncoveredPositionError, match="does not multiply the price"):
        calculate_risk([Position(cls_future, 1)], scenarios=Scenarios({"factor": _path(1, 1)}))


_DDI = replace(
    FORWARD,
    symbol="DDIF27",
    formula_id=7,
    risk_factors={0: "coupon", 3: "dollar", 9: "index"},
)
_DDI_SCENARIOS = Scenarios(
    {
        "coupon": _path(1, 1, 1, 1),
        "dollar": _path(5, 5.1, 5.2, 5.2),
        "index": _path(100, 100, 100, 100),
    }
)


@pytest.mark.parametrize("decimal_limit", [None, Decimal(0)], ids=["unknown", "zero"])
@pytest.mark.parametrize("int_day", [1, 2])
def test_first_ddi_inside_the_liquidity_transition_raises(
    *, int_day: int, decimal_limit: Decimal | None
) -> None:
    """Nothing is known to close from the day on.

    Parameters
    ----------
    int_day : int
        Day of the transition.
    decimal_limit : Decimal | None
        Limit after it.
    """
    cls_future = replace(
        _DDI,
        liquidity_transition_day=int_day,
        daily_liquidity_limit_after_transition=decimal_limit,
    )
    with pytest.raises(UncoveredPositionError):
        calculate_risk([Position(cls_future, 1)], scenarios=_DDI_SCENARIOS)


def test_ddi_with_no_transition_is_calculated() -> None:
    """``None`` is the caller's statement that the limit holds on every day."""
    assert calculate_risk([Position(_DDI, -1)], scenarios=_DDI_SCENARIOS).risk > 0


def test_sizes_that_differ_past_the_caller_s_precision_raise() -> None:
    """With 4 digits, 45001 and 45002 are the same ``Decimal`` product."""
    cls_first = replace(INDEPENDENT, multiplier=Decimal(45001))
    cls_second = replace(INDEPENDENT, symbol="CCMK27", multiplier=Decimal(45002))
    positions = [Position(cls_first, -1000), Position(cls_second, 1000)]
    with localcontext() as cls_context:
        cls_context.prec = 4
        with pytest.raises(UncoveredPositionError, match="different sizes or terms"):
            calculate_risk(positions, scenarios=_independent_corn(70, 70, 70, 70))


def test_a_remainder_too_small_for_a_float_is_still_open() -> None:
    """It reaches the transition day, and the limit after it is unknown."""
    cls_future = replace(
        FORWARD,
        daily_liquidity_limit=Decimal("0." + "9" * 325),
        minimum_closeout_day=1,
        liquidity_transition_day=2,
    )
    with pytest.raises(UncoveredPositionError, match="after the liquidity transition"):
        calculate_risk([Position(cls_future, 1)], scenarios=_corn(70, 69, 69, 69))


def test_independent_rate_is_checked_before_the_envelope_replaces_it() -> None:
    """A rate factor of the caller's matrix is positive even when it is not read."""
    cls_future = replace(DOLLAR, independent_factors=frozenset({1}))
    cls_scenarios = Scenarios(
        {"dollar": _path(5, 5, 5, 5), "rate": _path(1, -1, 1, 1), "coupon": _path(1, 1, 1, 1)},
        envelopes={"rate": (np.full(3, -2.0), np.full(3, 2.0))},
    )
    with pytest.raises(ValueError, match="rate or carry factor"):
        calculate_risk([Position(cls_future, 1)], scenarios=cls_scenarios)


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
    cls_result = calculate_balance(
        [Position(FORWARD, 1)],
        scenarios=_corn(70, 67, 69, 69),
        collateral=Decimal(0),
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
        calculate_balance(
            [Position(FORWARD, 1)],
            scenarios=_corn(70, 69, 68, 68),
            collateral=Decimal(0),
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
    decimal_loss = _to_decimal(-float_permanent - float_transitory)
    assert decimal_loss.quantize(Decimal("0.01"), rounding=ROUND_DOWN) == Decimal(str_risk)


IN_SET = replace(FORWARD, independent_set="A")


def test_resource_with_an_independent_set_raises() -> None:
    """No page says how the resource is split between a set and the rest."""
    with pytest.raises(UncoveredPositionError, match="independent set"):
        calculate_balance(
            [Position(IN_SET, 1)],
            scenarios=_corn(70, 69, 68, 68),
            collateral=Decimal(0),
            liquidity=LiquidityResource(limit=Decimal(1), eligible=frozenset({"CCMH27"})),
        )


def test_collateral_covers_the_loss_of_an_independent_set() -> None:
    """Cash has no risk factor: it pays the set's loss as any other."""
    cls_result = calculate_balance(
        [Position(IN_SET, 1)], scenarios=_corn(70, 69, 68, 68), collateral=Decimal(1000)
    )
    assert cls_result.balance == Decimal("100.00")


def test_resource_applies_to_the_fixed_levels_of_an_independent_factor() -> None:
    """Section 7.10.2.1, p. 363: the exposure fixes the price, and then the losses are measured."""
    cls_future = replace(FORWARD, independent_factors=frozenset({7}))
    cls_scenarios = Scenarios(
        {"corn": np.array([[70.0, 70, 70, 70], [70, 70, 70, 70]])},
        envelopes={"corn": (np.array([67.0, 69, 69]), np.array([80.0, 80, 80]))},
    )
    cls_result = calculate_balance(
        [Position(cls_future, 1)],
        scenarios=cls_scenarios,
        collateral=Decimal(0),
        liquidity=LiquidityResource(limit=Decimal(500), eligible=frozenset({"CCMH27"})),
    )
    assert (cls_result.permanent_loss, cls_result.transitory_loss) == (450, 400)


def test_precision_of_the_caller_does_not_change_the_balance() -> None:
    """A program that works with 4 digits still gets the whole amount."""
    with localcontext() as cls_context:
        cls_context.prec = 4
        cls_result = calculate_balance(
            [Position(FORWARD, 123)],
            scenarios=_corn(70, 69, 68.5, 68.5),
            collateral=Decimal("100000.07"),
        )
    assert (cls_result.balance, cls_result.margin_call) == (Decimal("16975.07"), 0)


def test_risk_takes_no_liquidity_resource() -> None:
    """The risk is B3's riskWithoutCollateral, which is before any resource."""
    with pytest.raises(TypeError):
        calculate_risk(  # type: ignore[call-arg]
            [Position(FORWARD, 1)],
            scenarios=_corn(70, 67, 69, 69),
            liquidity=LiquidityResource(limit=Decimal(500), eligible=frozenset({"CCMH27"})),
        )


def test_losses_of_a_balance_count_the_collateral() -> None:
    """Equations 7.8 and 7.9: of a dip of 1,350 and a final loss of 450, 500 in cash leaves 850."""
    cls_result = calculate_balance(
        [Position(FORWARD, 1)], scenarios=_corn(70, 67, 69, 69), collateral=Decimal(500)
    )
    assert (cls_result.permanent_loss, cls_result.transitory_loss) == (0, 850)


UNIT = replace(FORWARD, multiplier=Decimal(1))


@pytest.mark.parametrize(
    ("float_price", "str_collateral", "str_balance"),
    [
        (-1.014999994, "0.004999994", "-1.01"),
        (-1e16, "9999999999999999", "-1"),
        (-100000000.02, "100000000.01", "-0.01"),
    ],
    ids=["finer_than_the_reading", "beyond_a_float", "cents_on_a_large_deposit"],
)
def test_collateral_is_subtracted_before_the_loss_is_read(
    *, float_price: float, str_collateral: str, str_balance: str
) -> None:
    """The balance, the margin call and the two losses say the same amount.

    Parameters
    ----------
    float_price : float
        Price after the fall from zero, which is also what one contract loses.
    str_collateral : str
        Cash deposited.
    str_balance : str
        Deficit.
    """
    cls_result = calculate_balance(
        [Position(UNIT, 1)],
        scenarios=_corn(0, float_price, float_price, float_price),
        collateral=Decimal(str_collateral),
    )
    decimal_call = -Decimal(str_balance)
    assert (
        cls_result.balance,
        cls_result.margin_call,
        cls_result.permanent_loss + cls_result.transitory_loss,
    ) == (Decimal(str_balance), decimal_call, decimal_call)


def test_resource_limit_is_subtracted_before_the_loss_is_read() -> None:
    """A dip of 1,000,000,000 with a resource of 999,999,999.99 still calls one cent."""
    cls_result = calculate_balance(
        [Position(UNIT, 1)],
        scenarios=_corn(0, -1e9, 0, 0),
        collateral=Decimal(0),
        liquidity=LiquidityResource(
            limit=Decimal("999999999.99"), eligible=frozenset({UNIT.symbol})
        ),
    )
    assert (cls_result.balance, cls_result.margin_call, cls_result.transitory_loss) == (
        Decimal("-0.01"),
        Decimal("0.01"),
        Decimal("0.01"),
    )


def test_collateral_types_are_public_at_the_root() -> None:
    """Data classes live in ``portfolio.py``, and ``core0`` keeps the same names."""
    assert (purecore_b3.LiquidityResource, purecore_b3.CollateralBalance) == (
        LiquidityResource,
        CollateralBalance,
    )


def test_balance_paid_to_the_cent_is_not_minus_zero() -> None:
    """The fall is one binary step past 0.30, which is what was deposited."""
    float_price = -(0.1 + 0.2)
    cls_result = calculate_balance(
        [Position(UNIT, 1)],
        scenarios=_corn(0, float_price, float_price, float_price),
        collateral=Decimal("0.30"),
    )
    assert str(cls_result.balance) == "0.00"


@pytest.mark.parametrize("tuple_rows", [(0, 1), (1, 0)])
def test_order_of_the_scenarios_does_not_hide_a_cent(tuple_rows: tuple[int, int]) -> None:
    """Both losses are 0.30 to eight decimals, and only one leaves a deficit of a cent.

    Parameters
    ----------
    tuple_rows : tuple[int, int]
        Order of the two scenarios.
    """
    arr_prices = np.array([[0, *[-0.300000001] * 3], [0, *[-0.300000004] * 3]])
    cls_result = calculate_balance(
        [Position(replace(FORWARD, multiplier=Decimal(1)), 1)],
        scenarios=Scenarios({"corn": arr_prices[list(tuple_rows)]}),
        collateral=Decimal("0.290000007"),
    )
    assert cls_result.balance == Decimal("-0.01")


def test_equal_loss_of_two_portfolios_gives_the_smallest_balance() -> None:
    """Both portfolios lose 0.01000011, and only the one without the far contract is short."""
    cls_far = replace(
        FORWARD,
        symbol="FAR",
        risk_factors={7: "far"},
        multiplier=Decimal(1),
        minimum_closeout_day=3,
        days_to_maturity=54,
        near_maturity_days=3,
    )
    cls_near = replace(
        cls_far,
        symbol="NEAR",
        risk_factors={7: "near"},
        days_to_maturity=10,
        near_maturity_days=10,
    )
    cls_result = calculate_balance(
        [Position(cls_far, 1), Position(cls_near, 1)],
        scenarios=Scenarios(
            {
                "far": _path(0, -999271408.0442812, 0, 0, 0),
                "near": _path(
                    0, 0.00000011920928955078125, 0, -198254253.9345774, -198254253.9345774
                ),
            }
        ),
        collateral=Decimal("999271408.03428113106866455078125"),
    )
    assert cls_result.balance == Decimal("-0.01")


def test_an_overflow_under_strict_numpy_settings_is_the_documented_error() -> None:
    """The caller's ``np.errstate`` does not replace the ``ValueError``."""
    cls_future = replace(FORWARD, multiplier=Decimal(1))
    cls_scenarios = _corn(0, 1e308, 1e308, 1e308)
    with np.errstate(all="raise"), pytest.raises(ValueError, match="too large to add up"):
        calculate_risk([Position(cls_future, 10)], scenarios=cls_scenarios)


def _manual_portfolio() -> tuple[list[Position], Scenarios]:
    """Return two futures that pay the flows of sections 7.6 and 7.7, and their scenario.

    The price of each one is the accumulated flow of the manual, less the collateral for all the
    positions. A day is added in front, where the first adjustment is settled.
    """
    arr_eligible = np.array([232960, -48380, -48380, -48380, -13080, -13080, -13080])
    arr_all = np.array([372856, -18135, -131144, -95844, -95844, 28766, -63066]) - 139896
    cls_future = replace(
        FORWARD,
        multiplier=Decimal(1),
        daily_liquidity_limit=Decimal(10**6),
        minimum_closeout_day=8,
    )
    list_positions = [
        Position(replace(cls_future, symbol=str_symbol, risk_factors={7: str_symbol}), 1)
        for str_symbol in ("ELIGIBLE", "OTHERS")
    ]
    dict_paths = {"ELIGIBLE": arr_eligible, "OTHERS": arr_all - arr_eligible}
    return list_positions, Scenarios(
        {
            str_symbol: _path(0, *arr_path, arr_path[-1], arr_path[-1])
            for str_symbol, arr_path in dict_paths.items()
        }
    )


def test_balance_of_the_manual_example_of_the_resource() -> None:
    """Sections 7.6.6 and 7.7.1, p. 340 and 346-347: -63,066 and -38,078 give -101,144."""
    list_positions, cls_scenarios = _manual_portfolio()
    cls_result = calculate_balance(
        list_positions,
        scenarios=cls_scenarios,
        collateral=Decimal(139896),
        liquidity=LiquidityResource(limit=Decimal(30000), eligible=frozenset({"ELIGIBLE"})),
    )
    assert (cls_result.balance, cls_result.permanent_loss, cls_result.transitory_loss) == (
        Decimal(-101144),
        Decimal(63066),
        Decimal(38078),
    )


def test_an_excess_of_collateral_includes_the_liquidity_resource() -> None:
    """The worst accumulated flow is -271,040, and the resource gives back 30,000 of it."""
    list_positions, cls_scenarios = _manual_portfolio()
    cls_result = calculate_balance(
        list_positions,
        scenarios=cls_scenarios,
        collateral=Decimal(1_000_000),
        liquidity=LiquidityResource(limit=Decimal(30000), eligible=frozenset({"ELIGIBLE"})),
    )
    assert cls_result.balance == Decimal(1_000_000 - 271_040 + 30_000)


def test_resource_goes_to_its_contract_when_an_independent_one_comes_first() -> None:
    """The flows are matched to the symbols by contract, and not by the order of the factors."""
    cls_first = replace(
        UNIT, symbol="INDEPENDENT", risk_factors={7: "flat"}, independent_factors=frozenset({7})
    )
    cls_second = replace(UNIT, symbol="ELIGIBLE", risk_factors={7: "dip"}, minimum_closeout_day=3)
    cls_scenarios = Scenarios(
        {"flat": _path(70, 70, 70, 70, 70), "dip": _path(100, 0, 100, 100, 100)},
        envelopes={"flat": (np.full(4, 70.0), np.full(4, 70.0))},
    )
    cls_result = calculate_balance(
        [Position(cls_first, 1), Position(cls_second, 1)],
        scenarios=cls_scenarios,
        collateral=Decimal(0),
        liquidity=LiquidityResource(limit=Decimal(500), eligible=frozenset({"ELIGIBLE"})),
    )
    assert cls_result.balance == 0


@pytest.mark.xfail(
    strict=True, raises=AssertionError, reason="docs/decisions.md: float64 near R$ 1 billion"
)
@pytest.mark.parametrize(
    ("int_day", "str_limit", "list_paths"),
    [
        (3, "1000000000", [(0, -1e9, 0, -0.01, -0.01)]),
        (2, "999999999.99", [(0, -1e9, 0, 0), (0, -0.009999994, -0.009999994, -0.009999994)]),
    ],
    ids=["cap_of_the_resource", "order_of_the_scenarios"],
)
def test_one_cent_near_a_billion_is_called(
    *, int_day: int, str_limit: str, list_paths: list[tuple[float, ...]]
) -> None:
    """The two examples of the limit of ``float64`` with the liquidity resource.

    Parameters
    ----------
    int_day : int
        First day of the closeout.
    str_limit : str
        The liquidity resource.
    list_paths : list[tuple[float, ...]]
        Prices of each scenario, from today on.
    """
    cls_result = calculate_balance(
        [Position(replace(UNIT, minimum_closeout_day=int_day), 1)],
        scenarios=Scenarios({"corn": np.array(list_paths, dtype=np.float64)}),
        collateral=Decimal(0),
        liquidity=LiquidityResource(limit=Decimal(str_limit), eligible=frozenset({UNIT.symbol})),
    )
    assert cls_result.margin_call == Decimal("0.01")
