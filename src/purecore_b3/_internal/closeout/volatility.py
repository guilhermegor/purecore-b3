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
_INT_BLOCK = 512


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
        Annual volatility as a fraction: a row per term and a column per delta, shared by every
        scenario, or one such matrix per scenario in a first dimension.
    """

    deltas: NDArray[np.float64]
    business_days: NDArray[np.float64]
    volatilities: NDArray[np.float64]


@dataclass(frozen=True, kw_only=True, eq=False)
class DeltaTerms(metaclass=TypeChecker):
    """What the delta of an option depends on, besides its volatility.

    Attributes
    ----------
    spot : float | NDArray[np.float64]
        Price of the underlying as the pricing formula uses it, one or one per scenario: times
        ``N`` in formulas ``60`` and ``67``, and times ``I`` in ``70``.
    strike : float
        Exercise price.
    rate : float | NDArray[np.float64]
        Interest rate, annual and continuously compounded, one or one per scenario.
    carry : float | NDArray[np.float64]
        Cost of carry, annual and continuously compounded, one or one per scenario.
    years : float
        Time to maturity in the delta formula.
    """

    spot: float | NDArray[np.float64]
    strike: float
    rate: float | NDArray[np.float64]
    carry: float | NDArray[np.float64]
    years: float


@type_checker
def implied_volatility(
    surface: VolatilitySurface, *, cls_terms: DeltaTerms, business_days: int
) -> float:
    """Return the volatility of one option in one scenario, calls and puts alike.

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
    """
    arr_volatilities = implied_volatilities(
        surface, cls_terms=cls_terms, business_days=business_days
    )
    require(arr_volatilities.size == 1, message="implied_volatility reads one scenario")
    return float(arr_volatilities[0])


@type_checker
def implied_volatilities(
    surface: VolatilitySurface, *, cls_terms: DeltaTerms, business_days: int
) -> NDArray[np.float64]:
    """Return the volatility of one option in every scenario of one day.

    Parameters
    ----------
    surface : VolatilitySurface
        The surface of the underlying, shared or one per scenario.
    cls_terms : DeltaTerms
        Terms of the option.
    business_days : int
        Business days to maturity, where the surface is read.

    Returns
    -------
    NDArray[np.float64]
        Annual volatility as a fraction, one per scenario.

    Raises
    ------
    UncoveredPositionError
        If in some scenario the document gives no grid for the smile, or two volatilities agree
        equally well. The message names the first such scenario, counted from 0.
    """
    int_count = _check_inputs(surface, cls_terms=cls_terms, business_days=business_days)
    arr_spot, arr_rate, arr_carry = (
        np.broadcast_to(np.asarray(obj_value, dtype=np.float64), (int_count,))
        for obj_value in (cls_terms.spot, cls_terms.rate, cls_terms.carry)
    )
    arr_smiles = np.broadcast_to(
        _smiles(surface, business_days=business_days), (int_count, surface.deltas.size)
    )
    return np.concatenate(
        [
            _search(
                surface.deltas,
                arr_smiles=arr_smiles[int_first : int_first + _INT_BLOCK],
                cls_terms=DeltaTerms(
                    spot=arr_spot[int_first : int_first + _INT_BLOCK],
                    strike=cls_terms.strike,
                    rate=arr_rate[int_first : int_first + _INT_BLOCK],
                    carry=arr_carry[int_first : int_first + _INT_BLOCK],
                    years=cls_terms.years,
                ),
                int_first=int_first,
            )
            for int_first in range(0, int_count, _INT_BLOCK)
        ]
    )


@type_checker
def _smiles(surface: VolatilitySurface, *, business_days: int) -> NDArray[np.float64]:
    """Return the volatility of each delta at the option's term, step 1.

    Parameters
    ----------
    surface : VolatilitySurface
        The surface.
    business_days : int
        Business days to maturity.

    Returns
    -------
    NDArray[np.float64]
        A row per surface and a column per delta.
    """
    int_terms, int_deltas = surface.business_days.size, surface.deltas.size
    arr_values = np.asarray(surface.volatilities, dtype=np.float64).reshape(
        -1, int_terms, int_deltas
    )
    return _spline(
        surface.business_days,
        arr_values=arr_values.swapaxes(1, 2).reshape(-1, int_terms),
        arr_points=np.full((1, 1), float(business_days)),
    ).reshape(-1, int_deltas)


@type_checker
def _search(
    arr_deltas: NDArray[np.float64],
    *,
    arr_smiles: NDArray[np.float64],
    cls_terms: DeltaTerms,
    int_first: int,
) -> NDArray[np.float64]:
    """Return the volatility of a block of scenarios, steps 2 to 4.

    Parameters
    ----------
    arr_deltas : NDArray[np.float64]
        Deltas of the surface.
    arr_smiles : NDArray[np.float64]
        A row per scenario and a column per delta.
    cls_terms : DeltaTerms
        Terms of the option in these scenarios.
    int_first : int
        Scenario of the first row.

    Returns
    -------
    NDArray[np.float64]
        One volatility per scenario.
    """
    arr_grid = _volatility_grid(arr_deltas, arr_smiles=arr_smiles, int_first=int_first)
    arr_points = _call_deltas(cls_terms, arr_volatilities=arr_grid)
    arr_errors = (
        arr_grid - _spline(arr_deltas, arr_values=arr_smiles, arr_points=arr_points)
    ) ** 2
    _require_scenarios(
        np.isfinite(arr_errors).all(axis=1),
        message="the delta of the option is not a number for these terms",
        int_first=int_first,
    )
    arr_is_best = arr_errors == arr_errors.min(axis=1, keepdims=True)
    arr_low = np.where(arr_is_best, arr_grid, np.inf).min(axis=1)
    arr_high = np.where(arr_is_best, arr_grid, -np.inf).max(axis=1)
    _require_scenarios(
        arr_high - arr_low <= _FLOAT_NOISE,
        message="two volatilities agree equally well with the surface",
        int_first=int_first,
    )
    return arr_low


@type_checker
def _require_scenarios(arr_covered: NDArray[np.bool_], *, message: str, int_first: int) -> None:
    """Raise, naming the first scenario the document does not cover.

    Parameters
    ----------
    arr_covered : NDArray[np.bool_]
        One flag per scenario of a block.
    message : str
        The problem.
    int_first : int
        Scenario of the first flag.

    Raises
    ------
    UncoveredPositionError
        If some flag is false.
    """
    if not arr_covered.all():
        raise UncoveredPositionError(
            f"scenario {int_first + int(np.argmin(arr_covered))}: {message}"
        )


@type_checker
def di_delta_terms(
    *,
    long_future: float | NDArray[np.float64],
    short_future: float | NDArray[np.float64],
    strike_rate: float,
    rate: float | NDArray[np.float64],
    calendar_days: tuple[int, int],
    business_days: tuple[int, int],
) -> DeltaTerms:
    """Return the delta terms of an option on the DI1 future, formula of p. 70.

    Parameters
    ----------
    long_future : float | NDArray[np.float64]
        Unit price of the underlying future, B3's ``F``.
    short_future : float | NDArray[np.float64]
        Unit price of the future that matures with the option, B3's ``K``.
    strike_rate : float
        Exercise rate, annual, as a fraction.
    rate : float | NDArray[np.float64]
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
    require(bool(np.all(long_future > 0)), message="the long future must be positive")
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
def _check_inputs(surface: VolatilitySurface, *, cls_terms: DeltaTerms, business_days: int) -> int:
    """Refuse a surface or a term that would give a wrong volatility with no error.

    Parameters
    ----------
    surface : VolatilitySurface
        The surface.
    cls_terms : DeltaTerms
        Terms of the option.
    business_days : int
        Business days to maturity.

    Returns
    -------
    int
        Number of scenarios.
    """
    _check_axis(surface.deltas, str_name="deltas")
    _check_axis(surface.business_days, str_name="business days")
    require(
        bool(surface.deltas[0] >= 0 and surface.deltas[-1] <= 1),
        message="deltas must be from 0 to 1",
    )
    require(business_days > 0, message="business days must be positive")
    require(0 <= cls_terms.strike < np.inf, message="strike cannot be negative")
    require(0 < cls_terms.years < np.inf, message="years must be positive")
    int_surfaces = _check_surface(surface)
    list_sizes = [
        int_surfaces,
        *map(_check_term, (cls_terms.spot, cls_terms.rate, cls_terms.carry)),
    ]
    int_count = max(list_sizes)
    require(
        set(list_sizes) <= {1, int_count}, message="every input must have one value per scenario"
    )
    require(
        bool((np.asarray(cls_terms.spot) > 0).all() and np.isfinite(cls_terms.spot).all()),
        message="spot and strike must be positive",
    )
    require(
        bool(np.isfinite(cls_terms.rate).all() and np.isfinite(cls_terms.carry).all()),
        message="rate and carry must be finite",
    )
    return int_count


@type_checker
def _check_surface(surface: VolatilitySurface) -> int:
    """Refuse a volatility that is missing, negative or infinite, naming its scenario.

    Parameters
    ----------
    surface : VolatilitySurface
        The surface.

    Returns
    -------
    int
        Number of surfaces.
    """
    tuple_shape = (surface.business_days.size, surface.deltas.size)
    require(
        surface.volatilities.ndim in {2, 3}
        and surface.volatilities.shape[-2:] == tuple_shape
        and surface.volatilities.size > 0,
        message="volatilities: a row per term and a column per delta",
    )
    require(
        not np.ma.is_masked(surface.volatilities),
        message="volatilities must be zero or more, and finite",
    )
    arr_values = surface.volatilities.reshape(-1, *tuple_shape)
    arr_is_valid = ((arr_values >= 0) & (arr_values < np.inf)).all(axis=(1, 2))
    require(
        bool(arr_is_valid.all()),
        message=f"scenario {int(np.argmin(arr_is_valid))}: "
        "volatilities must be zero or more, and finite",
    )
    return int(arr_values.shape[0])


@type_checker
def _check_term(obj_value: float | NDArray[np.float64]) -> int:
    """Return how many scenarios a term has, refusing more than one dimension.

    Parameters
    ----------
    obj_value : float | NDArray[np.float64]
        One value, or one per scenario.

    Returns
    -------
    int
        Number of values.
    """
    require(
        np.ndim(obj_value) <= 1 and np.size(obj_value) > 0 and not np.ma.is_masked(obj_value),
        message="every input must have one value per scenario",
    )
    return int(np.size(obj_value))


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
        and not np.ma.is_masked(arr_axis)
        and arr_axis.size >= _INT_MINIMUM_VERTICES
        and bool(np.isfinite(arr_axis).all())
        and bool((np.diff(arr_axis) > 0).all()),
        message=f"{str_name}: at least two finite vertices, rising",
    )


@type_checker
def _volatility_grid(
    arr_deltas: NDArray[np.float64], *, arr_smiles: NDArray[np.float64], int_first: int
) -> NDArray[np.float64]:
    """Return the volatilities to try in each scenario, step 2.

    Parameters
    ----------
    arr_deltas : NDArray[np.float64]
        Deltas of the surface.
    arr_smiles : NDArray[np.float64]
        Volatility of each delta at the option's term, a row per scenario.
    int_first : int
        Scenario of the first row.

    Returns
    -------
    NDArray[np.float64]
        A row per scenario, from the smallest to the largest volatility of its smile. A shorter
        grid repeats its last value.
    """
    float_span = float(arr_deltas[-1] - arr_deltas[0])
    int_points = min(
        int(np.floor(float_span / _FLOAT_DELTA_STEP + _FLOAT_NOISE)) + 1, _INT_MAXIMUM_DELTAS
    )
    arr_partition = arr_deltas[0] + np.arange(int_points) * _FLOAT_DELTA_STEP
    arr_values = _spline(arr_deltas, arr_values=arr_smiles, arr_points=arr_partition[np.newaxis])
    arr_low, arr_high = arr_values.min(axis=1), arr_values.max(axis=1)
    arr_range = arr_high - arr_low
    arr_counts = np.maximum(
        np.ceil(arr_range / _FLOAT_VOLATILITY_STEP + 1 - _FLOAT_NOISE).astype(np.int64),
        _INT_MINIMUM_INTERVALS + 1,
    )
    _require_scenarios(
        arr_counts < _INT_MAXIMUM_VOLATILITIES,
        message="the smile is too wide for the grid the document defines",
        int_first=int_first,
    )
    arr_step = np.where(
        arr_counts == _INT_MINIMUM_INTERVALS + 1,
        arr_range / _INT_MINIMUM_INTERVALS,
        _FLOAT_VOLATILITY_STEP,
    )
    arr_index = np.minimum(np.arange(arr_counts.max()), arr_counts[:, np.newaxis] - 1)
    return np.minimum(
        arr_low[:, np.newaxis] + arr_index * arr_step[:, np.newaxis], arr_high[:, np.newaxis]
    )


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
        A row per scenario of volatilities to try.

    Returns
    -------
    NDArray[np.float64]
        One delta per volatility.
    """
    arr_spot, arr_rate, arr_carry = (
        np.atleast_1d(np.asarray(obj_value, dtype=np.float64))[:, np.newaxis]
        for obj_value in (cls_terms.spot, cls_terms.rate, cls_terms.carry)
    )
    arr_deviation = np.maximum(arr_volatilities, _FLOAT_MINIMUM) * np.sqrt(cls_terms.years)
    float_strike = max(cls_terms.strike, _FLOAT_MINIMUM)
    arr_drift = np.log(arr_spot / float_strike) + (arr_rate - arr_carry) * cls_terms.years
    arr_d1 = arr_drift / arr_deviation + arr_deviation / 2
    return np.exp(-arr_carry * cls_terms.years) * _normal_cdf(arr_d1)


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
        A row per curve and a column per vertex.
    arr_points : NDArray[np.float64]
        Where to read: a row per curve, or one row for all of them.

    Returns
    -------
    NDArray[np.float64]
        A row per curve and a column per point.
    """
    arr_second = _second_derivatives(arr_axis, arr_values=arr_values.T).T
    arr_x = np.clip(arr_points, arr_axis[0], arr_axis[-1])
    arr_upper = np.clip(np.searchsorted(arr_axis, arr_x), 1, arr_axis.size - 1)
    arr_lower = arr_upper - 1
    arr_width = arr_axis[arr_upper] - arr_axis[arr_lower]
    arr_a = (arr_axis[arr_upper] - arr_x) / arr_width
    arr_b = 1 - arr_a
    arr_result = (
        arr_a * np.take_along_axis(arr_values, arr_lower, axis=1)
        + arr_b * np.take_along_axis(arr_values, arr_upper, axis=1)
        + (
            (arr_a**3 - arr_a) * np.take_along_axis(arr_second, arr_lower, axis=1)
            + (arr_b**3 - arr_b) * np.take_along_axis(arr_second, arr_upper, axis=1)
        )
        * arr_width**2
        / 6
    )
    return np.clip(
        arr_result, arr_values.min(axis=1, keepdims=True), arr_values.max(axis=1, keepdims=True)
    )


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
