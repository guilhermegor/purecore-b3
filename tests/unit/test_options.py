"""Option premiums and the minimum margin of short options.

The premiums in the parity tests are B3's reference premiums of 2026-12-23; the discount factor
to 2027-04-01 and the spot prices are the ones those premiums imply.
"""

from __future__ import annotations

from dataclasses import replace
from functools import partial, reduce
import math

import numpy as np
from numpy.typing import NDArray
import pytest

from purecore_b3._internal.closeout import options
from purecore_b3.errors import UncoveredPositionError


_FLOAT_DISCOUNT = 0.967010
_FLOAT_DOLLAR = 5561.54
_FLOAT_IDI = 549176.80
_FLOAT_DI1_APRIL = 96701.03
_FLOAT_DI1_JANUARY = 99695.73


def _array(float_value: float) -> NDArray[np.float64]:
    return np.array([float_value], dtype=np.float64)


def _terms(**kwargs: object) -> options.OptionTerms:
    dict_terms = {
        "spot": _array(100.0),
        "strike": 100.0,
        "rate": _array(0.12),
        "carry": _array(0.04),
        "volatility": _array(0.3),
        "business_days": 126,
        "is_call": True,
        "multiplier": 1.0,
    }
    return options.OptionTerms(**{**dict_terms, **kwargs})


def _premium(int_formula: int, **kwargs: object) -> float:
    return float(options.option_premiums(int_formula, cls_terms=_terms(**kwargs))[0])


def _parity(int_formula: int, **kwargs: object) -> float:
    return _premium(int_formula, is_call=True, **kwargs) - _premium(
        int_formula, is_call=False, **kwargs
    )


def _di_premium(float_rate: float, *, is_call: bool, **kwargs: object) -> float:
    dict_terms = {
        "long_future": _array(_FLOAT_DI1_APRIL),
        "short_future": _array(_FLOAT_DI1_JANUARY),
        "strike_rate": float_rate,
        "volatility": _array(0.1),
        "notional": 100000.0,
        "calendar_days": (12, 99),
        "business_days": (6, 66),
        "is_call": is_call,
    }
    return float(options.di_option_premiums(**{**dict_terms, **kwargs})[0])


def _step_back(
    tuple_nodes: tuple[NDArray[np.float64], NDArray[np.float64]],
    _: int,
    *,
    float_up: float,
    float_discount: float,
    float_probability: float,
    float_sign: float,
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """One step of the tree, from the leaves towards today; the strike is 100."""
    arr_spot, arr_value = tuple_nodes
    arr_spot = arr_spot[1:] * float_up
    arr_kept = float_discount * (
        float_probability * arr_value[:-1] + (1 - float_probability) * arr_value[1:]
    )
    return arr_spot, np.maximum(arr_kept, float_sign * (arr_spot - 100))


def _tree_premium(*, spot: float, rate: float, carry: float, is_call: bool) -> float:
    """American option by a binomial tree of 2,000 steps, half a year, volatility 30%."""
    float_step = 0.5 / 2000
    float_up = math.exp(0.3 * math.sqrt(float_step))
    float_probability = (math.exp((rate - carry) * float_step) - 1 / float_up) / (
        float_up - 1 / float_up
    )
    float_sign = 1.0 if is_call else -1.0
    arr_leaves = spot * float_up ** (np.arange(2000, -1, -1) * 2.0 - 2000)

    fn_step = partial(
        _step_back,
        float_up=float_up,
        float_discount=math.exp(-rate * float_step),
        float_probability=float_probability,
        float_sign=float_sign,
    )
    tuple_leaves = (arr_leaves, np.maximum(float_sign * (arr_leaves - 100), 0))
    return float(reduce(fn_step, range(2000), tuple_leaves)[1][0])


def _leg(float_strike: float, *, int_quantity: int, **kwargs: object) -> options.OptionLeg:
    dict_leg = {
        "strike": float_strike,
        "is_call": True,
        "quantity": int_quantity,
        "multiplier": 1.0,
        "scenario_premium": 1.0,
        "market_premium": 0.5,
    }
    return options.OptionLeg(**{**dict_leg, **kwargs})


def _minimum(*legs: options.OptionLeg, **kwargs: float) -> dict[bool, float]:
    return options.minimum_margin_values(legs, cls_underlying=replace(_CLS_UNDERLYING, **kwargs))


@pytest.mark.parametrize(
    ("strike", "call", "put"),
    [(4600.0, 1113.337, 0.043), (5500.0, 302.758, 59.774), (6500.0, 21.645, 745.671)],
)
def test_dollar_parity_matches_b3_premiums(*, strike: float, call: float, put: float) -> None:
    """Formula 60 discounts as B3 does."""
    float_rate = -math.log(_FLOAT_DISCOUNT) / 0.25
    float_got = _parity(
        60,
        spot=_array(_FLOAT_DOLLAR),
        strike=strike,
        rate=_array(float_rate),
        carry=_array(0.0),
        business_days=63,
    )
    assert float_got == pytest.approx(call - put, abs=0.01)


@pytest.mark.parametrize(
    ("strike", "call", "put"), [(564700.0, 3106.12, 0.01), (570700.0, 7.74, 2703.68)]
)
def test_idi_parity_matches_b3_premiums(*, strike: float, call: float, put: float) -> None:
    """Formula 61 has no carry."""
    float_rate = -math.log(_FLOAT_DISCOUNT) / 0.25
    float_got = _parity(
        61, spot=_array(_FLOAT_IDI), strike=strike, rate=_array(float_rate), business_days=63
    )
    assert float_got == pytest.approx(call - put, abs=0.5)


@pytest.mark.parametrize(
    ("rate", "call", "put"), [(0.10, 757.79, 0.01), (0.1375, 18.50, 35.48), (0.175, 0.01, 760.77)]
)
def test_di_parity_matches_b3_premiums(*, rate: float, call: float, put: float) -> None:
    """Formula 63 is a call on the rate, on B3's DI1 unit prices."""
    float_got = _di_premium(rate, is_call=True) - _di_premium(rate, is_call=False)
    assert float_got == pytest.approx(call - put, abs=2.0)


def test_di_option_on_maturity_day_is_intrinsic() -> None:
    """The strike unit price is the face value discounted by the strike rate."""
    float_got = _di_premium(0.10, is_call=True, business_days=(0, 60))
    assert float_got == pytest.approx(100000 / 1.1 ** (60 / 252) - _FLOAT_DI1_APRIL)


def test_normal_distribution_matches_the_error_function() -> None:
    """B3's printed algorithm."""
    arr_points = np.linspace(-40, 40, 4001)
    arr_want = np.array([0.5 * math.erfc(-x / math.sqrt(2)) for x in arr_points])
    np.testing.assert_allclose(options._normal_cdf(arr_points), arr_want, rtol=0, atol=1e-14)


@pytest.mark.parametrize("rho", [0.786, -0.786])
def test_bivariate_distribution_at_the_origin(rho: float) -> None:
    """Known value: a quarter plus the arc sine over two pi."""
    arr_got = options._bivariate_cdf(_array(0.0), arr_b=_array(0.0), float_rho=rho)
    assert arr_got[0] == pytest.approx(0.25 + math.asin(rho) / (2 * math.pi), abs=1e-12)


@pytest.mark.parametrize("formula_id", [60, 61, 62, 64, 65, 69, 70])
def test_maturity_day_is_intrinsic(formula_id: int) -> None:
    """With no days left the premium is the intrinsic value."""
    float_got = _premium(
        formula_id,
        strike=90.0,
        business_days=0,
        spread=_array(1.0),
        exchange_rate=_array(1.0),
    )
    assert float_got == pytest.approx(10.0)


def test_zero_volatility_gives_the_discounted_forward() -> None:
    """The floor of 1e-7 makes the option certain."""
    float_got = _premium(60, volatility=_array(0.0), strike=90.0)
    assert float_got == pytest.approx(100 * math.exp(-0.02) - 90 * math.exp(-0.06))


def test_unit_scales_the_spot_price() -> None:
    """Formula 60 prices ``S × N``."""
    float_got = _premium(60, spot=_array(10.0), trading_unit=10.0)
    assert float_got == pytest.approx(_premium(60))


def test_spread_scales_the_spot_price() -> None:
    """Formula 70 prices ``S × I``."""
    float_got = _premium(70, spot=_array(50.0), spread=_array(2.0))
    assert float_got == pytest.approx(_premium(61))


def test_exchange_rate_and_multiplier_scale_the_premium() -> None:
    """Formula 69 is formula 65 in foreign currency."""
    float_got = _premium(69, exchange_rate=_array(5.0), multiplier=10.0)
    assert float_got == pytest.approx(50 * _premium(65))


def test_black_formula_takes_the_rate_as_carry() -> None:
    """Formula 62 has no drift."""
    assert _premium(62) == pytest.approx(_premium(60, carry=_array(0.12)))


def test_future_style_option_is_not_discounted() -> None:
    """Formula 67 passes a zero rate and ``c - i`` as carry."""
    float_got = _parity(67, strike=90.0)
    assert float_got == pytest.approx(100 * math.exp(0.08 * 0.5) - 90)


@pytest.mark.parametrize("spot", [80.0, 100.0, 120.0])
@pytest.mark.parametrize("is_call", [True, False])
def test_american_premium_is_close_to_a_tree(*, spot: float, is_call: bool) -> None:
    """Formula 64 against an independent method."""
    float_got = _premium(64, spot=_array(spot), carry=_array(0.08), is_call=is_call)
    float_want = _tree_premium(spot=spot, rate=0.12, carry=0.08, is_call=is_call)
    assert float_got == pytest.approx(float_want, abs=0.15)


def test_american_call_without_carry_is_european() -> None:
    """With ``c <= 0`` early exercise is worth nothing."""
    float_got = _premium(64, carry=_array(-0.01))
    assert float_got == pytest.approx(_premium(60, carry=_array(-0.01)))


def test_american_call_deep_in_the_money_is_exercised() -> None:
    """Above the trigger price the premium is the intrinsic value."""
    assert _premium(64, spot=_array(400.0), carry=_array(0.2)) == pytest.approx(300.0)


def test_american_premium_outside_its_bounds_raises() -> None:
    """A volatility of 2,000% breaks the approximation."""
    with pytest.raises(UncoveredPositionError, match="no reliable value"):
        _premium(64, volatility=_array(20.0))


def test_unknown_formula_raises() -> None:
    """Formula 68 is not covered."""
    with pytest.raises(UncoveredPositionError, match="formula 68"):
        _premium(68)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"spot": _array(0.0)},
        {"spot": _array(np.nan)},
        {"spot": np.ma.masked_array([100.0], mask=[True])},
        {"strike": -1.0},
        {"strike": math.nan},
        {"rate": _array(np.inf)},
        {"volatility": _array(np.nan)},
        {"business_days": -1},
        {"multiplier": 0.0},
        {"trading_unit": 2.0},
    ],
)
def test_bad_terms_raise(kwargs: dict[str, object]) -> None:
    """A missing or impossible value never becomes a premium."""
    with pytest.raises(ValueError, match="must|cannot|needs"):
        _premium(61, **kwargs)


@pytest.mark.parametrize("formula_id", [69, 70])
def test_missing_extra_factor_raises(formula_id: int) -> None:
    """Formulas 69 and 70 need one more factor."""
    with pytest.raises(ValueError, match="needs"):
        _premium(formula_id)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"business_days": (6, 6)},
        {"calendar_days": (0, 99)},
        {"strike_rate": -0.01},
        {"notional": 0.0},
        {"long_future": _array(0.0)},
        {"short_future": _array(90000.0)},
        {"volatility": _array(np.nan)},
    ],
)
def test_bad_di_terms_raise(kwargs: dict[str, object]) -> None:
    """A future that does not mature after the option, or a rate without a logarithm."""
    with pytest.raises(ValueError, match="must|cannot|needs"):
        _di_premium(kwargs.pop("strike_rate", 0.1), is_call=True, **kwargs)


_CLS_UNDERLYING = options.Underlying(
    price=100.0, neutral_price=100.0, envelope_down=-0.1, envelope_up=0.1, minimum_delta=0.1
)


def test_short_far_call_pays_the_minimum_premium() -> None:
    """``100 × 0.1 × 0.1 + 0.5`` per contract instead of the scenario premium of 1."""
    assert _minimum(_leg(130.0, int_quantity=-10)) == {True: pytest.approx(-15.0)}


def test_short_far_put_pays_the_minimum_premium() -> None:
    """The put side uses the lower envelope."""
    assert _minimum(_leg(80.0, int_quantity=-10, is_call=False)) == {False: pytest.approx(-15.0)}


def test_minimum_margin_uses_the_multiplier() -> None:
    """The floor is per unit of the underlying, the premiums are per contract."""
    dict_got = _minimum(
        _leg(130.0, int_quantity=-10, multiplier=50.0, scenario_premium=50.0, market_premium=25.0)
    )
    assert dict_got == {True: pytest.approx(-750.0)}


def test_scenario_premium_above_the_minimum_stays() -> None:
    """The rule never lowers a short position."""
    assert _minimum(_leg(130.0, int_quantity=-10, scenario_premium=3.0)) == {
        True: pytest.approx(-30.0)
    }


def test_minimum_margin_stops_at_the_worst_payoff() -> None:
    """``M*`` cannot lose more than the payoff does."""
    assert _minimum(_leg(130.0, int_quantity=-10, market_premium=20.0)) == {
        True: pytest.approx(-130.0)
    }


def test_disregarded_long_call_covers_the_short_beyond_it() -> None:
    """Four of the ten short contracts keep the scenario premium."""
    assert _minimum(_leg(120.0, int_quantity=4), _leg(130.0, int_quantity=-10)) == {
        True: pytest.approx(-13.0)
    }


def test_long_call_within_the_limit_lowers_the_net_short_quantity() -> None:
    """Six of the ten are net short, and the far put makes the payoff negative."""
    dict_got = _minimum(
        _leg(105.0, int_quantity=4),
        _leg(130.0, int_quantity=-10),
        _leg(80.0, int_quantity=-30, is_call=False, scenario_premium=2.0),
    )
    assert dict_got[True] == pytest.approx(-13.0)


@pytest.mark.parametrize(
    "legs",
    [
        (),
        (_leg(105.0, int_quantity=-10),),
        (_leg(130.0, int_quantity=10),),
        (_leg(105.0, int_quantity=4), _leg(130.0, int_quantity=-10)),
        (_leg(130.0, int_quantity=-10), _leg(105.0, int_quantity=10)),
        (
            _leg(95.0, int_quantity=5),
            _leg(130.0, int_quantity=-10),
            _leg(140.0, int_quantity=20),
        ),
        (_leg(130.0, int_quantity=-1), _leg(105.0, int_quantity=-10, is_call=False)),
    ],
    ids=[
        "empty",
        "near_the_money",
        "only_long",
        "no_loss",
        "no_net_short",
        "no_negative_payoff",
        "worst_price_within_the_limits",
    ],
)
def test_set_the_rule_disregards(legs: tuple[options.OptionLeg, ...]) -> None:
    """Nothing to replace."""
    assert _minimum(*legs) == {}


@pytest.mark.parametrize(
    ("is_call", "strikes"),
    [(True, (60.0, 125.0, 130.0)), (False, (140.0, 75.0, 70.0))],
    ids=["call", "put"],
)
def test_net_short_share_applies_to_what_is_left_of_each_short(
    *, is_call: bool, strikes: tuple[float, float, float]
) -> None:
    """The long covers the far short; only the near one is net short, and all of it."""
    float_near, float_long, float_far = strikes
    dict_got = _minimum(
        _leg(
            float_near,
            int_quantity=-3,
            is_call=is_call,
            scenario_premium=0.13479,
            market_premium=0.95204,
        ),
        _leg(
            float_long,
            int_quantity=3,
            is_call=is_call,
            scenario_premium=1.39752,
            market_premium=0.61174,
        ),
        _leg(
            float_far,
            int_quantity=-1,
            is_call=is_call,
            scenario_premium=2.96104,
            market_premium=0.24974,
        ),
        envelope_down=-0.15,
        envelope_up=0.15,
        minimum_delta=0.05,
    )
    assert dict_got == {is_call: pytest.approx(-(3 * (0.75 + 0.95204) + 2.96104))}


def test_covering_choice_the_document_does_not_state_raises() -> None:
    """Five long contracts, two short positions beyond them that the rule values differently."""
    with pytest.raises(UncoveredPositionError, match="not stated"):
        _minimum(
            _leg(120.0, int_quantity=5),
            _leg(130.0, int_quantity=-10),
            _leg(140.0, int_quantity=-10, market_premium=2.0),
        )


def test_covering_choice_among_overlapping_longs_raises() -> None:
    """The farther long reaches two shorts, and which one it removes changes the margin."""
    with pytest.raises(UncoveredPositionError, match="not stated"):
        _minimum(
            _leg(120.0, int_quantity=1),
            _leg(135.0, int_quantity=1),
            _leg(130.0, int_quantity=-1),
            _leg(140.0, int_quantity=-1),
            _leg(150.0, int_quantity=-2, market_premium=2.0),
        )


def test_covering_choice_with_the_same_margin_is_not_refused() -> None:
    """Both shorts gain the same from the rule, so the choice does not matter."""
    dict_got = _minimum(
        _leg(120.0, int_quantity=5),
        _leg(130.0, int_quantity=-10),
        _leg(140.0, int_quantity=-10),
    )
    assert dict_got == {True: pytest.approx(-27.5)}


def test_long_that_covers_every_short_beyond_it_is_not_a_choice() -> None:
    """All of both positions are removed, so the set is disregarded."""
    assert (
        _minimum(
            _leg(120.0, int_quantity=20),
            _leg(130.0, int_quantity=-10),
            _leg(140.0, int_quantity=-10),
        )
        == {}
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"price": math.nan},
        {"neutral_price": 0.0},
        {"envelope_down": math.nan},
        {"envelope_down": 0.05},
        {"envelope_up": math.inf},
        {"minimum_delta": -0.1},
    ],
)
def test_bad_underlying_raises(kwargs: dict[str, float]) -> None:
    """A wrong input must not turn the rule off."""
    with pytest.raises(ValueError, match="must|cannot|needs"):
        _minimum(_leg(130.0, int_quantity=-10), **kwargs)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"strike": math.nan},
        {"quantity": 0},
        {"multiplier": math.inf},
        {"scenario_premium": -1.0},
        {"market_premium": math.nan},
    ],
)
def test_bad_leg_raises(kwargs: dict[str, object]) -> None:
    """A wrong position must not turn the rule off."""
    with pytest.raises(ValueError, match="must|cannot|needs"):
        _minimum(replace(_leg(130.0, int_quantity=-10), **kwargs))


def test_long_and_short_of_different_multipliers_raise() -> None:
    """Contract counts of different sizes cannot cover each other."""
    with pytest.raises(UncoveredPositionError, match="multipliers"):
        _minimum(
            _leg(130.0, int_quantity=-10, multiplier=50.0),
            _leg(120.0, int_quantity=5, multiplier=10.0),
        )


def test_negative_american_approximation_raises() -> None:
    """It is within the 0.1% slack of the European value, and still is not a premium."""
    with pytest.raises(UncoveredPositionError, match="no reliable value"):
        _premium(
            64,
            spot=_array(60.5),
            strike=100.0,
            rate=_array(0.02),
            carry=_array(0.3),
            volatility=_array(0.05),
            business_days=63,
        )


def test_two_dimensional_terms_raise() -> None:
    """``(n, 1)`` against ``(n,)`` would broadcast to ``n × n``."""
    with pytest.raises(ValueError, match="spot"):
        _premium(61, spot=np.full((2, 1), 100.0))


@pytest.mark.parametrize("formula_id", [61, 64])
def test_zero_dimensional_terms_give_one_premium(formula_id: int) -> None:
    """One scenario can come as a scalar array."""
    arr_got = options.option_premiums(formula_id, cls_terms=_terms(spot=np.array(100.0)))
    assert arr_got.tolist() == [_premium(formula_id)]


def test_zero_dimensional_di_futures_give_one_premium() -> None:
    """One scenario can come as a scalar array."""
    arr_got = options.di_option_premiums(
        long_future=np.array(90000.0),
        short_future=np.array(95000.0),
        strike_rate=0.1,
        volatility=np.array(0.1),
        notional=100000.0,
        calendar_days=(30, 400),
        business_days=(21, 273),
        is_call=True,
    )
    assert arr_got.shape == (1,)


def test_long_options_of_different_multipliers_have_no_minimum() -> None:
    """With nothing short there is nothing to cover."""
    legs = (
        _leg(130.0, int_quantity=5, multiplier=50.0),
        _leg(120.0, int_quantity=5, multiplier=10.0),
        _leg(80.0, int_quantity=-10, is_call=False),
    )
    assert _minimum(*legs) == {False: pytest.approx(-15.0)}


def _maturity_di(**kwargs: object) -> NDArray[np.float64]:
    dict_terms = {
        "long_future": _array(90000.0),
        "short_future": _array(95000.0),
        "strike_rate": 0.1,
        "volatility": _array(0.1),
        "notional": 100000.0,
        "calendar_days": (0, 370),
        "business_days": (0, 252),
        "is_call": True,
    }
    return options.di_option_premiums(**{**dict_terms, **kwargs})


def test_maturity_day_gives_one_premium_per_scenario() -> None:
    """The volatility has three scenarios, and the spot is shared by them."""
    cls_terms = _terms(business_days=0, volatility=np.full(3, 0.3), spot=_array(120.0))
    assert options.option_premiums(61, cls_terms=cls_terms).tolist() == [20.0] * 3


def test_di_maturity_day_gives_one_premium_per_scenario() -> None:
    """The same for formula ``63``."""
    assert _maturity_di(volatility=np.full(3, 0.1)).shape == (3,)


def test_maturity_day_refuses_different_scenario_counts() -> None:
    """A term the maturity day does not use still has to match."""
    cls_terms = _terms(business_days=0, volatility=np.full(3, 0.3), spot=np.full(2, 100.0))
    with pytest.raises(ValueError, match="shape"):
        options.option_premiums(61, cls_terms=cls_terms)


def test_di_maturity_day_refuses_different_scenario_counts() -> None:
    """The same for formula ``63``."""
    with pytest.raises(ValueError, match="shape"):
        _maturity_di(volatility=np.full(3, 0.1), long_future=np.full(2, 90000.0))


def test_american_value_below_immediate_exercise_raises() -> None:
    """With a negative rate and no carry the European value is under ``S - K``."""
    with pytest.raises(UncoveredPositionError, match="no reliable value"):
        _premium(
            64,
            spot=_array(120.0),
            rate=_array(-0.1),
            carry=_array(0.0),
            volatility=_array(0.01),
            business_days=252,
        )
