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
    arr_days = np.array(_copy_days(list_days), dtype=np.float64)
    arr_years = arr_days / int_base
    require(bool((arr_years > 0).all()), message="every vertex needs a positive number of days")
    require(bool(np.isfinite(arr_copy).all()), message="every rate must be finite")
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        arr_simple = arr_copy * arr_years + 1
        arr_above = (arr_copy > -int_base / arr_days) & (arr_simple > 0)
        arr_factors = (
            np.where(arr_above, arr_simple, _FLOAT_MINIMUM)
            if bool_simple
            else np.where(arr_copy > -1, (1 + arr_copy) ** arr_years, _FLOAT_MINIMUM)
        )
    return _check_range(arr_factors)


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
    arr_vertex = np.array(_copy_days(list_vertex_days), dtype=np.int64)
    arr_target = np.array(_copy_days(list_target_days), dtype=np.int64)
    _check_curves(arr_copy, arr_vertex=arr_vertex, arr_target=arr_target)
    arr_before = np.clip(
        np.searchsorted(arr_vertex, arr_target, side="right") - 1, 0, len(arr_vertex) - 2
    )
    arr_weight = (arr_target - arr_vertex[arr_before]) / (
        arr_vertex[arr_before + 1] - arr_vertex[arr_before]
    )
    arr_day = np.arange(len(arr_target))
    arr_low = arr_copy[:, arr_day, arr_before]
    with np.errstate(divide="ignore", invalid="ignore", over="ignore", under="ignore"):
        arr_result = arr_low * (arr_copy[:, arr_day, arr_before + 1] / arr_low) ** arr_weight
    return _check_range(arr_result)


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
def _check_curves(
    arr_values: NDArray[np.float64],
    *,
    arr_vertex: NDArray[np.int64],
    arr_target: NDArray[np.int64],
) -> None:
    """Refuse curves and terms that the formula cannot read.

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
    require(len(arr_vertex) >= 2, message="a curve needs at least two vertices")  # noqa: PLR2004
    require(
        bool(arr_vertex[0] > 0 and (np.diff(arr_vertex) > 0).all()),
        message="vertex days must be positive and increasing",
    )
    require(arr_values.shape[1] == len(arr_target), message="values need one target per day")
    require(
        bool((np.isfinite(arr_values) & (arr_values > 0)).all()),
        message="every value must be positive and finite",
    )
    _check_covered(arr_vertex, arr_target=arr_target)


@type_checker
def _check_covered(arr_vertex: NDArray[np.int64], *, arr_target: NDArray[np.int64]) -> None:
    """Refuse a term before the first vertex or after the last one.

    Parameters
    ----------
    arr_vertex : NDArray[np.int64]
        Days of each vertex, increasing.
    arr_target : NDArray[np.int64]
        Days of each target.

    Raises
    ------
    UncoveredPositionError
        If a target is outside the curve.
    """
    arr_outside = arr_target[(arr_target < arr_vertex[0]) | (arr_target > arr_vertex[-1])]
    if arr_outside.size:
        raise UncoveredPositionError(
            f"a term of {arr_outside[0]} days is outside the curve, which goes from "
            f"{arr_vertex[0]} to {arr_vertex[-1]} days"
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
