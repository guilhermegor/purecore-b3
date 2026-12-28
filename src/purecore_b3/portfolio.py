"""What goes into a margin calculation and what comes out of it.

The fields of :class:`Future` follow the parameters B3 publishes for each instrument group, so a
caller can fill them from B3's daily files.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.4.1, p. 253
   (closeout parameters) and section 7.5.1, p. 333-337 (scenarios).
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=253

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from math import inf
from types import MappingProxyType

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.levels import copy_levels
from purecore_b3._internal.utils.typing import TypeChecker
from purecore_b3._internal.validation import (
    copy_risk_factor,
    require,
    store_fields,
    validate_fields,
)


@dataclass(frozen=True)
class AccrualStarted(metaclass=TypeChecker):
    """A swap future of risk formula ``13`` or ``18`` already accruing, B3's ``T0 < 0``."""


@dataclass(frozen=True, kw_only=True)
class AccrualPending(metaclass=TypeChecker):
    """A swap future of risk formula ``18`` not yet accruing, B3's ``T0 >= 0``.

    Attributes
    ----------
    auction_factor : Decimal
        B3's ``c_start``: the coupon traded at the auction, as the factor for the term from the
        start of accrual to maturity, such as ``1.05``.
    sessions_to_start : int
        B3 trading sessions until accrual starts, counted like the days of the scenarios. It is
        not ``T0``, which counts business days.
    """

    auction_factor: Decimal
    sessions_to_start: int

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or a factor that is not positive."""
        validate_fields(self)
        store_fields(self, dict_values={"sessions_to_start": int(self.sessions_to_start)})
        require(
            self.auction_factor.is_finite() and self.auction_factor > 0,
            message="auction_factor must be positive and finite",
        )


@dataclass(frozen=True, kw_only=True)
class Future(metaclass=TypeChecker):
    """A listed futures contract, with the parameters B3 publishes for it.

    Attributes
    ----------
    symbol : str
        Trading code, such as ``DOLG27``.
    formula_id : int
        B3's risk formula: ``1`` exchange rate, ``6`` DI1, ``8`` index, ``10`` forward curve.
    risk_factors : Mapping[int, str]
        The scenario of each term of the formula, by B3's qualifier: ``0`` underlying price,
        ``1`` interest rate, ``2`` cost of carry, ``7`` forward price, ``9`` spot index. Rates
        and carry are factors for the contract's remaining term, such as ``1.0133``.
    multiplier : Decimal
        Contract multiplier, the ``M`` of the formula.
    trading_unit : Decimal
        Trading unit or notional, the ``N`` of the formula; ``1`` when the formula has none.
    daily_liquidity_limit : Decimal
        Most contracts B3 assumes it can close in one day.
    minimum_closeout_day : int
        First day of the closeout on which the contract can be traded.
    days_to_maturity : int
        Business days until the contract matures.
    near_maturity_days : int
        A contract this close to maturity, or closer, is also left out in a second calculation.
    optimized_closeout : bool
        Whether B3's parameter table puts the contract in a group with optimised closeout.
    start : AccrualStarted | AccrualPending | None
        Only for risk formulas ``13`` and ``18``: whether accrual has started. ``None`` says
        nothing, and those formulas are then not covered.
    """

    symbol: str
    formula_id: int
    risk_factors: Mapping[int, str]
    multiplier: Decimal
    trading_unit: Decimal
    daily_liquidity_limit: Decimal
    minimum_closeout_day: int
    days_to_maturity: int
    near_maturity_days: int
    optimized_closeout: bool
    start: AccrualStarted | AccrualPending | None = None

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or outside its range."""
        validate_fields(self)
        store_fields(
            self,
            dict_values={
                "formula_id": int(self.formula_id),
                "risk_factors": MappingProxyType(
                    dict(
                        copy_risk_factor(int_qualifier, str_factor=str_factor)
                        for int_qualifier, str_factor in self.risk_factors.items()
                    )
                ),
                "minimum_closeout_day": int(self.minimum_closeout_day),
                "days_to_maturity": int(self.days_to_maturity),
                "near_maturity_days": int(self.near_maturity_days),
            },
        )
        dict_valid = {
            "multiplier must be positive and finite": 0 < float(self.multiplier) < inf,
            "trading_unit must be positive and finite": 0 < float(self.trading_unit) < inf,
            "daily_liquidity_limit must be zero or more, and finite": (
                float(self.daily_liquidity_limit) < inf and self.daily_liquidity_limit >= 0
            ),
            "minimum_closeout_day must be positive": self.minimum_closeout_day > 0,
            "days_to_maturity must be positive": self.days_to_maturity > 0,
            "near_maturity_days cannot be negative": self.near_maturity_days >= 0,
        }
        for str_message, bool_valid in dict_valid.items():
            require(bool_valid, message=f"{self.symbol}: {str_message}")


@dataclass(frozen=True)
class Position(metaclass=TypeChecker):
    """Contracts held in one future.

    Attributes
    ----------
    future : Future
        The contract.
    quantity : int
        Contracts, positive when the holder gains with a higher settlement price and negative
        otherwise. For DI1 the settlement price is the unit price (PU), so a holder who gains
        with a higher *rate* has a negative quantity.
    """

    future: Future
    quantity: int

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or a position with no contracts."""
        validate_fields(self)
        store_fields(self, dict_values={"quantity": int(self.quantity)})
        require(self.quantity != 0, message=f"{self.future.symbol}: quantity cannot be zero")


@dataclass(frozen=True, eq=False)
class Scenarios(metaclass=TypeChecker):
    """The path of every risk factor in every scenario.

    Attributes
    ----------
    levels : Mapping[str, NDArray[np.float64]]
        One matrix per risk factor, all with the same shape: a row per scenario and a column per
        day. Column 0 is today's level and column ``t`` is the level on D+t, also after a contract
        matures: a rate or carry factor is always positive. These are levels,
        not shocks. The same row is the same scenario in every matrix. The object keeps its own
        read-only copy.
    """

    levels: Mapping[str, NDArray[np.float64]]

    def __post_init__(self) -> None:
        """Refuse matrices of different shapes, empty, or with a missing value."""
        validate_fields(self)
        dict_copies = {
            str_name: copy_levels(arr_level, str_factor=str_name)
            for str_name, arr_level in self.levels.items()
        }
        store_fields(self, dict_values={"levels": MappingProxyType(dict_copies)})
        require(len(self.levels) > 0, message="scenarios need at least one risk factor")
        set_shapes = {arr_level.shape for arr_level in self.levels.values()}
        require(len(set_shapes) == 1, message="every risk factor needs the same shape")
        tuple_shape = set_shapes.pop()
        require(
            len(tuple_shape) == 2 and tuple_shape[0] >= 1 and tuple_shape[1] >= 2,  # noqa: PLR2004
            message="each risk factor needs scenarios in rows, and today plus a day in columns",
        )
        for str_name, arr_level in self.levels.items():
            require(
                bool((abs(arr_level) < inf).all()),
                message=f"{str_name}: every level must be a finite number",
            )

    @property
    def horizon(self) -> int:
        """Number of days after today.

        Returns
        -------
        int
            The last day of the closeout, B3's ``T``.
        """
        return next(iter(self.levels.values())).shape[1] - 1


@dataclass(frozen=True)
class RiskResult(metaclass=TypeChecker):
    """Margin of a portfolio, in reais. Every amount is zero or positive.

    Amounts are truncated to cents, so the two losses can add up to one cent less than the risk.

    Attributes
    ----------
    risk : Decimal
        Margin the portfolio needs before any collateral, B3's residual risk.
    permanent_loss : Decimal
        Part of the risk still lost when the closeout ends.
    transitory_loss : Decimal
        Part of the risk that is only a temporary need of cash during the closeout.
    worst_scenario : int
        Row of :attr:`Scenarios.levels` that gives this risk, counted from 0.
    left_out : tuple[str, ...]
        Contracts near maturity left out of the worst portfolio; empty when it is the whole one.
    """

    risk: Decimal
    permanent_loss: Decimal
    transitory_loss: Decimal
    worst_scenario: int
    left_out: tuple[str, ...]

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type."""
        validate_fields(self)
