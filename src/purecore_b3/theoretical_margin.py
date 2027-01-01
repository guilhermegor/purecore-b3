"""Sum of the margins that each position would require alone, a reference for a margin call.

It is for a sanity check only. It is **not** B3's margin of the portfolio (``CORE0``). With
positions that offset each other the sum is above it, and B3 can ask nothing. With a position
larger than the daily liquidity limit, or with a concentration charge, B3 can ask **more** than
the sum. So it is neither a ceiling nor a floor. ``docs/validation.md`` has one case of each on
B3's simulator.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 5.3, p. 147-148
   (margin per unit and concentration charge) and section 7.6 (liquidity resource), p. 337.
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=147
.. [2] B3. Technical note on fund leverage, April 2024, section 4.2, p. 14-16 (borrowed stock).
   https://www.b3.com.br/data/files/8B/77/54/7D/60A4C810DC9DE3C8AC094EA8/NotaTecnica_AlavancagemFI.pdf#page=14

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext

from purecore_b3._internal.utils.typing import TypeChecker, type_checker
from purecore_b3._internal.validation import require, store_fields, validate_fields
from purecore_b3.unit_margin import Holding, UnitMargin


_EXACT = Context(prec=400)


@dataclass(frozen=True, kw_only=True)
class MarginPosition(metaclass=TypeChecker):
    """Units of one instrument held in one way.

    Attributes
    ----------
    instrument_id : str
        The same identification as in the margin per unit.
    holding : Holding
        The kind of position; it says the side, so ``quantity`` has no sign.
    quantity : int
        Units, one or more.
    holding_day : int or None
        Holding period of this position in business days, when it is not the one of the call.
    """

    instrument_id: str
    holding: Holding
    quantity: int
    holding_day: int | None = None

    def __post_init__(self) -> None:
        """Refuse a wrong type, a quantity that is not positive or a negative day."""
        validate_fields(self)
        int_day = None if self.holding_day is None else int(self.holding_day)
        store_fields(self, dict_values={"quantity": int(self.quantity), "holding_day": int_day})
        require(self.quantity > 0, message=f"{self.instrument_id}: quantity must be positive")
        require(
            self.holding_day is None or self.holding_day >= 0,
            message=f"{self.instrument_id}: holding_day cannot be negative",
        )


@dataclass(frozen=True, kw_only=True)
class MarginLine(metaclass=TypeChecker):
    """What one position adds to the total.

    Attributes
    ----------
    instrument_id : str
        The instrument.
    holding : Holding
        The kind of position.
    quantity : int
        Units.
    holding_day : int
        Holding period of the margin per unit used.
    unit_margin : Decimal
        Margin of one unit.
    amount : Decimal
        ``quantity`` times ``unit_margin``, exact.
    """

    instrument_id: str
    holding: Holding
    quantity: int
    holding_day: int
    unit_margin: Decimal
    amount: Decimal

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type."""
        validate_fields(self)


@dataclass(frozen=True, kw_only=True)
class GrossTheoreticalMargin(metaclass=TypeChecker):
    """Required margin of each position alone, and the sum. No position offsets another.

    Attributes
    ----------
    total : Decimal
        Sum of the ``amount`` of the lines. When ``is_partial`` is true it covers only those
        lines: the positions in ``missing`` are not in it.
    lines : tuple[MarginLine, ...]
        One per position that has a margin per unit, in the order given.
    missing : tuple[MarginPosition, ...]
        Positions without a margin per unit. They are not counted as zero.
    """

    total: Decimal
    lines: tuple[MarginLine, ...]
    missing: tuple[MarginPosition, ...]

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type."""
        validate_fields(self)

    @property
    def is_partial(self) -> bool:
        """Whether the total leaves a position out.

        Returns
        -------
        bool
            True when ``missing`` is not empty; ``total`` then covers only ``lines``.
        """
        return bool(self.missing)


@type_checker
def calculate_theoretical_margin(
    positions: Sequence[MarginPosition],
    *,
    unit_margins: Sequence[UnitMargin],
    holding_day: int = 2,
) -> GrossTheoreticalMargin:
    """Return the required margin of each position alone, and the sum.

    The result is a reference for a margin call, for a sanity check only. It is not B3's margin
    of the portfolio (``CORE0``): B3 can ask less, or more for a large position. A position
    without a margin per unit is listed in ``missing`` and is not in the total, which then
    covers only ``lines``: read ``is_partial`` with ``total``.

    The default of 2 business days is a choice of this package for a sanity check, not a rule
    published by B3. A longer holding period changes the number.

    Parameters
    ----------
    positions : Sequence[MarginPosition]
        What is held.
    unit_margins : Sequence[UnitMargin]
        Required margin per unit, from :func:`purecore_b3.unit_margin.calculate_required_margin`.
        Those of instruments that are not held are ignored. For an unsettled purchase, the
        amount already carries the caller's ``sale_covered_by_liquidity``.
    holding_day : int, optional
        Holding period in business days, for the positions that do not state their own.

    Returns
    -------
    GrossTheoreticalMargin
        One line per position with a margin per unit, the missing positions and the total. An
        empty list of positions gives a total of 0.

    Raises
    ------
    ValueError
        If a margin per unit is of another measure or repeated, one instrument has margins of a
        future or option and of a stock, or a position has a margin per unit only for another
        holding day.

    References
    ----------
    .. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 5.3, p. 147.
       https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=147
    """
    holding_day = int(holding_day)
    require(holding_day >= 0, message="holding_day cannot be negative")
    set_held = {cls_position.instrument_id for cls_position in positions}
    dict_margins = _index_margins(
        [cls_margin for cls_margin in unit_margins if cls_margin.instrument_id in set_held]
    )
    tuple_found = tuple(
        (
            cls_position,
            _find_margin(cls_position, dict_margins=dict_margins, int_holding_day=holding_day),
        )
        for cls_position in positions
    )
    tuple_lines = tuple(
        _multiply(cls_position, cls_margin=cls_margin)
        for cls_position, cls_margin in tuple_found
        if cls_margin is not None
    )
    with localcontext(_EXACT):
        decimal_total = sum((cls_line.amount for cls_line in tuple_lines), start=Decimal(0))
    return GrossTheoreticalMargin(
        total=decimal_total,
        lines=tuple_lines,
        missing=tuple(cls_position for cls_position, cls_margin in tuple_found if not cls_margin),
    )


@type_checker
def _find_margin(
    cls_position: MarginPosition,
    *,
    dict_margins: dict[tuple[str, str, int], UnitMargin],
    int_holding_day: int,
) -> UnitMargin | None:
    """Return the margin per unit of a position, refusing one of another holding day only.

    Parameters
    ----------
    cls_position : MarginPosition
        The position.
    dict_margins : dict[tuple[str, str, int], UnitMargin]
        The margins per unit, by instrument, holding and day.
    int_holding_day : int
        Holding day of the call, for a position without its own.

    Returns
    -------
    UnitMargin or None
        None when there is no margin per unit for the instrument and holding.
    """
    int_day = int_holding_day if cls_position.holding_day is None else cls_position.holding_day
    tuple_held = (cls_position.instrument_id, cls_position.holding)
    cls_margin = dict_margins.get((*tuple_held, int_day))
    require(
        cls_margin is not None or tuple_held not in {tuple_key[:2] for tuple_key in dict_margins},
        message=f"{cls_position.instrument_id}: no margin per unit for holding day {int_day}, "
        "only for another one",
    )
    return cls_margin


@type_checker
def _index_margins(
    list_margins: Sequence[UnitMargin],
) -> dict[tuple[str, str, int], UnitMargin]:
    """Return each margin per unit under its instrument, holding and day.

    Parameters
    ----------
    list_margins : Sequence[UnitMargin]
        The margins per unit.

    Returns
    -------
    dict[tuple[str, str, int], UnitMargin]
        The same margins, by key.
    """
    dict_margins: dict[tuple[str, str, int], UnitMargin] = {}
    dict_sides: dict[str, bool] = {}
    for cls_margin in list_margins:
        _add_margin(cls_margin, dict_margins=dict_margins, dict_sides=dict_sides)
    return dict_margins


@type_checker
def _add_margin(
    cls_margin: UnitMargin,
    *,
    dict_margins: dict[tuple[str, str, int], UnitMargin],
    dict_sides: dict[str, bool],
) -> None:
    """Add one margin per unit, refusing the wrong measure, a second class and a repeated key.

    Parameters
    ----------
    cls_margin : UnitMargin
        The margin per unit.
    dict_margins : dict[tuple[str, str, int], UnitMargin]
        The margins added so far.
    dict_sides : dict[str, bool]
        Per instrument added so far, whether its margins are of ``long`` or ``short``.
    """
    require(
        cls_margin.measure == "required_margin",
        message=f"{cls_margin.instrument_id}: only the required margin is summed, not "
        f"{cls_margin.measure}",
    )
    bool_side = cls_margin.holding in {"long", "short"}
    require(
        dict_sides.setdefault(cls_margin.instrument_id, bool_side) == bool_side,
        message=f"{cls_margin.instrument_id}: margins of two classes for one instrument",
    )
    tuple_key = (cls_margin.instrument_id, cls_margin.holding, cls_margin.holding_day)
    require(
        tuple_key not in dict_margins,
        message=f"{cls_margin.instrument_id}: two margins per unit for {cls_margin.holding} on "
        f"holding day {cls_margin.holding_day}; for unsettled purchases of one settlement date, "
        "pass one at the average price paid, weighted by quantity; call again for another date",
    )
    dict_margins[tuple_key] = cls_margin


@type_checker
def _multiply(cls_position: MarginPosition, *, cls_margin: UnitMargin) -> MarginLine:
    """Return the line of one position.

    Parameters
    ----------
    cls_position : MarginPosition
        The position.
    cls_margin : UnitMargin
        Its margin per unit.

    Returns
    -------
    MarginLine
        Quantity, margin per unit and product.
    """
    with localcontext(_EXACT):
        decimal_amount = cls_position.quantity * cls_margin.amount
    return MarginLine(
        instrument_id=cls_position.instrument_id,
        holding=cls_position.holding,
        quantity=cls_position.quantity,
        holding_day=cls_margin.holding_day,
        unit_margin=cls_margin.amount,
        amount=decimal_amount,
    )
