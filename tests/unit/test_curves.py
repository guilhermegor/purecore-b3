"""Rates by vertex become the factor of one contract's remaining term."""

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray
import pytest

from purecore_b3 import UncoveredPositionError
from purecore_b3._internal.closeout.interpolation import interpolate_forward
from purecore_b3.curves import convert_rates, interpolate_curve


def _curve(*list_values: float) -> NDArray[np.float64]:
    """Return one scenario and one day of a curve.

    Parameters
    ----------
    *list_values : float
        The value at each vertex.

    Returns
    -------
    NDArray[np.float64]
        Shape ``(1, 1, vertices)``.
    """
    return np.array([[list_values]], dtype=np.float64)


def test_dollar_future_of_the_session() -> None:
    """B3 prints 5,687.41 for ``DOLG27`` on 2026-12-23."""
    arr_rate = convert_rates(np.array([0.1366]), days=[26], year_base=252, compounding="compound")
    arr_coupon = convert_rates(np.array([0.0562]), days=[40], year_base=360, compounding="simple")
    assert 1000 * 5.6478 * arr_rate[0] / arr_coupon[0] == pytest.approx(5687.41, abs=0.02)


def test_di1_future_of_the_session() -> None:
    """B3 prints a unit price of 92,634.15 for ``DI1Q27`` on 2026-12-23."""
    arr_rate = convert_rates(np.array([0.1362]), days=[151], year_base=252, compounding="compound")
    assert 100_000 / arr_rate[0] == pytest.approx(92_634.15, abs=0.01)


@pytest.mark.parametrize(
    ("str_compounding", "float_rate", "float_factor"),
    [
        ("simple", 0.1, 1.05),
        ("compound", 0.21, 1.1),
        ("simple", -2.0, 1e-7),
        ("simple", -3.0, 1e-7),
        ("compound", -1.0, 1e-7),
        ("compound", -1.5, 1e-7),
    ],
)
def test_conversion_over_half_a_year(
    *, str_compounding: str, float_rate: float, float_factor: float
) -> None:
    """Below the lowest rate of the formula the factor is B3's minimum value.

    Parameters
    ----------
    str_compounding : str
        Capitalization.
    float_rate : float
        Annual rate.
    float_factor : float
        Expected factor.
    """
    arr_factor = convert_rates(
        np.array([float_rate]),
        days=[126],
        year_base=252,
        compounding=str_compounding,  # type: ignore[arg-type]
    )
    assert arr_factor[0] == pytest.approx(float_factor)


def test_conversion_uses_the_days_of_each_vertex() -> None:
    """The last axis is the vertex."""
    arr_factor = convert_rates(
        np.full((2, 3, 2), 0.36), days=[10, 20], year_base=360, compounding="simple"
    )
    np.testing.assert_allclose(arr_factor[1, 2], [1.01, 1.02])


@pytest.mark.parametrize(
    ("int_target", "float_value"),
    [(10, 100.0), (20, 110.0), (30, 121.0), (50, 133.1)],
)
def test_interpolation_grows_at_a_constant_rate_between_vertices(
    *, int_target: int, float_value: float
) -> None:
    """Halfway in days is halfway in the exponent, and a vertex keeps its value.

    Parameters
    ----------
    int_target : int
        Days of the target.
    float_value : float
        Expected value.
    """
    arr_value = interpolate_curve(
        _curve(100.0, 121.0, 133.1), vertex_days=[10, 30, 50], target_days=[int_target]
    )
    assert arr_value[0, 0] == pytest.approx(float_value)


def test_each_scenario_and_day_reads_its_own_curve() -> None:
    """The term gets one day shorter in each column."""
    arr_curves = np.array(
        [
            [[1.0, 4.0], [2.0, 8.0], [3.0, 3.0]],
            [[5.0, 5.0], [6.0, 6.0], [7.0, 28.0]],
        ]
    )
    arr_value = interpolate_curve(arr_curves, vertex_days=[1, 3], target_days=[3, 2, 1])
    np.testing.assert_allclose(arr_value, [[4.0, 4.0, 3.0], [5.0, 6.0, 7.0]])


@pytest.mark.parametrize("int_target", [9, 31, 0, -1])
def test_a_term_outside_the_curve_raises(int_target: int) -> None:
    """The document gives no rule there.

    Parameters
    ----------
    int_target : int
        Days of the target.
    """
    with pytest.raises(UncoveredPositionError, match="outside the curve"):
        interpolate_curve(_curve(1.0, 2.0), vertex_days=[10, 30], target_days=[int_target])


@pytest.mark.parametrize(
    ("arr_values", "list_vertex", "list_target", "str_message"),
    [
        (np.ones((2, 2)), [1, 2], [1, 1], "scenario, day and vertex"),
        (np.ones((0, 1, 2)), [1, 2], [1], "scenario, day and vertex"),
        (np.ones((1, 1, 2)), [1, 2, 3], [1], "one value per vertex"),
        (np.ones((1, 1, 1)), [1], [1], "at least two vertices"),
        (np.ones((1, 1, 2)), [2, 2], [2], "increasing"),
        (np.ones((1, 1, 2)), [0, 2], [1], "positive"),
        (np.ones((1, 2, 2)), [1, 2], [1], "one target per day"),
        (_curve(1.0, 0.0), [1, 2], [1], "positive and finite"),
        (_curve(1.0, -1.0), [1, 2], [1], "positive and finite"),
        (_curve(1.0, np.nan), [1, 2], [1], "positive and finite"),
        (_curve(1.0, np.inf), [1, 2], [1], "positive and finite"),
        (np.ma.masked_invalid(_curve(1.0, np.nan)), [1, 2], [1], "masked"),
        (_curve(1e-300, 1e300), [1, 3], [2], "too large or too small"),
    ],
)
def test_interpolation_refuses_broken_input(
    *,
    arr_values: NDArray[np.float64],
    list_vertex: Sequence[int],
    list_target: Sequence[int],
    str_message: str,
) -> None:
    """A wrong factor would become a wrong margin with no error.

    Parameters
    ----------
    arr_values : NDArray[np.float64]
        Curves.
    list_vertex : Sequence[int]
        Days of the vertices.
    list_target : Sequence[int]
        Days of the targets.
    str_message : str
        Part of the error.
    """
    with pytest.raises(ValueError, match=str_message):
        interpolate_curve(arr_values, vertex_days=list_vertex, target_days=list_target)


@pytest.mark.parametrize(
    ("arr_rates", "list_days", "int_base", "str_message"),
    [
        (np.array([0.1]), [1, 2], 252, "one value per vertex"),
        (np.array(0.1), [1], 252, "one value per vertex"),
        (np.array([0.1]), [0], 252, "positive"),
        (np.array([0.1]), [1], 365, "252 or 360"),
        (np.array([np.nan]), [1], 252, "finite"),
        (np.array([-np.inf]), [1], 252, "finite"),
        (np.ma.masked_invalid([np.nan]), [1], 252, "masked"),
        (np.array([1e300]), [2520], 252, "too large or too small"),
    ],
)
def test_conversion_refuses_broken_input(
    *, arr_rates: NDArray[np.float64], list_days: Sequence[int], int_base: int, str_message: str
) -> None:
    """A missing rate would otherwise become the minimum value.

    Parameters
    ----------
    arr_rates : NDArray[np.float64]
        Annual rates.
    list_days : Sequence[int]
        Days of the vertices.
    int_base : int
        Days of the year.
    str_message : str
        Part of the error.
    """
    with pytest.raises(ValueError, match=str_message):
        convert_rates(arr_rates, days=list_days, year_base=int_base, compounding="compound")


def test_conversion_refuses_an_unknown_capitalization() -> None:
    """There are two formulas."""
    with pytest.raises(TypeError, match="(?i)compounding"):
        convert_rates(
            np.array([0.1]),
            days=[1],
            year_base=252,
            compounding="continuous",  # type: ignore[arg-type]
        )


def _spoil(obj_bad: object) -> list[int]:
    """Return a long list of days with one bad entry in the middle.

    The check of the annotation only looks at a sample of a list.

    Parameters
    ----------
    obj_bad : object
        The entry that is not an integer.

    Returns
    -------
    list[int]
        Increasing days, but for that entry.
    """
    list_days: list[object] = list(range(1, 1002))
    list_days[500] = obj_bad
    return list_days  # type: ignore[return-value]


@pytest.mark.parametrize("obj_bad", [501.5, 501.0, True, np.float64(501.5)])
@pytest.mark.parametrize("str_list", ["days", "vertex_days", "target_days"])
def test_every_day_has_to_be_an_integer(*, str_list: str, obj_bad: object) -> None:
    """A fraction of a day would be cut off, and give the factor of another term.

    Parameters
    ----------
    str_list : str
        The list with the bad entry.
    obj_bad : object
        The entry.
    """
    dict_days = dict.fromkeys(("days", "vertex_days", "target_days"), list(range(1, 1002)))
    dict_days[str_list] = _spoil(obj_bad)
    with pytest.raises(TypeError, match="(?i)days"):
        interpolate_curve(
            convert_rates(
                np.full((1, 1001, 1001), 0.1),
                days=dict_days["days"],
                year_base=252,
                compounding="compound",
            ),
            vertex_days=dict_days["vertex_days"],
            target_days=dict_days["target_days"],
        )


def test_numpy_integers_are_days_too() -> None:
    """Days often come from an array."""
    list_days = list(np.array([10, 30]))
    arr_factor = convert_rates(
        np.array([0.1, 0.1]), days=list_days, year_base=252, compounding="compound"
    )
    arr_value = interpolate_curve(
        arr_factor[None, None], vertex_days=list_days, target_days=list_days[:1]
    )
    assert arr_value[0, 0] == pytest.approx(1.1 ** (10 / 252))


@pytest.mark.parametrize("int_base", [252, 360])
def test_the_exact_limit_of_the_simple_rate_gives_the_minimum(int_base: int) -> None:
    """The document puts ``i <= -T / t`` on the minimum, whatever the binary rounding.

    Parameters
    ----------
    int_base : int
        Days of the year.
    """
    list_days = list(range(1, 2001))
    arr_factor = convert_rates(
        -int_base / np.array(list_days), days=list_days, year_base=int_base, compounding="simple"
    )
    np.testing.assert_array_equal(arr_factor, np.full(len(list_days), 1e-7))


def test_conversion_refuses_a_curve_with_no_vertex() -> None:
    """An empty result would pass for a curve."""
    with pytest.raises(ValueError, match="at least one vertex"):
        convert_rates(np.empty((2, 0)), days=[], year_base=252, compounding="simple")


@pytest.mark.parametrize("float_ulps", [1, 2, 3])
@pytest.mark.parametrize("int_days", [1, 5, 23, 126])
@pytest.mark.parametrize("int_base", [252, 360])
def test_a_simple_rate_just_above_the_limit_is_refused(
    *, int_base: int, int_days: int, float_ulps: int
) -> None:
    """Inside the domain the factor cancels to noise, which is not B3's minimum value.

    Parameters
    ----------
    int_base : int
        Days of the year.
    int_days : int
        Days of the vertex.
    float_ulps : int
        How many binary steps above the limit.
    """
    float_rate = -int_base / int_days
    float_rate += float_ulps * np.abs(np.spacing(float_rate))
    with pytest.raises(ValueError, match="too close to the limit"):
        convert_rates(
            np.array([float_rate]), days=[int_days], year_base=int_base, compounding="simple"
        )


def test_a_small_simple_factor_above_the_minimum_is_kept() -> None:
    """A factor the arithmetic can still tell apart is returned."""
    arr_factor = convert_rates(
        np.array([-1.999998]), days=[126], year_base=252, compounding="simple"
    )
    assert arr_factor[0] == pytest.approx(1e-6)


@pytest.mark.parametrize(("float_low", "float_high"), [(1e300, 1e-10), (1e-10, 1e300)])
def test_vertices_too_far_apart_are_refused(*, float_low: float, float_high: float) -> None:
    """Their ratio is not a normal number, and the result would be far off with no error.

    Parameters
    ----------
    float_low : float
        Value at the first vertex.
    float_high : float
        Value at the last vertex.
    """
    with pytest.raises(ValueError, match="ratio of two vertices"):
        interpolate_curve(_curve(float_low, float_high), vertex_days=[1, 3], target_days=[2])


@pytest.mark.parametrize("type_int", [np.uint16, np.uint64, np.int64])
@pytest.mark.parametrize("int_base", [252, 360])
def test_a_numpy_year_base_gives_the_same_factor(*, int_base: int, type_int: type) -> None:
    """An unsigned base would wrap around when the limit of the rate negates it.

    Parameters
    ----------
    int_base : int
        Days of the year.
    type_int : type
        NumPy type of the base.
    """
    arr_factor = convert_rates(
        np.array([0.01]), days=[126], year_base=type_int(int_base), compounding="simple"
    )
    assert arr_factor[0] == pytest.approx(1 + 0.01 * 126 / int_base)


@pytest.mark.parametrize(("int_target", "float_value"), [(1, 1e300), (2, 1e-300), (3, 1e300)])
def test_a_vertex_gives_its_stored_value(*, int_target: int, float_value: float) -> None:
    """Rebuilding it from the ratio of two vertices can overflow.

    Parameters
    ----------
    int_target : int
        Days of a vertex.
    float_value : float
        Its value.
    """
    arr_value = interpolate_curve(
        _curve(1e300, 1e-300, 1e300), vertex_days=[1, 2, 3], target_days=[int_target]
    )
    assert arr_value[0, 0] == float_value


@pytest.mark.parametrize("int_target", [2**63, -(2**63) - 1, 10**400])
def test_a_huge_term_is_outside_the_curve(int_target: int) -> None:
    """It does not fit the integers of the arrays.

    Parameters
    ----------
    int_target : int
        Days of the target.
    """
    with pytest.raises(UncoveredPositionError, match="outside the curve"):
        interpolate_curve(_curve(1.0, 2.0), vertex_days=[10, 30], target_days=[int_target])


@pytest.mark.parametrize("int_days", [2**63, 10**400])
def test_a_huge_vertex_is_refused(int_days: int) -> None:
    """No curve has it.

    Parameters
    ----------
    int_days : int
        Days of the last vertex.
    """
    with pytest.raises(ValueError, match="too large"):
        interpolate_curve(_curve(1.0, 2.0), vertex_days=[10, int_days], target_days=[20])


@pytest.mark.parametrize("int_days", [2**63, 10**400])
def test_conversion_refuses_a_huge_vertex(int_days: int) -> None:
    """The same limit holds for the days of a rate.

    Parameters
    ----------
    int_days : int
        Days of the vertex.
    """
    with pytest.raises(ValueError, match="too large"):
        convert_rates(np.array([0.1]), days=[int_days], year_base=252, compounding="simple")


def test_a_day_next_to_a_huge_vertex_is_not_taken_for_a_vertex() -> None:
    """The weight rounds to 1, and the days are still compared as integers."""
    arr_result = interpolate_forward(
        np.array([[[100.0, 121.0]]]), list_vertex_days=[1, 2**60], list_target_days=[2**60 - 1]
    )
    assert arr_result.item() == pytest.approx(121.0)
