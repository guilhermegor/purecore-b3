"""Assets deposited as collateral in CORE0.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.6.5.1,
   p. 339-340 (liquidity resource), 7.7.1, p. 344-347, and 7.7.2, p. 347-348 (balance).
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=339

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from dataclasses import dataclass

from purecore_b3._internal.utils.typing import TypeChecker
from purecore_b3._internal.validation import require
from purecore_b3.core0.assets import Asset, _check_fields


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
        _check_fields(self, "quantity")
        require(
            0 < self.quantity <= 10**15,
            message=f"{self.asset.symbol}: collateral quantity must be from 1 to 10**15",
        )
