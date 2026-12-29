"""The data classes refuse what would later give a wrong margin."""

from decimal import Decimal
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
import pytest

from purecore_b3 import Future, Position, RiskResult, Scenarios


@pytest.fixture
def dict_future() -> dict[str, object]:
    """Return the fields of a valid future.

    Returns
    -------
    dict[str, object]
        Arguments of :class:`Future`.
    """
    return {
        "symbol": "CCMH27",
        "formula_id": 10,
        "risk_factors": {7: "corn"},
        "multiplier": Decimal(450),
        "trading_unit": Decimal(1),
        "daily_liquidity_limit": Decimal(2000),
        "minimum_closeout_day": 2,
        "days_to_maturity": 54,
        "near_maturity_days": 3,
        "optimized_closeout": False,
        "liquidity_transition_day": None,
        "independent_factors": frozenset(),
        "independent_set": None,
    }


@pytest.mark.parametrize(
    ("str_field", "obj_value"),
    [
        ("multiplier", Decimal(0)),
        ("multiplier", Decimal("Infinity")),
        ("multiplier", Decimal("NaN")),
        ("trading_unit", Decimal("1e400")),
        ("trading_unit", Decimal("1e-400")),
        ("multiplier", Decimal("1e-400")),
        ("multiplier", Decimal("1e400")),
        ("daily_liquidity_limit", Decimal("Infinity")),
        ("trading_unit", Decimal(-1)),
        ("daily_liquidity_limit", Decimal(-1)),
        ("daily_liquidity_limit", Decimal("-1e-400")),
        ("daily_liquidity_limit", Decimal("NaN")),
        ("minimum_closeout_day", 0),
        ("days_to_maturity", 0),
        ("near_maturity_days", -1),
        ("closeout_group", "USD"),
        ("liquidity_transition_day", 0),
        ("daily_liquidity_limit_after_transition", Decimal(1)),
    ],
)
def test_future_refuses_a_parameter_outside_its_range(
    *, dict_future: dict[str, object], str_field: str, obj_value: object
) -> None:
    """The error names the field.

    Parameters
    ----------
    dict_future : dict[str, object]
        A valid future.
    str_field : str
        The field to change.
    obj_value : object
        A value out of range.
    """
    with pytest.raises(ValueError, match=str_field):
        Future(**{**dict_future, str_field: obj_value})  # type: ignore[arg-type]


def test_future_refuses_a_blank_closeout_group(dict_future: dict[str, object]) -> None:
    """A blank label would join contracts of different groups.

    Parameters
    ----------
    dict_future : dict[str, object]
        A valid future.
    """
    dict_fields = {**dict_future, "optimized_closeout": True, "closeout_group": " "}
    with pytest.raises(ValueError, match="closeout_group cannot be blank"):
        Future(**dict_fields)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "decimal_limit", [Decimal(-1), Decimal("-1e-400"), Decimal("NaN"), Decimal("Infinity")]
)
def test_future_refuses_a_broken_limit_after_the_transition(
    *, dict_future: dict[str, object], decimal_limit: Decimal
) -> None:
    """The new limit has the range of the old one.

    Parameters
    ----------
    dict_future : dict[str, object]
        A valid future.
    decimal_limit : Decimal
        A limit out of range.
    """
    dict_fields = {
        **dict_future,
        "liquidity_transition_day": 2,
        "daily_liquidity_limit_after_transition": decimal_limit,
    }
    with pytest.raises(ValueError, match="after_transition must be zero or more"):
        Future(**dict_fields)  # type: ignore[arg-type]


def test_future_needs_a_statement_on_the_liquidity_transition(
    dict_future: dict[str, object],
) -> None:
    """A forgotten transition near maturity would give a wrong margin with no error.

    Parameters
    ----------
    dict_future : dict[str, object]
        A valid future.
    """
    del dict_future["liquidity_transition_day"]
    with pytest.raises(TypeError, match="liquidity_transition_day"):
        Future(**dict_future)  # type: ignore[arg-type]


@pytest.mark.parametrize("str_field", ["independent_factors", "independent_set"])
def test_future_needs_a_statement_on_independence(
    *, dict_future: dict[str, object], str_field: str
) -> None:
    """A forgotten independent factor would give a wrong margin with no error.

    Parameters
    ----------
    dict_future : dict[str, object]
        A valid future.
    str_field : str
        The field left out.
    """
    del dict_future[str_field]
    with pytest.raises(TypeError, match=str_field):
        Future(**dict_future)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("str_field", "obj_value"),
    [("independent_factors", frozenset({99})), ("independent_set", " ")],
)
def test_future_refuses_a_broken_statement_on_independence(
    *, dict_future: dict[str, object], str_field: str, obj_value: object
) -> None:
    """A qualifier the contract lacks, or a blank set, states nothing.

    Parameters
    ----------
    dict_future : dict[str, object]
        A valid future.
    str_field : str
        The field to change.
    obj_value : object
        A broken value.
    """
    with pytest.raises(ValueError, match=str_field):
        Future(**{**dict_future, str_field: obj_value})  # type: ignore[arg-type]


def test_future_refuses_one_factor_both_independent_and_not(
    dict_future: dict[str, object],
) -> None:
    """The levels are replaced by name, so the name cannot serve a dependent term too.

    Parameters
    ----------
    dict_future : dict[str, object]
        A valid future.
    """
    dict_fields = {
        **dict_future,
        "risk_factors": {0: "corn", 7: "corn"},
        "independent_factors": frozenset({7}),
    }
    with pytest.raises(ValueError, match="cannot share a factor"):
        Future(**dict_fields)  # type: ignore[arg-type]


def test_scenarios_keep_their_own_envelopes() -> None:
    """A matrix reused by the caller does not reach the object."""
    arr_envelope = np.array([1.0])
    cls_scenarios = Scenarios(
        {"corn": np.ones((1, 2))}, envelopes={"corn": (arr_envelope, arr_envelope)}
    )
    arr_envelope[0] = 9.0
    assert cls_scenarios.envelopes["corn"][0][0] == 1.0


def test_future_refuses_a_float_multiplier(dict_future: dict[str, object]) -> None:
    """The multiplier is exact.

    Parameters
    ----------
    dict_future : dict[str, object]
        A valid future.
    """
    with pytest.raises(TypeError, match="(?i)multiplier"):
        Future(**{**dict_future, "multiplier": 0.2})  # type: ignore[arg-type]


def test_future_refuses_any_risk_factor_that_is_not_text(dict_future: dict[str, object]) -> None:
    """Every entry is checked, not a sample of them.

    Parameters
    ----------
    dict_future : dict[str, object]
        A valid future.
    """
    dict_factors = {0: "spot", 1: 123, 2: "carry"}
    with pytest.raises(TypeError, match="(?i)factor"):
        Future(**{**dict_future, "risk_factors": dict_factors})  # type: ignore[arg-type]


def test_position_refuses_zero_contracts(dict_future: dict[str, object]) -> None:
    """A line with no contract is a mistake in the portfolio.

    Parameters
    ----------
    dict_future : dict[str, object]
        A valid future.
    """
    cls_future = Future(**dict_future)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="CCMH27: quantity"):
        Position(cls_future, 0)


@pytest.mark.parametrize(
    ("dict_levels", "str_message"),
    [
        ({}, "at least one risk factor"),
        ({"a": np.ones((2, 3)), "b": np.ones((2, 4))}, "same shape"),
        ({"a": np.ones(3)}, "scenarios in rows"),
        ({"a": np.ones((0, 3))}, "scenarios in rows"),
        ({"a": np.ones((2, 1))}, "scenarios in rows"),
        ({"a": np.array([[1.0, np.nan]])}, "a: every level"),
        ({"a": np.ma.masked_invalid([[1.0, np.nan]])}, "a: every level.*masked"),
    ],
)
def test_scenarios_refuse_a_broken_matrix(
    *, dict_levels: dict[str, NDArray[np.float64]], str_message: str
) -> None:
    """A missing or misaligned level would change the margin in silence.

    Parameters
    ----------
    dict_levels : dict[str, NDArray[np.float64]]
        The matrices.
    str_message : str
        Part of the error.
    """
    with pytest.raises(ValueError, match=str_message):
        Scenarios(dict_levels)


def test_horizon_does_not_count_today() -> None:
    """Column 0 is today."""
    assert Scenarios({"a": np.ones((2, 11))}).horizon == 10


def test_scenarios_keep_their_own_levels() -> None:
    """A matrix the caller reuses does not change scenarios already built."""
    arr_level = np.ones((2, 3))
    cls_scenarios = Scenarios({"a": arr_level})
    arr_level[0, 0] = 5
    assert cls_scenarios.levels["a"][0, 0] == 1


def test_scenarios_keep_their_own_mapping() -> None:
    """Emptying the caller's dictionary does not empty the scenarios."""
    dict_levels = {"a": np.ones((2, 3))}
    cls_scenarios = Scenarios(dict_levels)
    dict_levels.clear()
    assert cls_scenarios.horizon == 2


def test_levels_are_a_plain_array(tmp_path: Path) -> None:
    """A memory map, used for large files, does not keep its own arithmetic.

    Parameters
    ----------
    tmp_path : Path
        Folder of the test.
    """
    arr_map = np.memmap(tmp_path / "levels", dtype=np.float64, mode="w+", shape=(2, 3))
    assert type(Scenarios({"a": arr_map}).levels["a"]) is np.ndarray


def test_levels_refuse_a_write() -> None:
    """The copy is read-only."""
    cls_scenarios = Scenarios({"a": np.ones((2, 3))})
    with pytest.raises(ValueError):  # noqa: PT011 -- the message is NumPy's
        cls_scenarios.levels["a"][0, 0] = 5


def test_future_keeps_its_own_risk_factors(dict_future: dict[str, object]) -> None:
    """Changing the caller's dictionary does not change the contract.

    Parameters
    ----------
    dict_future : dict[str, object]
        A valid future.
    """
    dict_factors = {7: "corn"}
    cls_future = Future(**{**dict_future, "risk_factors": dict_factors})  # type: ignore[arg-type]
    dict_factors[7] = "cattle"
    assert cls_future.risk_factors[7] == "corn"


def test_numpy_integers_are_accepted_and_stored_as_int(dict_future: dict[str, object]) -> None:
    """Quantities often come from an array.

    Parameters
    ----------
    dict_future : dict[str, object]
        A valid future.
    """
    cls_future = Future(**{**dict_future, "days_to_maturity": np.int64(54)})  # type: ignore[arg-type]
    cls_position = Position(cls_future, np.int64(10))  # type: ignore[arg-type]
    assert {type(cls_future.days_to_maturity), type(cls_position.quantity)} == {int}


def test_result_refuses_a_text_amount() -> None:
    """The result is checked like the other types."""
    with pytest.raises(TypeError, match="(?i)risk"):
        RiskResult("bad", Decimal(0), Decimal(0), 0, ())  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "tuple_case",
    [
        ([4.0], [6.0, 6.0]),
        ([6.0, 6.0], [4.0, 4.0]),
        ([4.0, np.nan], [6.0, 6.0]),
        ([4.0, 4.0], [6.0, 4.5]),
        ([5.5, 4.0], [6.0, 6.0]),
    ],
    ids=["length", "inverted", "missing", "below-superior", "above-inferior"],
)
def test_scenarios_refuse_an_envelope_that_is_not_the_factor_s(*, tuple_case: tuple) -> None:
    """A wrong term or unit would lower the margin with no error.

    Parameters
    ----------
    tuple_case : tuple
        Inferior and superior ends for a factor that stays at 5.
    """
    list_inferior, list_superior = tuple_case
    with pytest.raises(ValueError, match="corn:"):
        Scenarios(
            {"corn": np.full((1, 3), 5.0)},
            envelopes={"corn": (np.array(list_inferior), np.array(list_superior))},
        )


@pytest.mark.parametrize(
    "tuple_case",
    [
        ({"independent_set": "BIT "}, "independent_set cannot have surrounding spaces"),
        (
            {"optimized_closeout": True, "closeout_group": " USD"},
            "closeout_group cannot have surrounding spaces",
        ),
    ],
)
def test_future_refuses_a_padded_label(
    *, dict_future: dict[str, object], tuple_case: tuple
) -> None:
    """A typo would put the contract in another group or set.

    Parameters
    ----------
    dict_future : dict[str, object]
        A valid future.
    tuple_case : tuple
        The fields and the message.
    """
    dict_change, str_message = tuple_case
    with pytest.raises(ValueError, match=str_message):
        Future(**{**dict_future, **dict_change})  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "str_field",
    [
        "multiplier",
        "trading_unit",
        "daily_liquidity_limit",
        "daily_liquidity_limit_after_transition",
    ],
)
def test_future_names_the_field_with_a_signalling_nan(
    *, dict_future: dict[str, object], str_field: str
) -> None:
    """A signalling NaN refuses the conversion itself, and the message still names the field.

    Parameters
    ----------
    dict_future : dict[str, object]
        A valid future.
    str_field : str
        The field to change.
    """
    dict_fields = {**dict_future, "liquidity_transition_day": 2, str_field: Decimal("sNaN")}
    with pytest.raises(ValueError, match=f"{str_field} must be"):
        Future(**dict_fields)  # type: ignore[arg-type]


@pytest.mark.parametrize("int_quantity", [10**400, -(10**400)], ids=["long", "short"])
def test_position_refuses_a_quantity_beyond_a_float(
    *, dict_future: dict[str, object], int_quantity: int
) -> None:
    """The closeout counts contracts as floats, so the error comes early and names the field.

    Parameters
    ----------
    dict_future : dict[str, object]
        A valid future.
    int_quantity : int
        More contracts than a float holds.
    """
    cls_future = Future(**dict_future)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="CCMH27: quantity is too large"):
        Position(cls_future, int_quantity)
