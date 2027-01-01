"""CORE1 for listed futures: B3 prints no worked example, so the amounts are done by hand.

``CORN`` pays R$ 450.00 per point and closes on D+2, so a path from 70 to 68 loses R$ 900.00 on a
contract bought, and a path from 70 to 72 loses the same on one sold.
In ``SCENARIOS`` corn falls in row 0 and rises in row 1, and cattle does the opposite.
"""

from dataclasses import replace
from decimal import Decimal

import numpy as np
import pytest

from purecore_b3 import Future, Position, Scenarios, UncoveredPositionError
from purecore_b3.core0 import Asset, SpotTrade, calculate_risk as calculate_allocated
from purecore_b3.core1 import UnallocatedRisk, calculate_risk


CORN = Future(
    symbol="CCMH27",
    formula_id=10,
    risk_factors={7: "corn"},
    multiplier=Decimal(450),
    trading_unit=Decimal(1),
    daily_liquidity_limit=Decimal(2000),
    minimum_closeout_day=2,
    days_to_maturity=54,
    near_maturity_days=3,
    optimized_closeout=False,
    liquidity_transition_day=None,
    independent_factors=frozenset(),
    independent_set=None,
)
CATTLE = replace(CORN, symbol="BGIG27", risk_factors={7: "cattle"})
CORN_PATHS = np.array([[70.0, 69.0, 68.0, 68.0], [70.0, 71.0, 72.0, 72.0]])
SCENARIOS = Scenarios({"corn": CORN_PATHS, "cattle": CORN_PATHS[::-1]})


def test_one_position_loses_what_core0_says() -> None:
    """With nothing to offset, the two modules agree."""
    positions = [Position(CORN, 3)]
    expected = calculate_allocated(positions, scenarios=SCENARIOS).risk
    assert calculate_risk(positions, scenarios=SCENARIOS, master_count=2).risk == expected


def test_a_purchase_does_not_offset_a_sale_of_the_same_contract() -> None:
    """Row 0 loses on the 3 bought and row 1 on the 2 sold: no netting to 1."""
    result = calculate_risk(
        [Position(CORN, 3), Position(CORN, -2)], scenarios=SCENARIOS, master_count=2
    )
    assert result == UnallocatedRisk(
        risk=Decimal("2700.00"),
        unlinked_loss=Decimal("2700.00"),
        master_loss=Decimal("0.00"),
        worst_scenario=0,
        masters=(),
    )


def test_gain_of_one_instrument_does_not_offset_another() -> None:
    """In row 0 corn loses and cattle gains; only the losses are added."""
    result = calculate_risk(
        [Position(CORN, 1), Position(CATTLE, 1)], scenarios=SCENARIOS, master_count=2
    )
    assert result.risk == Decimal("900.00")


def test_losses_of_different_positions_add_up_in_the_same_scenario() -> None:
    """Corn bought and cattle sold both lose in row 0."""
    result = calculate_risk(
        [Position(CORN, 1), Position(CATTLE, -1)], scenarios=SCENARIOS, master_count=2
    )
    assert result.risk == Decimal("1800.00")


def test_trades_of_one_side_share_the_daily_limit() -> None:
    """1,500 and 1,500 bought are one position of 3,000, which takes two days to close."""
    scenarios = Scenarios({"corn": np.array([[70.0, 70.0, 70.0, 68.0, 68.0]])})
    result = calculate_risk([Position(CORN, 1500)] * 2, scenarios=scenarios, master_count=2)
    assert result.risk == Decimal("900000.00")


def test_a_purchase_and_a_sale_each_take_the_whole_limit() -> None:
    """2,000 bought and 2,000 sold both close on D+2 under a limit of 2,000."""
    result = calculate_risk(
        [Position(CORN, 2000), Position(CORN, -2000)], scenarios=SCENARIOS, master_count=2
    )
    assert result.risk == Decimal("1800000.00")


def test_master_accounts_without_a_count_raise() -> None:
    """No number is assumed."""
    with pytest.raises(TypeError, match="master_count"):
        calculate_risk(  # type: ignore[call-arg]
            [], scenarios=SCENARIOS, masters={"a": [Position(CORN, 1)]}
        )


def test_a_contract_near_maturity_stays_in() -> None:
    """Both contracts lose in row 0, and neither is left out."""
    near = replace(CATTLE, days_to_maturity=3)
    result = calculate_risk(
        [Position(CORN, 1), Position(near, -1)], scenarios=SCENARIOS, master_count=2
    )
    assert result.risk == Decimal("1800.00")


def test_a_master_account_does_not_offset_the_other_trades() -> None:
    """The same contract bought outside and sold inside a master account: row 0 or row 1."""
    result = calculate_risk(
        [Position(CORN, 2000)],
        scenarios=SCENARIOS,
        masters={"a": [Position(CORN, -2000)]},
        master_count=2,
    )
    assert result.risk == Decimal("1800000.00")


def test_a_purchase_does_not_offset_a_sale_inside_a_master_account() -> None:
    """Row 0 loses on the 3 bought, and the 2 sold do not pay for it."""
    result = calculate_risk(
        [],
        scenarios=SCENARIOS,
        masters={"a": [Position(CORN, 3), Position(CORN, -2)]},
        master_count=2,
    )
    assert result.risk == Decimal("2700.00")


def test_two_descriptions_across_master_accounts_raise() -> None:
    """The check covers every trade of the participant."""
    other = replace(CORN, multiplier=Decimal(1))
    with pytest.raises(ValueError, match="described differently"):
        calculate_risk(
            [Position(CORN, 1)],
            scenarios=SCENARIOS,
            masters={"a": [Position(other, 1)]},
            master_count=2,
        )


def test_only_the_largest_master_accounts_count() -> None:
    """Of three, the two that lose most in the scenario are added to the other trades."""
    result = calculate_risk(
        [Position(CORN, 1)],
        scenarios=SCENARIOS,
        masters={
            "a": [Position(CORN, 5)],
            "b": [Position(CORN, 1)],
            "c": [Position(CORN, 4)],
        },
        master_count=2,
    )
    assert result == UnallocatedRisk(
        risk=Decimal("9000.00"),
        unlinked_loss=Decimal("900.00"),
        master_loss=Decimal("8100.00"),
        worst_scenario=0,
        masters=("a", "c"),
    )


def test_master_accounts_are_added_in_one_scenario() -> None:
    """A loses in row 0 and B in row 1: their worst rows are not added together."""
    result = calculate_risk(
        [],
        scenarios=SCENARIOS,
        masters={"a": [Position(CORN, 2)], "b": [Position(CORN, -1)]},
        master_count=2,
    )
    assert result.risk == Decimal("1800.00")


def test_an_independent_factor_takes_the_losing_envelope_of_each_position() -> None:
    """Netted, 1 bought and 1 sold would share one end; alone, each takes its own."""
    corn = replace(CORN, independent_factors=frozenset({7}))
    scenarios = Scenarios(
        {"corn": CORN_PATHS},
        envelopes={"corn": (np.array([69.0, 68.0, 68.0]), np.array([71.0, 72.0, 72.0]))},
    )
    result = calculate_risk(
        [Position(corn, 1), Position(corn, -1)], scenarios=scenarios, master_count=2
    )
    assert result.risk == Decimal("1800.00")


def test_each_contract_of_an_independent_set_takes_its_own_worst_row() -> None:
    """Corn bought loses in row 0 and cattle bought in row 1."""
    positions = [
        Position(replace(CORN, independent_set="s"), 1),
        Position(replace(CATTLE, independent_set="s"), 1),
    ]
    assert calculate_risk(positions, scenarios=SCENARIOS, master_count=2).risk == Decimal(
        "1800.00"
    )


def test_set_losses_below_a_cent_add_up() -> None:
    """Each contract of the set loses R$ 0.006, and together they lose more than a cent."""
    small = replace(CORN, multiplier=Decimal("0.003"), independent_set="s")
    positions = [
        Position(small, 1),
        Position(replace(small, symbol="BGIG27", risk_factors={7: "cattle"}), 1),
    ]
    result = calculate_risk(positions, scenarios=SCENARIOS, master_count=2)
    assert result.risk == Decimal("0.01")


def test_master_count_below_two_raises() -> None:
    """B3's number is at least 2."""
    with pytest.raises(ValueError, match="master_count"):
        calculate_risk([Position(CORN, 1)], scenarios=SCENARIOS, master_count=1)


@pytest.mark.parametrize("masters", [{}, {"a": []}])
def test_no_trade_raises(masters: dict[str, list[Position]]) -> None:
    """An empty group is a caller's mistake."""
    with pytest.raises(ValueError, match="no position"):
        calculate_risk([], scenarios=SCENARIOS, masters=masters, master_count=2)


def test_one_symbol_with_two_descriptions_raises() -> None:
    """The sum of its trades would take the parameters of one of them."""
    other = replace(CORN, multiplier=Decimal(1))
    with pytest.raises(ValueError, match="described differently"):
        calculate_risk(
            [Position(CORN, 1), Position(other, 1)], scenarios=SCENARIOS, master_count=2
        )


@pytest.mark.parametrize("in_master", [False, True])
def test_an_asset_position_raises(in_master: bool) -> None:
    """Only futures are covered: a spot trade is refused, not ignored."""
    asset = Asset(
        symbol="PETR4",
        risk_factor="corn",
        settlement_days=2,
        daily_liquidity_limit=Decimal(1000),
        independent=False,
        independent_set=None,
    )
    trade = SpotTrade(asset=asset, quantity=1, settled=False, price=Decimal(10), settlement_day=2)
    own = [] if in_master else [trade]
    masters = {"a": [trade]} if in_master else {}
    with pytest.raises(UncoveredPositionError, match="SpotTrade"):
        calculate_risk(own, scenarios=SCENARIOS, masters=masters, master_count=2)


def test_an_uncovered_formula_raises() -> None:
    """The same refusal as CORE0."""
    with pytest.raises(UncoveredPositionError):
        calculate_risk(
            [Position(replace(CORN, formula_id=13), 1)], scenarios=SCENARIOS, master_count=2
        )


def test_two_losses_too_large_to_add_raise() -> None:
    """Each position loses 1e308, which a float holds, and their sum is not finite."""
    huge = Decimal("5e307")
    positions = [
        Position(replace(CORN, multiplier=huge), 1),
        Position(replace(CATTLE, multiplier=huge), -1),
    ]
    with pytest.raises(ValueError, match="too large"):
        calculate_risk(positions, scenarios=SCENARIOS, master_count=2)
