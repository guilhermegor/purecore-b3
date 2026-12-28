"""Over-the-counter prices and closeout, against identities and the manual's figures."""

from collections.abc import Callable
import math

import numpy as np
from numpy.typing import NDArray
import pytest

from purecore_b3 import UncoveredPositionError
from purecore_b3._internal.closeout.otc import (
    FlexOption,
    SwapLeg,
    flexible_option_values,
    fx_forward_values,
    fx_leg_values,
    index_leg_values,
    metal_forward_values,
    prefixed_leg_values,
    rate_leg_values,
    transfer_flows,
)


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
        days_to_maturity=50,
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
        days_to_maturity=1,
    )
    assert arr_values.tolist()[0] == pytest.approx([1000 * (5 / 1.1 - 5.5 / 1.2), 500, 1500])


def test_swap_at_the_market_rate_is_worth_zero_at_the_start() -> None:
    """A fixed leg at the curve's own rate is worth the leg at 100% of the floating rate."""
    float_factor = 1.12 ** (504 / 252)
    arr_fixed = prefixed_leg_values(
        rate=_path(float_factor, float_factor),
        value=1e6,
        contract_rate=0.12,
        days_to_maturity=504,
    )
    arr_floating = rate_leg_values(
        rate=_path(float_factor, float_factor),
        index=_path(100, 100.05),
        value=1e6,
        contract_rate=0.0,
        percentage=1.0,
        days_to_maturity=504,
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
        days_to_maturity=100,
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
        days_to_maturity=3,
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
            days_to_maturity=9,
        ),
        lambda: prefixed_leg_values(
            rate=_path(1, np.nan), value=1.0, contract_rate=0.1, days_to_maturity=9
        ),
        lambda: fx_forward_values(
            spot=_path(1, 1),
            rate=_path(1, 1),
            carry=_path(1),
            notional=1.0,
            start_price=1.0,
            days_to_maturity=9,
        ),
        lambda: rate_leg_values(
            rate=_path(1, 1),
            index=np.ma.masked_invalid([[1.0, np.nan]]),
            value=1.0,
            contract_rate=0.0,
            percentage=1.0,
            days_to_maturity=9,
        ),
        lambda: rate_leg_values(
            rate=_path(1, 0.01),
            index=_path(1, 1),
            value=1.0,
            contract_rate=0.0,
            percentage=50.0,
            days_to_maturity=2,
        ),
        lambda: prefixed_leg_values(
            rate=_path(1, 1), value=1.0, contract_rate=0.1, days_to_maturity=0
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
    return FlexOption(**{**dict_fields, **dict_change})  # type: ignore[arg-type]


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
