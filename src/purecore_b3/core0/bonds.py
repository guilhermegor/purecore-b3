"""Private fixed income spot trades of one customer.

A trade settles on D+1 and is closed by the opposite trade, at the price of the scenario. Of fixed
income, securities lending, repos, public bonds and delivery failures are not covered.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.4.2.3,
   p. 280-281.
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=280
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.bonds import measure_bond_trades
from purecore_b3._internal.utils.typing import TypeChecker, type_checker
from purecore_b3._internal.validation import require, require_amount
from purecore_b3.core0.assets import _check_fields, _require_quantity
from purecore_b3.errors import UncoveredPositionError


@dataclass(frozen=True, kw_only=True)
class PrivateBond(metaclass=TypeChecker):
    """A private fixed income security, such as a debenture.

    Attributes
    ----------
    symbol : str
        Trading code.
    risk_factor : str
        The scenario of its price, in reais per unit.
    daily_liquidity_limit : Decimal
        Units that can be traded on one day. A fraction of a unit is dropped.
    independent : bool
        Whether B3 marks the factor of its price as independent. There is no default.
    independent_set : str | None
        Label of the independent set of factors it belongs to. ``None`` states there is none;
        there is no default.
    """

    symbol: str
    risk_factor: str
    daily_liquidity_limit: Decimal
    independent: bool
    independent_set: str | None

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or outside its range."""
        _check_fields(self)
        require_amount(self.daily_liquidity_limit, name=f"{self.symbol}: daily_liquidity_limit")
        require(
            self.independent_set is None
            or (self.independent_set == self.independent_set.strip() != ""),
            message=f"{self.symbol}: independent_set cannot be blank or have surrounding spaces",
        )


@dataclass(frozen=True, kw_only=True)
class BondTrade(metaclass=TypeChecker):
    """A spot trade in a private bond that settles on D+1.

    A trade that has settled, or settles on another day, is not a ``BondTrade``: nothing here can
    tell, and its margin would be wrong.

    Attributes
    ----------
    bond : PrivateBond
        What was traded.
    quantity : int
        Units, positive when bought and negative when sold.
    price : Decimal
        Reais per unit, not a percentage of face value.
    delivery_failure : bool
        Whether it is the position of a failed delivery, which is not covered.
    """

    bond: PrivateBond
    quantity: int
    price: Decimal
    delivery_failure: bool = False

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or outside its range."""
        _check_fields(self, "quantity")
        _require_quantity(self.quantity, str_symbol=self.bond.symbol)
        require_amount(self.price, name=f"{self.bond.symbol}: price")

    @property
    def settles_first_day(self) -> bool:
        """Whether it settles on D+1.

        Returns
        -------
        bool
            It does.
        """
        return True


@type_checker
def _refuse(bool_uncovered: bool, *, message: str) -> None:
    """Raise for what this version does not cover.

    Parameters
    ----------
    bool_uncovered : bool
        Whether it is not covered.
    message : str
        The reason, for the caller.

    Raises
    ------
    UncoveredPositionError
        If it is not covered.
    """
    if bool_uncovered:
        raise UncoveredPositionError(message)


@type_checker
def _close_bond(
    trades: Sequence[BondTrade], *, prices: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Return the cash of closing the trades of one bond together.

    Parameters
    ----------
    trades : Sequence[BondTrade]
        Trades of one bond, at least one.
    prices : NDArray[np.float64]
        Price of the bond: a row per scenario, and a column per day from today to ``T``.

    Returns
    -------
    NDArray[np.float64]
        Reais: a row per scenario, and a column per day from D+1.

    Raises
    ------
    ValueError
        If the trades are not of one bond.
    UncoveredPositionError
        If the bond is independent, a trade is a delivery failure, or the net quantity is above
        the daily limit.
    """
    require(
        len({cls_trade.bond for cls_trade in trades}) == 1,
        message="the trades closed together must be of one bond",
    )
    cls_bond = trades[0].bond
    _refuse(
        cls_bond.independent or cls_bond.independent_set is not None,
        message=f"{cls_bond.symbol}: a private bond with an independent factor or set is not "
        "covered, its own scenario search is not wired",
    )
    _refuse(
        any(cls_trade.delivery_failure for cls_trade in trades),
        message=f"{cls_bond.symbol}: a delivery failure of a private bond is not covered, the "
        "manual describes no treatment for it",
    )
    _refuse(
        abs(sum(cls_trade.quantity for cls_trade in trades)) > int(cls_bond.daily_liquidity_limit),
        message=f"{cls_bond.symbol}: a quantity above the daily liquidity limit is not covered, "
        "section 7.4.2.3 does not say how it is split over days",
    )
    return measure_bond_trades(
        [(cls_trade.quantity, float(cls_trade.price)) for cls_trade in trades], prices=prices
    )
