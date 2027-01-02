"""Margin per unit and haircut, with rows of B3's ``MT`` file of 23/12/2026."""

from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal, localcontext

import numpy as np
import pytest

from purecore_b3 import MaximumMargin, UncoveredPositionError, UnitMargin
from purecore_b3.unit_margin import (
    Holding,
    InstrumentClass,
    Market,
    calculate_haircut,
    calculate_required_margin,
    calculate_worst_scenario_loss,
)


def _row_of(tuple_row: tuple[InstrumentClass, str, str, str]) -> MaximumMargin:
    """Build the record of an instrument on holding day 2.

    Parameters
    ----------
    tuple_row : tuple
        Class, reference price, long column and short column.

    Returns
    -------
    MaximumMargin
        The record.
    """
    str_class, str_reference, str_long, str_short = tuple_row
    return MaximumMargin(
        instrument_id="X",
        instrument_class=str_class,
        holding_day=2,
        reference_price=Decimal(str_reference),
        long_value=Decimal(str_long),
        short_value=Decimal(str_short),
        market="round_lot" if str_class == "equity" else None,
        price_factor=1,
    )


_DI1F29 = ("future", "77793.08", "-3334.305", "-2739.6157")
_PETRA469W4 = ("option", "0.14", "0", "-6.5292")
_BOVA11 = ("equity", "164.69", "135.0458", "194.3342")


@pytest.mark.parametrize(
    ("tuple_row", "str_holding", "str_expected"),
    [
        (_DI1F29, "long", "3334.305"),
        (_DI1F29, "short", "2739.6157"),
        (_PETRA469W4, "long", "0"),
        (_PETRA469W4, "short", "6.5292"),
        (_BOVA11, "settled", "0"),
        (_BOVA11, "borrowed", "194.3342"),
    ],
)
def test_required_margin(
    *, tuple_row: tuple[InstrumentClass, str, str, str], str_holding: Holding, str_expected: str
) -> None:
    """Return each class's margin as zero or positive.

    Parameters
    ----------
    tuple_row : tuple
        Class and amounts of the record.
    str_holding : Holding
        Kind of position.
    str_expected : str
        Margin per unit.
    """
    result = calculate_required_margin(_row_of(tuple_row), holding=str_holding)

    assert result.amount == Decimal(str_expected)


@pytest.mark.parametrize(
    ("str_price", "str_expected"),
    [("164.69", "29.6442"), ("170.00", "34.9542"), ("130.00", "0")],
)
def test_unsettled_purchase(*, str_price: str, str_expected: str) -> None:
    """Require what the worst sale does not pay back.

    Parameters
    ----------
    str_price : str
        Purchase price.
    str_expected : str
        Margin per unit.
    """
    result = calculate_required_margin(
        _row_of(_BOVA11),
        holding="unsettled",
        purchase_price=Decimal(str_price),
        sale_covered_by_liquidity=True,
    )

    assert result.amount == Decimal(str_expected)


@pytest.mark.parametrize(
    ("tuple_row", "str_holding", "str_expected"),
    [
        (_DI1F29, "long", "3334.305"),
        (_DI1F29, "short", "2739.6157"),
        (_PETRA469W4, "short", "6.3892"),
        (_BOVA11, "settled", "29.6442"),
        (_BOVA11, "unsettled", "29.6442"),
        (_BOVA11, "borrowed", "29.6442"),
        (("equity", "100", "100", "183.1968"), "settled", "0"),
        (("equity", "100", "9.702", "100"), "borrowed", "0"),
    ],
)
def test_worst_scenario_loss(
    *, tuple_row: tuple[InstrumentClass, str, str, str], str_holding: Holding, str_expected: str
) -> None:
    """Return the loss against the reference price, never below zero.

    Parameters
    ----------
    tuple_row : tuple
        Class and amounts of the record.
    str_holding : Holding
        Kind of position.
    str_expected : str
        Loss per unit.
    """
    result = calculate_worst_scenario_loss(_row_of(tuple_row), holding=str_holding)

    assert result.amount == Decimal(str_expected)


@pytest.mark.parametrize(
    ("str_price", "bool_covered", "str_expected"),
    [
        ("130", True, "0"),
        ("164.69", True, "2964.42"),
        ("170", True, "3495.42"),
        ("130", False, "13000"),
        ("164.69", False, "16469"),
        ("170", False, "17000"),
    ],
)
def test_matches_the_simulator_of_2026_12_28(
    *, str_price: str, bool_covered: bool, str_expected: str
) -> None:
    """Give B3's simulator amounts for 100 ``BOVA11``, with and without the resource.

    Parameters
    ----------
    str_price : str
        Purchase price.
    bool_covered : bool
        Whether the liquidity resource covers the sale.
    str_expected : str
        Margin of 100 units.
    """
    result = calculate_required_margin(
        _row_of(_BOVA11),
        holding="unsettled",
        purchase_price=Decimal(str_price),
        sale_covered_by_liquidity=bool_covered,
    )

    assert result.amount * 100 == Decimal(str_expected)


@pytest.mark.parametrize(
    ("str_holding", "obj_price", "obj_covered"),
    [("unsettled", Decimal(170), None), ("settled", None, True), ("borrowed", None, False)],
)
def test_resource_choice_out_of_place_raises(
    *, str_holding: Holding, obj_price: Decimal | None, obj_covered: bool | None
) -> None:
    """Ask about the resource for an unsettled purchase, and only for it.

    Parameters
    ----------
    str_holding : Holding
        Kind of position.
    obj_price : Decimal or None
        Purchase price.
    obj_covered : bool or None
        Answer about the resource.
    """
    with pytest.raises(ValueError, match="pass True if"):
        calculate_required_margin(
            _row_of(_BOVA11),
            holding=str_holding,
            purchase_price=obj_price,
            sale_covered_by_liquidity=obj_covered,
        )


def test_borrowed_stock_of_the_technical_note() -> None:
    """Give the margin of B3's ``USIM5`` example: 6,950,000 for a notional of 5,000,000."""
    cls_margin = _row_of(("equity", "1", "0.61", "1.39"))

    result = calculate_required_margin(cls_margin, holding="borrowed")

    assert result.amount * 5_000_000 == Decimal(6_950_000)


def test_result_carries_its_origin() -> None:
    """Keep the instrument, the day, the position and the measure with the amount."""
    result = calculate_required_margin(_row_of(_BOVA11), holding="borrowed")

    assert result == UnitMargin(
        instrument_id="X",
        holding="borrowed",
        holding_day=2,
        measure="required_margin",
        amount=Decimal("194.3342"),
    )


def test_precision_of_the_caller_does_not_change_the_amount() -> None:
    """Subtract with the package's own decimal context."""
    with localcontext(prec=3):
        result = calculate_worst_scenario_loss(_row_of(_BOVA11), holding="settled")

    assert result.amount == Decimal("29.6442")


@pytest.mark.parametrize(
    ("str_class", "str_long", "str_short"),
    [
        ("future", "135.0458", "194.3342"),
        ("option", "0", "6.5292"),
        ("future", "1", "-1"),
        ("equity", "-3334.305", "-2739.6157"),
        ("equity", "0", "-1"),
        ("equity", "194.3342", "135.0458"),
    ],
)
def test_signs_of_another_convention_raise(
    *, str_class: InstrumentClass, str_long: str, str_short: str
) -> None:
    """Never convert signs that do not fit the class.

    Parameters
    ----------
    str_class : InstrumentClass
        Class of the instrument.
    str_long : str
        Long column.
    str_short : str
        Short column.
    """
    with pytest.raises(UncoveredPositionError, match="convention"):
        _row_of((str_class, "10", str_long, str_short))


@pytest.mark.parametrize(
    ("str_reference", "str_long", "str_short"),
    [
        ("NaN", "0", "0"),
        ("1", "NaN", "0"),
        ("1", "0", "Infinity"),
        ("-1", "0", "0"),
    ],
)
def test_unusable_amounts_raise(*, str_reference: str, str_long: str, str_short: str) -> None:
    """Refuse an amount that is not a number, infinite or a negative price.

    Parameters
    ----------
    str_reference : str
        Reference price.
    str_long : str
        Long column.
    str_short : str
        Short column.
    """
    with pytest.raises(ValueError, match="X: "):
        _row_of(("equity", str_reference, str_long, str_short))


@pytest.mark.parametrize("str_market", ["odd_lot", "block_lot"])
def test_loss_outside_the_round_lot_raises(*, str_market: Market) -> None:
    """Never compare with the old reference price of the odd lot or the block lot.

    Parameters
    ----------
    str_market : Market
        Market of the record.
    """
    cls_margin = replace(_row_of(_BOVA11), market=str_market)

    with pytest.raises(UncoveredPositionError, match="round lot"):
        calculate_worst_scenario_loss(cls_margin, holding="settled")


@pytest.mark.parametrize("str_market", ["odd_lot", "block_lot"])
def test_required_margin_outside_the_round_lot_is_answered(*, str_market: Market) -> None:
    """The required margin does not read the reference price.

    Parameters
    ----------
    str_market : Market
        Market of the record.
    """
    cls_margin = replace(_row_of(_BOVA11), market=str_market)

    result = calculate_required_margin(cls_margin, holding="borrowed")

    assert result.amount == Decimal("194.3342")


@pytest.mark.parametrize(("str_class", "obj_market"), [("equity", None), ("future", "round_lot")])
def test_market_out_of_place_raises(
    *, str_class: InstrumentClass, obj_market: Market | None
) -> None:
    """Ask for the market of an equity record, and only of it.

    Parameters
    ----------
    str_class : InstrumentClass
        Class of the instrument.
    obj_market : Market or None
        Market given.
    """
    with pytest.raises(ValueError, match="market is required"):
        replace(_row_of((str_class, "10", "0", "0")), market=obj_market)


def test_empty_field_is_not_zero() -> None:
    """Refuse a missing column."""
    with pytest.raises(TypeError):
        MaximumMargin(
            instrument_id="X",
            instrument_class="equity",
            holding_day=2,
            reference_price=Decimal(1),
            long_value=None,
            short_value=Decimal(1),
            market="round_lot",
            price_factor=1,
        )


@pytest.mark.parametrize(
    ("str_holding", "obj_price"),
    [
        ("unsettled", None),
        ("unsettled", Decimal(0)),
        ("unsettled", Decimal("NaN")),
        ("settled", Decimal(10)),
    ],
)
def test_purchase_price_out_of_place_raises(
    *, str_holding: Holding, obj_price: Decimal | None
) -> None:
    """Ask for a usable price for an unsettled purchase, and only for it.

    Parameters
    ----------
    str_holding : Holding
        Kind of position.
    obj_price : Decimal or None
        Purchase price.
    """
    with pytest.raises(ValueError, match="purchase_price"):
        calculate_required_margin(_row_of(_BOVA11), holding=str_holding, purchase_price=obj_price)


@pytest.mark.parametrize(
    ("tuple_row", "str_holding"),
    [(_BOVA11, "short"), (_BOVA11, "long"), (_DI1F29, "borrowed")],
)
def test_holding_of_another_class_raises(
    *, tuple_row: tuple[InstrumentClass, str, str, str], str_holding: Holding
) -> None:
    """Refuse a kind of position the class does not have.

    Parameters
    ----------
    tuple_row : tuple
        Class and amounts of the record.
    str_holding : Holding
        Kind of position.
    """
    with pytest.raises(UncoveredPositionError, match="no holding"):
        calculate_required_margin(_row_of(tuple_row), holding=str_holding)


@pytest.mark.parametrize(
    ("str_class", "str_holding"),
    [
        ("future", "long"),
        ("future", "short"),
        ("option", "short"),
        ("equity", "borrowed"),
    ],
)
def test_record_with_zero_on_both_sides_raises(
    *, str_class: InstrumentClass, str_holding: Holding
) -> None:
    """Never take two zeros of the file for a margin of zero.

    Parameters
    ----------
    str_class : InstrumentClass
        Class of the instrument.
    str_holding : Holding
        Kind of position.
    """
    cls_margin = _row_of((str_class, "10", "0", "0"))

    with pytest.raises(UncoveredPositionError, match="both sides"):
        calculate_required_margin(cls_margin, holding=str_holding)


def test_long_option_with_zero_on_both_sides_requires_nothing() -> None:
    """A long option requires no margin, whatever the file has for the short side."""
    cls_margin = _row_of(("option", "10", "0", "0"))

    result = calculate_required_margin(cls_margin, holding="long")

    assert result.amount == 0


def test_loss_of_a_record_with_zero_on_both_sides_raises() -> None:
    """Never answer a loss of zero from two zeros of the file."""
    cls_margin = _row_of(("equity", "10", "0", "0"))

    with pytest.raises(UncoveredPositionError, match="both sides"):
        calculate_worst_scenario_loss(cls_margin, holding="borrowed")


def test_option_with_a_long_value_raises() -> None:
    """A long option column other than zero is not an option's."""
    with pytest.raises(UncoveredPositionError, match="convention"):
        _row_of(("option", "10", "-1", "-2"))


def test_matches_the_simulator_of_petr4() -> None:
    """Give B3's simulator amount for 100 ``PETR4`` bought at 50.00 and not settled."""
    result = calculate_required_margin(
        _row_of(("equity", "41.04", "28.728", "51.3")),
        holding="unsettled",
        purchase_price=Decimal("50.00"),
        sale_covered_by_liquidity=True,
    )

    assert result.amount * 100 == Decimal("2127.20")


@pytest.mark.parametrize(
    ("tuple_row", "str_holding"),
    [
        (("equity", "100", "137.9915", "183.1968"), "settled"),
        (("equity", "100", "137.9915", "183.1968"), "unsettled"),
        (("equity", "100", "9.702", "66.15"), "borrowed"),
    ],
)
def test_loss_with_a_value_beyond_the_reference_price_raises(
    *, tuple_row: tuple[InstrumentClass, str, str, str], str_holding: Holding
) -> None:
    """Never answer zero when the reference price does not match the worst scenario.

    Parameters
    ----------
    tuple_row : tuple
        Class and amounts of the record.
    str_holding : Holding
        Kind of position.
    """
    cls_margin = _row_of(tuple_row)

    with pytest.raises(UncoveredPositionError, match="beyond the reference price"):
        calculate_worst_scenario_loss(cls_margin, holding=str_holding)


@pytest.mark.parametrize(
    ("str_holding", "obj_price", "obj_covered", "str_expected"),
    [("settled", None, None, "0"), ("unsettled", Decimal(50), False, "50")],
)
def test_amount_that_reads_no_value_ignores_the_two_zeros(
    *,
    str_holding: Holding,
    obj_price: Decimal | None,
    obj_covered: bool | None,
    str_expected: str,
) -> None:
    """Answer what does not depend on the file, as for a long option.

    Parameters
    ----------
    str_holding : Holding
        Kind of position.
    obj_price : Decimal or None
        Purchase price.
    obj_covered : bool or None
        Whether the resource covers the sale.
    str_expected : str
        Margin per unit.
    """
    result = calculate_required_margin(
        _row_of(("equity", "10", "0", "0")),
        holding=str_holding,
        purchase_price=obj_price,
        sale_covered_by_liquidity=obj_covered,
    )

    assert result.amount == Decimal(str_expected)


def test_covered_purchase_with_two_zeros_raises() -> None:
    """The covered purchase reads the value of the sale."""
    cls_margin = _row_of(("equity", "10", "0", "0"))

    with pytest.raises(UncoveredPositionError, match="both sides"):
        calculate_required_margin(
            cls_margin,
            holding="unsettled",
            purchase_price=Decimal(50),
            sale_covered_by_liquidity=True,
        )


def test_minimum_value_of_zero_is_a_whole_haircut() -> None:
    """An asset with no collateral value is discounted whole."""
    decimal_haircut = calculate_haircut(reference_price=Decimal(10), minimum_value=Decimal(0))

    assert decimal_haircut == 1


_DI1F27 = ("future", "99695.73", "0", "-58.8652")


@pytest.mark.parametrize("fn_measure", [calculate_required_margin, calculate_worst_scenario_loss])
def test_future_side_with_zero_raises(*, fn_measure: Callable[..., UnitMargin]) -> None:
    """Never take a single zero of a future for a margin of zero.

    Parameters
    ----------
    fn_measure : Callable
        One of the two measures.
    """
    cls_margin = _row_of(_DI1F27)

    with pytest.raises(UncoveredPositionError, match="long side"):
        fn_measure(cls_margin, holding="long")


@pytest.mark.parametrize("fn_measure", [calculate_required_margin, calculate_worst_scenario_loss])
def test_future_side_with_a_value_is_answered(*, fn_measure: Callable[..., UnitMargin]) -> None:
    """The other side of the same record is a computed margin.

    Parameters
    ----------
    fn_measure : Callable
        One of the two measures.
    """
    result = fn_measure(_row_of(_DI1F27), holding="short")

    assert result.amount == Decimal("58.8652")


@pytest.mark.parametrize("str_amount", ["0." + "8" + "9" * 400, "1E-1000399", "1E+20", "0E-41"])
def test_amount_outside_the_bounds_is_refused(*, str_amount: str) -> None:
    """Never subtract an amount the decimal context would round.

    Parameters
    ----------
    str_amount : str
        An amount with too many digits or places.
    """
    with pytest.raises(ValueError, match="40 decimal places"):
        _row_of(("equity", str_amount, "0", "0"))


@pytest.mark.parametrize(
    ("str_price", "str_minimum"), [("1", "0." + "8" + "9" * 400), ("1E-1000399", "0")]
)
def test_haircut_of_amounts_outside_the_bounds_is_refused(
    *, str_price: str, str_minimum: str
) -> None:
    """Refuse the two cases where the subtraction was not exact.

    Parameters
    ----------
    str_price : str
        Reference price.
    str_minimum : str
        Minimum value.
    """
    with pytest.raises(ValueError, match="40 decimal places"):
        calculate_haircut(reference_price=Decimal(str_price), minimum_value=Decimal(str_minimum))


def test_purchase_price_outside_the_bounds_is_refused() -> None:
    """The purchase price enters the same subtraction."""
    with pytest.raises(ValueError, match="40 decimal places"):
        calculate_required_margin(
            _row_of(_BOVA11),
            holding="unsettled",
            purchase_price=Decimal("1E-1000399"),
            sale_covered_by_liquidity=True,
        )


_IBOV11 = ("equity", "166987.43", "1369.2969", "1970.4516")


@pytest.mark.parametrize(
    ("str_holding", "str_expected"), [("settled", "300.5774"), ("borrowed", "300.5773")]
)
def test_loss_of_a_price_quoted_per_hundred(*, str_holding: Holding, str_expected: str) -> None:
    """``IBOV11`` of 23/12/2026 has a quotation factor of 100.

    Parameters
    ----------
    str_holding : Holding
        Kind of position.
    str_expected : str
        Loss per unit.
    """
    cls_margin = replace(_row_of(_IBOV11), price_factor=100)

    result = calculate_worst_scenario_loss(cls_margin, holding=str_holding)

    assert result.amount == Decimal(str_expected)


def test_quotient_does_not_follow_the_context_of_the_caller() -> None:
    """Divide the reference price under the package's own context."""
    cls_margin = replace(_row_of(_IBOV11), price_factor=100)

    with localcontext(prec=3):
        result = calculate_worst_scenario_loss(cls_margin, holding="settled")

    assert result.amount == Decimal("300.5774")


@pytest.mark.parametrize("int_factor", [0, -1])
def test_price_factor_must_be_positive(*, int_factor: int) -> None:
    """Refuse a factor that cannot divide a price.

    Parameters
    ----------
    int_factor : int
        Quotation factor.
    """
    with pytest.raises(ValueError, match="price_factor"):
        replace(_row_of(_BOVA11), price_factor=int_factor)


def test_loss_of_a_short_option_is_the_cost_above_the_premium() -> None:
    """``IBOVA141``: premium of 25,908 per 100 and a buyback of 557.0575."""
    cls_margin = replace(_row_of(("option", "25908", "0", "-557.0575")), price_factor=100)

    result = calculate_worst_scenario_loss(cls_margin, holding="short")

    assert result.amount == Decimal("297.9775")


def test_loss_of_a_short_option_that_costs_its_premium_is_zero() -> None:
    """Nothing is lost when the buyback costs what the option is worth today."""
    cls_margin = _row_of(("option", "2", "0", "-2"))

    result = calculate_worst_scenario_loss(cls_margin, holding="short")

    assert result.amount == 0


@pytest.mark.parametrize(("str_reference", "str_short"), [("0", "-1"), ("0.01", "-0.0038")])
def test_loss_of_a_short_option_without_a_usable_premium_raises(
    *, str_reference: str, str_short: str
) -> None:
    """Refuse a premium of zero, or above the worst buyback.

    Parameters
    ----------
    str_reference : str
        Reference price.
    str_short : str
        Short column.
    """
    cls_margin = _row_of(("option", str_reference, "0", str_short))

    with pytest.raises(UncoveredPositionError, match="premium"):
        calculate_worst_scenario_loss(cls_margin, holding="short")


def test_loss_of_a_long_option_raises() -> None:
    """Never answer 0 for a long option: the holder can lose the premium."""
    cls_margin = _row_of(_PETRA469W4)

    with pytest.raises(UncoveredPositionError, match="premium"):
        calculate_worst_scenario_loss(cls_margin, holding="long")


def test_loss_without_reference_price_raises() -> None:
    """Never compare a stock with a price of zero."""
    cls_margin = _row_of(("equity", "0", "100.6795", "144.8804"))

    with pytest.raises(UncoveredPositionError, match="reference price"):
        calculate_worst_scenario_loss(cls_margin, holding="borrowed")


@pytest.mark.parametrize(
    ("str_reference", "str_minimum", "str_expected"),
    [("164.69", "135.0458", "0.18"), ("55.1", "41.325", "0.25"), ("41.04", "28.728", "0.3")],
)
def test_haircut(*, str_reference: str, str_minimum: str, str_expected: str) -> None:
    """Match the discounts of ``BOVA11``, ``VALE3`` and ``PETR4``.

    Parameters
    ----------
    str_reference : str
        Reference price.
    str_minimum : str
        Minimum collateral value.
    str_expected : str
        Haircut.
    """
    decimal_haircut = calculate_haircut(
        reference_price=Decimal(str_reference), minimum_value=Decimal(str_minimum)
    )

    assert decimal_haircut == Decimal(str_expected)


def test_haircut_keeps_28_digits_of_a_small_discount() -> None:
    """Subtract before dividing, so a small discount loses no digits."""
    decimal_haircut = calculate_haircut(
        reference_price=Decimal("3"), minimum_value=Decimal("2.99")
    )

    assert decimal_haircut == Decimal("0.003333333333333333333333333334")


@pytest.mark.parametrize(("str_reference", "str_minimum"), [("0", "1"), ("14.495", "57.3251")])
def test_haircut_undefined_raises(*, str_reference: str, str_minimum: str) -> None:
    """Never answer zero when there is no haircut.

    Parameters
    ----------
    str_reference : str
        Reference price.
    str_minimum : str
        Minimum collateral value.
    """
    with pytest.raises(UncoveredPositionError, match="no haircut"):
        calculate_haircut(
            reference_price=Decimal(str_reference), minimum_value=Decimal(str_minimum)
        )


@pytest.mark.parametrize(("str_reference", "str_minimum"), [("NaN", "1"), ("10", "-1")])
def test_haircut_of_unusable_amounts_raises(*, str_reference: str, str_minimum: str) -> None:
    """Refuse a missing or negative amount.

    Parameters
    ----------
    str_reference : str
        Reference price.
    str_minimum : str
        Minimum collateral value.
    """
    with pytest.raises(ValueError, match="amount|negative"):
        calculate_haircut(
            reference_price=Decimal(str_reference), minimum_value=Decimal(str_minimum)
        )


def test_bought_stock_worth_nothing_in_the_worst_scenario() -> None:
    """Lose the whole reference price of ``BDLL3``, whose bought column is 0."""
    cls_margin = _row_of(("equity", "4.5", "0", "13.5"))

    result = calculate_worst_scenario_loss(cls_margin, holding="settled")

    assert result.amount == Decimal("4.5")


def test_matches_the_simulator_of_a_short_option() -> None:
    """Give B3's simulator amount of 2026-12-28 for 100 ``PETRA6`` sold."""
    cls_margin = _row_of(("option", "6.49", "0", "-18.002"))

    result = calculate_required_margin(cls_margin, holding="short")

    assert result.amount * 100 == Decimal("1800.20")


def test_numpy_integers_are_accepted_and_stored_as_int() -> None:
    """Accept the integers a NumPy or pandas column gives, as ``Future`` does."""
    cls_margin = replace(
        _row_of(_BOVA11),
        holding_day=np.int64(2),  # type: ignore[arg-type]
        price_factor=np.int64(1),  # type: ignore[arg-type]
    )

    assert (type(cls_margin.holding_day), type(cls_margin.price_factor)) == (int, int)


@pytest.mark.parametrize(
    ("dict_change", "str_message"),
    [
        ({"instrument_id": ""}, "instrument_id cannot be empty"),
        ({"holding_day": -1}, "negative holding_day"),
    ],
    ids=["empty_id", "negative_day"],
)
def test_record_with_an_unusable_identification_raises(
    *, dict_change: dict[str, object], str_message: str
) -> None:
    """A record that names no instrument or no day is refused.

    Parameters
    ----------
    dict_change : dict[str, object]
        The broken field.
    str_message : str
        Part of the error.
    """
    with pytest.raises(ValueError, match=str_message):
        replace(_row_of(_BOVA11), **dict_change)  # type: ignore[arg-type]


@pytest.mark.parametrize("str_amount", ["-1", "NaN", "Infinity"])
def test_unit_margin_that_is_not_zero_or_more_raises(str_amount: str) -> None:
    """A margin per unit is never negative or missing.

    Parameters
    ----------
    str_amount : str
        The amount.
    """
    with pytest.raises(ValueError, match="amount must be zero or more"):
        UnitMargin(
            instrument_id="X",
            holding="settled",
            holding_day=2,
            measure="required_margin",
            amount=Decimal(str_amount),
        )


def test_price_factor_with_an_endless_quotient_is_truncated() -> None:
    """1 over 3 has no end, and the loss of the borrowed unit is what is left of 1."""
    cls_margin = replace(_row_of(("equity", "1", "0.1", "1")), price_factor=3)

    result = calculate_worst_scenario_loss(cls_margin, holding="borrowed")

    assert str(result.amount).startswith("0." + "6" * 100)
