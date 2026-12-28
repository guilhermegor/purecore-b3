"""Over-the-counter prices and closeout, against identities and the manual's figures."""

from collections.abc import Callable
import math

import numpy as np
from numpy.typing import NDArray
import pytest

from purecore_b3 import UncoveredPositionError
from purecore_b3._internal.closeout.otc import (
    FlexOption,
    flexible_option_values,
    fx_forward_values,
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
