"""Array arithmetic of rate conversion and forward interpolation."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.levels import copy_levels
from purecore_b3._internal.utils.typing import type_checker
from purecore_b3._internal.validation import require
from purecore_b3.errors import UncoveredPositionError


_FLOAT_MINIMUM = 1e-7
_FLOAT_TINY = float(np.finfo(np.float64).tiny)
_INT_LIMIT = 2**63


@type_checker
def compound_rates(
    arr_rates: NDArray[np.float64], *, list_days: Sequence[int], int_base: int, bool_simple: bool
) -> NDArray[np.float64]:
    """Return the factor of each annual rate over the days of its vertex.

    Parameters
    ----------
    arr_rates : NDArray[np.float64]
        Annual rates, with the vertex on the last axis.
    list_days : Sequence[int]
        Days of each vertex.
    int_base : int
        Days of the year.
    bool_simple : bool
        Simple capitalization instead of compound.

    Returns
    -------
    NDArray[np.float64]
        Factors, with the shape of the rates.
    """
    arr_copy = copy_levels(arr_rates, str_factor="rates")
    require(int_base in {252, 360}, message="the year has 252 or 360 days")
    require(
        arr_copy.ndim >= 1 and arr_copy.shape[-1] == len(list_days),
        message="rates need one value per vertex on the last axis",
    )
    require(arr_copy.size > 0, message="rates need at least one vertex")
    list_copy = _copy_days(list_days)
    _check_size(list_copy)
    arr_days = np.array(list_copy, dtype=np.float64)
    require(bool((arr_days > 0).all()), message="every vertex needs a positive number of days")
    require(bool(np.isfinite(arr_copy).all()), message="every rate must be finite")
    fn_convert = _convert_simple if bool_simple else _convert_compound
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        arr_factors = fn_convert(arr_copy, arr_days=arr_days, int_base=int(int_base))
    return _check_range(arr_factors)


@type_checker
def _convert_simple(
    arr_rates: NDArray[np.float64], *, arr_days: NDArray[np.float64], int_base: int
) -> NDArray[np.float64]:
    """Return the factors of simple capitalization.

    Parameters
    ----------
    arr_rates : NDArray[np.float64]
        Annual rates.
    arr_days : NDArray[np.float64]
        Days of each vertex.
    int_base : int
        Days of the year.

    Returns
    -------
    NDArray[np.float64]
        Factors, with the minimum value at and below the limit of the rate. A rate above the
        limit whose factor is under the minimum is refused.
    """
    arr_factors = arr_rates * (arr_days / int_base) + 1
    arr_above = arr_rates > -int_base / arr_days
    require(
        bool((~arr_above | (arr_factors >= _FLOAT_MINIMUM)).all()),
        message="a rate is too close to the limit of its formula to give a factor",
    )
    return np.where(arr_above, arr_factors, _FLOAT_MINIMUM)


@type_checker
def _convert_compound(
    arr_rates: NDArray[np.float64], *, arr_days: NDArray[np.float64], int_base: int
) -> NDArray[np.float64]:
    """Return the factors of compound capitalization.

    Parameters
    ----------
    arr_rates : NDArray[np.float64]
        Annual rates.
    arr_days : NDArray[np.float64]
        Days of each vertex.
    int_base : int
        Days of the year.

    Returns
    -------
    NDArray[np.float64]
        Factors, with the minimum value for a rate of -1 or lower.
    """
    return np.where(arr_rates > -1, (1 + arr_rates) ** (arr_days / int_base), _FLOAT_MINIMUM)


@type_checker
def interpolate_forward(
    arr_values: NDArray[np.float64],
    *,
    list_vertex_days: Sequence[int],
    list_target_days: Sequence[int],
) -> NDArray[np.float64]:
    """Return each curve read at the target of its day.

    Parameters
    ----------
    arr_values : NDArray[np.float64]
        Prices or factors by scenario, day and vertex.
    list_vertex_days : Sequence[int]
        Days of each vertex.
    list_target_days : Sequence[int]
        Days of the target in each column of days.

    Returns
    -------
    NDArray[np.float64]
        A row per scenario, and a column per day.
    """
    arr_copy = copy_levels(arr_values, str_factor="values")
    list_vertex = _copy_days(list_vertex_days)
    list_target = _copy_days(list_target_days)
    _check_vertices(list_vertex)
    _check_covered(list_vertex, list_target=list_target)
    arr_vertex = np.array(list_vertex, dtype=np.int64)
    arr_target = np.array(list_target, dtype=np.int64)
    _check_curves(arr_copy, arr_vertex=arr_vertex, arr_target=arr_target)
    arr_before = np.clip(
        np.searchsorted(arr_vertex, arr_target, side="right") - 1, 0, len(arr_vertex) - 2
    )
    arr_weight = (arr_target - arr_vertex[arr_before]) / (
        arr_vertex[arr_before + 1] - arr_vertex[arr_before]
    )
    arr_day = np.arange(len(arr_target))
    arr_low = arr_copy[:, arr_day, arr_before]
    arr_high = arr_copy[:, arr_day, arr_before + 1]
    arr_between = (arr_target != arr_vertex[arr_before]) & (
        arr_target != arr_vertex[arr_before + 1]
    )
    arr_ratio = _divide_vertices(arr_high, arr_low=arr_low, arr_between=arr_between)
    with np.errstate(over="ignore", under="ignore"):
        arr_result = arr_low * arr_ratio**arr_weight
    return _check_range(np.where(arr_target == arr_vertex[arr_before + 1], arr_high, arr_result))


@type_checker
def _divide_vertices(
    arr_high: NDArray[np.float64],
    *,
    arr_low: NDArray[np.float64],
    arr_between: NDArray[np.bool_],
) -> NDArray[np.float64]:
    """Return the ratio of the two vertices around each target.

    A ratio that is not a normal number has lost precision, or all of it.

    Parameters
    ----------
    arr_high : NDArray[np.float64]
        Value at the vertex after the target.
    arr_low : NDArray[np.float64]
        Value at the vertex before the target.
    arr_between : NDArray[np.bool_]
        Days whose target is not on a vertex, the only ones that use the ratio.

    Returns
    -------
    NDArray[np.float64]
        The ratio, and 1 where the target is on a vertex.
    """
    with np.errstate(over="ignore", under="ignore"):
        arr_ratio = np.where(arr_between, arr_high / arr_low, 1.0)
    require(
        bool((np.isfinite(arr_ratio) & (arr_ratio >= _FLOAT_TINY)).all()),
        message="the ratio of two vertices is too large or too small",
    )
    return arr_ratio


@type_checker
def _copy_days(list_days: Sequence[int]) -> list[int]:
    """Return the days, after checking each one and not a sample of them.

    Parameters
    ----------
    list_days : Sequence[int]
        The caller's days.

    Returns
    -------
    list[int]
        The same days, as plain integers.
    """
    return [_copy_day(int_days) for int_days in list_days]


@type_checker
def _copy_day(int_days: int) -> int:
    """Return one number of days, checked by the annotations.

    Parameters
    ----------
    int_days : int
        A whole number of days.

    Returns
    -------
    int
        The same number, as a plain integer.
    """
    return int(int_days)


@type_checker
def _check_size(list_days: Sequence[int]) -> None:
    """Refuse a number of days that the arrays cannot hold.

    Parameters
    ----------
    list_days : Sequence[int]
        Days of each vertex.
    """
    require(
        max(map(abs, list_days), default=0) < _INT_LIMIT,
        message="a number of days is too large",
    )


@type_checker
def _check_vertices(list_vertex: Sequence[int]) -> None:
    """Refuse vertices that the formula cannot read.

    Parameters
    ----------
    list_vertex : Sequence[int]
        Days of each vertex.
    """
    require(len(list_vertex) >= 2, message="a curve needs at least two vertices")  # noqa: PLR2004
    _check_size(list_vertex)
    require(
        list_vertex[0] > 0 and list(list_vertex) == sorted(set(list_vertex)),
        message="vertex days must be positive and increasing",
    )


@type_checker
def _check_covered(list_vertex: Sequence[int], *, list_target: Sequence[int]) -> None:
    """Refuse a term before the first vertex or after the last one.

    The days are still Python integers here, so a huge one is compared and not converted.

    Parameters
    ----------
    list_vertex : Sequence[int]
        Days of each vertex, increasing.
    list_target : Sequence[int]
        Days of each target.

    Raises
    ------
    UncoveredPositionError
        If a target is outside the curve.
    """
    list_outside = [
        int_days for int_days in list_target if not list_vertex[0] <= int_days <= list_vertex[-1]
    ]
    if list_outside:
        raise UncoveredPositionError(
            f"a term of {list_outside[0]} days is outside the curve, which goes from "
            f"{list_vertex[0]} to {list_vertex[-1]} days"
        )


@type_checker
def _check_curves(
    arr_values: NDArray[np.float64],
    *,
    arr_vertex: NDArray[np.int64],
    arr_target: NDArray[np.int64],
) -> None:
    """Refuse curves that do not match the days.

    Parameters
    ----------
    arr_values : NDArray[np.float64]
        Curves.
    arr_vertex : NDArray[np.int64]
        Days of each vertex.
    arr_target : NDArray[np.int64]
        Days of each target.
    """
    require(
        arr_values.ndim == 3 and arr_values.size > 0,  # noqa: PLR2004
        message="values need one axis each for scenario, day and vertex",
    )
    require(arr_values.shape[2] == len(arr_vertex), message="values need one value per vertex")
    require(arr_values.shape[1] == len(arr_target), message="values need one target per day")
    require(
        bool((np.isfinite(arr_values) & (arr_values > 0)).all()),
        message="every value must be positive and finite",
    )


@type_checker
def _check_range(arr_result: NDArray[np.float64]) -> NDArray[np.float64]:
    """Refuse a result that a float cannot hold.

    Parameters
    ----------
    arr_result : NDArray[np.float64]
        Factors or prices.

    Returns
    -------
    NDArray[np.float64]
        The same array.
    """
    require(
        bool((np.isfinite(arr_result) & (arr_result > 0)).all()),
        message="a result is too large or too small",
    )
    return arr_result
