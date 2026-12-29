"""The factor or price of a contract's remaining term, read from a curve by vertex.

B3 publishes scenarios of rates and prices by curve vertex. A contract needs them at its own
maturity, and :class:`~purecore_b3.portfolio.Scenarios` holds rates and carry as factors for that
term. For a rate curve: convert each vertex with :func:`convert_rates`, then read the term with
:func:`interpolate_curve`. A forward price curve needs only the second step.

Version 1.22 also prints a "linear (360)" interpolation for simple 360 rates and does not say which
curves use it. It is not implemented: see ``docs/decisions.md``.

References
----------
.. [1] B3. *CORE – Fórmulas e Mapeamentos*, v1.22, December 2026, section 6.3, p. 95-96 (rate
   conversion), and section 6.4 a, p. 96-97 (forward interpolation).
   https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=95

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.interpolation import compound_rates, interpolate_forward
from purecore_b3._internal.utils.typing import type_checker


__all__ = [
    "convert_rates",
    "interpolate_curve",
]


@type_checker
def convert_rates(
    rates: NDArray[np.float64],
    *,
    days: Sequence[int],
    year_base: int,
    compounding: Literal["simple", "compound"],
) -> NDArray[np.float64]:
    """Turn annual rates into the factor of each vertex's term.

    Parameters
    ----------
    rates : NDArray[np.float64]
        Annual rates as fractions (``0.1366`` is 13.66%), with the vertex on the last axis.
    days : Sequence[int]
        Days of each vertex on the curve's base: business days when ``year_base`` is 252, and
        calendar days when it is 360.
    year_base : int
        Days of the year, ``252`` or ``360``.
    compounding : Literal['simple', 'compound']
        Capitalization of the curve.

    Returns
    -------
    NDArray[np.float64]
        Factors with the shape of ``rates``. A rate at or below the lowest one of the formula
        gives B3's minimum value, ``1e-7``.

    Raises
    ------
    ValueError
        If a rate is missing or not finite, the sizes do not match, a number of days is not
        positive, the year base is another one, there is no vertex, a factor does not fit a
        float, or a simple rate is so close to its limit that the factor is under the
        minimum value.
    TypeError
        If ``compounding`` is another word, a day is not an integer, or ``days`` is not a
        sequence. A NumPy array is not one: pass ``array.tolist()``.
    """
    return compound_rates(
        rates, list_days=days, int_base=year_base, bool_simple=compounding == "simple"
    )


@type_checker
def interpolate_curve(
    values: NDArray[np.float64], *, vertex_days: Sequence[int], target_days: Sequence[int]
) -> NDArray[np.float64]:
    """Read every scenario's curve of each day at the contract's remaining term.

    Parameters
    ----------
    values : NDArray[np.float64]
        Prices, or factors for each vertex's term, with shape ``(scenarios, days, vertices)``.
    vertex_days : Sequence[int]
        Days of each vertex on the curve's interpolation base, increasing.
    target_days : Sequence[int]
        Days left to maturity in each day of ``values``, on the same base. Column ``t`` is B3's
        ``t``-th trading session after the calculation date, and its term is counted from the date
        of that session, so a business day with no session counts too. After 2026-12-23 a contract
        26 business days from maturity takes ``[26, 24, 23, 22, 20]``, not
        ``[26, 25, 24, 23, 22]``. This is a reading that no B3 document states: see
        ``docs/decisions.md``. :func:`~purecore_b3.calendar.count_closeout_terms` counts these
        terms from the dates.

    Returns
    -------
    NDArray[np.float64]
        A row per scenario and a column per day, ready for ``Scenarios``.

    Raises
    ------
    ValueError
        If a value is missing, not finite or not positive, the sizes do not match, or the vertex
        days are not positive and increasing, or two vertices around a target are so far
        apart that their ratio loses precision.
    TypeError
        If a day is not an integer, or a list of days is not a sequence. A NumPy array is not
        one: pass ``array.tolist()``.
    UncoveredPositionError
        If a target is before the first vertex or after the last one.
    """
    return interpolate_forward(values, list_vertex_days=vertex_days, list_target_days=target_days)
