"""Independent risk factors, Manual section 7.10.2; B3 prints no number for them."""

import tracemalloc

import numpy as np
import pytest

from purecore_b3._internal.closeout.independent import fix_levels, measure_exposure, pick_set_paths


INFERIOR = np.array([90.0, 80.0, 70.0])
SUPERIOR = np.array([110.0, 120.0, 130.0])


def test_long_exposure_takes_the_inferior_envelope_of_each_day() -> None:
    """Equation 7.45: exposure above zero."""
    arr_levels = fix_levels(
        np.array([3.0, 2.0, 1.0]), arr_inferior=INFERIOR, arr_superior=SUPERIOR
    )
    np.testing.assert_array_equal(arr_levels, [90.0, 80.0, 70.0])


def test_short_exposure_takes_the_superior_envelope_of_each_day() -> None:
    """Equation 7.45: exposure below zero."""
    arr_levels = fix_levels(
        np.array([-3.0, -2.0, -1.0]), arr_inferior=INFERIOR, arr_superior=SUPERIOR
    )
    np.testing.assert_array_equal(arr_levels, [110.0, 120.0, 130.0])


def test_no_exposure_takes_the_superior_envelope() -> None:
    """Equation 7.45 puts zero with the superior envelope."""
    arr_levels = fix_levels(np.zeros(3), arr_inferior=INFERIOR, arr_superior=SUPERIOR)
    np.testing.assert_array_equal(arr_levels, SUPERIOR)


def test_the_end_is_chosen_day_by_day() -> None:
    """Both the exposure and the end carry the day's index."""
    arr_levels = fix_levels(
        np.array([1.0, -1.0, 1.0]), arr_inferior=INFERIOR, arr_superior=SUPERIOR
    )
    np.testing.assert_array_equal(arr_levels, [90.0, 120.0, 70.0])


def test_contracts_on_one_factor_offset_each_other() -> None:
    """The exposure is net over every instrument of the factor."""
    arr_exposure = measure_exposure([np.array([5.0, 1.0]), np.array([-2.0, -4.0])])
    np.testing.assert_array_equal(arr_exposure, [3.0, -3.0])


def test_the_noise_of_binary_fractions_is_no_exposure() -> None:
    """``0.1 + 0.2 - 0.3`` is zero, not a long position."""
    arr_exposure = measure_exposure([np.array([0.1]), np.array([0.2]), np.array([-0.3])])
    np.testing.assert_array_equal(arr_exposure, [0.0])


@pytest.mark.parametrize(
    "list_quantities",
    [
        [],
        [np.array([])],
        [np.array([1.0]), np.array([1.0, 2.0])],
        [np.zeros((2, 2))],
        [np.array([np.nan])],
        [np.array([np.inf])],
        [np.array([1e308]), np.array([1e308])],
        [np.ma.masked_array([1.0], mask=[True])],
    ],
)
def test_exposure_refuses_quantities_it_cannot_add(list_quantities: list) -> None:
    """Nothing that is not a finite amount per day becomes an exposure."""
    with pytest.raises(ValueError, match="quantities"):
        measure_exposure(list_quantities)


@pytest.mark.parametrize(
    "tuple_case",
    [
        (np.array([]), np.array([]), np.array([])),
        (np.ones(2), INFERIOR, SUPERIOR),
        (np.ones((1, 3)), INFERIOR.reshape(1, 3), SUPERIOR.reshape(1, 3)),
        (np.array([1.0, np.nan, 1.0]), INFERIOR, SUPERIOR),
        (np.ones(3), np.array([90.0, -np.inf, 70.0]), SUPERIOR),
        (np.ones(3), INFERIOR, np.array([110.0, np.nan, 130.0])),
        (np.ones(3), SUPERIOR, INFERIOR),
        (np.ma.masked_array(np.ones(3), mask=[1, 0, 0]), INFERIOR, SUPERIOR),
        (np.ones(3), np.ma.masked_array(INFERIOR, mask=[1, 0, 0]), SUPERIOR),
        (np.ones(3), INFERIOR, np.ma.masked_array(SUPERIOR, mask=[1, 0, 0])),
    ],
)
def test_levels_refuse_an_envelope_they_cannot_use(tuple_case: tuple) -> None:
    """A wrong envelope would give a wrong margin with no error."""
    arr_exposure, arr_inferior, arr_superior = tuple_case
    with pytest.raises(ValueError, match="envelope"):
        fix_levels(arr_exposure, arr_inferior=arr_inferior, arr_superior=arr_superior)


def test_the_worst_path_of_a_set_does_not_stack_its_contracts() -> None:
    """Forty contracts do not take forty matrices of memory."""
    list_flows = [np.ones((10_000, 10)) for _ in range(40)]
    tracemalloc.start()
    try:
        pick_set_paths(["a"] * 40, list_flows=list_flows)
        int_peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert int_peak < 8 * list_flows[0].nbytes
