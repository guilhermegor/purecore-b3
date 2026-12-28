"""Collateral, liquidity resource and collateral balance of CORE0.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.6.5.1,
   p. 339-340 (liquidity resource), 7.7.1, p. 344-347, and 7.7.2, p. 347-348 (balance).
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=339

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from purecore_b3._internal.utils.typing import TypeChecker, validate_type
from purecore_b3._internal.validation import require, require_amount, validate_fields
from purecore_b3.core0.assets import Asset


@dataclass(frozen=True, kw_only=True)
class CollateralAsset(metaclass=TypeChecker):
    """Stocks or fixed income ETF shares deposited as collateral.

    B3 gives no value to what exceeds its deposit limits (Manual, section 6.3): pass only the
    quantity it accepts.

    The cover of a covered sale or of a covered borrowed asset is not collateral. Listing the same
    units here too lowers the margin twice, and the package cannot notice it.

    Attributes
    ----------
    asset : Asset
        What is deposited.
    quantity : int
        Units.
    liquid : bool
        Whether B3 lists it as liquid collateral. There is no default.
    """

    asset: Asset
    quantity: int
    liquid: bool

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or a quantity out of range."""
        validate_fields(self)
        require(
            0 < self.quantity <= 10**15,
            message=f"{self.asset.symbol}: collateral quantity must be from 1 to 10**15",
        )


@dataclass(frozen=True, kw_only=True)
class LiquidityLimit(metaclass=TypeChecker):
    """Liquidity resource of the customer, when no position is eligible for it.

    Illiquid collateral counts only up to this amount.

    Attributes
    ----------
    limit : Decimal
        The customer's ``VRL`` of CORE0, in reais, set by the participant up to B3's maximum.
    """

    limit: Decimal

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or a bad limit."""
        validate_fields(self)
        require_amount(self.limit, name="limit")


@dataclass(frozen=True, kw_only=True)
class LiquidityResource(LiquidityLimit):
    """Liquidity resource (RL) available for one group of eligible positions.

    B3's risk model parameter table says which instruments are eligible, and in which group.
    Only one group is covered.

    Attributes
    ----------
    limit : Decimal
        The customer's ``VRL`` of CORE0, in reais, set by the participant up to B3's maximum.
    eligible : frozenset[str]
        Symbols of the positions in the eligible group.
    """

    eligible: frozenset[str]

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type, a bad limit or an empty group."""
        super().__post_init__()
        for str_symbol in self.eligible:
            validate_type(str_symbol, expected_type=str, param_name="eligible")
        require(len(self.eligible) > 0, message="eligible cannot be empty")


@dataclass(frozen=True, kw_only=True)
class CollateralBalance(metaclass=TypeChecker):
    """Collateral balance of a customer, in reais.

    Amounts are truncated to cents.

    Attributes
    ----------
    balance : Decimal
        Excess of collateral when positive, and deficit when negative, B3's ``S``.
    margin_call : Decimal
        The deficit as a positive amount, zero when there is none. B3's residual risk.
    permanent_loss : Decimal
        Part of the margin call still lost when the closeout ends.
    transitory_loss : Decimal
        Part of the margin call that is only a temporary need of cash during the closeout.
    worst_scenario : int
        Row of :attr:`~purecore_b3.portfolio.Scenarios.levels` the balance comes from, counted
        from 0.
    left_out : tuple[str, ...]
        Symbols of the contracts near maturity, and of the assets with a settlement on D+1, that
        the worst portfolio leaves out; empty when it is the whole one.
    """

    balance: Decimal
    margin_call: Decimal
    permanent_loss: Decimal
    transitory_loss: Decimal
    worst_scenario: int
    left_out: tuple[str, ...]

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type."""
        validate_fields(self)
