"""Over-the-counter prices and closeout, against identities and the manual's figures."""

from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
import math

import numpy as np
from numpy.typing import NDArray
import pytest

from purecore_b3 import Scenarios, UncoveredPositionError, calculate_theoretical_margin
from purecore_b3._internal.closeout.otc import (
    Barrier,
    BaseAhead,
    FlexOption,
    KnockMarket,
    SwapLeg,
    adjust_barrier,
    composed_forward_values,
    flexible_option_flows,
    flexible_option_values,
    fx_forward_values,
    fx_leg_values,
    index_leg_values,
    knock_premiums,
    metal_forward_values,
    prefixed_leg_values,
    rate_leg_values,
    transfer_flows,
)
from purecore_b3.core0 import Asset, SpotTrade, calculate_balance, calculate_risk
from purecore_b3.core2 import calculate_risk as calculate_participant_risk


def _left(days: int, *, columns: int) -> tuple[int, ...]:
    """Return the days of saque left on each column, when every one has a session.

    Parameters
    ----------
    days : int
        Days from today to maturity.
    columns : int
        Days of the scenarios, from D+0.

    Returns
    -------
    tuple[int, ...]
        A number per column.
    """
    return tuple(max(days - column, 0) for column in range(columns))


def _path(*floats: float) -> NDArray[np.float64]:
    """Return one scenario, from today on.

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


def test_metal_forward_is_the_discounted_difference() -> None:
    """Formulas 151 and 3.4 a, p. 22 and 53: H x N x (S - K / i)."""
    arr_values = metal_forward_values(
        spot=_path(100, 110),
        rate=_path(1.25, 1.1),
        helper=_path(5, 6),
        notional=10.0,
        start_price=99.0,
        rate_business_days=_left(50, columns=2),
    )
    assert arr_values.tolist()[0] == pytest.approx([5 * 10 * (100 - 79.2), 6 * 10 * (110 - 90)])


def test_fx_forward_is_the_intrinsic_value_on_and_after_maturity() -> None:
    """Page 259: at maturity the contract pays what it defines, with no discount."""
    arr_values = fx_forward_values(
        spot=_path(5, 6, 7),
        rate=_path(1.2, 1.2, 1.2),
        carry=_path(1.1, 1.1, 1.1),
        notional=1000.0,
        start_price=5.5,
        rate_business_days=_left(1, columns=3),
    )
    assert arr_values.tolist()[0] == pytest.approx([1000 * (5 / 1.1 - 5.5 / 1.2), 500, 1500])


def test_swap_at_the_market_rate_is_worth_zero_at_the_start() -> None:
    """A fixed leg at the curve's own rate is worth the leg at 100% of the floating rate."""
    float_factor = 1.12 ** (504 / 252)
    arr_fixed = prefixed_leg_values(
        rate=_path(float_factor, float_factor),
        value=1e6,
        contract_rate=0.12,
        rate_business_days=_left(504, columns=2),
    )
    arr_floating = rate_leg_values(
        rate=_path(float_factor, float_factor),
        index=_path(100, 100.05),
        value=1e6,
        contract_rate=0.0,
        percentage=1.0,
        rate_business_days=_left(504, columns=2),
    )
    assert arr_fixed[0, 0] - arr_floating[0, 0] == pytest.approx(0, abs=1e-6)


def test_floating_leg_at_the_whole_rate_accrues_the_index() -> None:
    """Formula 122, p. 47: with p = 1 and r = 0 the curve cancels out."""
    arr_values = rate_leg_values(
        rate=_path(1.3, 1.5, 1.7),
        index=_path(200, 201, 203),
        value=1000.0,
        contract_rate=0.0,
        percentage=1.0,
        rate_business_days=_left(100, columns=3),
    )
    assert arr_values.tolist()[0] == pytest.approx([1000, 1005, 1015])


def test_floating_leg_at_a_percentage_of_the_rate() -> None:
    """Formulas 3.3 a and g, p. 44 and 47, worked by hand for one day and p = 0.5."""
    arr_values = rate_leg_values(
        rate=_path(1.3, 1.21),
        index=_path(100, 102),
        value=1000.0,
        contract_rate=0.0,
        percentage=0.5,
        rate_business_days=_left(3, columns=2),
    )
    float_current = 1000 * (1 + 0.02 * 0.5)
    float_projected = (1 + (1.21**0.5 - 1) * 0.5) ** 2
    assert arr_values[0, 1] == pytest.approx(float_current * float_projected / 1.21)


@pytest.mark.parametrize(
    ("int_formula", "float_carry"), [(181, 0.04), (182, 0.0), (183, 0.11), (184, 0.11)]
)
def test_flexible_options_keep_put_call_parity(*, int_formula: int, float_carry: float) -> None:
    """Call minus put is N times the discounted forward minus strike, times H in formula 184.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    float_carry : float
        Carry the formula passes to Garman's.
    """
    dict_terms = {
        "spot": _path(100, 100),
        "rate": _path(0.11, 0.11),
        "carry": _path(0.04, 0.04),
        "volatility": _path(0.3, 0.3),
        "exchange_rate": _path(5, 5) if int_formula == 184 else None,
        "strike": 95.0,
        "notional": 10.0,
        "days_to_maturity": 126,
        "rate_business_days": (126, 125),
    }
    arr_call = flexible_option_values(
        int_formula, cls_option=FlexOption(is_call=True, **dict_terms)
    )
    arr_put = flexible_option_values(
        int_formula, cls_option=FlexOption(is_call=False, **dict_terms)
    )
    float_years = 126 / 252
    float_forward = 100 * math.exp(-float_carry * float_years) - 95 * math.exp(-0.11 * float_years)
    float_rate = 5 if int_formula == 184 else 1
    assert arr_call[0, 0] - arr_put[0, 0] == pytest.approx(10 * float_forward * float_rate)


def test_flexible_option_on_its_maturity_day_is_worth_its_intrinsic_value() -> None:
    """Formula 3.5 h, p. 62, with no barrier."""
    cls_option = FlexOption(
        spot=_path(100, 120),
        rate=_path(0.1, 0.1),
        carry=_path(0, 0),
        volatility=_path(0.3, 0.3),
        strike=95.0,
        notional=10.0,
        days_to_maturity=1,
        rate_business_days=(1, 0),
        is_call=True,
    )
    assert flexible_option_values(181, cls_option=cls_option)[0, 1] == pytest.approx(250)


@pytest.mark.parametrize(
    ("int_maturity", "int_first", "int_lag", "bool_option", "int_column", "float_value"),
    [
        (99, 10, 0, False, 10, 10),
        (99, 5, 1, False, 6, 5),
        (99, 10, 1, True, 10, 10),
        (6, 10, 0, False, 6, 6),
        (10, 10, 0, False, 10, 10),
        (4, 10, 0, True, 5, 4),
        (7, 10, 0, True, 8, 7),
        (10, 10, 0, True, 10, 10),
        (7, 5, 1, True, 8, 7),
        (5, 5, 1, False, 5, 5),
    ],
)
def test_one_flow_on_the_day_it_settles(
    *,
    int_maturity: int,
    int_first: int,
    int_lag: int,
    bool_option: bool,
    int_column: int,
    float_value: float,
) -> None:
    """Figures 7.10 to 7.19, p. 259-263: a transfer at market value, or the maturity.

    Parameters
    ----------
    int_maturity : int
        Days to maturity.
    int_first : int
        First day of the closeout on which the contract can be transferred.
    int_lag : int
        Days between the transfer and its payment.
    bool_option : bool
        A flexible option.
    int_column : int
        Day of the only flow.
    float_value : float
        Its value, which is the day it was priced on.
    """
    arr_flows = transfer_flows(
        _path(*range(11)),
        days_to_maturity=int_maturity,
        rate_business_days=_left(int_maturity, columns=11),
        minimum_closeout_day=int_first,
        settlement_days=int_lag,
        is_option=bool_option,
    )
    assert arr_flows.tolist()[0] == [float_value * (day == int_column) for day in range(1, 11)]


@pytest.mark.parametrize(("int_maturity", "int_first"), [(6, 5), (10, 5)])
def test_swap_maturing_after_the_transfer_day_raises(*, int_maturity: int, int_first: int) -> None:
    """The manual only shows a transfer on D+T, so which comes first is open.

    Parameters
    ----------
    int_maturity : int
        Days to maturity.
    int_first : int
        Transfer day.
    """
    with pytest.raises(UncoveredPositionError, match="matures between"):
        transfer_flows(
            _path(*range(11)),
            days_to_maturity=int_maturity,
            rate_business_days=_left(int_maturity, columns=11),
            minimum_closeout_day=int_first,
            settlement_days=1,
            is_option=False,
        )


def test_transfer_after_the_last_day_raises() -> None:
    """There is no day of the scenarios to price it on."""
    with pytest.raises(UncoveredPositionError, match="after the last day"):
        transfer_flows(
            _path(0, 1),
            days_to_maturity=99,
            rate_business_days=_left(99, columns=2),
            minimum_closeout_day=2,
            settlement_days=0,
            is_option=False,
        )


@pytest.mark.parametrize(
    "fn_price",
    [
        lambda: metal_forward_values(
            spot=_path(1, 1),
            rate=_path(1, 0),
            helper=_path(1, 1),
            notional=1.0,
            start_price=1.0,
            rate_business_days=_left(9, columns=2),
        ),
        lambda: prefixed_leg_values(
            rate=_path(1, np.nan),
            value=1.0,
            contract_rate=0.1,
            rate_business_days=_left(9, columns=2),
        ),
        lambda: fx_forward_values(
            spot=_path(1, 1),
            rate=_path(1, 1),
            carry=_path(1),
            notional=1.0,
            start_price=1.0,
            rate_business_days=_left(9, columns=2),
        ),
        lambda: rate_leg_values(
            rate=_path(1, 1),
            index=np.ma.masked_invalid([[1.0, np.nan]]),
            value=1.0,
            contract_rate=0.0,
            percentage=1.0,
            rate_business_days=_left(9, columns=2),
        ),
        lambda: rate_leg_values(
            rate=_path(1, 0.01),
            index=_path(1, 1),
            value=1.0,
            contract_rate=0.0,
            percentage=50.0,
            rate_business_days=_left(2, columns=2),
        ),
        lambda: prefixed_leg_values(
            rate=_path(1, 1), value=1.0, contract_rate=0.1, rate_business_days=_left(0, columns=2)
        ),
    ],
)
def test_broken_input_raises(fn_price: Callable[[], object]) -> None:
    """A wrong matrix must not broadcast into a price.

    Parameters
    ----------
    fn_price : Callable[[], object]
        A call with one broken input.
    """
    with pytest.raises(ValueError, match="otc:"):
        fn_price()


def _leg(**dict_change: object) -> SwapLeg:
    """Return a leg with its base date today and no discount.

    Parameters
    ----------
    **dict_change : object
        Fields to replace.

    Returns
    -------
    SwapLeg
        The leg, over three columns of calendar days.
    """
    dict_fields: dict[str, object] = {
        "value": 1000.0,
        "contract_rate": 0.0,
        "start_level": 0.0,
        "elapsed_days": (0, 1, 4),
        "days_to_maturity": 180,
        "days_to_base": 0,
        "calendar_days_since_base": 0,
        "carry": _path(1, 1, 1),
        "base_carry": _path(1, 1, 1),
        "base_rate": _path(1, 1, 1),
    }
    return SwapLeg(**{**dict_fields, **dict_change})  # type: ignore[arg-type]


def test_index_leg_with_no_rate_and_no_carry_follows_the_index() -> None:
    """Formula 123, p. 48: VBA is V0 x S / S0."""
    arr_values = index_leg_values(
        cls_leg=_leg(), index=_path(200, 210, 190), day_base=360, is_linear=True
    )
    assert arr_values.tolist()[0] == pytest.approx([1000, 1050, 950])


@pytest.mark.parametrize(
    ("dict_change", "float_value"),
    [
        ({"days_to_base": 30, "start_level": 100.0}, 1000 * 2 * (1 + 0.1 * 150 / 360) / 1.25),
        ({"days_to_base": 30}, 1000 * (1 + 0.1 * 150 / 360) * 1.1 / (1.25 * 1.05)),
        (
            {"days_to_base": -90, "calendar_days_since_base": 90},
            1000 * (1 + 0.1 / 1.025 * 180 / 360) / 1.25,
        ),
    ],
)
def test_index_leg_conditions_of_the_base_date(
    *, dict_change: dict[str, object], float_value: float
) -> None:
    """Formula 123, p. 47-48: start level, no start level, and a base date already passed.

    Parameters
    ----------
    dict_change : dict[str, object]
        The case.
    float_value : float
        Value on the last day, worked by hand.
    """
    cls_leg = _leg(
        contract_rate=0.1,
        carry=_path(1.25, 1.25, 1.25),
        base_carry=_path(1.1, 1.1, 1.1),
        base_rate=_path(1.05, 1.05, 1.05),
        **dict_change,
    )
    arr_values = index_leg_values(
        cls_leg=cls_leg, index=_path(200, 200, 200), day_base=360, is_linear=True
    )
    assert arr_values[0, 2] == pytest.approx(float_value)


def test_index_leg_compounds_on_business_days() -> None:
    """Formula 123, p. 48, with an exponential carry curve of base 252."""
    cls_leg = _leg(contract_rate=0.1, elapsed_days=(0, 1, 2), days_to_maturity=504)
    arr_values = index_leg_values(
        cls_leg=cls_leg, index=_path(1, 1, 1), day_base=252, is_linear=False
    )
    assert arr_values[0, 0] == pytest.approx(1000 * 1.1**2)


def test_index_leg_on_business_days_takes_a_flat_count() -> None:
    """Formula 123, p. 47-49: the term T + H is that of today, whether H grows or not."""
    cls_leg = _leg(contract_rate=0.1, elapsed_days=(0, 1, 1), days_to_maturity=504)
    arr_values = index_leg_values(
        cls_leg=cls_leg, index=_path(1, 1, 1), day_base=252, is_linear=False
    )
    assert arr_values.tolist()[0] == pytest.approx([1000 * 1.1**2] * 3)


def test_index_leg_on_business_days_refuses_a_falling_count() -> None:
    """Days of saque never come back."""
    with pytest.raises(ValueError, match="otc:"):
        index_leg_values(
            cls_leg=_leg(elapsed_days=(0, 2, 1)),
            index=_path(1, 1, 1),
            day_base=252,
            is_linear=False,
        )


def test_accrual_leg_multiplies_by_the_pro_rata_index() -> None:
    """Formula 124, p. 49: no division by the accrual since the base date is printed."""
    cls_leg = _leg(contract_rate=0.1, days_to_base=-90, calendar_days_since_base=90)
    arr_values = index_leg_values(
        cls_leg=cls_leg,
        index=_path(200, 200, 200),
        day_base=360,
        is_linear=True,
        accrual=_path(1.01, 1.02, 1.03),
    )
    assert arr_values[0, 2] == pytest.approx(1000 * 1.03 * (1 + 0.1 * 180 / 360))


@pytest.mark.parametrize(
    ("bool_inverse", "dict_change", "float_value"),
    [
        (False, {}, 1000 * (6 * 3) / (5 * 2)),
        (True, {}, 1000 * (3 / 6) / (2 / 5)),
        (False, {"days_to_base": 30, "start_level": 9.0}, 1000 * 18 / 9),
        (True, {"days_to_base": 30, "start_level": 0.25}, 1000 * 0.5 / 0.25),
        (False, {"days_to_base": 30}, 1000 * 1.2),
    ],
)
def test_fx_leg_follows_the_composed_rate(
    *, bool_inverse: bool, dict_change: dict[str, object], float_value: float
) -> None:
    """Formulas 125 and 126, p. 50-52: S x M, or M / S.

    Parameters
    ----------
    bool_inverse : bool
        Formula 126.
    dict_change : dict[str, object]
        The case.
    float_value : float
        Value on the last day, worked by hand.
    """
    arr_values = fx_leg_values(
        cls_leg=_leg(**dict_change),
        spot=_path(5, 5, 6),
        helper=_path(2, 2, 3),
        spread=_path(1, 1, 1),
        base_spread=_path(1.2, 1.2, 1.2),
        is_inverse=bool_inverse,
    )
    assert arr_values[0, 2] == pytest.approx(float_value)


def test_fx_leg_is_discounted_by_carry_and_spread() -> None:
    """Page 51: VBA x r / (c x s)."""
    arr_values = fx_leg_values(
        cls_leg=_leg(carry=_path(1.25, 1.25, 1.25)),
        spot=_path(5, 5, 5),
        helper=_path(1, 1, 1),
        spread=_path(1.6, 1.6, 1.6),
        base_spread=_path(1, 1, 1),
        is_inverse=False,
    )
    assert arr_values[0, 0] == pytest.approx(500)


@pytest.mark.parametrize("int_base", [1, 4])
def test_base_date_inside_the_closeout_raises(int_base: int) -> None:
    """The printed term would accrue from today, before the base date.

    Parameters
    ----------
    int_base : int
        Days to the base date.
    """
    with pytest.raises(UncoveredPositionError, match="base date falls inside"):
        index_leg_values(
            cls_leg=_leg(days_to_base=int_base),
            index=_path(1, 1, 1),
            day_base=360,
            is_linear=True,
        )


@pytest.mark.parametrize(
    "dict_change",
    [
        {"elapsed_days": (0, 4, 1)},
        {"elapsed_days": (0, 1, 1)},
        {"elapsed_days": (1, 2, 3)},
        {"elapsed_days": (0, 1)},
        {"days_to_maturity": 0},
        {"days_to_base": 180},
        {"days_to_base": -1},
        {"calendar_days_since_base": 1},
        {"start_level": -1.0},
        {"value": float("nan")},
        {"carry": _path(1, 0, 1)},
    ],
)
def test_broken_leg_raises(dict_change: dict[str, object]) -> None:
    """A leg that does not add up is refused.

    Parameters
    ----------
    dict_change : dict[str, object]
        The broken field.
    """
    with pytest.raises(ValueError, match="otc:"):
        index_leg_values(
            cls_leg=_leg(**dict_change), index=_path(1, 1, 1), day_base=360, is_linear=True
        )


def _option(**dict_change: object) -> FlexOption:
    """Return a call at 95 on a spot of 100, half a year long.

    Parameters
    ----------
    **dict_change : object
        Fields to replace.

    Returns
    -------
    FlexOption
        The option.
    """
    dict_fields: dict[str, object] = {
        "spot": _path(100, 130),
        "rate": _path(0.11, 0.11),
        "carry": _path(0.04, 0.04),
        "volatility": _path(0.3, 0.3),
        "strike": 95.0,
        "notional": 10.0,
        "days_to_maturity": 126,
        "is_call": True,
    }
    dict_fields.update(dict_change)
    dict_fields.setdefault(
        "rate_business_days",
        _left(dict_fields["days_to_maturity"], columns=dict_fields["spot"].shape[1]),
    )
    return FlexOption(**dict_fields)  # type: ignore[arg-type]


def test_composed_option_keeps_put_call_parity() -> None:
    """Formula 185, p. 24: spot S x H and carry c + s."""
    dict_terms = {"exchange_rate": _path(2, 2), "spread": _path(0.02, 0.02), "strike": 190.0}
    arr_call = flexible_option_values(185, cls_option=_option(**dict_terms))
    arr_put = flexible_option_values(185, cls_option=_option(is_call=False, **dict_terms))
    float_forward = 200 * math.exp(-0.06 * 0.5) - 190 * math.exp(-0.11 * 0.5)
    assert arr_call[0, 0] - arr_put[0, 0] == pytest.approx(10 * float_forward)


def test_limit_barrier_is_the_difference_of_two_options() -> None:
    """Formula 3.5 b, p. 56: P(K) - P(B)."""
    arr_values = flexible_option_values(181, cls_option=_option(limit_barrier=110.0))
    arr_strike = flexible_option_values(181, cls_option=_option())
    arr_barrier = flexible_option_values(181, cls_option=_option(strike=110.0))
    assert arr_values.tolist()[0] == pytest.approx((arr_strike - arr_barrier).tolist()[0])


@pytest.mark.parametrize(
    ("dict_change", "float_value"),
    [
        ({"limit_barrier": 110.0}, 10 * (110 - 95)),
        ({"limit_barrier": 90.0, "is_call": False, "spot": _path(100, 70)}, 10 * (95 - 90)),
    ],
)
def test_limit_barrier_caps_the_intrinsic_value(
    *, dict_change: dict[str, object], float_value: float
) -> None:
    """Formula 3.5 h, p. 62: min(S, B) for a call, max(S, B) for a put.

    Parameters
    ----------
    dict_change : dict[str, object]
        The case.
    float_value : float
        Value at maturity.
    """
    cls_option = _option(days_to_maturity=1, **dict_change)
    assert flexible_option_values(181, cls_option=cls_option)[0, 1] == pytest.approx(float_value)


@pytest.mark.parametrize(
    ("int_formula", "dict_change"),
    [
        (181, {"limit_barrier": 95.0}),
        (181, {"limit_barrier": 90.0}),
        (181, {"limit_barrier": 100.0, "is_call": False}),
        (181, {"spread": _path(0, 0)}),
        (185, {"exchange_rate": _path(2, 2)}),
        (184, {}),
    ],
)
def test_option_with_a_wrong_term_raises(
    *, int_formula: int, dict_change: dict[str, object]
) -> None:
    """A barrier on the wrong side, or a term the formula does not have.

    Parameters
    ----------
    int_formula : int
        Risk formula.
    dict_change : dict[str, object]
        The wrong term.
    """
    with pytest.raises(ValueError, match="otc:"):
        flexible_option_values(int_formula, cls_option=_option(**dict_change))


_FLOAT_SPOT = 100.0
_FLOAT_RATE = 0.11
_FLOAT_YIELD = 0.04
_FLOAT_VOLATILITY = 0.3
_FLOAT_YEARS = 0.5
_LIST_CASES = [
    (bool_down, bool_call, float_strike)
    for bool_down in (True, False)
    for bool_call in (True, False)
    for float_strike in ((95.0, 85.0) if bool_down else (115.0, 105.0))
]


def _area(arr_y: NDArray[np.float64], *, arr_x: NDArray[np.float64]) -> np.float64:
    """Return the trapezoidal integral, which NumPy renamed between 1.26 and 2.

    Parameters
    ----------
    arr_y : NDArray[np.float64]
        Values.
    arr_x : NDArray[np.float64]
        Points.

    Returns
    -------
    np.float64
        The area.
    """
    return np.sum((arr_y[1:] + arr_y[:-1]) * np.diff(arr_x)) / 2


def _normal(arr_x: NDArray[np.float64]) -> NDArray[np.float64]:
    """Return a normal density.

    Parameters
    ----------
    arr_x : NDArray[np.float64]
        Standardised points.

    Returns
    -------
    NDArray[np.float64]
        The density.
    """
    return np.exp(-(arr_x**2) / 2) / math.sqrt(2 * math.pi)


def _integrated(
    *, bool_down: bool, bool_call: bool, float_strike: float, float_rebate: float
) -> tuple[float, float]:
    """Price both knock options by numerical integration, with none of B3's variables.

    The chance that a Brownian bridge between today and the final price touches the barrier is
    ``exp(-2 h (h - m) / (sigma^2 T))``; the knock-out rebate is paid on the first passage.

    Parameters
    ----------
    bool_down : bool
        Barrier at 90, otherwise at 110.
    bool_call : bool
        Call or put.
    float_strike : float
        Strike.
    float_rebate : float
        Rebate.

    Returns
    -------
    tuple[float, float]
        Knock-in and knock-out.
    """
    float_barrier = math.log((90.0 if bool_down else 110.0) / _FLOAT_SPOT)
    arr_m, arr_weight, arr_hit = _bridge(float_barrier, bool_down=bool_down)
    float_phi = 1.0 if bool_call else -1.0
    arr_payoff = np.maximum(float_phi * (_FLOAT_SPOT * np.exp(arr_m) - float_strike), 0)
    float_discount = math.exp(-_FLOAT_RATE * _FLOAT_YEARS)
    float_in = float_discount * _area(
        arr_weight * (arr_payoff * arr_hit + float_rebate * (1 - arr_hit)), arr_x=arr_m
    )
    float_out = float_discount * _area(
        arr_weight * arr_payoff * (1 - arr_hit), arr_x=arr_m
    ) + float_rebate * _paid_on_first_passage(float_barrier)
    return float(float_in), float(float_out)


def _bridge(
    float_barrier: float, *, bool_down: bool
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
    """Return final log returns, their density and the chance each path touched the barrier.

    Parameters
    ----------
    float_barrier : float
        ``ln(H / S)``.
    bool_down : bool
        Down barrier.

    Returns
    -------
    tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]
        The three.
    """
    float_drift = (_FLOAT_RATE - _FLOAT_YIELD - _FLOAT_VOLATILITY**2 / 2) * _FLOAT_YEARS
    float_deviation = _FLOAT_VOLATILITY * math.sqrt(_FLOAT_YEARS)
    arr_m = np.linspace(-12, 12, 480001) * float_deviation + float_drift
    arr_weight = _normal((arr_m - float_drift) / float_deviation) / float_deviation
    arr_crossed = (arr_m <= float_barrier) if bool_down else (arr_m >= float_barrier)
    with np.errstate(over="ignore"):
        arr_bridge = np.exp(-2 * float_barrier * (float_barrier - arr_m) / float_deviation**2)
    return arr_m, arr_weight, np.where(arr_crossed, 1.0, arr_bridge)


def _paid_on_first_passage(float_barrier: float) -> float:
    """Return the value of one paid when the barrier is first touched, before maturity.

    Parameters
    ----------
    float_barrier : float
        ``ln(H / S)``.

    Returns
    -------
    float
        The value.
    """
    float_drift = _FLOAT_RATE - _FLOAT_YIELD - _FLOAT_VOLATILITY**2 / 2
    arr_time = np.linspace(0, _FLOAT_YEARS, 200001)[1:]
    arr_spread = _FLOAT_VOLATILITY * np.sqrt(arr_time)
    arr_passage = (
        abs(float_barrier)
        / (arr_spread * arr_time)
        * _normal((float_barrier - float_drift * arr_time) / arr_spread)
    )
    return float(_area(np.exp(-_FLOAT_RATE * arr_time) * arr_passage, arr_x=arr_time))


def _priced(
    *, bool_down: bool, bool_call: bool, float_strike: float, float_rebate: float
) -> tuple[float, float]:
    """Return the module's two prices for the same case, with no adjustment of the barrier.

    Parameters
    ----------
    bool_down : bool
        Barrier at 90, otherwise at 110.
    bool_call : bool
        Call or put.
    float_strike : float
        Strike.
    float_rebate : float
        Rebate.

    Returns
    -------
    tuple[float, float]
        Knock-in and knock-out.
    """
    cls_market = KnockMarket(
        spot=np.array([_FLOAT_SPOT]),
        rate=np.array([_FLOAT_RATE]),
        dividend=np.array([_FLOAT_YIELD]),
        volatility=np.array([_FLOAT_VOLATILITY]),
        years=_FLOAT_YEARS,
    )
    arr_in, arr_out = knock_premiums(
        cls_market,
        strike=float_strike,
        level=np.array([90.0 if bool_down else 110.0]),
        is_down=bool_down,
        is_call=bool_call,
        rebate=float_rebate,
    )
    return float(arr_in[0]), float(arr_out[0])


@pytest.mark.parametrize("float_rebate", [0.0, 3.0])
@pytest.mark.parametrize(("bool_down", "bool_call", "float_strike"), _LIST_CASES)
def test_knock_prices_agree_with_numerical_integration(
    *, bool_down: bool, bool_call: bool, float_strike: float, float_rebate: float
) -> None:
    """An independent method, for every row of B3's table, p. 57.

    Parameters
    ----------
    bool_down : bool
        Down barrier.
    bool_call : bool
        Call.
    float_strike : float
        Strike.
    float_rebate : float
        Rebate.
    """
    dict_case = {
        "bool_down": bool_down,
        "bool_call": bool_call,
        "float_strike": float_strike,
        "float_rebate": float_rebate,
    }
    assert _priced(**dict_case) == pytest.approx(_integrated(**dict_case), abs=2e-3)


@pytest.mark.parametrize(("bool_down", "bool_call", "float_strike"), _LIST_CASES)
def test_knock_in_plus_knock_out_is_the_plain_option(
    *, bool_down: bool, bool_call: bool, float_strike: float
) -> None:
    """With no rebate one of the two always exists.

    Parameters
    ----------
    bool_down : bool
        Down barrier.
    bool_call : bool
        Call.
    float_strike : float
        Strike.
    """
    float_in, float_out = _priced(
        bool_down=bool_down, bool_call=bool_call, float_strike=float_strike, float_rebate=0.0
    )
    cls_option = _option(
        spot=_path(100),
        rate=_path(0.11),
        carry=_path(0.04),
        volatility=_path(0.3),
        strike=float_strike,
        notional=1.0,
        is_call=bool_call,
    )
    float_plain = flexible_option_values(181, cls_option=cls_option)[0, 0]
    assert float_in + float_out == pytest.approx(float_plain, abs=1e-9)


@pytest.mark.parametrize(("float_level", "int_sign"), [(110.0, 1), (90.0, -1)])
def test_barrier_is_adjusted_away_from_the_spot(*, float_level: float, int_sign: int) -> None:
    """Formula 6.5 a, p. 99-100.

    Parameters
    ----------
    float_level : float
        Barrier.
    int_sign : int
        Direction.
    """
    arr_level = adjust_barrier(float_level, spot=np.array([100.0]), volatility=np.array([0.3]))
    assert arr_level[0] == pytest.approx(
        float_level * math.exp(int_sign * 0.5826 * 0.3 / math.sqrt(252))
    )


def _knock(float_level: float, *, is_down: bool = True, was_breached: bool = False) -> Barrier:
    """Return a barrier.

    Parameters
    ----------
    float_level : float
        Level.
    is_down : bool
        Down barrier.
    was_breached : bool
        Breached before today.

    Returns
    -------
    Barrier
        The barrier.
    """
    return Barrier(level=float_level, is_down=is_down, was_breached=was_breached)


def _values(int_formula: int = 181, **dict_change: object) -> list[float]:
    """Return the value on each day of one scenario whose spot falls from 100 to 80 and back.

    Parameters
    ----------
    int_formula : int
        Risk formula.
    **dict_change : object
        Fields of the option.

    Returns
    -------
    list[float]
        One value per day.
    """
    dict_fields: dict[str, object] = {
        "spot": _path(100, 80, 100),
        "rate": _path(0.11, 0.11, 0.11),
        "carry": _path(0.04, 0.04, 0.04),
        "volatility": _path(0.3, 0.3, 0.3),
        "notional": 1.0,
        **dict_change,
    }
    return flexible_option_values(int_formula, cls_option=_option(**dict_fields))[0].tolist()


def test_knock_out_breached_in_the_closeout_is_worth_the_rebate_from_then_on() -> None:
    """Page 57: a breach on day t holds afterwards, though the price comes back."""
    assert _values(knock_out=_knock(90.0), rebate=3.0)[1:] == pytest.approx([3, 3])


def test_knock_in_breached_in_the_closeout_is_the_plain_option_from_then_on() -> None:
    """Page 56: after the breach, P_Kin is P_G."""
    assert _values(knock_in=_knock(90.0))[1:] == pytest.approx(_values()[1:])


def test_barrier_breached_before_today_needs_no_price_move() -> None:
    """Page 56."""
    assert _values(knock_out=_knock(50.0, was_breached=True)) == pytest.approx([0, 0, 0])


@pytest.mark.parametrize(
    ("dict_barriers", "float_expected"),
    [({"knock_in": _knock(50.0)}, 3.0), ({"knock_out": _knock(50.0)}, 5.0)],
)
def test_knock_at_maturity(*, dict_barriers: dict[str, object], float_expected: float) -> None:
    """Formula 3.5 h, p. 62: an unbreached knock-in pays R, an unbreached knock-out the payoff.

    Parameters
    ----------
    dict_barriers : dict[str, object]
        The barrier.
    float_expected : float
        Value on the maturity day.
    """
    assert _values(days_to_maturity=2, rebate=3.0, **dict_barriers)[2] == pytest.approx(
        float_expected
    )


@pytest.mark.parametrize("float_limit", [None, 110.0])
@pytest.mark.parametrize("is_call", [True, False])
def test_knock_in_with_knock_out_below_is_the_difference_of_two_knock_ins(
    *, float_limit: float | None, is_call: bool
) -> None:
    """Formulas 3.5 f and g, p. 60-61, with no rebate and both barriers below.

    Parameters
    ----------
    float_limit : float | None
        Limit barrier of a call; mirrored for a put.
    is_call : bool
        Call.
    """
    float_barrier = None if float_limit is None else (float_limit if is_call else 80.0)
    dict_common = {"limit_barrier": float_barrier, "is_call": is_call, "spot": _path(100, 99, 98)}
    list_both = _values(knock_in=_knock(90.0), knock_out=_knock(70.0), **dict_common)
    arr_difference = np.subtract(
        _values(knock_in=_knock(90.0), **dict_common),
        _values(knock_in=_knock(70.0), **dict_common),
    )
    assert list_both == pytest.approx(arr_difference.tolist())


def test_knock_out_on_the_other_side_is_left_out_of_a_waiting_knock_in() -> None:
    """Formula 3.5 f, p. 60, when eta_in differs from eta_out."""
    dict_common = {"spot": _path(100, 99, 98), "knock_in": _knock(90.0)}
    list_both = _values(knock_out=_knock(130.0, is_down=False), **dict_common)
    assert list_both == pytest.approx(_values(**dict_common))


def test_rebate_of_a_double_barrier_after_the_knock_in_is_the_knock_out_one() -> None:
    """Formula 3.5 f, p. 60: once in, the option is a knock-out."""
    dict_common = {"spot": _path(100, 99, 98), "rebate": 3.0, "knock_out": _knock(70.0)}
    list_both = _values(knock_in=_knock(90.0, was_breached=True), **dict_common)
    assert list_both == pytest.approx(_values(**dict_common))


def test_composed_barrier_is_on_the_composed_price() -> None:
    """Page 24: formula 185 is on S x H, so an exchange rate of 0.8 breaches 90."""
    list_values = _values(
        185,
        exchange_rate=_path(1, 0.8, 1),
        spread=_path(0, 0, 0),
        spot=_path(100, 100, 100),
        knock_out=_knock(90.0),
    )
    assert list_values[1:] == pytest.approx([0, 0])


def test_converted_barrier_option_is_in_reais() -> None:
    """Page 26: formula 184 multiplies by the exchange rate."""
    dict_common = {"knock_out": _knock(70.0)}
    list_reais = _values(184, exchange_rate=_path(5, 5, 5), **dict_common)
    assert list_reais == pytest.approx([5 * value for value in _values(183, **dict_common)])


@pytest.mark.parametrize(
    "dict_change",
    [
        {"knock_in": _knock(0.0)},
        {"rebate": 3.0},
        {"knock_in": _knock(90.0), "strike": 0.0},
        {"knock_in": _knock(90.0), "rebate": -1.0},
        {"knock_in": _knock(90.0), "volatility": _path(0.3, 0, 0.3)},
    ],
)
def test_broken_barrier_raises(dict_change: dict[str, object]) -> None:
    """A barrier that does not add up is refused.

    Parameters
    ----------
    dict_change : dict[str, object]
        The broken field.
    """
    with pytest.raises(ValueError, match="otc:"):
        _values(**dict_change)


@pytest.mark.parametrize(
    "dict_change",
    [
        {"knock_in": _knock(90.0), "rebate": 3.0, "notional": 10.0},
        {"knock_in": _knock(90.0), "rebate": 3.0, "limit_barrier": 110.0},
        {"knock_in": _knock(70.0), "knock_out": _knock(90.0)},
        {"knock_in": _knock(120.0, is_down=False), "knock_out": _knock(110.0, is_down=False)},
    ],
)
def test_barrier_case_the_pages_do_not_settle_raises(dict_change: dict[str, object]) -> None:
    """The documents disagree or say nothing.

    Parameters
    ----------
    dict_change : dict[str, object]
        The case.
    """
    with pytest.raises(UncoveredPositionError, match="not covered"):
        _values(**dict_change)


@pytest.mark.parametrize(("is_call", "float_limit"), [(True, 110.0), (False, 80.0)])
def test_limit_knock_in_plus_limit_knock_out_is_the_limit_option(
    *, is_call: bool, float_limit: float
) -> None:
    """Formulas 3.5 b, d and e, with no rebate.

    Parameters
    ----------
    is_call : bool
        Call.
    float_limit : float
        Limit barrier.
    """
    dict_common = {"is_call": is_call, "limit_barrier": float_limit, "spot": _path(100, 99, 98)}
    arr_sum = np.add(
        _values(knock_in=_knock(90.0), **dict_common),
        _values(knock_out=_knock(90.0), **dict_common),
    )
    assert arr_sum.tolist() == pytest.approx(_values(**dict_common), abs=1e-9)


def test_fixed_leg_with_a_base_date_ahead_compounds_from_it() -> None:
    """Formula 121, p. 46: the exponent is T - T0."""
    arr_values = prefixed_leg_values(
        rate=_path(1.1, 1.2),
        value=1000.0,
        contract_rate=0.12,
        rate_business_days=_left(504, columns=2),
        days_to_base=126,
    )
    float_growth = 1.12 ** (378 / 252)
    assert arr_values[0].tolist() == pytest.approx(
        [1000 * float_growth / 1.1, 1000 * float_growth / 1.2]
    )


def test_floating_leg_with_a_base_date_ahead_projects_from_it() -> None:
    """Formula 122, p. 46-47: at 100% it is V0 x R / i_t0, whatever the index did."""
    arr_values = rate_leg_values(
        rate=_path(1.3, 1.4),
        index=_path(100, 150),
        value=1000.0,
        contract_rate=0.02,
        percentage=1.0,
        rate_business_days=_left(504, columns=2),
        base=BaseAhead(days=126, rate=_path(1.05, 1.06)),
    )
    float_growth = 1.02 ** (378 / 252)
    assert arr_values[0].tolist() == pytest.approx(
        [1000 * float_growth / 1.05, 1000 * float_growth / 1.06]
    )


@pytest.mark.parametrize(
    ("int_base", "arr_base_rate", "type_error", "str_match"),
    [
        (1, _path(1, 1), UncoveredPositionError, "inside the closeout"),
        (-1, _path(1, 1), ValueError, "otc:"),
        (0, _path(1, 1), ValueError, "otc:"),
        (504, _path(1, 1), ValueError, "otc:"),
    ],
)
def test_interest_rate_leg_with_a_wrong_base_date_raises(
    *,
    int_base: int,
    arr_base_rate: NDArray[np.float64],
    type_error: type[Exception],
    str_match: str,
) -> None:
    """A base date inside the closeout, not ahead, or after maturity.

    Parameters
    ----------
    int_base : int
        Days to the base date.
    arr_base_rate : NDArray[np.float64]
        Factor to the base date.
    type_error : type[Exception]
        Expected error.
    str_match : str
        Part of its message.
    """
    with pytest.raises(type_error, match=str_match):
        rate_leg_values(
            rate=_path(1, 1),
            index=_path(1, 1),
            value=1.0,
            contract_rate=0.0,
            percentage=1.0,
            rate_business_days=_left(504, columns=2),
            base=BaseAhead(days=int_base, rate=arr_base_rate),
        )


def _barrier_option(*, int_breach: int, **dict_change: object) -> FlexOption:
    """Return a call over D+0 to D+10, whose spot is 130 from day ``int_breach`` on.

    Parameters
    ----------
    int_breach : int
        First day above 120; ``11`` for never.
    **dict_change : object
        Fields to replace.

    Returns
    -------
    FlexOption
        The option.
    """
    dict_fields: dict[str, object] = {
        "spot": _path(*(130 if day >= int_breach else 100 for day in range(11))),
        "rate": _path(*[0.11] * 11),
        "carry": _path(*[0.04] * 11),
        "volatility": _path(*[0.3] * 11),
        "notional": 1.0,
        "rebate": 3.0,
    }
    return _option(**{**dict_fields, **dict_change})


@pytest.mark.parametrize(
    ("int_breach", "int_maturity", "str_barrier", "int_column", "float_value"),
    [
        (6, 126, "knock_out", 7, 3.0),
        (5, 126, "knock_out", 6, 3.0),
        (10, 126, "knock_out", 10, 3.0),
        (11, 4, "knock_in", 5, 3.0),
        (11, 5, "knock_in", 6, 3.0),
        (2, 7, "knock_in", 8, 35.0),
        (2, 4, "knock_in", 5, 35.0),
        (6, 4, "knock_out", 5, 5.0),
    ],
)
def test_flexible_option_flow_of_each_way_out(
    *, int_breach: int, int_maturity: int, str_barrier: str, int_column: int, float_value: float
) -> None:
    """Figures 7.12 to 7.17, p. 260-262: knock-out, or maturity with or without knock-in.

    Parameters
    ----------
    int_breach : int
        First day beyond the barrier.
    int_maturity : int
        Days to maturity.
    str_barrier : str
        Which barrier the option has, at 120.
    int_column : int
        Day of the only flow.
    float_value : float
        The rebate, or the intrinsic value of a call struck at 95.
    """
    cls_option = _barrier_option(
        int_breach=int_breach,
        days_to_maturity=int_maturity,
        **{str_barrier: _knock(120.0, is_down=False)},
    )
    arr_flows = flexible_option_flows(
        181, cls_option=cls_option, minimum_closeout_day=10, settlement_days=0
    )
    assert arr_flows[0].tolist() == pytest.approx(
        [float_value * (day == int_column) for day in range(1, 11)]
    )


@pytest.mark.parametrize("int_breach", [5, 6])
def test_knock_out_closes_only_up_to_the_transfer_day(*, int_breach: int) -> None:
    """A knock-out after the transfer on D+5, paid a day later, no longer matters.

    Parameters
    ----------
    int_breach : int
        First day beyond the barrier.
    """
    cls_option = _barrier_option(int_breach=int_breach, knock_out=_knock(120.0, is_down=False))
    arr_flows = flexible_option_flows(
        181, cls_option=cls_option, minimum_closeout_day=5, settlement_days=1
    )
    float_value = flexible_option_values(181, cls_option=cls_option)[0, 5]
    assert arr_flows[0].tolist() == pytest.approx(
        [float_value * (day == 6) for day in range(1, 11)]
    )


def test_each_scenario_has_its_own_knock_out_day() -> None:
    """One scenario breaches and is paid the rebate; the other is transferred."""
    cls_one = _barrier_option(int_breach=3)
    cls_never = _barrier_option(int_breach=11)
    cls_option = _barrier_option(
        int_breach=11,
        knock_out=_knock(120.0, is_down=False),
        **{
            str_name: np.vstack([getattr(cls_one, str_name), getattr(cls_never, str_name)])
            for str_name in ("spot", "rate", "carry", "volatility")
        },
    )
    arr_flows = flexible_option_flows(
        181, cls_option=cls_option, minimum_closeout_day=10, settlement_days=0
    )
    assert [np.flatnonzero(arr_row).tolist() for arr_row in arr_flows] == [[3], [9]]


_STOCK = Asset(
    symbol="PETR4",
    risk_factor="petr4",
    settlement_days=2,
    daily_liquidity_limit=Decimal(1000000),
    independent=False,
    independent_set=None,
)
_TRADE = SpotTrade(asset=_STOCK, quantity=100, settled=False, settlement_day=2, price=Decimal(10))
_SCENARIOS = Scenarios({"petr4": np.full((1, 11), 10.0)})


@pytest.mark.parametrize(
    "fn_calculate",
    [
        lambda cls_otc: calculate_risk([cls_otc], scenarios=_SCENARIOS),
        lambda cls_otc: calculate_risk(
            [], asset_positions=[_TRADE, cls_otc], scenarios=_SCENARIOS
        ),
        lambda cls_otc: calculate_balance([cls_otc], scenarios=_SCENARIOS, collateral=Decimal(0)),
        lambda cls_otc: calculate_participant_risk(
            {"a": [_TRADE, cls_otc]}, scenarios=_SCENARIOS, defaulting_customers=2
        ),
        lambda cls_otc: calculate_theoretical_margin([cls_otc], unit_margins=[], holding_day=0),
    ],
)
def test_no_margin_counts_a_contract_as_zero(fn_calculate: Callable[[object], object]) -> None:
    """No calculation takes over-the-counter contracts yet, so each one refuses them.

    Parameters
    ----------
    fn_calculate : Callable[[object], object]
        A calculation, given a flexible option.
    """
    cls_otc = _option()
    with pytest.raises((TypeError, AttributeError, UncoveredPositionError)):
        fn_calculate(cls_otc)


@pytest.mark.parametrize(
    "fn_price",
    [
        lambda days: flexible_option_values(181, cls_option=_option(rate_business_days=days)),
        lambda days: flexible_option_values(
            181, cls_option=_option(rate_business_days=days, knock_out=_knock(80.0))
        ),
        lambda days: prefixed_leg_values(
            rate=_path(1.1, 1.1),
            value=1000.0,
            contract_rate=0.12,
            rate_business_days=days,
        ),
        lambda days: rate_leg_values(
            rate=_path(1.1, 1.1),
            index=_path(100, 101),
            value=1000.0,
            contract_rate=0.12,
            percentage=1.0,
            rate_business_days=days,
        ),
    ],
)
def test_term_of_the_rate_can_differ_from_the_sessions(
    fn_price: Callable[[tuple[int, int]], NDArray[np.float64]],
) -> None:
    """Two more days of saque than sessions, as around a holiday of the exchange only.

    Parameters
    ----------
    fn_price : Callable[[tuple[int, int]], NDArray[np.float64]]
        A price, given the days of saque left on D+0 and D+1.
    """
    assert fn_price((128, 127))[0, 0] != pytest.approx(fn_price((126, 125))[0, 0], rel=1e-9)


def test_term_of_the_rate_prices_the_option() -> None:
    """The exponent is in days of saque: 128 of them price as a maturity 128 away."""
    arr_values = flexible_option_values(181, cls_option=_option(rate_business_days=(128, 127)))
    arr_same = flexible_option_values(181, cls_option=_option(days_to_maturity=128))
    assert arr_values.tolist() == arr_same.tolist()


def test_factor_is_one_only_once_no_day_of_saque_is_left() -> None:
    """A forward still discounts on the column where the sessions run out."""
    arr_values = fx_forward_values(
        spot=_path(5, 6),
        rate=_path(1.2, 1.2),
        carry=_path(1.1, 1.1),
        notional=1000.0,
        start_price=5.5,
        rate_business_days=(2, 1),
    )
    assert arr_values[0, 1] == pytest.approx(1000 * (6 / 1.1 - 5.5 / 1.2))


def test_leg_on_business_days_can_elapse_more_days_than_sessions() -> None:
    """On a base of 252 the elapsed days are days of saque, not columns."""
    cls_leg = _leg(contract_rate=0.1, elapsed_days=(0, 2, 3), days_to_maturity=504)
    arr_values = index_leg_values(
        cls_leg=cls_leg, index=np.ones_like(cls_leg.carry), day_base=252, is_linear=False
    )
    assert np.isfinite(arr_values).all()


@pytest.mark.parametrize(
    "dict_change",
    [
        {"rate_business_days": (126,)},
        {"rate_business_days": (125, 126)},
        {"rate_business_days": (0, 0)},
        {"rate_business_days": (1, -1)},
        {"volatility": _path(0.3, 0.3, 0.3)},
    ],
)
def test_option_with_misaligned_days_raises(dict_change: dict[str, object]) -> None:
    """Days or a volatility that do not match the columns must not be priced.

    Parameters
    ----------
    dict_change : dict[str, object]
        The wrong input.
    """
    with pytest.raises(ValueError, match="otc:"):
        flexible_option_values(181, cls_option=_option(**dict_change))


def test_days_of_saque_cannot_be_left_out() -> None:
    """The count of sessions must never stand in for it without the caller saying so."""
    with pytest.raises(TypeError, match="rate_business_days"):
        prefixed_leg_values(rate=_path(1, 1), value=1.0, contract_rate=0.1)  # type: ignore[call-arg]


@pytest.mark.parametrize("is_option", [True, False])
def test_maturity_with_a_day_of_saque_left_raises(*, is_option: bool) -> None:
    """A maturity with no session: the value on the last session is not yet what is paid.

    Parameters
    ----------
    is_option : bool
        A flexible option.
    """
    with pytest.raises(UncoveredPositionError, match="no trading session"):
        transfer_flows(
            _path(*range(11)),
            days_to_maturity=4,
            rate_business_days=_left(5, columns=11),
            minimum_closeout_day=10,
            settlement_days=0,
            is_option=is_option,
        )


def test_knock_out_of_before_today_is_not_paid_again() -> None:
    """Its rebate was due by today, so the contract has nothing left to close."""
    cls_option = _barrier_option(
        int_breach=11, knock_out=_knock(120.0, is_down=False, was_breached=True)
    )
    with pytest.raises(UncoveredPositionError, match="before today"):
        flexible_option_flows(
            181, cls_option=cls_option, minimum_closeout_day=10, settlement_days=0
        )


@pytest.mark.parametrize("float_rate", [0.0, -5.0])
@pytest.mark.parametrize(("int_formula", "arr_spread"), [(184, None), (185, _path(0, 0))])
def test_exchange_rate_that_is_not_positive_raises(
    *, int_formula: int, arr_spread: NDArray[np.float64] | None, float_rate: float
) -> None:
    """It would erase the premium or reverse its sign.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    arr_spread : NDArray[np.float64] | None
        The spread formula 185 asks for.
    float_rate : float
        The wrong rate.
    """
    cls_option = _option(exchange_rate=_path(float_rate, float_rate), spread=arr_spread)
    with pytest.raises(ValueError, match="otc:"):
        flexible_option_values(int_formula, cls_option=cls_option)


@pytest.mark.parametrize(
    "dict_change",
    [
        {"spot": _path(-1, 1)},
        {"helper": _path(0, 1)},
        {"notional": -1.0},
        {"notional": float("nan")},
        {"start_price": float("inf")},
    ],
)
def test_forward_with_a_wrong_input_raises(dict_change: dict[str, object]) -> None:
    """A price, an exchange rate or a notional that cannot be one.

    Parameters
    ----------
    dict_change : dict[str, object]
        The wrong input.
    """
    dict_fields: dict[str, object] = {
        "spot": _path(1, 1),
        "rate": _path(1, 1),
        "helper": _path(1, 1),
        "notional": 1.0,
        "start_price": 1.0,
        "rate_business_days": (9, 8),
    }
    with pytest.raises(ValueError, match="otc:"):
        metal_forward_values(**{**dict_fields, **dict_change})  # type: ignore[arg-type]


def test_knocked_out_option_needs_no_session_at_maturity() -> None:
    """The rebate is defined, so the missing payoff of the maturity is never read."""
    cls_option = _barrier_option(
        int_breach=3,
        days_to_maturity=7,
        knock_out=_knock(120.0, is_down=False),
        rate_business_days=tuple(max(8 - column, 0) for column in range(11)),
    )
    arr_flows = flexible_option_flows(
        181, cls_option=cls_option, minimum_closeout_day=10, settlement_days=0
    )
    assert np.flatnonzero(arr_flows[0]).tolist() == [3]


def _composed(
    *, spot: float, start_price: float, is_inverse: bool, carry: float = 1.0, spread: float = 1.0
) -> float:
    """Return one contract of 1000 in the helper currency, at a helper rate of 5, on D+0.

    Parameters
    ----------
    spot : float
        The exchange rate.
    start_price : float
        The agreed one.
    is_inverse : bool
        Formula 154.
    carry : float
        Carry factor.
    spread : float
        Spread factor.

    Returns
    -------
    float
        Reais.
    """
    arr_values = composed_forward_values(
        spot=_path(spot, spot),
        helper=_path(5, 5),
        carry=_path(carry, carry),
        spread=_path(spread, spread),
        notional=1000.0,
        start_price=start_price,
        rate_business_days=(126, 125),
        is_inverse=is_inverse,
    )
    return float(arr_values[0, 0])


@pytest.mark.parametrize(("is_inverse", "start_price"), [(False, 1.10 / 1.02), (True, 150 * 1.02)])
def test_composed_forward_is_worth_zero_at_covered_parity(
    *, is_inverse: bool, start_price: float
) -> None:
    """The fair price is S / s when direct, and S x s when inverse.

    Parameters
    ----------
    is_inverse : bool
        Formula 154.
    start_price : float
        The fair price.
    """
    float_spot = 150.0 if is_inverse else 1.10
    float_value = _composed(
        spot=float_spot, start_price=start_price, is_inverse=is_inverse, carry=1.03, spread=1.02
    )
    assert float_value == pytest.approx(0, abs=1e-9)


def test_composed_relations_are_one_position_quoted_two_ways() -> None:
    """Formulas 3.4 c and d, p. 54: 154 at 1/S and 1/K is 153 at S and K."""
    float_direct = _composed(
        spot=1.10, start_price=1.08, is_inverse=False, carry=1.02, spread=0.99
    )
    float_inverse = _composed(
        spot=1 / 1.10, start_price=1 / 1.08, is_inverse=True, carry=1.02, spread=0.99
    )
    assert float_inverse == pytest.approx(float_direct)


@pytest.mark.parametrize(("is_inverse", "float_value"), [(False, -500.0), (True, 5000 / 11)])
def test_composed_forward_sign_when_the_rate_rises(
    *, is_inverse: bool, float_value: float
) -> None:
    """A rate 10% up: 153 loses, as the foreign currency gained, and 154 gains.

    Parameters
    ----------
    is_inverse : bool
        Formula 154.
    float_value : float
        H x N x (1 - 1.1), or H x N x (1 - 1 / 1.1).
    """
    assert _composed(spot=1.1, start_price=1.0, is_inverse=is_inverse) == pytest.approx(
        float_value
    )


def test_composed_forward_is_the_helper_leg_less_the_composed_swap_leg() -> None:
    """Page 54 against p. 45 and 51: H x N / c less the leg 125 of H x N."""
    cls_leg = _leg(
        value=5000.0,
        start_level=1.08,
        days_to_base=1,
        carry=_path(1.02, 1.02, 1.02),
    )
    arr_ones = np.ones_like(cls_leg.carry)
    with_spread = fx_leg_values(
        cls_leg=replace(cls_leg, days_to_base=0),
        spot=_path(1.10, 1.10, 1.10),
        helper=arr_ones,
        spread=_path(0.99, 0.99, 0.99),
        base_spread=arr_ones,
        is_inverse=False,
    )
    float_foreign = float(with_spread[0, 0]) * 1.10 / 1.08
    float_value = _composed(spot=1.10, start_price=1.08, is_inverse=False, carry=1.02, spread=0.99)
    assert float_value == pytest.approx(5000 / 1.02 - float_foreign)


def test_composed_forward_with_no_agreed_price_raises() -> None:
    """The document puts 1e-7 in its place, which would invent a price."""
    with pytest.raises(ValueError, match="otc:"):
        _composed(spot=1.1, start_price=0.0, is_inverse=False)


@pytest.mark.parametrize("str_field", ["exchange_rate", "spread"])
@pytest.mark.parametrize("int_formula", [181, 182, 183, 184, 185])
def test_flexible_formula_takes_exactly_its_optional_factors(
    *, int_formula: int, str_field: str
) -> None:
    """One the formula lacks is not ignored, and one it needs is not left out.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    str_field : str
        The factor added when the formula lacks it, and removed when it needs it.
    """
    dict_terms = {
        "exchange_rate": _path(5, 5) if int_formula in {184, 185} else None,
        "spread": _path(0.01, 0.01) if int_formula == 185 else None,
    }
    dict_terms[str_field] = _path(1, 1) if dict_terms[str_field] is None else None
    with pytest.raises(ValueError, match="goes with formula"):
        flexible_option_values(int_formula, cls_option=_option(**dict_terms))


@pytest.mark.parametrize(
    "fn_price",
    [
        lambda: prefixed_leg_values(
            rate=_path(1, np.inf),
            value=1.0,
            contract_rate=0.1,
            rate_business_days=_left(9, columns=2),
        ),
        lambda: rate_leg_values(
            rate=_path(1, np.inf),
            index=_path(1, 1),
            value=1.0,
            contract_rate=0.0,
            percentage=1.0,
            rate_business_days=_left(9, columns=2),
        ),
        lambda: index_leg_values(
            cls_leg=_leg(base_rate=_path(1, np.inf, 1)),
            index=_path(1, 1, 1),
            day_base=360,
            is_linear=True,
        ),
        lambda: fx_leg_values(
            cls_leg=_leg(),
            spot=_path(1, 1, 1),
            helper=_path(1, 1, 1),
            spread=_path(1, np.inf, 1),
            base_spread=_path(1, 1, 1),
            is_inverse=False,
        ),
        lambda: prefixed_leg_values(
            rate=_path(1, 1), value=1.0, contract_rate=0.1, rate_business_days=(9,)
        ),
        lambda: rate_leg_values(
            rate=_path(1, 1),
            index=_path(1, 1),
            value=1.0,
            contract_rate=0.0,
            percentage=1.0,
            rate_business_days=(9, 8, 7),
        ),
        lambda: fx_leg_values(
            cls_leg=_leg(elapsed_days=(0, 1)),
            spot=_path(1, 1, 1),
            helper=_path(1, 1, 1),
            spread=_path(1, 1, 1),
            base_spread=_path(1, 1, 1),
            is_inverse=False,
        ),
    ],
)
def test_each_leg_kind_refuses_an_infinite_rate_and_days_of_another_shape(
    fn_price: Callable[[], object],
) -> None:
    """Review of #60: no leg prices from a rate or a day count that does not fit.

    Parameters
    ----------
    fn_price : Callable[[], object]
        A call with one broken input.
    """
    with pytest.raises(ValueError, match="otc:"):
        fn_price()
