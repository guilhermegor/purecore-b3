"""The data classes refuse what would later give a wrong margin."""

from decimal import Decimal

import numpy as np
from numpy.typing import NDArray
import pytest

from purecore_b3 import Future, Position, Scenarios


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
    }


@pytest.mark.parametrize(
    ("str_field", "obj_value"),
    [
        ("multiplier", Decimal(0)),
        ("trading_unit", Decimal(-1)),
        ("daily_liquidity_limit", Decimal(-1)),
        ("minimum_closeout_day", 0),
        ("days_to_maturity", 0),
        ("near_maturity_days", -1),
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


def test_future_refuses_a_float_multiplier(dict_future: dict[str, object]) -> None:
    """The multiplier is exact.

    Parameters
    ----------
    dict_future : dict[str, object]
        A valid future.
    """
    with pytest.raises(TypeError, match="(?i)multiplier"):
        Future(**{**dict_future, "multiplier": 0.2})  # type: ignore[arg-type]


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
