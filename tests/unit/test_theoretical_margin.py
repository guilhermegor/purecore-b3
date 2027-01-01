"""Sum of margins per unit, with synthetic positions and the technical note's ``USIM5``."""

from decimal import Decimal, localcontext

import numpy as np
import pytest

from purecore_b3 import MaximumMargin, UncoveredPositionError, UnitMargin
from purecore_b3.theoretical_margin import MarginPosition, calculate_theoretical_margin
from purecore_b3.unit_margin import calculate_required_margin


def _unit(str_amount: str, *, int_day: int = 2) -> UnitMargin:
    """Build the required margin of one short future.

    Parameters
    ----------
    str_amount : str
        Margin per unit.
    int_day : int
        Holding day.

    Returns
    -------
    UnitMargin
        The margin per unit.
    """
    return UnitMargin(
        instrument_id="DI",
        holding="short",
        holding_day=int_day,
        measure="required_margin",
        amount=Decimal(str_amount),
    )


def _held(
    *, str_id: str = "DI", int_quantity: int = 3, int_day: int | None = None
) -> MarginPosition:
    """Build a short position.

    Parameters
    ----------
    str_id : str
        Instrument.
    int_quantity : int
        Units.
    int_day : int or None
        Holding day of the position.

    Returns
    -------
    MarginPosition
        The position.
    """
    return MarginPosition(
        instrument_id=str_id, holding="short", quantity=int_quantity, holding_day=int_day
    )


def test_borrowed_stock_of_the_technical_note() -> None:
    """Give B3's 6,950,000 for the borrowed ``USIM5`` of the technical note."""
    cls_row = MaximumMargin(
        instrument_id="USIM5",
        instrument_class="equity",
        holding_day=2,
        reference_price=Decimal(1),
        long_value=Decimal("0.61"),
        short_value=Decimal("1.39"),
        market="round_lot",
        price_factor=1,
    )
    cls_position = MarginPosition(instrument_id="USIM5", holding="borrowed", quantity=5_000_000)

    result = calculate_theoretical_margin(
        [cls_position], unit_margins=[calculate_required_margin(cls_row, holding="borrowed")]
    )

    assert result.total == Decimal(6_950_000)


def test_line_shows_how_the_amount_was_made() -> None:
    """Keep quantity, margin per unit, day and product."""
    result = calculate_theoretical_margin([_held()], unit_margins=[_unit("2739.6157")])
    cls_line = result.lines[0]

    assert (cls_line.quantity, cls_line.unit_margin, cls_line.holding_day, cls_line.amount) == (
        3,
        Decimal("2739.6157"),
        2,
        Decimal("8218.8471"),
    )


def test_positions_add_up_without_offsetting() -> None:
    """Sum every position, also two of the same instrument."""
    result = calculate_theoretical_margin(
        [_held(), _held(int_quantity=1)], unit_margins=[_unit("10.5")]
    )

    assert result.total == Decimal(42)


def test_position_without_margin_is_listed() -> None:
    """Never count a position without a margin per unit as zero in silence."""
    cls_unknown = _held(str_id="DOL")

    result = calculate_theoretical_margin([_held(), cls_unknown], unit_margins=[_unit("10")])

    assert result.missing == (cls_unknown,)


@pytest.mark.parametrize(
    ("list_positions", "bool_expected"), [([], False), ([_held(str_id="DOL")], True)]
)
def test_total_says_when_it_is_partial(
    *, list_positions: list[MarginPosition], bool_expected: bool
) -> None:
    """Flag a total that leaves a position out.

    Parameters
    ----------
    list_positions : list[MarginPosition]
        The positions.
    bool_expected : bool
        Whether the total is partial.
    """
    result = calculate_theoretical_margin(list_positions, unit_margins=[_unit("10")])

    assert result.is_partial is bool_expected


def test_empty_list_sums_to_zero() -> None:
    """No position, nothing to require and nothing left out."""
    result = calculate_theoretical_margin([], unit_margins=[])

    assert (result.total, result.is_partial) == (0, False)


def test_one_instrument_of_two_classes_is_refused() -> None:
    """A future side and a stock holding for one instrument contradict each other."""
    cls_stock = UnitMargin(
        instrument_id="DI",
        holding="borrowed",
        holding_day=2,
        measure="required_margin",
        amount=Decimal(1),
    )

    with pytest.raises(ValueError, match="two classes"):
        calculate_theoretical_margin([_held()], unit_margins=[_unit("10"), cls_stock])


def test_refusal_of_a_unit_margin_names_the_instrument() -> None:
    """The caller learns which position cannot be calculated."""
    cls_row = MaximumMargin(
        instrument_id="DI1F27",
        instrument_class="future",
        holding_day=2,
        reference_price=Decimal("99695.73"),
        long_value=Decimal(0),
        short_value=Decimal("-58.8652"),
        market=None,
        price_factor=1,
    )

    with pytest.raises(UncoveredPositionError, match="DI1F27"):
        calculate_required_margin(cls_row, holding="long")


@pytest.mark.parametrize(
    ("int_position_day", "int_call_day", "str_expected"),
    [(None, 2, "30"), (None, 5, "60"), (5, 2, "60")],
)
def test_holding_day(
    *, int_position_day: int | None, int_call_day: int, str_expected: str
) -> None:
    """Use the position's day, or the one of the call.

    Parameters
    ----------
    int_position_day : int or None
        Day of the position.
    int_call_day : int
        Day of the call.
    str_expected : str
        Total.
    """
    result = calculate_theoretical_margin(
        [_held(int_day=int_position_day)],
        unit_margins=[_unit("10"), _unit("20", int_day=5)],
        holding_day=int_call_day,
    )

    assert result.total == Decimal(str_expected)


def test_default_holding_day_is_two() -> None:
    """Take day 2 when nothing is said."""
    result = calculate_theoretical_margin(
        [_held()], unit_margins=[_unit("20", int_day=5), _unit("10")]
    )

    assert result.lines[0].holding_day == 2


def test_margin_of_another_day_is_refused() -> None:
    """Never mix holding days in silence."""
    with pytest.raises(ValueError, match="only for another one"):
        calculate_theoretical_margin([_held()], unit_margins=[_unit("20", int_day=5)])


def test_loss_is_not_summed() -> None:
    """Sum only the required margin."""
    cls_loss = UnitMargin(
        instrument_id="DI",
        holding="short",
        holding_day=2,
        measure="worst_scenario_loss",
        amount=Decimal(1),
    )

    with pytest.raises(ValueError, match="only the required margin"):
        calculate_theoretical_margin([_held()], unit_margins=[cls_loss])


def test_two_margins_for_one_key_raise() -> None:
    """Never pick one of two margins per unit."""
    with pytest.raises(ValueError, match="two margins"):
        calculate_theoretical_margin([_held()], unit_margins=[_unit("1"), _unit("2")])


def test_two_margins_say_what_to_do() -> None:
    """Point two purchases at two prices to the average price."""
    with pytest.raises(ValueError, match="average price paid"):
        calculate_theoretical_margin([_held()], unit_margins=[_unit("1"), _unit("2")])


def test_negative_margin_per_unit_is_refused() -> None:
    """Refuse a short future taken straight from the ``MT`` file."""
    with pytest.raises(ValueError, match="zero or more"):
        _unit("-2739.6157")


@pytest.mark.parametrize("int_quantity", [0, -1])
def test_quantity_must_be_positive(*, int_quantity: int) -> None:
    """Take the side from the holding, never from a sign.

    Parameters
    ----------
    int_quantity : int
        Units.
    """
    with pytest.raises(ValueError, match="quantity"):
        _held(int_quantity=int_quantity)


def test_negative_holding_day_is_refused() -> None:
    """Refuse a day that does not exist."""
    with pytest.raises(ValueError, match="holding_day"):
        calculate_theoretical_margin([], unit_margins=[], holding_day=-1)


def test_negative_holding_day_of_a_position_is_refused() -> None:
    """Refuse it on the position as on the call."""
    with pytest.raises(ValueError, match="holding_day"):
        _held(int_day=-1)


def test_numpy_integers_are_accepted() -> None:
    """Take quantities and days read from a table."""
    result = calculate_theoretical_margin(
        [_held(int_quantity=np.int64(3), int_day=np.int64(2))],
        unit_margins=[_unit("10")],
        holding_day=np.int64(2),
    )

    assert (result.total, type(result.lines[0].quantity)) == (Decimal(30), int)


def test_precision_of_the_caller_does_not_change_the_total() -> None:
    """Multiply and add with the package's own decimal context."""
    with localcontext(prec=3):
        result = calculate_theoretical_margin([_held()], unit_margins=[_unit("2739.6157")])

    assert result.total == Decimal("8218.8471")


def test_margins_of_instruments_not_held_are_ignored() -> None:
    """A duplicate or another measure of an instrument that is not held changes nothing."""
    cls_other = UnitMargin(
        instrument_id="DOL",
        holding="short",
        holding_day=2,
        measure="worst_scenario_loss",
        amount=Decimal(1),
    )

    cls_result = calculate_theoretical_margin(
        [_held()], unit_margins=[_unit("20"), cls_other, cls_other]
    )

    assert cls_result.total == Decimal(60)
