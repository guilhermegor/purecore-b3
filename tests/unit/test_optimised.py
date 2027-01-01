"""The optimised closeout estimate against table 7.22 of B3's manual, p. 331-332.

``TABLE_7_22`` is the table as printed, D+1 to D+10; D+7 to D+9 are its "..." column.
"""

import pytest

from purecore_b3._internal.closeout.optimised import (
    Instrument,
    Rolling,
    Structured,
    estimate_open_quantities,
)


HORIZON = 10

TABLE_7_22 = {
    "DDI4": [-40000, -40000, -30000, -20000, -10000, 0, 0, 0, 0, 0],
    "DDI5": [10000, 10000, 10000, 0, 0, 0, 0, 0, 0, 0],
    "DOL2": [15000, 15000, 15000, 19982, 19964, 19964, 19964, 19964, 19964, 19964],
    "DOL1": [0, 0, 14982, 10000, 10000, 0, 0, 0, 0, 0],
    "DDI1": [0, 0, -10000, -10000, -10000, 0, 0, 0, 0, 0],
    "DDI2": [0, 0, 0, -37, -10037, -20037, -20037, -20037, -20037, -20037],
}


def _days(int_limit: int, *, int_from: int = 1, int_after: int = HORIZON + 1) -> list[int]:
    """Return a daily limit that holds from ``int_from`` up to the day before ``int_after``."""
    return [int_limit if int_from <= day < int_after else 0 for day in range(1, HORIZON + 1)]


def _instruments() -> dict[str, Instrument]:
    """Return the instruments of tables 7.1 to 7.6, liquidity transition on D+4."""
    return {
        "DDI4": Instrument(unit_exposure=273000.0, days_to_maturity=69, daily_limits=_days(0)),
        "DDI5": Instrument(unit_exposure=272000.0, days_to_maturity=91, daily_limits=_days(0)),
        "DOL2": Instrument(
            unit_exposure=274000.0,
            days_to_maturity=26,
            daily_limits=[0, 5000, 5000] + [50000] * 7,
        ),
        "DOL1": Instrument(
            unit_exposure=273000.0,
            days_to_maturity=5,
            daily_limits=_days(50000, int_from=2, int_after=4),
        ),
        "DDI1": Instrument(unit_exposure=273000.0, days_to_maturity=5, daily_limits=_days(0)),
        "DDI2": Instrument(unit_exposure=273000.0, days_to_maturity=26, daily_limits=_days(0)),
    }


def _estimate(dict_quantities: dict[str, int]) -> dict[str, list[int]]:
    """Run the estimate with the operations of the manual's example."""
    list_short_legs = ["DDI1"] * 2 + ["DDI2"] * 8
    dict_open = estimate_open_quantities(
        dict_quantities,
        instruments=_instruments(),
        immunisation=["DOL1"] * 3 + ["DOL2"] * 7,
        structured=[
            Structured(
                long_leg="DDI4", short_legs=list_short_legs, daily_limits=_days(10000, int_from=2)
            ),
            Structured(
                long_leg="DDI5", short_legs=list_short_legs, daily_limits=_days(15000, int_from=2)
            ),
        ],
        rolling=[Rolling(short_leg="DOL1", long_leg="DOL2", day=3, limit=30000)],
    )
    return {str_name: [int(q) for q in arr_open] for str_name, arr_open in dict_open.items()}


@pytest.fixture
def example() -> dict[str, list[int]]:
    """Return the estimate for the portfolio of table 7.1."""
    return _estimate({"DDI4": -40000, "DDI5": 10000, "DOL2": 15000})


@pytest.mark.parametrize("str_name", ["DDI4", "DDI5", "DOL2", "DOL1", "DDI1", "DDI2"])
def test_quantities_match_table_7_22(*, example: dict[str, list[int]], str_name: str) -> None:
    """Every printed cell of these rows is reproduced."""
    assert example[str_name] == TABLE_7_22[str_name]


def test_mirrored_portfolio_gives_mirrored_quantities(example: dict[str, list[int]]) -> None:
    """Selling what was bought changes only the signs."""
    mirrored = _estimate({"DDI4": 40000, "DDI5": -10000, "DOL2": -15000})
    assert mirrored == {name: [-q for q in row] for name, row in example.items()}


def test_portfolio_that_leaves_on_one_day_is_closed_at_once() -> None:
    """Item (ii): no hedge when every position fits the day's limit."""
    result = _estimate({"DOL2": 5000})
    assert (result["DOL2"][:3], any(result["DOL1"])) == ([5000, 5000, 0], False)


def test_long_and_short_that_offset_are_closed_together() -> None:
    """Item (viii): both sides leave at the pace of the smaller limit."""
    instruments = {
        "A": Instrument(unit_exposure=1.0, days_to_maturity=20, daily_limits=[10] * 4),
        "B": Instrument(unit_exposure=1.0, days_to_maturity=30, daily_limits=[5] * 4),
    }
    result = estimate_open_quantities(
        {"A": 20, "B": -20}, instruments=instruments, immunisation=[None] * 4
    )
    assert {name: row.tolist() for name, row in result.items()} == {
        "A": [20, 15, 10, 5],
        "B": [-20, -15, -10, -5],
    }


@pytest.mark.parametrize(
    ("unit_exposure", "daily_limits", "message"),
    [
        (0.0, [1, 1], "unit_exposure"),
        (float("nan"), [1, 1], "unit_exposure"),
        (1.0, [1], "daily series"),
        (1.0, [-1, 1], "negative"),
    ],
)
def test_bad_instrument_is_refused(
    *, unit_exposure: float, daily_limits: list[int], message: str
) -> None:
    """A zero exposure or a short series would give quantities that mean nothing."""
    instrument = Instrument(
        unit_exposure=unit_exposure, days_to_maturity=9, daily_limits=daily_limits
    )
    with pytest.raises(ValueError, match=message):
        estimate_open_quantities({"A": 1}, instruments={"A": instrument}, immunisation=[None] * 2)


def test_pair_of_different_sizes_never_adds_exposure() -> None:
    """Rounding the coarser side to zero leaves the finer side open too."""
    instruments = {
        "A": Instrument(unit_exposure=50.0, days_to_maturity=20, daily_limits=[1, 0]),
        "B": Instrument(unit_exposure=10.0, days_to_maturity=30, daily_limits=[2, 0]),
    }
    result = estimate_open_quantities(
        {"A": 1, "B": -3}, instruments=instruments, immunisation=[None] * 2
    )
    assert [result["A"][1], result["B"][1]] == [1, -3]


@pytest.mark.parametrize(
    ("quantities", "message"),
    [({"C": 1}, "needs an instrument"), ({"A": 2}, "matured instrument")],
)
def test_position_or_hedge_without_a_live_instrument_is_refused(
    *, quantities: dict[str, int], message: str
) -> None:
    """A hedge in a matured instrument would vanish on the next day."""
    instruments = {
        "A": Instrument(unit_exposure=1.0, days_to_maturity=9, daily_limits=[0, 0, 0]),
        "H": Instrument(unit_exposure=1.0, days_to_maturity=1, daily_limits=[0, 9, 0]),
    }
    with pytest.raises(ValueError, match=message):
        estimate_open_quantities(
            quantities, instruments=instruments, immunisation=[None, "H", None]
        )


def test_immunisation_uses_up_the_day_limit() -> None:
    """The pair step cannot trade again what the hedge already traded."""
    instruments = {
        "A": Instrument(unit_exposure=100.0, days_to_maturity=20, daily_limits=[5, 0]),
        "H": Instrument(unit_exposure=10.0, days_to_maturity=30, daily_limits=[5, 0]),
    }
    result = estimate_open_quantities(
        {"A": -1, "H": 6}, instruments=instruments, immunisation=["H", None]
    )
    assert [result["A"][1], result["H"][1]] == [-1, 10]


def test_closing_never_touches_the_other_side_after_rounding() -> None:
    """A rounded overshoot does not turn into a closeout of the opposite exposure."""
    instruments = {
        "A": Instrument(unit_exposure=50.0, days_to_maturity=20, daily_limits=[5, 0]),
        "B": Instrument(unit_exposure=10.0, days_to_maturity=30, daily_limits=[1, 0]),
        "C": Instrument(unit_exposure=10.0, days_to_maturity=40, daily_limits=[0, 0]),
    }
    result = estimate_open_quantities(
        {"A": 2, "B": -1, "C": -6}, instruments=instruments, immunisation=[None] * 2
    )
    assert [result["A"][1], result["B"][1]] == [1, -1]


@pytest.mark.parametrize(
    ("immunisation", "short_leg", "day", "message"),
    [
        ([], "A", 1, "at least one day"),
        ([None] * 2, "A", 0, "rolling day"),
        ([None] * 2, "A", 2, "rolling day"),
        ([None] * 2, "Z", 1, "unknown instrument"),
        (["Z", None], "A", 1, "unknown instrument"),
    ],
)
def test_input_that_would_be_ignored_is_refused(
    *, immunisation: list[str | None], short_leg: str, day: int, message: str
) -> None:
    """Nothing the caller passes is dropped in silence."""
    instrument = Instrument(
        unit_exposure=1.0, days_to_maturity=9, daily_limits=[0] * len(immunisation)
    )
    with pytest.raises(ValueError, match=message):
        estimate_open_quantities(
            {"A": 1},
            instruments={"A": instrument},
            immunisation=immunisation,
            rolling=[Rolling(short_leg=short_leg, long_leg="A", day=day, limit=1)],
        )


def test_pair_never_closes_more_than_the_other_side_can_offset() -> None:
    """A coarse contract whose pair does not fit the limit stays open."""
    instruments = {
        "A": Instrument(unit_exposure=100.0, days_to_maturity=20, daily_limits=[1, 0]),
        "B": Instrument(unit_exposure=10.0, days_to_maturity=30, daily_limits=[6, 0]),
    }
    result = estimate_open_quantities(
        {"A": 1, "B": -10}, instruments=instruments, immunisation=[None] * 2
    )
    assert [result["A"][1], result["B"][1]] == [1, -10]


def test_matured_short_leg_is_refused_even_when_it_nets_to_zero() -> None:
    """Two operations that cancel on a matured short leg still trade it."""
    instruments = {
        "L1": Instrument(unit_exposure=1.0, days_to_maturity=9, daily_limits=[0, 0, 0]),
        "L2": Instrument(unit_exposure=1.0, days_to_maturity=9, daily_limits=[0, 0, 0]),
        "S": Instrument(unit_exposure=1.0, days_to_maturity=1, daily_limits=[0, 0, 0]),
    }
    operations = [
        Structured(long_leg=name, short_legs=["S"] * 3, daily_limits=[0, 1, 0])
        for name in ("L1", "L2")
    ]
    with pytest.raises(ValueError, match="matured instrument"):
        estimate_open_quantities(
            {"L1": 1, "L2": -1},
            instruments=instruments,
            immunisation=[None] * 3,
            structured=operations,
        )


def test_mismatch_counts_the_short_legs_not_yet_netted() -> None:
    """A short leg traded earlier in the day already offsets what is left after the maturity."""
    dict_maturities = {"L1": 20, "L2": 30, "SLATE": 40, "SEARLY": 5, "E": 5}
    instruments = {
        name: Instrument(unit_exposure=1.0, days_to_maturity=days, daily_limits=[0, 0])
        for name, days in dict_maturities.items()
    }
    result = estimate_open_quantities(
        {"L1": 10, "L2": -10, "E": 10},
        instruments=instruments,
        immunisation=[None] * 2,
        structured=[
            Structured(long_leg="L1", short_legs=["SLATE"] * 2, daily_limits=[10, 0]),
            Structured(long_leg="L2", short_legs=["SEARLY"] * 2, daily_limits=[10, 0]),
        ],
    )
    assert [result["L2"][1], result["SEARLY"][1]] == [-10, 0]


def test_matured_hedge_rolled_out_the_same_day_is_refused() -> None:
    """A trade in a matured instrument is refused even when nothing of it stays."""
    instruments = {
        "A": Instrument(unit_exposure=1.0, days_to_maturity=9, daily_limits=[0, 0, 0]),
        "H": Instrument(unit_exposure=1.0, days_to_maturity=1, daily_limits=[0, 9, 0]),
        "N": Instrument(unit_exposure=1.0, days_to_maturity=9, daily_limits=[0, 0, 0]),
    }
    with pytest.raises(ValueError, match="matured instrument"):
        estimate_open_quantities(
            {"A": -3},
            instruments=instruments,
            immunisation=[None, "H", None],
            rolling=[Rolling(short_leg="H", long_leg="N", day=2, limit=9)],
        )


def test_roll_into_a_matured_instrument_is_refused() -> None:
    """The rolled contracts would vanish on the next day."""
    instruments = {
        "A": Instrument(unit_exposure=1.0, days_to_maturity=9, daily_limits=[0, 0, 0]),
        "H": Instrument(unit_exposure=1.0, days_to_maturity=1, daily_limits=[0, 0, 0]),
    }
    with pytest.raises(ValueError, match="matured instrument"):
        estimate_open_quantities(
            {"A": 3},
            instruments=instruments,
            immunisation=[None] * 3,
            rolling=[Rolling(short_leg="A", long_leg="H", day=2, limit=9)],
        )


def test_last_day_trades_nothing() -> None:
    """What is open on D+T is closed, so a hedge of that day is not traded."""
    instruments = {
        "A": Instrument(unit_exposure=1.0, days_to_maturity=9, daily_limits=[0, 0]),
        "H": Instrument(unit_exposure=1.0, days_to_maturity=1, daily_limits=[0, 9]),
    }
    result = estimate_open_quantities({"A": -3}, instruments=instruments, immunisation=[None, "H"])
    assert result["A"].tolist() == [-3, -3]


def test_rolling_stops_at_its_limit() -> None:
    """No more than the limit of the rolling operation changes maturity."""
    instruments = {
        "A": Instrument(unit_exposure=1.0, days_to_maturity=5, daily_limits=[0, 0]),
        "B": Instrument(unit_exposure=1.0, days_to_maturity=30, daily_limits=[0, 0]),
    }
    result = estimate_open_quantities(
        {"A": 10},
        instruments=instruments,
        immunisation=[None] * 2,
        rolling=[Rolling(short_leg="A", long_leg="B", day=1, limit=3)],
    )
    assert [result["A"][1], result["B"][1]] == [7, 3]
