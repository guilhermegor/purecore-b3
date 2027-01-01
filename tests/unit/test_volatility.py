"""The volatility read from a surface of B3.

The dollar surface and premiums are B3's of 2026-12-23, February 2027 maturity; the forward and
the discount factor are the ones put-call parity of those premiums implies.
"""

from __future__ import annotations

from dataclasses import replace
import math

import numpy as np
from numpy.typing import NDArray
import pytest

from purecore_b3._internal.closeout import options, volatility
from purecore_b3.errors import UncoveredPositionError


_ARR_DELTAS = np.array([0.01, 0.10, 0.25, 0.37, 0.50, 0.63, 0.75, 0.90, 0.99])
_CLS_DOLLAR = volatility.VolatilitySurface(
    deltas=_ARR_DELTAS,
    business_days=np.array([6.0, 26.0, 44.0]),
    volatilities=np.array(
        [
            [0.1804, 0.1439, 0.1280, 0.1212, 0.1162, 0.1129, 0.1110, 0.1118, 0.1236],
            [0.2117, 0.1701, 0.1522, 0.1443, 0.1382, 0.1337, 0.1304, 0.1278, 0.1323],
            [0.2159, 0.1739, 0.1560, 0.1481, 0.1421, 0.1374, 0.1340, 0.1308, 0.1333],
        ]
    ),
)
_FLOAT_FORWARD = 5612.75
_FLOAT_RATE = -math.log(0.986873) / (26 / 252)


def _terms(strike: float, **kwargs: object) -> volatility.DeltaTerms:
    dict_terms = {
        "spot": _FLOAT_FORWARD,
        "strike": strike,
        "rate": _FLOAT_RATE,
        "carry": 0.0,
        "years": 26 / 252,
    }
    return volatility.DeltaTerms(**{**dict_terms, **kwargs})


def _read(
    strike: float = 5600.0,
    *,
    business_days: int = 26,
    surface: volatility.VolatilitySurface = _CLS_DOLLAR,
    **kwargs: object,
) -> float:
    return volatility.implied_volatility(
        surface, cls_terms=_terms(strike, **kwargs), business_days=business_days
    )


def _flat(float_value: float) -> volatility.VolatilitySurface:
    return replace(_CLS_DOLLAR, volatilities=np.full((3, 9), float_value))


def _di_terms(**kwargs: object) -> volatility.DeltaTerms:
    dict_terms = {
        "long_future": 96701.03,
        "short_future": 99695.73,
        "strike_rate": 0.12,
        "rate": 0.128,
        "calendar_days": (12, 102),
        "business_days": (6, 68),
    }
    return volatility.di_delta_terms(**{**dict_terms, **kwargs})


def _random_surfaces(int_count: int) -> volatility.VolatilitySurface:
    cls_random = np.random.default_rng(3)
    arr_level = cls_random.uniform(0.05, 0.6, (int_count, 1, 1))
    arr_shape = cls_random.uniform(0.8, 1.6, (int_count, 3, 9))
    return replace(_CLS_DOLLAR, volatilities=arr_level * arr_shape)


def _one_scenario(int_row: int, *, arr_spot: NDArray[np.float64]) -> float:
    cls_surfaces = _random_surfaces(arr_spot.size)
    return _read(
        surface=replace(cls_surfaces, volatilities=cls_surfaces.volatilities[int_row]),
        spot=float(arr_spot[int_row]),
        business_days=30,
    )


def _read_all(surface: volatility.VolatilitySurface, **kwargs: object) -> NDArray[np.float64]:
    return volatility.implied_volatilities(
        surface, cls_terms=_terms(5600.0, **kwargs), business_days=26
    )


def _tie() -> NDArray[np.float64]:
    """Return a surface whose end value is halfway between two volatilities of the grid.

    The range is ``150 / 1024``, so the grid steps by exactly ``1 / 1024``, and a call far in
    the money reads the end value.
    """
    arr_row = np.full(9, 0.25 + 150 / 1024)
    arr_row[0], arr_row[-1] = 0.25, 0.25 + 10.5 / 1024
    return np.tile(arr_row, (3, 1))


def _array(float_value: float) -> NDArray[np.float64]:
    return np.array([float_value], dtype=np.float64)


def _premium(strike: float, *, is_call: bool) -> float:
    cls_terms = options.OptionTerms(
        spot=_array(_FLOAT_FORWARD),
        strike=strike,
        rate=_array(_FLOAT_RATE),
        carry=_array(0.0),
        volatility=_array(_read(strike)),
        business_days=26,
        is_call=is_call,
        multiplier=1.0,
    )
    return float(options.option_premiums(61, cls_terms=cls_terms)[0])


def _natural_spline(arr_values: NDArray[np.float64], *, float_point: float) -> float:
    """Solve the linear system of the same spline, an independent method."""
    arr_width = np.diff(_ARR_DELTAS)
    arr_system = np.diag(np.r_[1, 2 * (arr_width[:-1] + arr_width[1:]), 1])
    arr_system += np.diag(np.r_[0, arr_width[1:]], 1) + np.diag(np.r_[arr_width[:-1], 0], -1)
    arr_right = np.r_[0, 6 * np.diff(np.diff(arr_values) / arr_width), 0]
    arr_second = np.linalg.solve(arr_system, arr_right)
    int_low = int(np.searchsorted(_ARR_DELTAS, float_point)) - 1
    float_a = (_ARR_DELTAS[int_low + 1] - float_point) / arr_width[int_low]
    float_b = 1 - float_a
    return float(
        float_a * arr_values[int_low]
        + float_b * arr_values[int_low + 1]
        + (
            (float_a**3 - float_a) * arr_second[int_low]
            + (float_b**3 - float_b) * arr_second[int_low + 1]
        )
        * arr_width[int_low] ** 2
        / 6
    )


@pytest.mark.parametrize(
    ("strike", "is_call", "premium"),
    [
        (4000.0, True, 1665.257),
        (5175.0, False, 1.027),
        (5375.0, True, 317.093),
        (5550.0, False, 40.623),
        (5750.0, True, 74.811),
        (5925.0, False, 267.548),
        (6125.0, True, 13.275),
    ],
)
def test_premium_matches_b3_reference_premium(
    *, strike: float, is_call: bool, premium: float
) -> None:
    """The level of the premium, within 2% or five cents."""
    assert _premium(strike, is_call=is_call) == pytest.approx(premium, rel=0.02, abs=0.05)


@pytest.mark.parametrize("strike", [5400.0, 5600.0, 6000.0])
def test_volatility_agrees_with_the_surface_at_its_own_delta(*, strike: float) -> None:
    """The answer of the search is a fixed point, within one step of the grid."""
    float_got = _read(strike)
    float_delta = float(
        volatility._call_deltas(_terms(strike), arr_volatilities=np.array([[float_got]]))[0, 0]
    )
    float_want = _natural_spline(_CLS_DOLLAR.volatilities[1], float_point=float_delta)
    assert float_got == pytest.approx(float_want, abs=0.001)


@pytest.mark.parametrize("point", [0.02, 0.3, 0.55, 0.95])
def test_spline_is_the_natural_cubic_spline(*, point: float) -> None:
    """Between vertices."""
    arr_got = volatility._spline(
        _ARR_DELTAS, arr_values=_CLS_DOLLAR.volatilities[1:2], arr_points=np.array([[point]])
    )
    assert arr_got[0, 0] == pytest.approx(
        _natural_spline(_CLS_DOLLAR.volatilities[1], float_point=point)
    )


@pytest.mark.parametrize(("point", "value"), [(-1.0, 1.0), (9.0, 2.0)], ids=["before", "after"])
def test_spline_is_flat_beyond_the_ends(*, point: float, value: float) -> None:
    """Page 99. The ends are neither the smallest nor the largest value."""
    arr_got = volatility._spline(
        np.array([0.0, 1.0, 2.0, 3.0]),
        arr_values=np.array([[1.0, 0.0, 3.0, 2.0]]),
        arr_points=np.array([[point]]),
    )
    assert arr_got[0, 0] == value


def test_spline_stays_within_the_vertex_values() -> None:
    """The cubic overshoots between the two highest vertices."""
    arr_got = volatility._spline(
        np.array([0.0, 1.0, 2.0, 3.0]),
        arr_values=np.array([[0.0, 1.0, 1.0, 0.0]]),
        arr_points=np.array([[1.5]]),
    )
    assert arr_got[0, 0] == 1.0


def test_delta_discounts_the_carry() -> None:
    """Page 70: ``exp(-c T) N(d1)``."""
    arr_got = volatility._call_deltas(
        _terms(1.0, carry=0.1, years=1.0), arr_volatilities=np.array([[0.2]])
    )
    assert arr_got[0, 0] == pytest.approx(math.exp(-0.1))


def test_flat_surface_gives_its_value() -> None:
    """Every delta has the same volatility."""
    assert _read(surface=_flat(0.2)) == pytest.approx(0.2)


def test_zero_surface_gives_zero() -> None:
    """B3 prints very small volatilities as zero."""
    assert _read(surface=_flat(0.0)) == 0.0


def test_delta_beyond_the_surface_takes_the_end_value() -> None:
    """A call far in the money has a delta above 0.99."""
    assert _read(1000.0) == pytest.approx(0.1323, abs=0.001)


@pytest.mark.parametrize(("business_days", "vertex"), [(1, 6), (500, 44)])
def test_term_beyond_the_surface_takes_the_end_row(*, business_days: int, vertex: int) -> None:
    """Page 99, applied to the term."""
    assert _read(business_days=business_days) == _read(business_days=vertex)


def test_two_volatilities_that_agree_equally_raise() -> None:
    """The document takes the smallest error and does not say which of two equal ones."""
    with pytest.raises(UncoveredPositionError, match="equally well"):
        _read(1000.0, business_days=6, surface=replace(_CLS_DOLLAR, volatilities=_tie()))


def test_smile_wider_than_the_grid_raises() -> None:
    """With 1,000 points the document defines no step."""
    arr_rows = np.tile(np.linspace(0.1, 1.5, 9), (3, 1))
    with pytest.raises(UncoveredPositionError, match="too wide"):
        _read(surface=replace(_CLS_DOLLAR, volatilities=arr_rows))


def test_wide_smile_uses_the_fixed_step() -> None:
    """Above 150 intervals the step is 0.001."""
    arr_smiles = np.linspace(0.1, 0.5, 9)[np.newaxis]
    arr_grid = volatility._volatility_grid(_ARR_DELTAS, arr_smiles=arr_smiles, int_first=0)
    np.testing.assert_allclose(np.diff(arr_grid), 0.001)


@pytest.mark.parametrize(
    "surface",
    [
        replace(_CLS_DOLLAR, deltas=_ARR_DELTAS[::-1]),
        replace(_CLS_DOLLAR, deltas=np.full(9, np.nan)),
        replace(_CLS_DOLLAR, business_days=np.array([6.0])),
        replace(_CLS_DOLLAR, volatilities=np.zeros((2, 9))),
        _flat(-0.1),
        _flat(math.nan),
        _flat(math.inf),
        replace(_CLS_DOLLAR, volatilities=np.ma.masked_array(np.full((3, 9), 0.2), mask=True)),
    ],
    ids=["falling", "nan_axis", "one_term", "shape", "negative", "nan", "infinite", "masked"],
)
def test_bad_surface_raises(surface: volatility.VolatilitySurface) -> None:
    """A wrong surface never becomes a volatility."""
    with pytest.raises(ValueError, match="vertices|volatilities"):
        _read(surface=surface)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"business_days": 0},
        {"spot": 0.0},
        {"spot": math.nan},
        {"years": 0.0},
        {"rate": math.nan},
        {"carry": math.inf},
    ],
)
def test_bad_terms_raise(kwargs: dict[str, float]) -> None:
    """A wrong term never becomes a volatility."""
    with pytest.raises(ValueError, match="must"):
        _read(**kwargs)


def test_di_delta_takes_the_forward_rate_as_spot() -> None:
    """Page 70: ``(K / F - 1)`` over the calendar time between the two maturities."""
    assert _di_terms().spot == pytest.approx((99695.73 / 96701.03 - 1) / 0.25)


def test_di_delta_takes_the_exercise_rate_over_the_business_days() -> None:
    """Page 70."""
    assert _di_terms().strike == pytest.approx((1.12 ** (62 / 252) - 1) / 0.25)


@pytest.mark.parametrize("kwargs", [{"calendar_days": (12, 12)}, {"long_future": 0.0}])
def test_bad_di_terms_raise(kwargs: dict[str, object]) -> None:
    """The future matures after the option."""
    with pytest.raises(ValueError, match="must"):
        _di_terms(**kwargs)


def test_every_scenario_is_read_as_if_it_were_alone() -> None:
    """Random surfaces and spot prices, in more than one block, with grids of different sizes."""
    arr_spot = np.random.default_rng(4).uniform(4500.0, 6500.0, 600)
    arr_got = volatility.implied_volatilities(
        _random_surfaces(600), cls_terms=_terms(5600.0, spot=arr_spot), business_days=30
    )
    arr_want = [_one_scenario(int_row, arr_spot=arr_spot) for int_row in range(600)]
    np.testing.assert_allclose(arr_got, arr_want, rtol=0, atol=1e-12)


def test_one_surface_serves_every_scenario() -> None:
    """Only the spot price changes."""
    arr_got = volatility.implied_volatilities(
        _CLS_DOLLAR, cls_terms=_terms(5600.0, spot=np.array([5400.0, 5800.0])), business_days=26
    )
    np.testing.assert_allclose(arr_got, [_read(spot=5400.0), _read(spot=5800.0)])


def test_a_refused_smile_names_its_scenario() -> None:
    """Scenario 700 is in the second block."""
    arr_values = np.full((900, 3, 9), 0.2)
    arr_values[700] = np.tile(np.linspace(0.1, 1.5, 9), (3, 1))
    with pytest.raises(UncoveredPositionError, match="scenario 700: the smile is too wide"):
        _read_all(replace(_CLS_DOLLAR, volatilities=arr_values))


def test_a_tie_names_its_scenario() -> None:
    """Only the second surface has two equal errors."""
    arr_values = np.full((3, 3, 9), 0.25)
    arr_values[1] = _tie()
    with pytest.raises(UncoveredPositionError, match="scenario 1: two volatilities"):
        volatility.implied_volatilities(
            replace(_CLS_DOLLAR, volatilities=arr_values),
            cls_terms=_terms(1000.0),
            business_days=6,
        )


def test_a_delta_that_overflows_raises() -> None:
    """``exp(-c T)`` is infinite and ``N(d1)`` is zero, so no error can be compared."""
    with pytest.raises(UncoveredPositionError, match="scenario 0: the delta"):
        _read(1e9, rate=-1e4, carry=-1e4)


def test_a_bad_volatility_names_its_scenario() -> None:
    """One missing number among all the surfaces."""
    arr_values = np.full((5, 3, 9), 0.2)
    arr_values[3, 1, 4] = math.nan
    with pytest.raises(ValueError, match="scenario 3: volatilities"):
        _read_all(replace(_CLS_DOLLAR, volatilities=arr_values))


@pytest.mark.parametrize(
    ("surface", "spot"),
    [
        (replace(_CLS_DOLLAR, volatilities=np.full((3, 3, 9), 0.2)), np.full(2, 5600.0)),
        (_CLS_DOLLAR, np.full((2, 2), 5600.0)),
        (_CLS_DOLLAR, np.array([])),
        (replace(_CLS_DOLLAR, volatilities=np.full((0, 3, 9), 0.2)), 5600.0),
    ],
    ids=["counts_differ", "two_dimensions", "no_spot", "no_surface"],
)
def test_inputs_of_different_scenarios_raise(
    *, surface: volatility.VolatilitySurface, spot: float | NDArray[np.float64]
) -> None:
    """Every input has one value, or one per scenario."""
    with pytest.raises(ValueError, match="scenario|volatilities"):
        _read_all(surface, spot=spot)


def test_the_scalar_reader_refuses_several_scenarios() -> None:
    """It returns one number."""
    with pytest.raises(ValueError, match="one scenario"):
        _read(spot=np.array([5400.0, 5800.0]))


def test_each_grid_reaches_the_largest_volatility_of_its_smile() -> None:
    """Step 2: the second smile is wider, so its grid is longer than the first."""
    arr_smiles = np.array([np.linspace(0.1, 0.2, 9), np.linspace(0.1, 0.5, 9)])
    arr_grid = volatility._volatility_grid(_ARR_DELTAS, arr_smiles=arr_smiles, int_first=0)
    np.testing.assert_allclose(arr_grid[:, -1], [0.2, 0.5])


def test_deltas_in_percent_raise() -> None:
    """A computed delta is from 0 to 1, so it would read only the first column."""
    with pytest.raises(ValueError, match="deltas"):
        _read(surface=replace(_CLS_DOLLAR, deltas=_CLS_DOLLAR.deltas * 100))


def test_delta_terms_of_several_scenarios_can_be_hashed() -> None:
    """The class holds arrays, so it compares by identity."""
    assert hash(_terms(5600.0, spot=np.array([5400.0, 5800.0])))


def test_zero_exercise_rate_is_read_as_the_minimum_strike() -> None:
    """``di_delta_terms`` gives a strike of zero, which p. 38 replaces by ``1e-7``."""
    assert _read(0.0) == _read(1e-7)


@pytest.mark.parametrize("axis", ["deltas", "business_days"])
def test_masked_axis_raises(axis: str) -> None:
    """A missing vertex is not skipped."""
    arr_axis = np.ma.masked_array(getattr(_CLS_DOLLAR, axis), mask=False)
    arr_axis[1] = np.ma.masked
    with pytest.raises(ValueError, match="vertices"):
        _read(surface=replace(_CLS_DOLLAR, **{axis: arr_axis}))
