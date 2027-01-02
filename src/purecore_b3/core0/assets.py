"""Stocks, forwards and securities lending of one customer.

Each position says what it delivers, receives and pays. The positions of one asset are closed
together. Days count from D+1 as ``1``.

A spot trade whose collateral the broker posts is left out of the customer's portfolio.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, sections 1.2.1,
   p. 12-13, 3.4, p. 82, 7.4.2.2, p. 263-280, 7.4.2.4, p. 281-294, 7.4.2.6, p. 300-312, and
   7.6.7, p. 341.
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=305

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.assets import (
    Movement,
    close_asset,
    delivers_late,
    find_borrowed_return_day,
    find_forward_purchase_day,
    find_lent_return_day,
    find_trades,
    measure_forward_shortfall,
    measure_repurchases,
)
from purecore_b3._internal.closeout.independent import fix_levels, measure_exposure
from purecore_b3._internal.utils.typing import TypeChecker, type_checker, validate_type
from purecore_b3._internal.validation import (
    require,
    require_amount,
    store_fields,
    validate_fields,
)
from purecore_b3.errors import UncoveredPositionError
from purecore_b3.portfolio import Scenarios


_INT_LARGEST_QUANTITY = 10**15
_INT_REPO_DAY = 6


@type_checker
def _check_fields(cls_instance: object, *tuple_integers: str) -> None:
    """Refuse a field of the wrong type, and keep the integer ones as plain ``int``.

    A NumPy integer is accepted, and its comparisons would give a NumPy ``bool``.

    Parameters
    ----------
    cls_instance : object
        The object being built.
    *tuple_integers : str
        Fields that hold an integer or ``None``.
    """
    validate_fields(cls_instance)
    dict_values = {str_name: getattr(cls_instance, str_name) for str_name in tuple_integers}
    store_fields(
        cls_instance,
        dict_values={
            str_name: None if obj_value is None else int(obj_value)
            for str_name, obj_value in dict_values.items()
        },
    )


@dataclass(frozen=True, kw_only=True)
class Asset(metaclass=TypeChecker):
    """A stock, or a share of a fixed income ETF, that positions deliver or receive.

    Attributes
    ----------
    symbol : str
        Trading code, such as ``PETR4``.
    risk_factor : str
        The scenario of its price.
    settlement_days : int
        Settlement days of a spot trade: ``2`` for stocks and ``1`` for fixed income ETF shares.
    daily_liquidity_limit : Decimal
        Units that can be traded on one day. A fraction of a unit is dropped.
    independent : bool
        Whether B3 marks the factor of its price as independent, as in
        :attr:`~purecore_b3.portfolio.Future.independent_factors`. There is no default. A
        declared factor needs an entry in :attr:`~purecore_b3.portfolio.Scenarios.envelopes`.
    independent_set : str | None
        Label of the independent set of factors it belongs to, as in
        :attr:`~purecore_b3.portfolio.Future.independent_set`. ``None`` states there is none;
        there is no default.
    """

    symbol: str
    risk_factor: str
    settlement_days: int
    daily_liquidity_limit: Decimal
    independent: bool
    independent_set: str | None

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or outside its range."""
        _check_fields(self, "settlement_days")
        require_amount(self.daily_liquidity_limit, name=f"{self.symbol}: daily_liquidity_limit")
        require(
            self.settlement_days in {1, 2},
            message=f"{self.symbol}: settlement_days must be 1 or 2",
        )
        require(
            self.independent_set is None
            or (self.independent_set == self.independent_set.strip() != ""),
            message=f"{self.symbol}: independent_set cannot be blank or have surrounding spaces",
        )

    @property
    def borrower_recall_days(self) -> int:
        """Days from a recall to the delivery by the borrower.

        Returns
        -------
        int
            The settlement days.
        """
        return self.settlement_days

    @property
    def lender_recall_days(self) -> int:
        """Days from a recall to the receipt by the lender.

        Returns
        -------
        int
            One more than the settlement days.
        """
        return self.settlement_days + 1


@dataclass(frozen=True)
class _Projection(metaclass=TypeChecker):
    """What one position brings to the closeout of its asset.

    Attributes
    ----------
    movements : tuple[Movement, ...]
        Settlements of the asset.
    cash : tuple[tuple[int, float], ...]
        Day and amount of what settles in money only.
    forwards : tuple[tuple[int, float, str], ...]
        Quantity, price and interest factor of each sale that a forward purchase closes.
    repurchases : tuple[tuple[int, int, float, float], ...]
        Day, quantity and both average prices of each repurchase to be reversed.
    """

    movements: tuple[Movement, ...] = ()
    cash: tuple[tuple[int, float], ...] = ()
    forwards: tuple[tuple[int, float, str], ...] = ()
    repurchases: tuple[tuple[int, int, float, float], ...] = ()


@dataclass(frozen=True, kw_only=True)
class PublicBond(metaclass=TypeChecker):
    """A federal government bond that a securities lending contract lends.

    Only a :class:`Loan` and a :class:`Repo` take it: spot trades, forwards and collateral in
    public bonds are not covered.

    Attributes
    ----------
    symbol : str
        Code of the bond and its maturity.
    risk_factor : str
        The scenario of its price, in reais per unit.
    daily_liquidity_limit : Decimal
        Units that can be traded on one day. A fraction of a unit is dropped.
    independent : bool
        Whether B3 marks the factor of its price as independent, which is not covered. There is
        no default.
    independent_set : str | None
        Label of its independent set of factors, which is not covered. ``None`` states there is
        none; there is no default.

    References
    ----------
    .. [1] B3. *Manual de Administração de Risco da Câmara B3*, 30/11/2026, section 7.4.2.4
       (e), p. 322-324.
       https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=322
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

    @property
    def settlement_days(self) -> int:
        """Settlement days of a spot trade.

        Returns
        -------
        int
            One.
        """
        return 1

    @property
    def borrower_recall_days(self) -> int:
        """Days from a recall to the delivery by the borrower, figure 7.58.

        Returns
        -------
        int
            Four.
        """
        return 4

    @property
    def lender_recall_days(self) -> int:
        """Days from a recall to the receipt by the lender, figure 7.60.

        Returns
        -------
        int
            Four.
        """
        return 4


@dataclass(frozen=True, kw_only=True)
class SpotTrade(metaclass=TypeChecker):
    """A trade in the spot market, or a delivery failure position.

    A purchase that has settled requires no margin and takes part in nothing: the stock it
    brought covers no other position unless a sale is marked as covered.

    Attributes
    ----------
    asset : Asset
        What was traded.
    quantity : int
        Units, positive when bought and negative when sold.
    settled : bool
        Whether the trade has already settled. There is no default.
    settlement_day : int | None
        Day it settles, from ``1`` to the settlement days. Required when not settled.
    price : Decimal | None
        Reais per unit. Required when not settled.
    covered : bool
        Whether a sale has the asset set aside for it.
    """

    asset: Asset
    quantity: int
    settled: bool
    settlement_day: int | None = None
    price: Decimal | None = None
    covered: bool = False

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type, a missing term or a term out of range."""
        _check_fields(self, "quantity", "settlement_day")
        _require_quantity(self.quantity, str_symbol=self.asset.symbol)
        require(
            not self.covered or self.quantity < 0,
            message=f"{self.asset.symbol}: only a sale can be covered",
        )
        require(
            not self.settled or self.settlement_day is None,
            message=f"{self.asset.symbol}: a settled trade has no settlement_day",
        )
        if not self.settled:
            _find_terms(self)

    @property
    def settles_first_day(self) -> bool:
        """Whether it settles on D+1.

        Returns
        -------
        bool
            It does.
        """
        return not self.settled and self.settlement_day == 1

    def project(self, *, horizon: int) -> _Projection:
        """Return what the trade brings to the closeout.

        Parameters
        ----------
        horizon : int
            Last day of the closeout.

        Returns
        -------
        _Projection
            Nothing when it has settled.
        """
        if self.settled:
            return _Projection()
        return _project_open_trade(self)


@type_checker
def _require_quantity(int_quantity: int, *, str_symbol: str) -> None:
    """Refuse a quantity of zero, or too large to add up exactly.

    Parameters
    ----------
    int_quantity : int
        Units.
    str_symbol : str
        The asset, for the message.
    """
    require(
        0 < abs(int_quantity) <= _INT_LARGEST_QUANTITY,
        message=f"{str_symbol}: quantity cannot be zero or above 10**15",
    )


@type_checker
def _find_terms(cls_trade: SpotTrade) -> tuple[int, float]:
    """Return when and at what price a trade not settled settles.

    Parameters
    ----------
    cls_trade : SpotTrade
        The trade.

    Returns
    -------
    tuple[int, float]
        Settlement day, and reais per unit.

    Raises
    ------
    ValueError
        If either is missing or out of range.
    """
    int_day = cls_trade.settlement_day
    decimal_price = cls_trade.price
    str_symbol = cls_trade.asset.symbol
    if int_day is None or decimal_price is None:
        raise ValueError(f"{str_symbol}: a trade not settled needs settlement_day and price")
    require_amount(decimal_price, name=f"{str_symbol}: price")
    require(
        0 < int_day <= cls_trade.asset.settlement_days,
        message=f"{str_symbol}: settlement_day is from 1 to the settlement days",
    )
    return int_day, float(decimal_price)


@type_checker
def _project_open_trade(cls_trade: SpotTrade) -> _Projection:
    """Return what a trade not settled brings to the closeout.

    Parameters
    ----------
    cls_trade : SpotTrade
        The trade.

    Returns
    -------
    _Projection
        A covered sale is money only: its cover delivers.
    """
    int_day, float_price = _find_terms(cls_trade)
    if cls_trade.covered:
        return _Projection(cash=((int_day, -cls_trade.quantity * float_price),))
    return _Projection(
        movements=(Movement(day=int_day, quantity=cls_trade.quantity, price=float_price),)
    )


@dataclass(frozen=True, kw_only=True)
class Forward(metaclass=TypeChecker):
    """A forward in the stock market.

    Attributes
    ----------
    asset : Asset
        What is traded.
    quantity : int
        Units, positive when bought and negative when sold.
    price : Decimal
        Reais per unit, paid at maturity.
    maturity : int
        Days to maturity.
    covered : bool
        Whether a sale has the asset set aside for it.
    interest_factor : str | None
        The scenario of ``1 + i`` up to the maturity. Required by an uncovered sale that matures
        after the closeout.
    """

    asset: Asset
    quantity: int
    price: Decimal
    maturity: int
    covered: bool = False
    interest_factor: str | None = None

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or outside its range."""
        _check_fields(self, "quantity", "maturity")
        _require_quantity(self.quantity, str_symbol=self.asset.symbol)
        require_amount(self.price, name=f"{self.asset.symbol}: price")
        require(self.maturity > 0, message=f"{self.asset.symbol}: maturity must be positive")
        require(
            not self.covered or self.quantity < 0,
            message=f"{self.asset.symbol}: only a sale can be covered",
        )

    @property
    def settles_first_day(self) -> bool:
        """Whether it settles on D+1.

        Returns
        -------
        bool
            It does.
        """
        return self.maturity == 1

    def project(self, *, horizon: int) -> _Projection:
        """Return what the forward brings to the closeout.

        Parameters
        ----------
        horizon : int
            Last day of the closeout.

        Returns
        -------
        _Projection
            A purchase settles early, on D+4 at the latest.

        Raises
        ------
        ValueError
            If a long uncovered sale has no interest factor.
        UncoveredPositionError
            If a purchase settles after the last day of the scenarios.
        """
        if self.quantity > 0:
            return _project_forward_purchase(self, int_horizon=horizon)
        return _project_forward_sale(self, int_horizon=horizon)


@type_checker
def _project_forward_purchase(cls_forward: Forward, *, int_horizon: int) -> _Projection:
    """Return what a bought forward brings to the closeout.

    Parameters
    ----------
    cls_forward : Forward
        The purchase.
    int_horizon : int
        Last day of the closeout.

    Returns
    -------
    _Projection
        The receipt of the asset against its price.

    Raises
    ------
    UncoveredPositionError
        If it settles after the last day of the scenarios.
    """
    int_day = find_forward_purchase_day(maturity=cls_forward.maturity)
    if int_day > int_horizon:
        raise UncoveredPositionError(
            f"{cls_forward.asset.symbol}: the forward purchase settles on D+{int_day}, "
            "after the last day"
        )
    return _Projection(
        movements=(
            Movement(day=int_day, quantity=cls_forward.quantity, price=float(cls_forward.price)),
        )
    )


@type_checker
def _project_forward_sale(cls_forward: Forward, *, int_horizon: int) -> _Projection:
    """Return what a sold forward brings to the closeout.

    Parameters
    ----------
    cls_forward : Forward
        The sale.
    int_horizon : int
        Last day of the closeout.

    Returns
    -------
    _Projection
        A covered sale that matures after the closeout brings nothing.
    """
    if cls_forward.covered:
        return _project_covered_sale(cls_forward, int_horizon=int_horizon)
    return _project_open_sale(cls_forward, int_horizon=int_horizon)


@type_checker
def _project_open_sale(cls_forward: Forward, *, int_horizon: int) -> _Projection:
    """Return what an uncovered forward sale brings to the closeout.

    Parameters
    ----------
    cls_forward : Forward
        The sale.
    int_horizon : int
        Last day of the closeout.

    Returns
    -------
    _Projection
        A delivery at maturity, or a sale that a forward purchase closes.
    """
    if cls_forward.maturity <= int_horizon:
        return _Projection(
            movements=(
                Movement(
                    day=cls_forward.maturity,
                    quantity=cls_forward.quantity,
                    price=float(cls_forward.price),
                ),
            )
        )
    return _project_long_sale(cls_forward)


@type_checker
def _project_covered_sale(cls_forward: Forward, *, int_horizon: int) -> _Projection:
    """Return the money of a covered forward sale.

    Parameters
    ----------
    cls_forward : Forward
        The sale.
    int_horizon : int
        Last day of the closeout.

    Returns
    -------
    _Projection
        Nothing when it matures after the closeout.
    """
    if cls_forward.maturity > int_horizon:
        return _Projection()
    float_amount = -cls_forward.quantity * float(cls_forward.price)
    return _Projection(cash=((cls_forward.maturity, float_amount),))


@type_checker
def _project_long_sale(cls_forward: Forward) -> _Projection:
    """Return an uncovered forward sale that a forward purchase closes.

    Parameters
    ----------
    cls_forward : Forward
        The sale.

    Returns
    -------
    _Projection
        Its quantity, price and interest factor.
    """
    str_factor = cls_forward.interest_factor
    if str_factor is None:
        raise ValueError(
            f"{cls_forward.asset.symbol}: a forward sale this long needs interest_factor"
        )
    return _Projection(forwards=((-cls_forward.quantity, float(cls_forward.price), str_factor),))


@dataclass(frozen=True, kw_only=True)
class CorporatePayment(metaclass=TypeChecker):
    """Money that the issuer of a borrowed asset pays, and that the borrower owes.

    Attributes
    ----------
    amount : Decimal
        Reais per unit that the borrower owes, such as a dividend or an interest on equity.
    days_to_payment : int
        Days to the payment date of the issuer, counted like ``maturity``: ``1`` is D+1.
    """

    amount: Decimal
    days_to_payment: int

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or outside its range."""
        _check_fields(self, "days_to_payment")
        require_amount(self.amount, name="amount")
        require(self.days_to_payment > 0, message="days_to_payment must be positive")


@dataclass(frozen=True, kw_only=True)
class Loan(metaclass=TypeChecker):
    """A securities lending contract.

    What a borrower owes goes in ``payments``: the corporate payments or coupons and the lending
    fee. The package computes neither, and leaving either out gives a margin that may be below
    B3's, with no error.

    ``payments`` is empty by default, and the package cannot know that one is missing: a borrowed
    asset with an event that is not informed gets a margin below B3's, with no error (Manual,
    section 7.4.2.4, p. 294). A payment is debited on its day even after the asset is returned.

    A split with a future date is not modelled: change ``quantity`` only for an event already
    completed, with prices in the same basis. Changing it early makes the margin of a purchase
    or a lent asset lower than B3's.

    Attributes
    ----------
    asset : Asset | PublicBond
        What is lent.
    quantity : int
        Units, positive when the holder lent them and negative when the holder borrowed them.
    maturity : int
        Days to maturity.
    grace : int | None
        Days to the end of the grace period, ``0`` when it has ended, and ``None`` when the
        lender cannot recall the asset. There is no default.
    covered : bool
        Whether a borrowed asset has its return set aside.
    to_collateral : bool
        Whether a lent asset returns straight into a collateral portfolio, which is not covered.
    payments : Sequence[CorporatePayment]
        What the borrower owes, the lending fee included, kept as a tuple.
    """

    asset: Asset | PublicBond
    quantity: int
    maturity: int
    grace: int | None
    covered: bool = False
    to_collateral: bool = False
    payments: Sequence[CorporatePayment] = ()

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or outside its range."""
        _check_fields(self, "quantity", "maturity", "grace")
        _require_quantity(self.quantity, str_symbol=self.asset.symbol)
        require(self.maturity > 0, message=f"{self.asset.symbol}: maturity must be positive")
        require(
            self.grace is None or self.grace >= 0,
            message=f"{self.asset.symbol}: grace cannot be negative",
        )
        require(
            not self.covered or self.quantity < 0,
            message=f"{self.asset.symbol}: only a borrowed asset can be covered",
        )
        require(
            not self.to_collateral or self.quantity > 0,
            message=f"{self.asset.symbol}: only a lent asset can return into collateral",
        )
        tuple_payments = tuple(self.payments)
        for cls_payment in tuple_payments:
            validate_type(cls_payment, expected_type=CorporatePayment, param_name="payments")
        require(
            self.quantity < 0 or not tuple_payments,
            message=f"{self.asset.symbol}: only a borrowed asset owes a payment",
        )
        store_fields(self, dict_values={"payments": tuple_payments})

    @property
    def settles_first_day(self) -> bool:
        """Whether it settles on D+1.

        Returns
        -------
        bool
            It does.
        """
        return self.maturity == 1

    def project(self, *, horizon: int) -> _Projection:
        """Return what the loan brings to the closeout.

        Parameters
        ----------
        horizon : int
            Last day of the closeout.

        Returns
        -------
        _Projection
            The return of the asset, when it is of use.

        Raises
        ------
        UncoveredPositionError
            If the loan needs a rule this version does not have.
        """
        _require_plain_bond(self)
        if self.quantity > 0:
            return _project_lent(self, int_horizon=horizon)
        return _project_borrowed(self, int_horizon=horizon)


@type_checker
def _require_plain_bond(cls_position: Loan | Repo) -> None:
    """Refuse a public bond with an independent factor or set.

    Parameters
    ----------
    cls_position : Loan | Repo
        The position.

    Raises
    ------
    UncoveredPositionError
        If it is in such a bond.
    """
    cls_asset = cls_position.asset
    if isinstance(cls_asset, PublicBond) and (
        cls_asset.independent or cls_asset.independent_set is not None
    ):
        raise UncoveredPositionError(
            f"{cls_asset.symbol}: a public bond with an independent factor or set is not covered"
        )


@type_checker
def _project_lent(cls_loan: Loan, *, int_horizon: int) -> _Projection:
    """Return when a lent asset comes back.

    Parameters
    ----------
    cls_loan : Loan
        The loan.
    int_horizon : int
        Last day of the closeout.

    Returns
    -------
    _Projection
        Nothing when it comes back too late.

    Raises
    ------
    UncoveredPositionError
        If it returns into a collateral portfolio.
    """
    if cls_loan.to_collateral:
        raise UncoveredPositionError(
            f"{cls_loan.asset.symbol}: a loan that returns into a collateral portfolio "
            "is not covered"
        )
    int_day = find_lent_return_day(
        maturity=cls_loan.maturity,
        grace=cls_loan.grace,
        recall_days=cls_loan.asset.lender_recall_days,
        horizon=int_horizon,
    )
    return _receive(int_day, int_quantity=cls_loan.quantity)


@type_checker
def _receive(int_day: int | None, *, int_quantity: int) -> _Projection:
    """Return a receipt with no money, or nothing when it has no day.

    Parameters
    ----------
    int_day : int | None
        Day of the receipt.
    int_quantity : int
        Units.

    Returns
    -------
    _Projection
        The receipt.
    """
    if int_day is None:
        return _Projection()
    return _Projection(movements=(Movement(day=int_day, quantity=int_quantity),))


@type_checker
def _project_borrowed(cls_loan: Loan, *, int_horizon: int) -> _Projection:
    """Return when a borrowed asset is due.

    Parameters
    ----------
    cls_loan : Loan
        The loan.
    int_horizon : int
        Last day of the closeout.

    Returns
    -------
    _Projection
        The return of the asset, unless it is covered, and what the borrower owes.
    """
    tuple_cash = tuple(
        (
            min(cls_payment.days_to_payment, int_horizon),
            cls_loan.quantity * float(cls_payment.amount),
        )
        for cls_payment in cls_loan.payments
    )
    if cls_loan.covered:
        return _Projection(cash=tuple_cash)
    int_day = find_borrowed_return_day(
        maturity=cls_loan.maturity,
        grace=cls_loan.grace,
        recall_days=cls_loan.asset.borrower_recall_days,
        horizon=int_horizon,
    )
    return _Projection(
        movements=(Movement(day=int_day, quantity=cls_loan.quantity, borrowed=True),),
        cash=tuple_cash,
    )


@dataclass(frozen=True, kw_only=True)
class Repurchase(metaclass=TypeChecker):
    """A repurchase position of a customer who failed to deliver an asset.

    Only the debtor's position enters the risk; B3 disregards the creditor's (Manual, section
    7.4.2.2, p. 279). It trades nothing: the debtor pays a difference when B3 reverses it.

    The margin can be below B3's in three cases: an order that the creditor executes before the
    reversal is not computed; the principal debited when the repurchase is registered is taken
    as already in the balance of that day; and page 279 of the manual also names the price of
    the settlement day (``P4``), which is higher when the price rises on that day.

    Attributes
    ----------
    asset : Asset
        The asset that was not delivered.
    quantity : int
        Units not delivered, positive.
    debtor_price : Decimal
        Average price of the debtor, printed on the repurchase order, in reais per unit.
    creditor_price : Decimal
        Average price of the creditor, printed on the repurchase order, in reais per unit.
    settlement_day : int
        Day the reversal settles, counted like a settlement: ``1`` is D+1.
    """

    asset: Asset
    quantity: int
    debtor_price: Decimal
    creditor_price: Decimal
    settlement_day: int

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or outside its range."""
        _check_fields(self, "quantity", "settlement_day")
        _require_quantity(self.quantity, str_symbol=self.asset.symbol)
        require(
            self.quantity > 0,
            message=f"{self.asset.symbol}: quantity of a repurchase must be positive",
        )
        require_amount(self.debtor_price, name=f"{self.asset.symbol}: debtor_price")
        require_amount(self.creditor_price, name=f"{self.asset.symbol}: creditor_price")
        require(
            self.debtor_price > 0 and self.creditor_price > 0,
            message=f"{self.asset.symbol}: the average prices of a repurchase must be positive",
        )
        require(
            self.settlement_day > 0,
            message=f"{self.asset.symbol}: settlement_day must be positive",
        )

    @property
    def settles_first_day(self) -> bool:
        """Whether it settles on D+1.

        Returns
        -------
        bool
            It does.
        """
        return self.settlement_day == 1

    def project(self, *, horizon: int) -> _Projection:
        """Return what the repurchase brings to the closeout.

        Parameters
        ----------
        horizon : int
            Last day of the closeout.

        Returns
        -------
        _Projection
            The difference to be paid when it is reversed.

        Raises
        ------
        UncoveredPositionError
            If it settles after the last day, or the asset has an independent factor.
        """
        _require_price_day(self, int_horizon=horizon)
        if self.asset.independent:
            raise UncoveredPositionError(
                f"{self.asset.symbol}: a repurchase of an independent asset is not covered"
            )
        tuple_terms = (
            self.settlement_day,
            self.quantity,
            float(self.debtor_price),
            float(self.creditor_price),
        )
        return _Projection(repurchases=(tuple_terms,))


@type_checker
def _require_price_day(cls_position: Repurchase, *, int_horizon: int) -> None:
    """Refuse a repurchase whose settlement day has no column of cash flows.

    Parameters
    ----------
    cls_position : Repurchase
        The position.
    int_horizon : int
        Last day of the closeout.

    Raises
    ------
    UncoveredPositionError
        If it settles after the last day.
    """
    if cls_position.settlement_day > int_horizon:
        raise UncoveredPositionError(
            f"{cls_position.asset.symbol}: the repurchase settles after the last day"
        )


@dataclass(frozen=True, kw_only=True)
class Repo(metaclass=TypeChecker):
    """A pre-fixed repo of a public bond, which the closeout settles early.

    The sign of ``quantity`` is the side, as in :class:`Loan`. The repurchase side (*recompra*,
    the original seller) receives the bond at the end. The resale side (*revenda*, the original
    buyer) delivers it at the end.

    A post-fixed repo is not covered, and nothing here can tell: passed as a pre-fixed one, it
    gets a margin with no error. It must not be passed.

    The fees (*emolumentos*) settle with the amount and are not computed: the repurchase side
    may add them to ``price``, and the resale side may give them in ``payments``.

    Attributes
    ----------
    asset : PublicBond
        The bond.
    quantity : int
        Units, positive for the repurchase side (*recompra*, receives the bond and pays) and
        negative for the resale side (*revenda*, delivers it and receives).
    price : Decimal
        Value of the operation per unit, in reais, corrected up to the day it settles: D+6, or
        the maturity if it comes first. Today's value is not it.
    maturity : int
        Days to maturity.
    covered : bool
        Whether the resale side has the bond set aside. The methodology disregards the position,
        so neither the bond nor ``price`` flows. Its ``payments`` are still charged: a reading
        of the package, since the text says nothing of the coupon.
    payments : Sequence[CorporatePayment]
        What the resale side owes: coupons, and fees if given. Kept as a tuple. Leaving a coupon
        out gives a margin that may be below B3's.

    References
    ----------
    .. [1] B3. *Manual de Administração de Risco da Câmara B3*, 30/11/2026, section 7.4.2.4 (f),
       p. 324-325, and section 7.4.2.6, p. 337.
       https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=324
    """

    asset: PublicBond
    quantity: int
    price: Decimal
    maturity: int
    covered: bool = False
    payments: Sequence[CorporatePayment] = ()

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or outside its range."""
        _check_fields(self, "quantity", "maturity")
        _require_quantity(self.quantity, str_symbol=self.asset.symbol)
        require_amount(self.price, name=f"{self.asset.symbol}: price")
        require(self.price > 0, message=f"{self.asset.symbol}: price must be positive")
        require(self.maturity > 0, message=f"{self.asset.symbol}: maturity must be positive")
        require(
            not self.covered or self.quantity < 0,
            message=f"{self.asset.symbol}: only the resale side can be covered",
        )
        tuple_payments = tuple(self.payments)
        for cls_payment in tuple_payments:
            validate_type(cls_payment, expected_type=CorporatePayment, param_name="payments")
        require(
            self.quantity < 0 or not tuple_payments,
            message=f"{self.asset.symbol}: only the resale side owes a coupon",
        )
        store_fields(self, dict_values={"payments": tuple_payments})

    @property
    def settles_first_day(self) -> bool:
        """Whether it settles on D+1.

        Returns
        -------
        bool
            It does.
        """
        return self.maturity == 1

    def project(self, *, horizon: int) -> _Projection:
        """Return what the repo brings to the closeout.

        Parameters
        ----------
        horizon : int
            Last day of the closeout.

        Returns
        -------
        _Projection
            The bond against its value on D+6 or at maturity, and what is owed; only what is
            owed when covered.

        Raises
        ------
        UncoveredPositionError
            If the bond has an independent factor or set.
        """
        _require_plain_bond(self)
        tuple_cash = tuple(
            (
                min(cls_payment.days_to_payment, horizon),
                self.quantity * float(cls_payment.amount),
            )
            for cls_payment in self.payments
        )
        if self.covered:
            return _Projection(cash=tuple_cash)
        cls_movement = Movement(
            day=min(self.maturity, _INT_REPO_DAY),
            quantity=self.quantity,
            price=float(self.price),
        )
        return _Projection(movements=(cls_movement,), cash=tuple_cash)


AssetPosition = SpotTrade | Forward | Loan | Repurchase | Repo


@type_checker
def _owed_after_the_first_day(positions: Sequence[AssetPosition]) -> list[Loan]:
    """Return what loans left out on D+1 still owe, equation 7.19.

    Section 7.6.7, p. 341, leaves out what settles on D+1. A payment dated later is still owed
    after the loan is returned.

    Parameters
    ----------
    positions : Sequence[AssetPosition]
        The positions a calculation leaves out.

    Returns
    -------
    list[Loan]
        A covered copy of each borrowed loan with later payments, which brings only those.
    """
    return [
        replace(cls_loan, covered=True, payments=tuple_later)
        for cls_loan in positions
        if isinstance(cls_loan, Loan)
        for tuple_later in [tuple(p for p in cls_loan.payments if p.days_to_payment > 1)]
        if tuple_later
    ]


@type_checker
def _close_positions(
    positions: Sequence[AssetPosition],
    *,
    scenarios: Scenarios,
    prices: NDArray[np.float64],
    sold: NDArray[np.int64] | None = None,
) -> NDArray[np.float64]:
    """Return the cash of closing the positions of one asset together.

    Parameters
    ----------
    positions : Sequence[AssetPosition]
        Positions of one asset, at least one.
    scenarios : Scenarios
        The scenarios, with the interest factors.
    prices : NDArray[np.float64]
        Price of the asset in this portfolio: a row per scenario, and a column per day from today.
    sold : NDArray[np.int64] | None
        Units of the same asset that the collateral sells on each day from D+1.

    Returns
    -------
    NDArray[np.float64]
        Reais: a row per scenario, and a column per day from D+1.

    Raises
    ------
    ValueError
        If a scenario is missing, a level is not positive or a settlement is after the last day.
    UncoveredPositionError
        If the closeout needs a rule this version does not have.
    """
    cls_asset = positions[0].asset
    arr_prices = prices
    list_projections = [
        cls_position.project(horizon=scenarios.horizon) for cls_position in positions
    ]
    int_limit = int(cls_asset.daily_liquidity_limit)
    _require_no_delivery(list_projections, sold=sold, str_symbol=cls_asset.symbol)
    _require_repos_on_time(positions, projections=list_projections, horizon=scenarios.horizon)
    arr_flows = close_asset(
        [cls_item for cls_group in list_projections for cls_item in cls_group.movements],
        prices=arr_prices,
        lag=cls_asset.settlement_days,
        daily_limit=_leave_limit(int_limit, sold=sold),
        cash=[tuple_item for cls_group in list_projections for tuple_item in cls_group.cash],
    )
    for int_quantity, float_price, str_factor in [
        tuple_item for cls_group in list_projections for tuple_item in cls_group.forwards
    ]:
        arr_factor = _find_levels(str_factor, cls_scenarios=scenarios, cls_asset=cls_asset)
        arr_flows += measure_forward_shortfall(
            prices=arr_prices,
            quantity=int_quantity,
            price=float_price,
            factor=arr_factor[:, 2],
            daily_limit=int_limit,
        )
        int_limit -= int_quantity
    return arr_flows + measure_repurchases(
        [tuple_item for cls_group in list_projections for tuple_item in cls_group.repurchases],
        prices=arr_prices,
    )


@type_checker
def _close_assets(
    positions: Sequence[AssetPosition],
    *,
    scenarios: Scenarios,
    deposits: Mapping[str, tuple[Asset, NDArray[np.int64]]] | None = None,
) -> tuple[dict[str, NDArray[np.float64]], dict[str, NDArray[np.float64]]]:
    """Return the flows and the prices of the assets of one portfolio.

    Parameters
    ----------
    positions : Sequence[AssetPosition]
        The positions this portfolio keeps.
    scenarios : Scenarios
        The scenarios.
    deposits : Mapping[str, tuple[Asset, NDArray[np.int64]]] | None
        By symbol, each asset deposited as collateral and the units sold on each day.

    Returns
    -------
    tuple[dict[str, NDArray[np.float64]], dict[str, NDArray[np.float64]]]
        Flows by symbol of the positions, and prices by symbol of positions and deposits.
    """
    dict_deposits = dict(deposits or {})
    dict_kept: dict[str, list[AssetPosition]] = {}
    for cls_position in positions:
        dict_kept.setdefault(cls_position.asset.symbol, []).append(cls_position)
    dict_prices = _price_assets(dict_kept, deposits=dict_deposits, scenarios=scenarios)
    dict_flows = {
        str_symbol: _close_positions(
            list_kept,
            scenarios=scenarios,
            prices=dict_prices[str_symbol],
            sold=_find_sold(str_symbol, deposits=dict_deposits),
        )
        for str_symbol, list_kept in dict_kept.items()
    }
    return dict_flows, dict_prices


@type_checker
def _find_sold(
    str_symbol: str, *, deposits: dict[str, tuple[Asset, NDArray[np.int64]]]
) -> NDArray[np.int64] | None:
    """Return what the collateral sells of one asset.

    Parameters
    ----------
    str_symbol : str
        The asset.
    deposits : dict[str, tuple[Asset, NDArray[np.int64]]]
        The assets deposited and their sales.

    Returns
    -------
    NDArray[np.int64] | None
        The sales, or ``None`` when the asset is not collateral.
    """
    if str_symbol not in deposits:
        return None
    return deposits[str_symbol][1]


@type_checker
def _price_assets(
    dict_kept: dict[str, list[AssetPosition]],
    *,
    deposits: dict[str, tuple[Asset, NDArray[np.int64]]],
    scenarios: Scenarios,
) -> dict[str, NDArray[np.float64]]:
    """Return the price of each asset, at the envelope for the independent ones.

    Parameters
    ----------
    dict_kept : dict[str, list[AssetPosition]]
        Positions of the portfolio by symbol.
    deposits : dict[str, tuple[Asset, NDArray[np.int64]]]
        The assets deposited and their sales.
    scenarios : Scenarios
        The scenarios.

    Returns
    -------
    dict[str, NDArray[np.float64]]
        A row per scenario, and a column per day from today.
    """
    dict_assets = {str_symbol: list_kept[0].asset for str_symbol, list_kept in dict_kept.items()}
    dict_assets |= {str_symbol: tuple_said[0] for str_symbol, tuple_said in deposits.items()}
    dict_prices = {
        str_symbol: _find_levels(
            cls_asset.risk_factor, cls_scenarios=scenarios, cls_asset=cls_asset
        )
        for str_symbol, cls_asset in dict_assets.items()
    }
    dict_sold = _collect_sales(dict_kept, deposits=deposits, int_horizon=scenarios.horizon)
    dict_fixed = {
        str_factor: _fix_price(str_factor, list_sold=list_sold, scenarios=scenarios)
        for str_factor, list_sold in dict_sold.items()
    }
    dict_prices.update(
        {
            str_symbol: dict_fixed[cls_asset.risk_factor]
            for str_symbol, cls_asset in dict_assets.items()
            if cls_asset.independent
        }
    )
    return dict_prices


@type_checker
def _collect_sales(
    dict_kept: dict[str, list[AssetPosition]],
    *,
    deposits: dict[str, tuple[Asset, NDArray[np.int64]]],
    int_horizon: int,
) -> dict[str, list[NDArray[np.int64]]]:
    """Return what positions and collateral sell on each day, by independent factor.

    Parameters
    ----------
    dict_kept : dict[str, list[AssetPosition]]
        Positions of the portfolio by symbol.
    deposits : dict[str, tuple[Asset, NDArray[np.int64]]]
        The assets deposited and their sales.
    int_horizon : int
        Last day of the closeout.

    Returns
    -------
    dict[str, list[NDArray[np.int64]]]
        One array of daily sales for each asset of the factor.
    """
    dict_sold = _collect_deposit_sales(deposits)
    for str_symbol, list_kept in dict_kept.items():
        _add_sales(
            list_kept,
            dict_sold=dict_sold,
            int_horizon=int_horizon,
            sold=_find_sold(str_symbol, deposits=deposits),
        )
    return dict_sold


@type_checker
def _collect_deposit_sales(
    deposits: dict[str, tuple[Asset, NDArray[np.int64]]],
) -> dict[str, list[NDArray[np.int64]]]:
    """Return what the collateral sells on each day, by independent factor.

    Parameters
    ----------
    deposits : dict[str, tuple[Asset, NDArray[np.int64]]]
        The assets deposited and their sales.

    Returns
    -------
    dict[str, list[NDArray[np.int64]]]
        One array of daily sales for each independent asset of the factor.
    """
    dict_sold: dict[str, list[NDArray[np.int64]]] = {}
    for cls_asset, arr_sold in deposits.values():
        _add_deposit_sales(cls_asset, dict_sold=dict_sold, sold=arr_sold)
    return dict_sold


@type_checker
def _add_deposit_sales(
    cls_asset: Asset | PublicBond,
    *,
    dict_sold: dict[str, list[NDArray[np.int64]]],
    sold: NDArray[np.int64],
) -> None:
    """Add what the collateral sells of an independent asset to its factor.

    Parameters
    ----------
    cls_asset : Asset | PublicBond
        The asset deposited.
    dict_sold : dict[str, list[NDArray[np.int64]]]
        Sales by factor, changed in place.
    sold : NDArray[np.int64]
        Units sold on each day.
    """
    if cls_asset.independent:
        dict_sold.setdefault(cls_asset.risk_factor, []).append(sold)


@type_checker
def _add_sales(
    positions: Sequence[AssetPosition],
    *,
    dict_sold: dict[str, list[NDArray[np.int64]]],
    int_horizon: int,
    sold: NDArray[np.int64] | None,
) -> None:
    """Add what the positions of an independent asset sell on each day to its factor.

    Parameters
    ----------
    positions : Sequence[AssetPosition]
        Positions of one asset.
    dict_sold : dict[str, list[NDArray[np.int64]]]
        Sales by factor, changed in place.
    int_horizon : int
        Last day of the closeout.
    sold : NDArray[np.int64] | None
        Units of the same asset that the collateral sells, which take the daily limit first.

    Raises
    ------
    UncoveredPositionError
        If a forward purchase closes a position of an independent asset.
    """
    cls_asset = positions[0].asset
    if not cls_asset.independent:
        return
    list_projections = [cls_position.project(horizon=int_horizon) for cls_position in positions]
    _require_no_forward(list_projections, str_symbol=cls_asset.symbol)
    dict_sold.setdefault(cls_asset.risk_factor, []).append(
        -find_trades(
            [cls_item for cls_group in list_projections for cls_item in cls_group.movements],
            horizon=int_horizon,
            lag=cls_asset.settlement_days,
            daily_limit=_leave_limit(int(cls_asset.daily_liquidity_limit), sold=sold),
        )
    )


@type_checker
def _require_no_forward(projections: Sequence[_Projection], *, str_symbol: str) -> None:
    """Refuse a forward purchase of an independent asset.

    Parameters
    ----------
    projections : Sequence[_Projection]
        What the positions of the asset bring.
    str_symbol : str
        The asset, for the message.

    Raises
    ------
    UncoveredPositionError
        If a forward purchase closes one of them.
    """
    if any(cls_group.forwards for cls_group in projections):
        raise UncoveredPositionError(
            f"{str_symbol}: a forward purchase of an independent asset is not covered"
        )


@type_checker
def _fix_price(
    str_factor: str, *, list_sold: Sequence[NDArray[np.int64]], scenarios: Scenarios
) -> NDArray[np.float64]:
    """Return the price of an independent factor, equation 7.45.

    The exposure of a spot instrument on a day is what the closeout trades that day, not what is
    still open (section 7.10.2.1, p. 363, quoted in ``docs/method.md``). A day with no trade has no
    exposure, so it takes the superior envelope. That also prices the principal of a late
    borrowed asset, which is our reading: no example shows it.

    Parameters
    ----------
    str_factor : str
        Name of the factor in the scenarios.
    list_sold : Sequence[NDArray[np.int64]]
        Units each asset of the factor sells on each day from D+1, negative when bought.
    scenarios : Scenarios
        The scenarios, with the envelopes.

    Returns
    -------
    NDArray[np.float64]
        Today's level of each scenario, and the same envelope level in all of them from D+1.

    Raises
    ------
    ValueError
        If the factor has no envelope.
    """
    require(
        str_factor in scenarios.envelopes,
        message=f"{str_factor}: an independent factor needs a scenario and an envelope",
    )
    arr_inferior, arr_superior = scenarios.envelopes[str_factor]
    arr_levels = scenarios.levels[str_factor].copy()
    arr_levels[:, 1:] = fix_levels(
        measure_exposure([arr_sold.astype(float) for arr_sold in list_sold]),
        arr_inferior=arr_inferior,
        arr_superior=arr_superior,
    )
    return arr_levels


@type_checker
def _require_no_delivery(
    projections: Sequence[_Projection], *, sold: NDArray[np.int64] | None, str_symbol: str
) -> None:
    """Refuse a delivery of an asset that is also collateral.

    Parameters
    ----------
    projections : Sequence[_Projection]
        What the positions of the asset bring.
    sold : NDArray[np.int64] | None
        Units the collateral sells, or none when the asset is not collateral.
    str_symbol : str
        The asset, for the message.

    Raises
    ------
    UncoveredPositionError
        If some position has to deliver it.
    """
    bool_delivers = any(
        cls_item.quantity < 0 for cls_group in projections for cls_item in cls_group.movements
    )
    bool_delivers = bool_delivers or any(cls_group.forwards for cls_group in projections)
    if sold is not None and bool_delivers:
        raise UncoveredPositionError(
            f"{str_symbol}: a delivery of an asset deposited as collateral is not covered"
        )


@type_checker
def _leave_limit(int_limit: int, *, sold: NDArray[np.int64] | None) -> int | NDArray[np.int64]:
    """Return what the daily limit leaves for the positions after the collateral.

    Parameters
    ----------
    int_limit : int
        Units that can be traded on one day.
    sold : NDArray[np.int64] | None
        Units the collateral sells on each day.

    Returns
    -------
    int | NDArray[np.int64]
        The limit, or what is left of it on each day. A limit is cut to twice the largest
        quantity, which fits ``int64`` and still leaves more than any position trades.
    """
    if sold is None:
        return int_limit
    return min(int_limit, 2 * _INT_LARGEST_QUANTITY) - sold


@type_checker
def _find_levels(
    str_factor: str, *, cls_scenarios: Scenarios, cls_asset: Asset | PublicBond
) -> NDArray[np.float64]:
    """Return the levels of one risk factor.

    Parameters
    ----------
    str_factor : str
        Name of the scenario.
    cls_scenarios : Scenarios
        The scenarios.
    cls_asset : Asset | PublicBond
        The asset that needs it, for the message.

    Returns
    -------
    NDArray[np.float64]
        A row per scenario, and a column per day from today.
    """
    require(
        str_factor in cls_scenarios.levels and cls_scenarios.horizon > 1,
        message=f"{cls_asset.symbol}: no scenario for risk factor {str_factor}, up to D+2 or more",
    )
    return cls_scenarios.levels[str_factor]


@type_checker
def _require_usable_loans(positions: Sequence[AssetPosition], *, horizon: int) -> None:
    """Refuse a lent asset that only helps a loan due after the closeout.

    Parameters
    ----------
    positions : Sequence[AssetPosition]
        The whole portfolio.
    horizon : int
        Last day of the closeout.

    Raises
    ------
    UncoveredPositionError
        If such a pair is in the portfolio.

    References
    ----------
    .. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.4.2.4,
       p. 293-294: the lent asset helps when it settles before the delivery is due, each on the
       day of the recall or of the maturity, whichever comes first.
       https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=293
    """
    list_late = [
        cls_item
        for cls_item in positions
        if isinstance(cls_item, Loan) and cls_item.maturity > horizon
    ]
    dict_due = {
        cls_item.asset.symbol: _find_expected_day(cls_item)
        for cls_item in sorted(list_late, key=_find_expected_day)
        if _is_due_at_the_end(cls_item, int_horizon=horizon)
    }
    list_symbols = [
        cls_item.asset.symbol
        for cls_item in list_late
        if _is_ignored(cls_item, int_horizon=horizon)
        and _find_expected_day(cls_item) <= dict_due.get(cls_item.asset.symbol, 0)
    ]
    if list_symbols:
        raise UncoveredPositionError(
            f"{list_symbols[0]}: a lent asset that returns after the closeout, for a loan due "
            "after it, is not covered"
        )


@type_checker
def _find_expected_day(cls_loan: Loan) -> int:
    """Return the day the asset of a loan is expected to move, even after the closeout.

    Parameters
    ----------
    cls_loan : Loan
        The loan.

    Returns
    -------
    int
        The day of the recall or of the maturity, whichever comes first: the return day with
        the horizon at the maturity, which cuts nothing off.
    """
    fn_find = find_lent_return_day if cls_loan.quantity > 0 else find_borrowed_return_day
    int_day = fn_find(
        maturity=cls_loan.maturity,
        grace=cls_loan.grace,
        recall_days=_find_recall_days(cls_loan),
        horizon=cls_loan.maturity,
    )
    return cls_loan.maturity if int_day is None else int_day


@type_checker
def _is_due_at_the_end(cls_loan: Loan, *, int_horizon: int) -> bool:
    """Return whether an uncovered borrowed asset is only due on the last day.

    Parameters
    ----------
    cls_loan : Loan
        A loan that matures after the closeout.
    int_horizon : int
        Last day.

    Returns
    -------
    bool
        It is.
    """
    return (
        cls_loan.quantity < 0
        and not cls_loan.covered
        and find_borrowed_return_day(
            maturity=cls_loan.maturity,
            grace=cls_loan.grace,
            recall_days=cls_loan.asset.borrower_recall_days,
            horizon=int_horizon,
        )
        == int_horizon
    )


@type_checker
def _is_ignored(cls_loan: Loan, *, int_horizon: int) -> bool:
    """Return whether a lent asset does not come back within the closeout.

    Parameters
    ----------
    cls_loan : Loan
        A loan that matures after the closeout.
    int_horizon : int
        Last day.

    Returns
    -------
    bool
        It does not.
    """
    return (
        cls_loan.quantity > 0
        and find_lent_return_day(
            maturity=cls_loan.maturity,
            grace=cls_loan.grace,
            recall_days=cls_loan.asset.lender_recall_days,
            horizon=int_horizon,
        )
        is None
    )


@type_checker
def _find_recall_days(cls_loan: Loan) -> int:
    """Return the days from a recall to the movement of the asset.

    Parameters
    ----------
    cls_loan : Loan
        The loan.

    Returns
    -------
    int
        Those of the lender for a lent asset, and of the borrower otherwise.
    """
    if cls_loan.quantity > 0:
        return cls_loan.asset.lender_recall_days
    return cls_loan.asset.borrower_recall_days


@type_checker
def _require_no_eligible_bond(
    positions: Sequence[AssetPosition], *, eligible: frozenset[str]
) -> None:
    """Refuse a public bond listed for the liquidity resource.

    Parameters
    ----------
    positions : Sequence[AssetPosition]
        The positions in assets.
    eligible : frozenset[str]
        Symbols the caller lists.

    Raises
    ------
    UncoveredPositionError
        If a public bond is among them.
    """
    list_listed = sorted(
        {
            cls_item.asset.symbol
            for cls_item in positions
            if isinstance(cls_item.asset, PublicBond) and cls_item.asset.symbol in eligible
        }
    )
    if list_listed:
        raise UncoveredPositionError(
            f"{', '.join(list_listed)}: a public bond is not eligible for the liquidity resource, "
            "remove it from eligible"
        )


@type_checker
def _require_repos_on_time(
    positions: Sequence[AssetPosition], *, projections: Sequence[_Projection], horizon: int
) -> None:
    """Refuse a bond with a repo to deliver that the closeout would not deliver on time.

    Parameters
    ----------
    positions : Sequence[AssetPosition]
        Positions of one asset.
    projections : Sequence[_Projection]
        What they bring.
    horizon : int
        Last day of the closeout.

    Raises
    ------
    UncoveredPositionError
        If some delivery of the asset is late.
    """
    cls_asset = positions[0].asset
    bool_delivers = any(
        isinstance(cls_item, Repo) and cls_item.quantity < 0 and not cls_item.covered
        for cls_item in positions
    )
    if bool_delivers and delivers_late(
        [cls_item for cls_group in projections for cls_item in cls_group.movements],
        horizon=horizon,
        lag=cls_asset.settlement_days,
        daily_limit=int(cls_asset.daily_liquidity_limit),
    ):
        raise UncoveredPositionError(
            f"{cls_asset.symbol}: a delivery failure of a repo is not covered"
        )
