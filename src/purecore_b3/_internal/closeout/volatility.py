"""The volatility of one option, read from a surface of B3 by delta and term.

The surface gives a volatility for each delta, and the delta depends on the volatility, so B3
searches a grid for the volatility that agrees with the surface best.

References
----------
.. [1] B3. *CORE – Fórmulas e Mapeamentos*, v1.22, December 2026. Option delta, p. 70; implied
   volatility, p. 80-84; natural cubic spline, p. 98-99.
   ``docs/method.md`` has the literal quote of each rule.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.options import _normal_cdf
from purecore_b3._internal.utils.typing import TypeChecker, type_checker
from purecore_b3._internal.validation import require
from purecore_b3.errors import UncoveredPositionError


_FLOAT_DELTA_STEP = 0.01
_INT_MAXIMUM_DELTAS = 150
_FLOAT_VOLATILITY_STEP = 0.001
_INT_MINIMUM_INTERVALS = 150
_INT_MAXIMUM_VOLATILITIES = 1000
_FLOAT_NOISE = 1e-9
_FLOAT_MINIMUM = 1e-7
_INT_MINIMUM_VERTICES = 2


@dataclass(frozen=True, kw_only=True, eq=False)
class VolatilitySurface(metaclass=TypeChecker):
    """The volatilities of one underlying in one scenario and day.

    Attributes
    ----------
    deltas : NDArray[np.float64]
        Call deltas of the columns, rising.
    business_days : NDArray[np.float64]
        Business days of the rows, rising.
    volatilities : NDArray[np.float64]
        Annual volatility as a fraction: a row per term and a column per delta.
    """

    deltas: NDArray[np.float64]
    business_days: NDArray[np.float64]
    volatilities: NDArray[np.float64]


@dataclass(frozen=True, kw_only=True)
class DeltaTerms(metaclass=TypeChecker):
    """What the delta of an option depends on, besides its volatility.

    Attributes
    ----------
    spot : float
        Price of the underlying.
    strike : float
        Exercise price.
    rate : float
        Interest rate, annual and continuously compounded.
    carry : float
        Cost of carry, annual and continuously compounded.
    years : float
        Time to maturity in the delta formula.
    """

    spot: float
    strike: float
    rate: float
    carry: float
    years: float


@type_checker
def implied_volatility(
    surface: VolatilitySurface, *, cls_terms: DeltaTerms, business_days: int
) -> float:
    """Return the volatility of one option, calls and puts alike.

    Parameters
    ----------
    surface : VolatilitySurface
        The surface of the underlying.
    cls_terms : DeltaTerms
        Terms of the option.
    business_days : int
        Business days to maturity, where the surface is read.

    Returns
    -------
    float
        Annual volatility as a fraction.

    Raises
    ------
    UncoveredPositionError
        If the document gives no grid for this smile, or two volatilities agree equally well.
    """
    _check_inputs(surface, cls_terms=cls_terms, business_days=business_days)
    arr_smile = _spline(
        surface.business_days,
        arr_values=surface.volatilities,
        arr_points=np.asarray(float(business_days)),
    )
    arr_grid = _volatility_grid(surface.deltas, arr_smile=arr_smile)
    arr_deltas = _call_deltas(cls_terms, arr_volatilities=arr_grid)
    arr_errors = (
        arr_grid - _spline(surface.deltas, arr_values=arr_smile, arr_points=arr_deltas)
    ) ** 2
    arr_best = arr_grid[arr_errors == arr_errors.min()]
    if float(np.ptp(arr_best)) > _FLOAT_NOISE:
        raise UncoveredPositionError("two volatilities agree equally well with the surface")
    return float(arr_best[0])


@type_checker
def di_delta_terms(
    *,
    long_future: float,
    short_future: float,
    strike_rate: float,
    rate: float,
    calendar_days: tuple[int, int],
    business_days: tuple[int, int],
) -> DeltaTerms:
    """Return the delta terms of an option on the DI1 future, formula of p. 70.

    Parameters
    ----------
    long_future : float
        Unit price of the underlying future, B3's ``F``.
    short_future : float
        Unit price of the future that matures with the option, B3's ``K``.
    strike_rate : float
        Exercise rate, annual, as a fraction.
    rate : float
        Interest rate to the option's maturity, continuously compounded.
    calendar_days : tuple[int, int]
        Calendar days to the maturity of the option and of the future.
    business_days : tuple[int, int]
        Business days to the maturity of the option and of the future.

    Returns
    -------
    DeltaTerms
        Forward rate as spot, and the exercise rate as strike.
    """
    int_option, int_future = calendar_days
    require(0 < int_option < int_future, message="the future must mature after the option")
    require(long_future > 0, message="the long future must be positive")
    float_tenor = (int_future - int_option) / 360
    float_growth = (1 + strike_rate) ** ((business_days[1] - business_days[0]) / 252)
    return DeltaTerms(
        spot=(short_future / long_future - 1) / float_tenor,
        strike=(float_growth - 1) / float_tenor,
        rate=rate,
        carry=rate,
        years=int_option / 360,
    )


@type_checker
def _check_inputs(
    surface: VolatilitySurface, *, cls_terms: DeltaTerms, business_days: int
) -> None:
    """Refuse a surface or a term that would give a wrong volatility with no error.

    Parameters
    ----------
    surface : VolatilitySurface
        The surface.
    cls_terms : DeltaTerms
        Terms of the option.
    business_days : int
        Business days to maturity.
    """
    _check_axis(surface.deltas, str_name="deltas")
    _check_axis(surface.business_days, str_name="business days")
    require(
        surface.volatilities.shape == (surface.business_days.size, surface.deltas.size),
        message="volatilities: a row per term and a column per delta",
    )
    require(
        not np.ma.is_masked(surface.volatilities)
        and bool(((surface.volatilities >= 0) & (surface.volatilities < np.inf)).all()),
        message="volatilities must be zero or more, and finite",
    )
    require(business_days > 0, message="business days must be positive")
    require(
        0 < cls_terms.spot < np.inf and 0 < cls_terms.strike < np.inf,
        message="spot and strike must be positive",
    )
    require(0 < cls_terms.years < np.inf, message="years must be positive")
    require(
        bool(np.isfinite([cls_terms.rate, cls_terms.carry]).all()),
        message="rate and carry must be finite",
    )


@type_checker
def _check_axis(arr_axis: NDArray[np.float64], *, str_name: str) -> None:
    """Refuse an axis that a spline cannot use.

    Parameters
    ----------
    arr_axis : NDArray[np.float64]
        Vertices.
    str_name : str
        What they are, for the message.
    """
    require(
        arr_axis.ndim == 1
        and arr_axis.size >= _INT_MINIMUM_VERTICES
        and bool(np.isfinite(arr_axis).all())
        and bool((np.diff(arr_axis) > 0).all()),
        message=f"{str_name}: at least two finite vertices, rising",
    )


@type_checker
def _volatility_grid(
    arr_deltas: NDArray[np.float64], *, arr_smile: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Return the volatilities to try, steps 1 and 2.

    Parameters
    ----------
    arr_deltas : NDArray[np.float64]
        Deltas of the surface.
    arr_smile : NDArray[np.float64]
        Volatility of each delta at the option's term.

    Returns
    -------
    NDArray[np.float64]
        From the smallest to the largest volatility of the smile.

    Raises
    ------
    UncoveredPositionError
        If the grid reaches its limit, where the document defines no step.
    """
    float_span = float(arr_deltas[-1] - arr_deltas[0])
    int_points = min(
        int(np.floor(float_span / _FLOAT_DELTA_STEP + _FLOAT_NOISE)) + 1, _INT_MAXIMUM_DELTAS
    )
    arr_partition = arr_deltas[0] + np.arange(int_points) * _FLOAT_DELTA_STEP
    arr_volatilities = _spline(arr_deltas, arr_values=arr_smile, arr_points=arr_partition)
    float_low, float_high = float(arr_volatilities.min()), float(arr_volatilities.max())
    float_range = float_high - float_low
    int_count = max(
        int(np.ceil(float_range / _FLOAT_VOLATILITY_STEP + 1 - _FLOAT_NOISE)),
        _INT_MINIMUM_INTERVALS + 1,
    )
    if int_count >= _INT_MAXIMUM_VOLATILITIES:
        raise UncoveredPositionError("the smile is too wide for the grid the document defines")
    float_step = (
        float_range / _INT_MINIMUM_INTERVALS
        if int_count == _INT_MINIMUM_INTERVALS + 1
        else _FLOAT_VOLATILITY_STEP
    )
    return np.minimum(float_low + np.arange(int_count) * float_step, float_high)


@type_checker
def _call_deltas(
    cls_terms: DeltaTerms, *, arr_volatilities: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Return the call delta of the option for each volatility, B3's ``ΔG``.

    Parameters
    ----------
    cls_terms : DeltaTerms
        Terms of the option.
    arr_volatilities : NDArray[np.float64]
        Volatilities to try.

    Returns
    -------
    NDArray[np.float64]
        One delta per volatility.
    """
    arr_deviation = np.maximum(arr_volatilities, _FLOAT_MINIMUM) * np.sqrt(cls_terms.years)
    float_drift = np.log(cls_terms.spot / cls_terms.strike) + (
        cls_terms.rate - cls_terms.carry
    ) * float(cls_terms.years)
    arr_d1 = float_drift / arr_deviation + arr_deviation / 2
    return np.exp(-cls_terms.carry * cls_terms.years) * _normal_cdf(arr_d1)


@type_checker
def _spline(
    arr_axis: NDArray[np.float64],
    *,
    arr_values: NDArray[np.float64],
    arr_points: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Return B3's natural cubic spline, flat beyond the ends and kept within the vertex values.

    Parameters
    ----------
    arr_axis : NDArray[np.float64]
        Vertices, rising.
    arr_values : NDArray[np.float64]
        Value of each vertex, in the first dimension; further dimensions are separate curves.
    arr_points : NDArray[np.float64]
        Where to read. With several curves, one point.

    Returns
    -------
    NDArray[np.float64]
        One value per point, or one per curve.
    """
    arr_second = _second_derivatives(arr_axis, arr_values=arr_values)
    arr_x = np.clip(arr_points, arr_axis[0], arr_axis[-1])
    arr_upper = np.clip(np.searchsorted(arr_axis, arr_x), 1, arr_axis.size - 1)
    arr_lower = arr_upper - 1
    arr_width = arr_axis[arr_upper] - arr_axis[arr_lower]
    arr_a = (arr_axis[arr_upper] - arr_x) / arr_width
    arr_b = 1 - arr_a
    arr_result = (
        arr_a * arr_values[arr_lower]
        + arr_b * arr_values[arr_upper]
        + ((arr_a**3 - arr_a) * arr_second[arr_lower] + (arr_b**3 - arr_b) * arr_second[arr_upper])
        * arr_width**2
        / 6
    )
    return np.clip(arr_result, arr_values.min(axis=0), arr_values.max(axis=0))


@type_checker
def _second_derivatives(
    arr_axis: NDArray[np.float64], *, arr_values: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Return the second derivative of the spline at each vertex, zero at both ends.

    Parameters
    ----------
    arr_axis : NDArray[np.float64]
        Vertices.
    arr_values : NDArray[np.float64]
        Value of each vertex.

    Returns
    -------
    NDArray[np.float64]
        Same shape as the values.
    """
    arr_second, arr_u = _forward_sweep(arr_axis, arr_values=arr_values)
    for int_n in range(arr_axis.size - 2, 0, -1):
        arr_second[int_n] = arr_second[int_n] * arr_second[int_n + 1] + arr_u[int_n]
    return arr_second


@type_checker
def _forward_sweep(
    arr_axis: NDArray[np.float64], *, arr_values: NDArray[np.float64]
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Return the two auxiliary lists of step 2 of the spline.

    Parameters
    ----------
    arr_axis : NDArray[np.float64]
        Vertices.
    arr_values : NDArray[np.float64]
        Value of each vertex.

    Returns
    -------
    tuple[NDArray[np.float64], NDArray[np.float64]]
        ``σ''`` before the back substitution, and ``u``.
    """
    arr_second = np.zeros_like(arr_values, dtype=np.float64)
    arr_u = np.zeros_like(arr_values, dtype=np.float64)
    for int_n in range(1, arr_axis.size - 1):
        float_before = arr_axis[int_n] - arr_axis[int_n - 1]
        float_after = arr_axis[int_n + 1] - arr_axis[int_n]
        float_s = float_before / (float_before + float_after)
        arr_p = float_s * arr_second[int_n - 1] + 2
        arr_second[int_n] = (float_s - 1) / arr_p
        arr_slopes = (arr_values[int_n + 1] - arr_values[int_n]) / float_after - (
            arr_values[int_n] - arr_values[int_n - 1]
        ) / float_before
        arr_u[int_n] = (
            6 * arr_slopes / (float_before + float_after) - float_s * arr_u[int_n - 1]
        ) / arr_p
    return arr_second, arr_u
