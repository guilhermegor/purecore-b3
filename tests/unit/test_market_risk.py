"""Risk formulas of CORE0 futures: B3's document, and its numbers of 2026-12-23."""

from dataclasses import replace
from decimal import Decimal

import numpy as np
import pytest

from purecore_b3 import (
    AccrualPending,
    AccrualStarted,
    Future,
    Position,
    Scenarios,
    UncoveredPositionError,
)
from purecore_b3._internal.closeout.market_risk import check_coverage, daily_adjustments
from purecore_b3.core0 import calculate_risk


_Paths = dict[int, tuple[float, float]]


class _Started(AccrualStarted):
    """A caller's subclass."""


class _Pending(AccrualPending):
    """A caller's subclass."""


def _future(
    int_formula: int, *, list_qualifiers: list[int], int_size: int = 1, int_unit: int = 1
) -> Future:
    """Return a contract that reads the factor ``q<n>`` for each qualifier ``n``.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    list_qualifiers : list[int]
        Qualifiers of the formula.
    int_size : int
        Multiplier.
    int_unit : int
        Trading unit.

    Returns
    -------
    Future
        The contract, which closes in one day.
    """
    return Future(
        symbol="TEST",
        formula_id=int_formula,
        risk_factors={int_qualifier: f"q{int_qualifier}" for int_qualifier in list_qualifiers},
        multiplier=Decimal(int_size),
        trading_unit=Decimal(int_unit),
        daily_liquidity_limit=Decimal(100),
        minimum_closeout_day=2,
        days_to_maturity=54,
        near_maturity_days=3,
        optimized_closeout=False,
        liquidity_transition_day=None,
        independent_factors=frozenset(),
        independent_set=None,
    )


def _adjust(
    int_formula: int, *, dict_paths: _Paths, int_size: int = 1, int_unit: int = 1
) -> float:
    """Return the adjustment of D+1 of one contract in one scenario.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    dict_paths : _Paths
        Level of each qualifier today and on D+1.
    int_size : int
        Multiplier.
    int_unit : int
        Trading unit.

    Returns
    -------
    float
        Reais.
    """
    cls_future = _future(
        int_formula, list_qualifiers=list(dict_paths), int_size=int_size, int_unit=int_unit
    )
    cls_scenarios = Scenarios(
        {
            f"q{int_qualifier}": np.array([tuple_path], dtype=np.float64)
            for int_qualifier, tuple_path in dict_paths.items()
        }
    )
    return daily_adjustments(cls_future, cls_scenarios=cls_scenarios).item()


@pytest.mark.parametrize(
    ("int_formula", "dict_paths", "float_expected"),
    [
        (2, {3: (5, 6), 0: (2, 3), 1: (4, 8), 2: (2, 2), 5: (4, 6)}, 6 * 3 * 8 / 12 - 5),
        (3, {3: (8, 9), 0: (2, 3), 1: (4, 6), 2: (2, 3), 5: (2, 3)}, 9 * 6 / 27 - 8 * 4 / 8),
        (5, {0: (100, 110), 2: (2, 3), 3: (5, 6)}, 6 * (330 - 200)),
        (7, {3: (8, 9), 0: (2, 3), 9: (10, 20)}, 9 / 3 - 2 * 8 / 2),
        (9, {6: (8, 9), 0: (2, 3), 9: (10, 20)}, 9 / 3 - 2 * 8 / 2),
        (11, {7: (10, 12), 3: (5, 6)}, 6 * 2),
        (12, {7: (10, 12), 5: (2, 3)}, 36 - 20),
        (15, {7: (10, 12), 5: (2, 3), 3: (5, 6)}, 6 * 16),
        (16, {1: (2, 4), 5: (5, 2), 9: (10, 20), 10: (1, 3)}, 1 / 8 - 2 * 3 / 10),
        (17, {3: (8, 9), 0: (2, 3), 5: (2, 3), 9: (10, 20), 10: (1, 3)}, 9 / 9 - 2 * 3 * 8 / 4),
        (20, {7: (10, 12), 3: (5, 6), 8: (2, 3)}, 6 / 3 * 2),
        (21, {7: (2, 3), 0: (5, 6), 1: (4, 8), 2: (2, 4)}, 3 * 6 * 8 / 4 - 2 * 5 * 4 / 2),
        (22, {7: (2, 4), 0: (5, 6), 1: (4, 8), 2: (2, 4)}, 6 * 8 / 4 / 4 - 5 * 4 / 2 / 2),
        (23, {1: (2, 4), 3: (5, 6), 8: (2, 3), -1: (1, 1.001)}, (1 / 4 - 1.001 / 2) * 18),
        (24, {1: (2, 4), 3: (5, 6), 8: (2, 3), -1: (1, 1.001)}, (1 / 4 - 1.001 / 2) * 2),
    ],
)
def test_adjustment_follows_the_document(
    *, int_formula: int, dict_paths: _Paths, float_expected: float
) -> None:
    """Each formula of v1.19, and 23 and 24 of v1.22, worked by hand.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    dict_paths : _Paths
        Level of each qualifier.
    float_expected : float
        The adjustment.
    """
    assert _adjust(int_formula, dict_paths=dict_paths) == pytest.approx(float_expected)


def test_multiplier_applies_to_the_new_formulas() -> None:
    """M multiplies the adjustment."""
    assert _adjust(11, dict_paths={7: (10, 12), 3: (5, 6)}, int_size=10) == 120


@pytest.mark.parametrize(
    ("int_formula", "dict_paths", "float_price", "float_tolerance"),
    [
        (15, {7: (1, 1 + 0.0403 * 86 / 360), 5: (1, 7378.44), 3: (1, 1)}, 7449.5, 0.1),
        (
            22,
            {
                0: (1, 5647.8),
                1: (1, 1.1363 ** (129 / 252)),
                2: (1, 1 + 0.0577 * 190 / 360),
                7: (1, 1850.2244),
            },
            3.163,
            0.002,
        ),
        (
            16,
            {1: (1, 1.1348 ** (257 / 252) / 100000), 5: (1, 1), 9: (1, 1), 10: (1, 1)},
            87894,
            10,
        ),
    ],
)
def test_price_is_close_to_the_settlement_of_b3(
    *, int_formula: int, dict_paths: _Paths, float_price: float, float_tolerance: float
) -> None:
    """Today is built to be worth 1, so the adjustment plus 1 is the price on D+1.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    dict_paths : _Paths
        Neutral levels of the session on D+1.
    float_price : float
        Reference price of B3's ``MT`` file.
    float_tolerance : float
        What the 4 decimals of the published levels allow.
    """
    float_adjustment = _adjust(int_formula, dict_paths=dict_paths)
    assert float_adjustment + 1 == pytest.approx(float_price, abs=float_tolerance)


def test_zero_forward_of_formula_22_is_replaced_by_the_minimum() -> None:
    """Page 37 divides by 0.0000001 when the forward value is zero."""
    dict_paths: _Paths = {7: (1, 0), 0: (1, 1), 1: (1, 1), 2: (1, 1)}
    assert _adjust(22, dict_paths=dict_paths) == pytest.approx(1e7 - 1)


def test_zero_index_of_yesterday_is_replaced_by_the_minimum() -> None:
    """Today's index may be zero; B3 then divides by 0.0000001."""
    dict_paths: _Paths = {6: (1, 1), 0: (1, 1), 9: (0, 1e-7)}
    assert _adjust(9, dict_paths=dict_paths) == pytest.approx(0)


@pytest.mark.parametrize(
    ("int_formula", "dict_paths", "str_message"),
    [
        (11, {7: (1, 1), 3: (1, 0)}, "q3: the level is zero or negative"),
        (12, {7: (1, 1), 5: (1, -1)}, "q5: the level is zero or negative"),
        (15, {7: (1, 0), 5: (1, 1), 3: (1, 1)}, "q7: the level is zero or negative"),
        (20, {7: (1, 1), 3: (1, 1), 8: (1, 0)}, "q8: the level is zero or negative"),
        (21, {7: (1, 0), 0: (1, 1), 1: (1, 1), 2: (1, 1)}, "q7: the level is zero or negative"),
        (22, {7: (1, -1), 0: (1, 1), 1: (1, 1), 2: (1, 1)}, "q7: the level is negative"),
        (9, {6: (1, 0), 0: (1, 1), 9: (1, 1)}, "q6: the level is zero or negative"),
        (9, {6: (1, 1), 0: (1, 1), 9: (-1, 1)}, "an index is negative"),
        (16, {1: (1, 1), 5: (1, 1), 9: (1, 1), 10: (1, 0)}, "zero after today"),
        (7, {3: (1, 1), 9: (1, 1)}, "needs qualifier 0"),
    ],
)
def test_level_that_would_hide_an_error_raises(
    *, int_formula: int, dict_paths: _Paths, str_message: str
) -> None:
    """A zero or negative term never turns into a silent zero or a wrong sign.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    dict_paths : _Paths
        Level of each qualifier.
    str_message : str
        Part of the error.
    """
    with pytest.raises(ValueError, match=str_message):
        _adjust(int_formula, dict_paths=dict_paths)


@pytest.mark.parametrize("int_formula", [4, 13, 14, 18, 19])
def test_formula_without_coverage_raises(int_formula: int) -> None:
    """13, 18 and 19 need data a contract does not carry; v1.22 does not define 4 and 14.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    """
    with pytest.raises(UncoveredPositionError, match=f"risk formula {int_formula} is not covered"):
        _adjust(int_formula, dict_paths={7: (1, 1)})


@pytest.mark.parametrize(
    ("int_formula", "dict_paths"),
    [
        (10, {7: (1, 2)}),
        (12, {7: (1, 2), 5: (1, 1)}),
        (15, {7: (1, 2), 5: (1, 1), 3: (1, 1)}),
    ],
)
def test_trading_unit_of_a_formula_without_it_raises(
    *, int_formula: int, dict_paths: _Paths
) -> None:
    """The document has no N in these formulas, so another value would change the margin.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    dict_paths : _Paths
        Level of each qualifier.
    """
    with pytest.raises(ValueError, match="trading_unit must be 1"):
        _adjust(int_formula, dict_paths=dict_paths, int_unit=2)


@pytest.mark.parametrize(
    ("int_formula", "dict_paths", "list_expected"),
    [
        (
            5,
            {
                0: [[100, 110, 120], [100, 90, 80]],
                2: [[2, 2, 2], [1, 1, 1]],
                3: [[5, 6, 7], [5, 4, 3]],
            },
            [[120, 140], [-40, -30]],
        ),
        (
            16,
            {
                1: [[1, 1, 1], [2, 4, 5]],
                5: [[1, 1, 1], [1, 1, 2]],
                9: [[10, 20, 20], [10, 10, 30]],
                10: [[1, 1, 3], [2, 4, 4]],
            },
            [[-1, -2], [-0.75, -0.65]],
        ),
    ],
)
def test_every_day_of_every_scenario_is_adjusted(
    *, int_formula: int, dict_paths: dict[int, list[list[int]]], list_expected: list[list[float]]
) -> None:
    """Each day uses its own levels and the day before, one scenario per row.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    dict_paths : dict[int, list[list[int]]]
        Level of each qualifier, a row per scenario and a column per day.
    list_expected : list[list[float]]
        The adjustments from D+1.
    """
    cls_future = _future(int_formula, list_qualifiers=list(dict_paths))
    cls_scenarios = Scenarios(
        {f"q{key}": np.array(value, dtype=np.float64) for key, value in dict_paths.items()}
    )
    arr_adjustments = daily_adjustments(cls_future, cls_scenarios=cls_scenarios)
    assert arr_adjustments == pytest.approx(np.array(list_expected, dtype=np.float64))


def test_margin_with_a_trading_unit_goes_through_the_whole_calculation() -> None:
    """Two long contracts of 50 x 1,000 lose 0.1 on D+1 and again on D+2."""
    cls_future = _future(1, list_qualifiers=[0, 1, 2], int_size=50, int_unit=1000)
    cls_scenarios = Scenarios(
        {
            "q0": np.array([[5, 4.9, 4.8, 4.8]]),
            "q1": np.ones((1, 4)),
            "q2": np.ones((1, 4)),
        }
    )
    cls_result = calculate_risk([Position(cls_future, 2)], scenarios=cls_scenarios)
    assert cls_result.risk == Decimal("20000.00")


@pytest.mark.parametrize(
    ("dict_paths", "float_price"),
    [
        ({1: (1, 1 + 0.0288 * 266 / 360)}, 97914.215),
        ({1: (1, 1 + 0.0664 * 266 / 360)}, 95320.545),
    ],
)
def test_international_rate_price_is_close_to_the_settlement_of_b3(
    *, dict_paths: _Paths, float_price: float
) -> None:
    """ESTU27 and TIEU27 on 2026-12-23: 100,000 over the factor of 266 days.

    Parameters
    ----------
    dict_paths : _Paths
        Factor of the contract's rate, built to be 1 today.
    float_price : float
        Reference price of B3's ``MT`` file.
    """
    dict_all = {**dict_paths, 3: (1, 1), 8: (1, 1), -1: (1, 1)}
    float_adjustment = _adjust(23, dict_paths=dict_all, int_unit=100000)
    assert float_adjustment + 100000 == pytest.approx(float_price, rel=0.0001)


@pytest.mark.parametrize("float_factor", [0.0244 / 360, 0.0244, 1.0244, -1.0])
def test_overnight_that_is_not_a_factor_of_one_day_raises(float_factor: float) -> None:
    """A rate, or the factor of a year, would change the margin with no error.

    Parameters
    ----------
    float_factor : float
        What was passed as the overnight factor.
    """
    dict_paths: _Paths = {1: (1, 1), 3: (1, 1), 8: (1, 1), -1: (1, float_factor)}
    with pytest.raises(ValueError, match="not a factor since the previous session"):
        _adjust(23, dict_paths=dict_paths)


@pytest.mark.parametrize(
    ("int_formula", "dict_paths", "int_unit", "tuple_expected"),
    [
        (
            5,
            {
                0: [[100, 101, 102, 103, 104, 104], [100, 90, 80, 90, 100, 100]],
                2: [[1, 1, 1, 1, 1, 1], [1, 1, 1, 1, 1, 1]],
                3: [[1, 1, 1, 1, 1, 1], [5, 2, 3, 4, 5, 5]],
            },
            1,
            (1, Decimal(150), Decimal(20), Decimal(130)),
        ),
        (
            16,
            {
                1: [[4, 4, 4, 4, 4, 4], [4, 4, 4, 4, 8, 8]],
                5: [[1, 1, 1, 1, 1, 1], [1, 1, 1, 1, 1, 1]],
                9: [[10, 10, 10, 10, 10, 10], [10, 10, 20, 20, 20, 20]],
                10: [[1, 1, 1, 1, 1, 1], [1, 1, 1, 2, 2, 2]],
            },
            1000,
            (1, Decimal(1375), Decimal(1375), Decimal(0)),
        ),
    ],
)
def test_margin_of_several_days_and_scenarios(
    *,
    int_formula: int,
    dict_paths: dict[int, list[list[int]]],
    int_unit: int,
    tuple_expected: tuple[int, Decimal, Decimal, Decimal],
) -> None:
    """Three contracts at one a day are open 3, 3, 2 and 1 on D+1 to D+4, and none on D+5.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    dict_paths : dict[int, list[list[int]]]
        Level of each qualifier, a row per scenario and a column per day.
    int_unit : int
        Trading unit.
    tuple_expected : tuple[int, Decimal, Decimal, Decimal]
        Worst scenario, risk, permanent and transitory loss.
    """
    cls_future = replace(
        _future(int_formula, list_qualifiers=list(dict_paths), int_unit=int_unit),
        daily_liquidity_limit=Decimal(1),
    )
    cls_scenarios = Scenarios(
        {f"q{key}": np.array(value, dtype=np.float64) for key, value in dict_paths.items()}
    )
    cls_result = calculate_risk([Position(cls_future, 3)], scenarios=cls_scenarios)
    assert (
        cls_result.worst_scenario,
        cls_result.risk,
        cls_result.permanent_loss,
        cls_result.transitory_loss,
    ) == tuple_expected


_PENDING = AccrualPending(auction_factor=Decimal(4), sessions_to_start=2)
_DICT_PENDING_PATHS = {
    3: [1, 12, 24],
    0: [1, 6, 8],
    5: [1, 2, 3],
    -2: [1, 2, 4],
    -3: [1, 1, 2],
}


def _swap(
    int_formula: int,
    *,
    start: AccrualStarted | AccrualPending | None,
    dict_paths: dict[int, list[int]],
) -> list[float]:
    """Return the adjustments of one swap future in one scenario.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    start : AccrualStarted | AccrualPending | None
        Where the contract is in relation to the start of accrual.
    dict_paths : dict[int, list[int]]
        Level of each qualifier from today on.

    Returns
    -------
    list[float]
        Reais on each day from D+1.
    """
    cls_future = replace(_future(int_formula, list_qualifiers=list(dict_paths)), start=start)
    cls_scenarios = Scenarios(
        {f"q{key}": np.array([value], dtype=np.float64) for key, value in dict_paths.items()}
    )
    return daily_adjustments(cls_future, cls_scenarios=cls_scenarios)[0].tolist()


@pytest.mark.parametrize(
    ("int_formula", "dict_paths", "float_expected"),
    [
        (18, {3: [8, 9], 0: [2, 3], 5: [2, 3], 9: [10, 20], 10: [1, 3]}, 11),
        (13, {3: [8, 9], 0: [2, 3], 9: [10, 20]}, 10),
    ],
)
def test_swap_after_the_start_follows_the_document(
    *, int_formula: int, dict_paths: dict[int, list[int]], float_expected: float
) -> None:
    """T0 < 0, p. 8 and 10 of v1.22, worked by hand: 13 has the index once more outside.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    dict_paths : dict[int, list[int]]
        Level of each qualifier.
    float_expected : float
        The adjustment.
    """
    list_adjustments = _swap(int_formula, start=AccrualStarted(), dict_paths=dict_paths)
    assert list_adjustments == pytest.approx([float_expected])


def test_swap_before_the_start_pays_the_value_and_then_its_changes() -> None:
    """T0 >= 0, p. 10 of v1.22: the value is 0.5 on D+1 and -0.25 on D+2."""
    list_adjustments = _swap(18, start=_PENDING, dict_paths=_DICT_PENDING_PATHS)
    assert list_adjustments == pytest.approx([0.5, -0.75])


@pytest.mark.parametrize(
    ("int_formula", "start"),
    [(13, None), (18, None), (13, _PENDING), (1, AccrualStarted()), (19, AccrualStarted())],
)
def test_swap_without_what_its_formula_needs_raises(
    *, int_formula: int, start: AccrualStarted | AccrualPending | None
) -> None:
    """No branch is assumed, and 13 before the start has no rule for its daily flow.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    start : AccrualStarted | AccrualPending | None
        What the contract says.
    """
    with pytest.raises(UncoveredPositionError, match=f"risk formula {int_formula} is not covered"):
        _swap(int_formula, start=start, dict_paths={7: [1, 1]})


def test_accrual_that_starts_inside_the_scenarios_raises() -> None:
    """No formula covers the day on which the contract changes from one branch to the other."""
    cls_start = replace(_PENDING, sessions_to_start=1)
    with pytest.raises(UncoveredPositionError, match="starts within the scenarios' days"):
        _swap(18, start=cls_start, dict_paths=_DICT_PENDING_PATHS)


@pytest.mark.parametrize("int_qualifier", [0, 3, 5, -2, -3])
def test_zero_factor_before_the_start_raises(int_qualifier: int) -> None:
    """Every term of the branch is a factor or a price that cannot be zero.

    Parameters
    ----------
    int_qualifier : int
        The term that gets a zero.
    """
    dict_paths = {**_DICT_PENDING_PATHS, int_qualifier: [1, 0, 1]}
    with pytest.raises(ValueError, match="zero or negative"):
        _swap(18, start=_PENDING, dict_paths=dict_paths)


@pytest.mark.parametrize(
    "str_factor", ["0", "-1", "Infinity", "NaN", "1e400", "1e-400", "0.05", "0.5"]
)
def test_auction_factor_that_is_not_a_factor_raises(str_factor: str) -> None:
    """A factor is finite and above 0.5: a rate is not one.

    Parameters
    ----------
    str_factor : str
        What was passed as the factor traded at the auction.
    """
    with pytest.raises(ValueError, match="auction_factor must be a factor"):
        replace(_PENDING, auction_factor=Decimal(str_factor))


@pytest.mark.parametrize(
    ("int_formula", "dict_paths"),
    [
        (2, {3: (1, 1), 0: (1, 1e200), 1: (1, 1), 2: (1, 1e200), 5: (1, 1e200)}),
        (16, {1: (1, 1e200), 5: (1, 1e200), 9: (1, 1), 10: (1, 1)}),
        (12, {7: (1, 1e-200), 5: (1, 1e-200)}),
        (22, {0: (1, 1), 1: (1, 1), 2: (1, 1e200), 7: (1, 1e200)}),
        (
            2,
            {3: (1e-200, 2e-200), 0: (1e-200, 1e-200), 1: (1, 1), 2: (1, 1), 5: (1e-100, 1e-100)},
        ),
    ],
)
def test_product_outside_the_float_range_raises(*, int_formula: int, dict_paths: _Paths) -> None:
    """An intermediate product must never end as a margin of zero.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    dict_paths : _Paths
        Level of each qualifier.
    """
    with pytest.raises(ValueError, match="too large or too small"):
        _adjust(int_formula, dict_paths=dict_paths)


@pytest.mark.parametrize("int_formula", [1, 8])
@pytest.mark.parametrize("float_spot", [0.0, -5.0])
def test_spot_of_a_carried_price_at_or_below_zero_raises(
    *, int_formula: int, float_spot: float
) -> None:
    """A price of zero or less would give no adjustment or one of the wrong sign.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    float_spot : float
        Spot on both days.
    """
    with pytest.raises(ValueError, match="the level is zero or negative"):
        _adjust(int_formula, dict_paths={0: (float_spot, float_spot), 1: (1, 1), 2: (1, 1)})


@pytest.mark.parametrize("int_formula", [1, 2, 3, 5, 6, 7, 8, 9, 11, 16, 17, 20, 21, 22, 23, 24])
def test_trading_unit_multiplies_the_adjustment(int_formula: int) -> None:
    """``N`` scales every formula that has it.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    """
    dict_paths = {
        int_qualifier: (2.0 + int_qualifier, 2.5 + 2 * int_qualifier)
        for int_qualifier in (0, 1, 2, 3, 5, 6, 7, 8, 9, 10)
    }
    dict_paths[-1] = (1.0, 1.001)
    float_one = _adjust(int_formula, dict_paths=dict_paths)
    float_ten = _adjust(int_formula, dict_paths=dict_paths, int_unit=10)
    np.testing.assert_allclose(float_ten / float_one, 10.0)


_SWAP_SCENARIOS = Scenarios({name: np.ones((1, 4)) for name in ("q0", "q3", "q5", "q9", "q10")})


def _first_maturity(int_formula: int) -> Future:
    """Return a first maturity of a swap future, four sessions before it matures.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.

    Returns
    -------
    Future
        A contract already accruing, with no liquidity transition.
    """
    list_qualifiers = [0, 3, 9] if int_formula == 13 else [0, 3, 5, 9, 10]
    return replace(
        _future(int_formula, list_qualifiers=list_qualifiers),
        start=AccrualStarted(),
        days_to_maturity=4,
    )


@pytest.mark.parametrize("int_day", [1, 2])
@pytest.mark.parametrize("decimal_after", [None, Decimal(0)])
def test_first_maturity_of_a_swap_after_the_transition_raises(
    *, int_day: int, decimal_after: Decimal | None
) -> None:
    """Nothing can be closed from the first closeout day on.

    Parameters
    ----------
    int_day : int
        Day of the liquidity transition.
    decimal_after : Decimal | None
        The limit after it.
    """
    cls_future = replace(
        _first_maturity(18),
        liquidity_transition_day=int_day,
        daily_liquidity_limit_after_transition=decimal_after,
    )
    with pytest.raises(UncoveredPositionError):
        calculate_risk([Position(cls_future, 10)], scenarios=_SWAP_SCENARIOS)


def test_first_maturity_of_a_swap_without_a_transition_is_calculated() -> None:
    """The refusal above comes from the transition."""
    cls_result = calculate_risk([Position(_first_maturity(18), 10)], scenarios=_SWAP_SCENARIOS)
    assert cls_result.risk == 0


@pytest.mark.parametrize(
    ("int_formula", "int_qualifier"),
    [(13, 0), (13, 3), (18, 0), (18, 3), (18, 5), (18, 9), (18, 10)],
)
def test_swap_with_an_independent_factor_raises(*, int_formula: int, int_qualifier: int) -> None:
    """No term of these formulas has a known sign under equation 7.45.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    int_qualifier : int
        The qualifier declared independent.
    """
    cls_future = replace(
        _first_maturity(int_formula), independent_factors=frozenset({int_qualifier})
    )
    with pytest.raises(UncoveredPositionError, match="does not multiply the price"):
        calculate_risk([Position(cls_future, 1)], scenarios=_SWAP_SCENARIOS)


@pytest.mark.parametrize(("int_formula", "int_qualifier"), [(1, 2), (18, 5)])
def test_daily_adjustments_refuses_an_independent_divisor(
    *, int_formula: int, int_qualifier: int
) -> None:
    """The step refuses on its own, without ``calculate_risk`` checking first.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    int_qualifier : int
        A term that divides the price.
    """
    cls_future = replace(
        _future(int_formula, list_qualifiers=[0, 1, 2, 3, 5]),
        start=AccrualStarted() if int_formula == 18 else None,
        independent_factors=frozenset({int_qualifier}),
    )
    with pytest.raises(UncoveredPositionError, match="does not multiply the price"):
        daily_adjustments(cls_future, cls_scenarios=_SWAP_SCENARIOS)


def test_swap_before_the_start_with_an_independent_factor_raises() -> None:
    """The pending branch refuses it too."""
    cls_future = replace(
        _future(18, list_qualifiers=list(_DICT_PENDING_PATHS)),
        start=_PENDING,
        independent_factors=frozenset({0}),
    )
    with pytest.raises(UncoveredPositionError, match="does not multiply the price"):
        daily_adjustments(cls_future, cls_scenarios=_SWAP_SCENARIOS)


def test_negative_sessions_to_start_raises() -> None:
    """A start in the past is ``AccrualStarted``."""
    with pytest.raises(ValueError, match="cannot be negative"):
        replace(_PENDING, sessions_to_start=-1)


def test_accrual_that_starts_after_the_maturity_raises() -> None:
    """A contract cannot begin to accrue after it has matured."""
    cls_start = replace(_PENDING, sessions_to_start=54)
    with pytest.raises(ValueError, match="after the contract matures"):
        _swap(18, start=cls_start, dict_paths=_DICT_PENDING_PATHS)


@pytest.mark.parametrize(
    ("int_formula", "cls_start"),
    [
        (13, _Started()),
        (18, _Pending(auction_factor=Decimal("1.05"), sessions_to_start=20)),
    ],
    ids=["started", "pending"],
)
def test_subclass_of_a_start_uses_the_formulas_of_its_base(
    *, int_formula: int, cls_start: AccrualStarted | AccrualPending
) -> None:
    """A subclass is accepted as a ``Future.start``, so it picks a formula too.

    Parameters
    ----------
    int_formula : int
        Risk formula.
    cls_start : AccrualStarted | AccrualPending
        An instance of a subclass.
    """
    cls_future = replace(_future(int_formula, list_qualifiers=[]), start=cls_start)
    assert check_coverage(cls_future) is None
