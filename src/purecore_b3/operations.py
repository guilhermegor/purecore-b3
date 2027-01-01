"""The operations of the optimised closeout, as a caller describes them.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.4.2.7,
   p. 317-332.
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=317

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from purecore_b3._internal.utils.typing import TypeChecker


@dataclass(frozen=True, kw_only=True)
class Structured(metaclass=TypeChecker):
    """A structured operation, such as an FRC.

    Attributes
    ----------
    long_leg : str
        Instrument whose position the operation closes.
    short_legs : Sequence[str]
        The short leg on each day, D+1 to D+T.
    daily_limits : Sequence[int]
        Most operations on each day, D+1 to D+T.
    """

    long_leg: str
    short_legs: Sequence[str]
    daily_limits: Sequence[int]


@dataclass(frozen=True, kw_only=True)
class Rolling(metaclass=TypeChecker):
    """A structured rolling operation, such as the DR1.

    Attributes
    ----------
    short_leg : str
        The maturity rolled out of.
    long_leg : str
        The maturity rolled into.
    day : int
        The only day, D+t, on which it is traded, before the last day of the horizon.
    limit : int
        Most operations on that day.
    """

    short_leg: str
    long_leg: str
    day: int
    limit: int
