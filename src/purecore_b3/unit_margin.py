"""Margin per unit and haircut from B3's maximum theoretical margin file (``MT``).

The file mixes two conventions: futures and options carry a loss, zero or negative, and stocks,
ETFs and BDRs carry the liquidation value in the worst scenario, zero or positive. This module
turns both into amounts that are zero or positive. Compared with B3's simulator: the required
margin of a stock purchase, settled or not, and of long and short options, within the limits of
``docs/validation.md``. Futures, borrowed stock, the loss and the haircut were not compared.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 5.3, p. 147-148
   (maximum theoretical margin), section 7.4.2.2, p. 263-265 (purchase not yet settled), and
   section 7.4.2, p. 304 (no liquidity resource).
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=147
.. [2] B3. Technical note on fund leverage, April 2024, section 4.2, p. 14-16 (borrowed stock).
   https://www.b3.com.br/data/files/8B/77/54/7D/60A4C810DC9DE3C8AC094EA8/NotaTecnica_AlavancagemFI.pdf#page=14

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_UP, Context, Decimal, localcontext
from typing import Literal

from purecore_b3._internal.utils.typing import TypeChecker, type_checker
from purecore_b3._internal.validation import require, store_fields, validate_fields
from purecore_b3.errors import UncoveredPositionError


InstrumentClass = Literal["future", "option", "equity"]
Holding = Literal["long", "short", "settled", "unsettled", "borrowed"]
Measure = Literal["required_margin", "worst_scenario_loss"]
Market = Literal["round_lot", "odd_lot", "block_lot"]

_HOLDINGS: dict[str, tuple[str, ...]] = {
    "future": ("long", "short"),
    "option": ("long", "short"),
    "equity": ("settled", "unsettled", "borrowed"),
}
_MAX_INTEGER_DIGITS = 20
_MIN_EXPONENT = -40
_EXACT = Context(prec=400, rounding=ROUND_DOWN)
_RATIO = Context(prec=28, rounding=ROUND_UP)


@dataclass(frozen=True, kw_only=True)
class MaximumMargin(metaclass=TypeChecker):
    """One instrument on one holding day, as B3's ``MT`` file publishes it.

    Attributes
    ----------
    instrument_id : str
        B3's instrument identification. The trading code is not a key.
    instrument_class : {"future", "option", "equity"}
        ``equity`` is a stock, unit, ETF or BDR. It is never guessed from a sign or a code.
    holding_day : int
        ``holdingDay`` of the record, in business days.
    reference_price : Decimal
        ``Preço de Referência``. Zero in some instruments of the file. It is the price of
        ``price_factor`` units.
    long_value : Decimal
        ``Margem Teórica Máxima - comprada - phi1``, with B3's sign.
    short_value : Decimal
        ``Margem Teórica Máxima - vendida - phi1``, with B3's sign.
    market : {"round_lot", "odd_lot", "block_lot"} or None
        Market of an equity record, as B3's instrument file gives it: code 10 (or 5, for an ETF
        of fixed income) is ``round_lot``, 20 is ``odd_lot`` (suffix ``F``) and 21, B3's ``BLOCK
        LOT``, is ``block_lot`` (suffixes ``M`` and ``Q``). Required for an equity, without a
        default, and None for a future or an option.
    price_factor : int
        Field ``PRIC_FCTR`` (``PricFctr``) of B3's instrument file, ``IN{yymmdd}.zip``: how many
        units the reference price is quoted for. Required, without a default. One unit is worth
        ``reference_price / price_factor``, truncated at 400 significant digits when the quotient
        does not end.
    """

    instrument_id: str
    instrument_class: InstrumentClass
    holding_day: int
    reference_price: Decimal
    long_value: Decimal
    short_value: Decimal
    market: Market | None
    price_factor: int

    def __post_init__(self) -> None:
        """Refuse missing or infinite amounts, and signs that fit no known convention.

        Raises
        ------
        UncoveredPositionError
            If the signs do not fit the class of the instrument.
        ValueError
            If the identification is empty, the holding day negative, an amount not finite or
            with more than 20 integer digits or 40 decimal places, the
            reference price negative, ``price_factor`` not positive, or ``market`` missing for an
            equity or given otherwise.
        TypeError
            If a field is missing or of another type.
        """
        validate_fields(self)
        store_fields(
            self,
            dict_values={
                "holding_day": int(self.holding_day),
                "price_factor": int(self.price_factor),
            },
        )
        require(self.instrument_id != "", message="instrument_id cannot be empty")
        require(
            (self.market is not None) == (self.instrument_class == "equity"),
            message=f"{self.instrument_id}: market is required for an equity, and only for it",
        )
        require(self.holding_day >= 0, message=f"{self.instrument_id}: negative holding_day")
        require(
            self.price_factor > 0,
            message=f"{self.instrument_id}: price_factor must be positive",
        )
        tuple_amounts = (self.reference_price, self.long_value, self.short_value)
        require(
            all(decimal_amount.is_finite() for decimal_amount in tuple_amounts),
            message=f"{self.instrument_id}: every amount must be a finite number",
        )
        _require_in_bounds(tuple_amounts, str_who=self.instrument_id)
        require(
            self.reference_price >= 0,
            message=f"{self.instrument_id}: reference_price cannot be negative",
        )
        dict_fits = {
            "future": max(self.long_value, self.short_value) <= 0,
            "option": self.long_value == 0 and self.short_value <= 0,
            "equity": 0 <= self.long_value <= self.short_value,
        }
        if not dict_fits[self.instrument_class]:
            raise UncoveredPositionError(
                f"{self.instrument_id}: long {self.long_value} and short {self.short_value} do "
                f"not fit the convention of the class {self.instrument_class}"
            )


@dataclass(frozen=True, kw_only=True)
class UnitMargin(metaclass=TypeChecker):
    """Amount per unit of an instrument, zero or positive, in reais.

    Attributes
    ----------
    instrument_id : str
        B3's instrument identification.
    holding : Holding
        The kind of position the amount is for.
    holding_day : int
        ``holdingDay`` of the record the amount comes from.
    measure : Measure
        ``required_margin`` is compared with IMBARQ014, ``worst_scenario_loss`` with the RCF.
    amount : Decimal
        Zero or more.
    """

    instrument_id: str
    holding: Holding
    holding_day: int
    measure: Measure
    amount: Decimal

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type or an amount that is not zero or more."""
        validate_fields(self)
        require(
            self.amount.is_finite() and self.amount >= 0,
            message=f"{self.instrument_id}: amount must be zero or more, and finite",
        )


@type_checker
def calculate_required_margin(
    margin: MaximumMargin,
    *,
    holding: Holding,
    purchase_price: Decimal | None = None,
    sale_covered_by_liquidity: bool | None = None,
) -> UnitMargin:
    """Return the margin one unit requires.

    A settled stock requires nothing and a borrowed one its whole liquidation value, principal
    included. A purchase not yet settled requires ``max(purchase_price - long_value, 0)`` when
    the liquidity resource covers the whole sale, and ``purchase_price`` when there is no
    resource (manual, p. 264, 265 and 304). A resource that covers only a part is not accepted.

    A long option requires 0 only while it is an option. Once exercised, report the stock and not
    the option: an exercised call is an ``unsettled`` purchase at the strike, which calls margin,
    and an exercised put is an unsettled sale, which this package does not cover. The manual
    (p. 281-283) says nothing on the early exercise of American options. B3's simulator answered
    0 for five of them on 2026-12-28; exercise on the same day was not tried.

    Parameters
    ----------
    margin : MaximumMargin
        The record of the instrument on the holding day.
    holding : Holding
        ``long`` or ``short`` for a future or an option; the other three for an equity.
    purchase_price : Decimal, optional
        Price per unit of the purchase; required when ``holding`` is ``unsettled``, and only then.
    sale_covered_by_liquidity : bool, optional
        True if a liquidity resource covers the whole sale of the purchase, False if there is
        none. Required when ``holding`` is ``unsettled``, and only then: there is no default.

    Returns
    -------
    UnitMargin
        The amount, zero or positive.

    Raises
    ------
    UncoveredPositionError
        If the holding does not fit the class, or the amount depends on a record with 0 on both
        sides. A long option, a settled stock and a purchase with no resource do not. Also if
        the column of the side held in a future is 0.
    ValueError
        If ``purchase_price`` or ``sale_covered_by_liquidity`` is missing for an unsettled
        purchase, given for another holding, or the price is not positive and finite, or has more
        than 20 integer digits or 40 decimal places.

    References
    ----------
    .. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, sections 5.3 and
       7.4.2.2, p. 147-148, 264 and 265, and section 7.4.2, p. 304 (no liquidity resource).
       https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=264
    .. [2] B3. Technical note on fund leverage, April 2024, section 4.2, p. 14-16.
       https://www.b3.com.br/data/files/8B/77/54/7D/60A4C810DC9DE3C8AC094EA8/NotaTecnica_AlavancagemFI.pdf#page=14
    """
    _require_holding(margin, str_holding=holding)
    require(
        (purchase_price is not None) == (holding == "unsettled"),
        message="purchase_price is required for an unsettled purchase, and only for it",
    )
    require(
        purchase_price is None or (purchase_price.is_finite() and purchase_price > 0),
        message="purchase_price must be positive and finite",
    )
    _require_in_bounds(
        () if purchase_price is None else (purchase_price,), str_who=margin.instrument_id
    )
    require(
        (sale_covered_by_liquidity is not None) == (holding == "unsettled"),
        message="sale_covered_by_liquidity is required for an unsettled purchase, and only "
        "for it: pass True if a liquidity resource covers the whole sale, False if there is none",
    )
    tuple_reads_nothing = (holding == "settled", sale_covered_by_liquidity is False)
    _require_computed_value(
        margin, str_holding=holding, bool_reads_file=not any(tuple_reads_nothing)
    )
    _require_side_of_future(margin, str_holding=holding)
    decimal_price = Decimal(0) if purchase_price is None else purchase_price
    decimal_recovered = margin.long_value if sale_covered_by_liquidity else Decimal(0)
    dict_amounts = {
        "long": margin.long_value,
        "short": margin.short_value,
        "settled": Decimal(0),
        "unsettled": _floor_difference(decimal_from=decimal_price, decimal_take=decimal_recovered),
        "borrowed": margin.short_value,
    }
    return _build(
        margin,
        str_holding=holding,
        str_measure="required_margin",
        decimal_amount=dict_amounts[holding],
    )


@type_checker
def calculate_worst_scenario_loss(margin: MaximumMargin, *, holding: Holding) -> UnitMargin:
    """Return what one unit loses in the worst scenario.

    For a future it is the same number as the required margin, a reading of this package: the
    file has no neutral flow, so the number can differ from the RCF by that amount. A short
    option loses what the buyback costs above the premium of one unit,
    ``|short_value| - reference_price / price_factor``. With that same price of one unit, a
    stock that was bought, settled or not, loses
    ``max(reference_price / price_factor - long_value, 0)``, and a borrowed one
    ``max(short_value - reference_price / price_factor, 0)``. A long option raises: its required
    margin is 0, but the holder can lose the premium, and the file has no value in the worst
    scenario.


    Parameters
    ----------
    margin : MaximumMargin
        The record of the instrument on the holding day.
    holding : Holding
        ``long`` or ``short`` for a future or an option; the other three for an equity.

    Returns
    -------
    UnitMargin
        The amount, zero or positive.

    Raises
    ------
    UncoveredPositionError
        If the holding is a long option or does not fit the class, the record has 0 on both
        sides, the side held in a future is 0, a short option has a premium of zero or above its
        buyback, or an equity is of the odd lot or the block lot,
        has a reference price of zero or a worst-case value beyond it.

    References
    ----------
    .. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 5.3,
       p. 147-148.
       https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=147
    .. [2] B3. Technical note on fund leverage, April 2024, section 3.2, p. 9 (worst scenario
       minus market value) and section 4.2, p. 14-16 (borrowed stock).
       https://www.b3.com.br/data/files/8B/77/54/7D/60A4C810DC9DE3C8AC094EA8/NotaTecnica_AlavancagemFI.pdf#page=9
    """
    _require_holding(margin, str_holding=holding)
    _require_loss_in_file(margin, str_holding=holding)
    _require_computed_value(margin, str_holding=holding, bool_reads_file=True)
    _require_side_of_future(margin, str_holding=holding)
    _require_round_lot(margin)
    _require_reference_price(margin)
    _require_within_reference(margin, str_holding=holding)
    decimal_price = _price_of_one_unit(margin)
    decimal_bought = _floor_difference(decimal_from=decimal_price, decimal_take=margin.long_value)
    dict_amounts = {
        "long": margin.long_value,
        "short": _short_loss(margin, str_holding=holding),
        "settled": decimal_bought,
        "unsettled": decimal_bought,
        "borrowed": _floor_difference(decimal_from=margin.short_value, decimal_take=decimal_price),
    }
    return _build(
        margin,
        str_holding=holding,
        str_measure="worst_scenario_loss",
        decimal_amount=dict_amounts[holding],
    )


@type_checker
def calculate_haircut(*, reference_price: Decimal, minimum_value: Decimal) -> Decimal:
    """Return the discount of an asset posted as collateral, ``1 - minimum_value / price``.

    The ``MT`` file has two minimum values, ``phi1`` and ``phi2``; the caller chooses one. The
    result is a fraction, such as ``0.18``, and is not the ``PercDeságio`` of the manual.

    Both amounts are in reais for one unit. The file already gives the minimum value so; divide
    only the reference price by the ``PRIC_FCTR`` of the record. The reference price of a foreign
    government bond is in its own currency, for 100 of face value: convert it first.

    Parameters
    ----------
    reference_price : Decimal
        ``Preço de Referência`` of the asset.
    minimum_value : Decimal
        Minimum collateral value of the same record, ``phi1`` or ``phi2``.

    Returns
    -------
    Decimal
        Between 0 and 1, with 28 significant digits, rounded up so that the discount is never
        understated.

    Raises
    ------
    UncoveredPositionError
        If the price is zero, where the haircut is undefined, or below the minimum value.
    ValueError
        If an amount is not finite, is negative, or has more than 20 integer digits or 40
        decimal places.

    References
    ----------
    .. [1] B3. Layout of the maximum theoretical margin file, sheet ``MARGEM TEÓRICA MÁXIMA``.
       https://www.b3.com.br/data/files/FD/11/45/61/A7155710DFA44257AC094EA8/MargemteoricaMaxima-Atualizado2.xlsx
    """
    require(
        reference_price.is_finite() and minimum_value.is_finite(),
        message="every amount must be a finite number",
    )
    require(
        min(reference_price, minimum_value) >= 0,
        message="reference_price and minimum_value cannot be negative",
    )
    _require_in_bounds((reference_price, minimum_value), str_who="haircut")
    if reference_price == 0 or minimum_value > reference_price:
        raise UncoveredPositionError(
            f"no haircut for a reference price of {reference_price} and a minimum value of "
            f"{minimum_value}"
        )
    decimal_discount = _floor_difference(decimal_from=reference_price, decimal_take=minimum_value)
    with localcontext(_RATIO):
        return decimal_discount / reference_price


@type_checker
def _require_holding(cls_margin: MaximumMargin, *, str_holding: str) -> None:
    """Refuse a holding that does not exist for the class of the instrument.

    Parameters
    ----------
    cls_margin : MaximumMargin
        The record of the instrument.
    str_holding : str
        The kind of position.

    Raises
    ------
    UncoveredPositionError
        If the class has no such holding.
    """
    if str_holding not in _HOLDINGS[cls_margin.instrument_class]:
        raise UncoveredPositionError(
            f"{cls_margin.instrument_id}: no holding {str_holding!r} for the class "
            f"{cls_margin.instrument_class}"
        )


@type_checker
def _require_computed_value(
    cls_margin: MaximumMargin, *, str_holding: str, bool_reads_file: bool
) -> None:
    """Refuse a record with 0 on both sides, which is not a computed margin of zero.

    What does not depend on the file is not refused: a long option, a settled stock and a
    purchase with no liquidity resource.

    Parameters
    ----------
    cls_margin : MaximumMargin
        The record of the instrument.
    str_holding : str
        The kind of position.
    bool_reads_file : bool
        Whether the amount depends on the two columns.

    Raises
    ------
    UncoveredPositionError
        If both columns are 0, the amount depends on them and it is not a long option.
    """
    tuple_values = (cls_margin.long_value, cls_margin.short_value)
    tuple_exempt = (
        not bool_reads_file,
        (cls_margin.instrument_class, str_holding) == ("option", "long"),
    )
    if tuple_values == (0, 0) and not any(tuple_exempt):
        raise UncoveredPositionError(
            f"{cls_margin.instrument_id}: the file has 0 on both sides, which is not a computed "
            "margin"
        )


@type_checker
def _require_round_lot(cls_margin: MaximumMargin) -> None:
    """Refuse the loss of a record whose reference price is old.

    The odd lot and the block lot carry the margins of the round lot with a reference price of
    their own, which does not follow the market.

    Parameters
    ----------
    cls_margin : MaximumMargin
        The record of the instrument.

    Raises
    ------
    UncoveredPositionError
        If it is an equity of the odd lot or the block lot.
    """
    if cls_margin.market in {"odd_lot", "block_lot"}:
        raise UncoveredPositionError(
            f"{cls_margin.instrument_id}: the reference price of the {cls_margin.market} is old; "
            "use the record of the round lot"
        )


@type_checker
def _require_within_reference(cls_margin: MaximumMargin, *, str_holding: str) -> None:
    """Refuse a stock whose worst-case value is better than its reference price.

    The loss would be floored at zero with no sign that the two numbers do not match.

    Parameters
    ----------
    cls_margin : MaximumMargin
        The record of the instrument.
    str_holding : str
        The kind of position.

    Raises
    ------
    UncoveredPositionError
        If a bought stock is worth more, or a borrowed one less, than the reference price.
    """
    decimal_price = _price_of_one_unit(cls_margin)
    dict_beyond = {
        "settled": cls_margin.long_value > decimal_price,
        "unsettled": cls_margin.long_value > decimal_price,
        "borrowed": cls_margin.short_value < decimal_price,
    }
    if dict_beyond.get(str_holding, False):
        raise UncoveredPositionError(
            f"{cls_margin.instrument_id}: the value in the worst scenario is beyond the reference "
            f"price of {decimal_price} per unit"
        )


@type_checker
def _require_side_of_future(cls_margin: MaximumMargin, *, str_holding: str) -> None:
    """Refuse the side of a future that the file has as 0.

    Such rows are contracts a few days from maturity, and no document of B3 says that the 0 is a
    computed margin.

    Parameters
    ----------
    cls_margin : MaximumMargin
        The record of the instrument.
    str_holding : str
        The kind of position.

    Raises
    ------
    UncoveredPositionError
        If it is a future and the column of the side held is 0.
    """
    dict_sides = {"long": cls_margin.long_value, "short": cls_margin.short_value}
    if cls_margin.instrument_class == "future" and dict_sides[str_holding] == 0:
        raise UncoveredPositionError(
            f"{cls_margin.instrument_id}: the file has 0 for the {str_holding} side of a future, "
            "which is not confirmed as a computed margin"
        )


@type_checker
def _require_loss_in_file(cls_margin: MaximumMargin, *, str_holding: str) -> None:
    """Refuse the loss of a long option, which the file does not give.

    Parameters
    ----------
    cls_margin : MaximumMargin
        The record of the instrument.
    str_holding : str
        The kind of position.

    Raises
    ------
    UncoveredPositionError
        If it is a long option.
    """
    if (cls_margin.instrument_class, str_holding) == ("option", "long"):
        raise UncoveredPositionError(
            f"{cls_margin.instrument_id}: the holder of a long option can lose the premium, and "
            "the file gives no value of the option in the worst scenario"
        )


@type_checker
def _require_reference_price(cls_margin: MaximumMargin) -> None:
    """Refuse an equity whose loss has nothing to be compared with.

    Parameters
    ----------
    cls_margin : MaximumMargin
        The record of the instrument.

    Raises
    ------
    UncoveredPositionError
        If it is an equity with a reference price of zero.
    """
    if cls_margin.instrument_class == "equity" and cls_margin.reference_price == 0:
        raise UncoveredPositionError(
            f"{cls_margin.instrument_id}: the loss is undefined with a reference price of zero"
        )


@type_checker
def _require_in_bounds(tuple_amounts: tuple[Decimal, ...], *, str_who: str) -> None:
    """Refuse an amount so large or so fine that a subtraction could round it.

    B3's layout gives at most 14 integer digits and 7 decimal places. The bounds leave a wide
    margin, also for an average price the caller computed, and keep every difference exact.

    Parameters
    ----------
    tuple_amounts : tuple[Decimal, ...]
        Finite amounts.
    str_who : str
        What the amounts belong to, for the message.
    """
    require(
        all(
            decimal_amount.adjusted() < _MAX_INTEGER_DIGITS
            and int(decimal_amount.as_tuple().exponent) >= _MIN_EXPONENT
            for decimal_amount in tuple_amounts
        ),
        message=f"{str_who}: an amount takes at most {_MAX_INTEGER_DIGITS} integer digits and "
        f"{-_MIN_EXPONENT} decimal places",
    )


@type_checker
def _short_loss(cls_margin: MaximumMargin, *, str_holding: str) -> Decimal:
    """Return the loss of a short future or option.

    Parameters
    ----------
    cls_margin : MaximumMargin
        The record of the instrument.
    str_holding : str
        The kind of position.

    Returns
    -------
    Decimal
        For a future, the short column with its sign. For a short option, what the buyback costs
        above the premium of one unit. For any other holding, the short column, which is not used.

    Raises
    ------
    UncoveredPositionError
        If the premium of a short option is zero or above the cost of buying it back.
    """
    if (cls_margin.instrument_class, str_holding) != ("option", "short"):
        return cls_margin.short_value
    decimal_premium = _price_of_one_unit(cls_margin)
    decimal_cost = cls_margin.short_value.copy_abs()
    _require_premium(
        cls_margin.instrument_id, decimal_premium=decimal_premium, decimal_cost=decimal_cost
    )
    return _floor_difference(decimal_from=decimal_cost, decimal_take=decimal_premium)


@type_checker
def _require_premium(
    str_instrument: str, *, decimal_premium: Decimal, decimal_cost: Decimal
) -> None:
    """Refuse a premium that cannot be the price of what the buyback costs.

    Parameters
    ----------
    str_instrument : str
        The instrument, for the message.
    decimal_premium : Decimal
        Premium of one unit.
    decimal_cost : Decimal
        Cost of buying one unit back in the worst scenario.

    Raises
    ------
    UncoveredPositionError
        If the premium is zero or above the cost.
    """
    if decimal_premium == 0 or decimal_premium > decimal_cost:
        raise UncoveredPositionError(
            f"{str_instrument}: a premium of {decimal_premium} per unit cannot be compared with a "
            f"buyback of {decimal_cost}"
        )


@type_checker
def _price_of_one_unit(cls_margin: MaximumMargin) -> Decimal:
    """Return the reference price of one unit, whatever the caller's context.

    Parameters
    ----------
    cls_margin : MaximumMargin
        The record of the instrument.

    Returns
    -------
    Decimal
        ``reference_price / price_factor``, truncated at 400 significant digits.
    """
    with localcontext(_EXACT):
        return cls_margin.reference_price / cls_margin.price_factor


@type_checker
def _floor_difference(*, decimal_from: Decimal, decimal_take: Decimal) -> Decimal:
    """Return ``decimal_from - decimal_take``, never below zero, whatever the caller's context.

    Parameters
    ----------
    decimal_from : Decimal
        Amount taken from.
    decimal_take : Decimal
        Amount taken.

    Returns
    -------
    Decimal
        The difference, zero or positive.
    """
    with localcontext(_EXACT):
        return max(decimal_from - decimal_take, Decimal(0))


@type_checker
def _build(
    cls_margin: MaximumMargin,
    *,
    str_holding: Holding,
    str_measure: Measure,
    decimal_amount: Decimal,
) -> UnitMargin:
    """Return the result, with the sign of a loss removed without rounding.

    Parameters
    ----------
    cls_margin : MaximumMargin
        The record the amount comes from.
    str_holding : Holding
        The kind of position.
    str_measure : Measure
        What the amount is.
    decimal_amount : Decimal
        The amount, with any sign.

    Returns
    -------
    UnitMargin
        The amount, zero or positive.
    """
    return UnitMargin(
        instrument_id=cls_margin.instrument_id,
        holding=str_holding,
        holding_day=cls_margin.holding_day,
        measure=str_measure,
        amount=decimal_amount.copy_abs(),
    )
