"""Test the estimate of the margin under the optimised closeout."""

from dataclasses import replace
from decimal import Decimal
from unittest.mock import Mock

import numpy as np
import pytest

from purecore_b3 import Future, Position, RiskResult, Scenarios, UncoveredPositionError
from purecore_b3.core0 import (
    OptimisedCloseout,
    RiskEstimate,
    Rolling,
    SpotTrade,
    Structured,
    calculate_risk,
    estimate_risk,
)


STUCK = Future(
    symbol="CCMH27",
    formula_id=10,
    risk_factors={7: "corn"},
    multiplier=Decimal(450),
    trading_unit=Decimal(1),
    daily_liquidity_limit=Decimal(0),
    minimum_closeout_day=2,
    days_to_maturity=54,
    near_maturity_days=3,
    optimized_closeout=True,
    liquidity_transition_day=None,
    independent_factors=frozenset(),
    independent_set=None,
)
HEDGE = replace(STUCK, symbol="CCMF27", daily_liquidity_limit=Decimal(100))
SCENARIOS = Scenarios({"corn": np.array([[70, 69, 67, 63, 60]], dtype=np.float64)})
PLAN = OptimisedCloseout(
    unit_exposures={"CCMH27": Decimal(1), "CCMF27": Decimal(1)},
    immunisation=[None, "CCMF27", None, None],
    hedges=[HEDGE],
)


@pytest.fixture
def hedged() -> RiskEstimate:
    """Return the estimate of 10 contracts that cannot be closed and are hedged on D+2."""
    return estimate_risk([Position(STUCK, 10)], scenarios=SCENARIOS, closeout=PLAN)


def test_the_default_calculation_still_refuses() -> None:
    """The estimate is never reached without asking for it."""
    with pytest.raises(UncoveredPositionError, match="optimised"):
        calculate_risk([Position(STUCK, 10)], scenarios=SCENARIOS)


def test_hedge_stops_the_loss_after_the_second_day(hedged: RiskEstimate) -> None:
    """Only the falls of D+1 and D+2, 1 and 2 points, are lost."""
    assert (hedged.risk, hedged.permanent_loss) == (Decimal("13500.00"), Decimal("13500.00"))


def test_result_carries_the_hedge_quantities(hedged: RiskEstimate) -> None:
    """The caller sees what the strategy holds on each day."""
    assert hedged.planned_quantities["CCMF27"] == (0, 0, -10, -10)


def test_result_says_it_is_an_estimate(hedged: RiskEstimate) -> None:
    """The notice names the issue of the differences."""
    assert (hedged.notice[:8], "issues/46" in hedged.notice) == ("Estimate", True)


def test_result_never_passes_as_a_margin() -> None:
    """A subclass would be accepted wherever a margin is."""
    assert not issubclass(RiskEstimate, RiskResult)


def test_position_that_leaves_by_the_limit_costs_the_same_as_the_margin() -> None:
    """With nothing to hedge, the strategy is the plain closeout."""
    cls_future = replace(STUCK, daily_liquidity_limit=Decimal(5))
    cls_plan = OptimisedCloseout(unit_exposures={"CCMH27": Decimal(1)}, immunisation=[None] * 4)
    cls_estimate = estimate_risk(
        [Position(cls_future, 10)], scenarios=SCENARIOS, closeout=cls_plan
    )
    cls_margin = calculate_risk(
        [Position(replace(cls_future, optimized_closeout=False), 10)], scenarios=SCENARIOS
    )
    assert cls_estimate.risk == cls_margin.risk


def test_stock_position_is_refused_as_uncovered() -> None:
    """Only futures are covered together with an estimate."""
    with pytest.raises(UncoveredPositionError, match="stocks"):
        estimate_risk(
            [Position(STUCK, 10)],
            scenarios=SCENARIOS,
            closeout=PLAN,
            asset_positions=[Mock(spec=SpotTrade)],
        )


def test_option_position_is_refused_as_uncovered() -> None:
    """The error says what is missing."""
    with pytest.raises(UncoveredPositionError, match="options"):
        estimate_risk(
            [Position(STUCK, 10)],
            scenarios=SCENARIOS,
            closeout=PLAN,
            option_positions=[object()],
        )


@pytest.mark.parametrize(
    ("dict_change", "error", "message"),
    [
        ({"independent_set": "1"}, UncoveredPositionError, "independent"),
        ({"liquidity_transition_day": 2}, UncoveredPositionError, "transition"),
        ({"optimized_closeout": False}, ValueError, "only for contracts"),
    ],
)
def test_contract_outside_the_scope_is_refused(
    *, dict_change: dict[str, object], error: type[Exception], message: str
) -> None:
    """Each limit of the estimate has its own message."""
    with pytest.raises(error, match=message):
        estimate_risk(
            [Position(replace(STUCK, **dict_change), 10)], scenarios=SCENARIOS, closeout=PLAN
        )


@pytest.mark.parametrize(
    ("dict_change", "message"),
    [
        ({"unit_exposures": {"CCMH27": Decimal(1)}}, "every hedge"),
        ({"immunisation": [None]}, "one entry per day"),
        ({"hedges": [HEDGE, HEDGE]}, "listed twice"),
    ],
)
def test_parameters_that_do_not_fit_are_refused(
    *, dict_change: dict[str, object], message: str
) -> None:
    """Nothing the caller passes is dropped in silence."""
    with pytest.raises(ValueError, match=message):
        estimate_risk(
            [Position(STUCK, 10)], scenarios=SCENARIOS, closeout=replace(PLAN, **dict_change)
        )


def test_position_of_the_same_group_outside_the_plan_is_refused() -> None:
    """A position of the PFR without exposure would be left out of the strategy."""
    cls_other = replace(STUCK, symbol="CCMK27")
    with pytest.raises(ValueError, match="no unit exposure"):
        estimate_risk(
            [Position(STUCK, 10), Position(cls_other, 1)], scenarios=SCENARIOS, closeout=PLAN
        )


def test_strategy_instrument_left_out_near_maturity_is_refused() -> None:
    """The manual does not say what becomes of a hedge held in a position that is left out."""
    cls_near = replace(HEDGE, symbol="CCMF27", days_to_maturity=3, near_maturity_days=3)
    cls_plan = OptimisedCloseout(
        unit_exposures={"CCMH27": Decimal(1), "CCMF27": Decimal(1)},
        immunisation=[None, "CCMF27", None, None],
    )
    with pytest.raises(UncoveredPositionError, match="CCMF27 is near maturity"):
        estimate_risk(
            [Position(STUCK, 10), Position(cls_near, 1)], scenarios=SCENARIOS, closeout=cls_plan
        )


def test_hedge_of_another_group_is_refused() -> None:
    """The immunisation instruments belong to the set of the same principal risk factor."""
    cls_plan = replace(PLAN, hedges=[replace(HEDGE, closeout_group="RATE")])
    with pytest.raises(ValueError, match="one principal risk factor"):
        estimate_risk(
            [Position(replace(STUCK, closeout_group="USD"), 10)],
            scenarios=SCENARIOS,
            closeout=cls_plan,
        )


@pytest.mark.parametrize(
    "dict_change", [{"day": 1.5}, {"limit": 1.5}], ids=["fractional day", "fractional limit"]
)
def test_fractional_rolling_field_is_refused(dict_change: dict[str, float]) -> None:
    """A day that no loop reaches would skip the operation in silence."""
    dict_fields = {"short_leg": "A", "long_leg": "B", "day": 1, "limit": 1} | dict_change
    with pytest.raises(TypeError):
        Rolling(**dict_fields)


def test_fractional_daily_limit_of_a_structured_operation_is_refused() -> None:
    """Every element is checked, not one sampled."""
    with pytest.raises(TypeError):
        Structured(long_leg="A", short_legs=["B"] * 3, daily_limits=[1, 1.5, 1])


def test_caller_cannot_change_a_stored_operation() -> None:
    """The plan keeps its own copy of the daily series."""
    list_limits = [1, 1]
    cls_operation = Structured(long_leg="A", short_legs=["B"] * 2, daily_limits=list_limits)
    list_limits[0] = 9
    assert cls_operation.daily_limits == (1, 1)


def test_worst_portfolio_is_chosen_before_truncating() -> None:
    """Two portfolios a tenth of a cent apart report the one that loses more."""
    cls_near = replace(
        STUCK,
        symbol="CCMN27",
        risk_factors={7: "other"},
        multiplier=Decimal("0.001"),
        daily_liquidity_limit=Decimal(100),
        days_to_maturity=3,
        optimized_closeout=False,
    )
    cls_scenarios = Scenarios(
        {
            "corn": np.array([[70, 69, 66.999999, 63, 60]], dtype=np.float64),
            "other": np.array([[10, 10, 11, 11, 11]], dtype=np.float64),
        }
    )
    cls_estimate = estimate_risk(
        [Position(STUCK, 10), Position(cls_near, 1)], scenarios=cls_scenarios, closeout=PLAN
    )
    assert cls_estimate.left_out == ("CCMN27",)


@pytest.mark.parametrize(
    ("int_day", "int_limit"),
    [(5, 0), (4, 10)],
    ids=["after_the_horizon", "closed_before_it"],
)
def test_unknown_limit_that_changes_nothing_is_accepted(*, int_day: int, int_limit: int) -> None:
    """The limit after the transition is never read.

    Parameters
    ----------
    int_day : int
        Day of the transition.
    int_limit : int
        Limit before it.
    """
    cls_future = replace(
        STUCK, daily_liquidity_limit=Decimal(int_limit), liquidity_transition_day=int_day
    )
    cls_plan = OptimisedCloseout(unit_exposures={"CCMH27": Decimal(1)}, immunisation=[None] * 4)
    cls_estimate = estimate_risk(
        [Position(cls_future, 10)], scenarios=SCENARIOS, closeout=cls_plan
    )
    assert cls_estimate.risk > 0


@pytest.mark.parametrize("str_field", ["hedges", "structured", "rolling"])
def test_wrong_element_of_the_closeout_is_refused_at_construction(*, str_field: str) -> None:
    """Every element is checked, not only the one the type checker samples.

    Parameters
    ----------
    str_field : str
        The sequence with the wrong element.
    """
    dict_good = {
        "hedges": HEDGE,
        "structured": Structured(long_leg="A", short_legs=["B"], daily_limits=[1]),
        "rolling": Rolling(short_leg="A", long_leg="B", day=1, limit=1),
    }
    with pytest.raises(TypeError, match=str_field.capitalize()):
        replace(PLAN, **{str_field: [dict_good[str_field]] * 30 + ["wrong"]})


def test_over_the_counter_position_is_refused_as_uncovered() -> None:
    """An estimate never counts a contract over the counter as zero."""
    with pytest.raises(UncoveredPositionError, match="OTC contracts"):
        estimate_risk(
            [Position(STUCK, 10)],
            scenarios=SCENARIOS,
            closeout=PLAN,
            otc_positions=[object()],
        )


def test_an_overflow_of_the_estimate_under_strict_settings_is_the_documented_error() -> None:
    """The caller's ``np.errstate`` does not replace the ``ValueError``."""
    cls_future = replace(STUCK, multiplier=Decimal(1), daily_liquidity_limit=Decimal(100))
    cls_plan = OptimisedCloseout(unit_exposures={"CCMH27": Decimal(1)}, immunisation=[None] * 4)
    cls_scenarios = Scenarios({"corn": np.array([[0, 1e308, 1e308, 1e308, 1e308]])})
    with np.errstate(all="raise"), pytest.raises(ValueError, match="too large to add up"):
        estimate_risk([Position(cls_future, 10)], scenarios=cls_scenarios, closeout=cls_plan)


def test_wrong_day_of_the_immunisation_is_refused_at_construction() -> None:
    """Every day is checked, not only the one the type checker samples."""
    with pytest.raises(TypeError, match="Immunisation"):
        replace(PLAN, immunisation=[None] * 30 + [5])
