"""Over-the-counter contracts in the margin of a customer."""

from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal

import numpy as np
import pytest

from purecore_b3 import (
    ExchangeLeg,
    FixedLeg,
    FlexibleOption,
    FloatingLeg,
    Future,
    IndexLeg,
    KnockBarrier,
    LiquidityResource,
    MinimumMargin,
    Option,
    OptionPosition,
    OtcForward,
    OtcPosition,
    Position,
    Scenarios,
    Swap,
    UncoveredPositionError,
)
from purecore_b3.core0 import (
    Asset,
    Collateral,
    CollateralAsset,
    calculate_balance,
    calculate_risk,
)
from purecore_b3.core1 import calculate_risk as calculate_unallocated_risk
from purecore_b3.core2 import calculate_risk as calculate_participant_risk


_DAYS = (100, 99, 98, 97)
_SCENARIOS = Scenarios(
    {
        "spot": np.array([[5.0, 5.0, 4.0, 5.0], [5.0, 5.0, 6.0, 5.0]]),
        "one": np.ones((2, 4)),
        "zero": np.zeros((2, 4)),
        "vol": np.full((2, 4), 0.2),
    }
)
_FORWARD = OtcForward(
    symbol="NDF1",
    formula_id=152,
    spot_factor="spot",
    rate_factor="one",
    helper_factor=None,
    carry_factor="one",
    notional=Decimal(1000),
    start_price=Decimal(5),
    days_to_maturity=100,
    rate_business_days=_DAYS,
    full_guarantee=True,
    minimum_closeout_day=2,
    settlement_days=1,
)
_SWAP = Swap(
    symbol="SWP1",
    active=FixedLeg(
        value=Decimal(1000), contract_rate=Decimal(0), rate_factor="one", days_to_base=0
    ),
    passive=FixedLeg(
        value=Decimal(900), contract_rate=Decimal(0), rate_factor="one", days_to_base=0
    ),
    days_to_maturity=100,
    rate_business_days=_DAYS,
    calendar_days=None,
    full_guarantee=True,
    minimum_closeout_day=2,
    settlement_days=0,
)
_OPTION = FlexibleOption(
    symbol="FLX1",
    formula_id=182,
    strike=Decimal(1),
    is_call=True,
    notional=Decimal(100),
    spot_factor="spot",
    rate_factor="zero",
    carry_factor=None,
    volatility_factor="vol",
    exchange_factor=None,
    spread_factor=None,
    limit_barrier=None,
    knock_in=None,
    knock_out=None,
    rebate=Decimal(0),
    days_to_maturity=100,
    rate_business_days=_DAYS,
    full_guarantee=True,
    minimum_closeout_day=2,
    settlement_days=0,
)


def _risk(*tuple_positions: OtcPosition) -> Decimal:
    """Return the margin of some over-the-counter positions.

    Parameters
    ----------
    *tuple_positions : OtcPosition
        The positions.

    Returns
    -------
    Decimal
        Reais.
    """
    return calculate_risk([], scenarios=_SCENARIOS, otc_positions=tuple_positions).risk


def _deposit(*, independent: bool) -> Collateral:
    """Return 200 units deposited whose price is the factor the forward is on.

    Parameters
    ----------
    independent : bool
        Whether B3 marks the factor of the price as independent.

    Returns
    -------
    Collateral
        No cash and one asset.
    """
    cls_asset = Asset(
        symbol="STOCK",
        risk_factor="spot",
        settlement_days=1,
        daily_liquidity_limit=Decimal(1000),
        independent=independent,
        independent_set=None,
    )
    cls_deposit = CollateralAsset(asset=cls_asset, quantity=200, liquid=True)
    return Collateral(cash=Decimal(0), assets=(cls_deposit,))


@pytest.mark.parametrize(
    ("cls_position", "str_risk"),
    [
        (OtcPosition(_FORWARD, 1), "1000.00"),
        (OtcPosition(_FORWARD, -2), "2000.00"),
        (OtcPosition(_SWAP, 1), "0.00"),
        (OtcPosition(_SWAP, -1), "100.00"),
        (OtcPosition(_OPTION, 1), "0.00"),
    ],
)
def test_contract_is_transferred_at_its_value(*, cls_position: OtcPosition, str_risk: str) -> None:
    """Section 7.4.2.1 (c), p. 259: the market value on the transfer day, D+2.

    The spot there is 4 in the worst scenario of the forward.

    Parameters
    ----------
    cls_position : OtcPosition
        The position.
    str_risk : str
        The margin.
    """
    assert _risk(cls_position) == Decimal(str_risk)


def test_contracts_offset_each_other() -> None:
    """Gains and losses of one day and scenario net, as between any two positions."""
    cls_other = replace(_FORWARD, symbol="NDF2")
    assert _risk(OtcPosition(_FORWARD, 1), OtcPosition(cls_other, -1)) == Decimal("0.00")


def test_contract_stays_when_every_listed_position_is_left_out() -> None:
    """Section 7.6.8, p. 342: only listed derivatives are left out, so the forward stays."""
    cls_future = Future(
        symbol="FUT",
        formula_id=10,
        risk_factors={7: "idx"},
        multiplier=Decimal(10),
        trading_unit=Decimal(1),
        daily_liquidity_limit=Decimal(1000),
        minimum_closeout_day=2,
        days_to_maturity=25,
        near_maturity_days=25,
        optimized_closeout=False,
        liquidity_transition_day=None,
        independent_factors=frozenset(),
        independent_set=None,
    )
    arr_index = np.array([[100.0, 100, 200, 200], [100.0, 100, 0, 0]])
    cls_result = calculate_risk(
        [Position(cls_future, 1)],
        scenarios=Scenarios({**_SCENARIOS.levels, "idx": arr_index}),
        otc_positions=[OtcPosition(_FORWARD, 1)],
    )
    assert (cls_result.risk, cls_result.left_out) == (Decimal("1000.00"), ("FUT",))


@pytest.mark.parametrize("cls_contract", [_FORWARD, _SWAP, _OPTION])
def test_contract_without_full_guarantee_raises(
    cls_contract: OtcForward | Swap | FlexibleOption,
) -> None:
    """Page 39: B3 does not answer for it, so its gains cannot offset a loss.

    Parameters
    ----------
    cls_contract : OtcForward | Swap | FlexibleOption
        The contract.
    """
    with pytest.raises(UncoveredPositionError, match="full guarantee"):
        _risk(OtcPosition(replace(cls_contract, full_guarantee=False), 1))


def test_metal_forward_takes_the_helper_rate() -> None:
    """Formula 151: twice the exchange rate, twice the loss."""
    cls_metal = replace(
        _FORWARD, formula_id=151, helper_factor="two", carry_factor=None, notional=Decimal(100)
    )
    cls_scenarios = Scenarios({**_SCENARIOS.levels, "two": np.full((2, 4), 2.0)})
    cls_result = calculate_risk(
        [], scenarios=cls_scenarios, otc_positions=[OtcPosition(cls_metal, 1)]
    )
    assert cls_result.risk == Decimal("200.00")


def test_balance_takes_the_contract() -> None:
    """The collateral pays what the contract loses."""
    cls_balance = calculate_balance(
        [],
        scenarios=_SCENARIOS,
        collateral=Decimal(400),
        otc_positions=[OtcPosition(_FORWARD, 1)],
    )
    assert cls_balance.margin_call == Decimal("600.00")


@pytest.mark.parametrize(
    "cls_leg",
    [
        FloatingLeg(
            value=Decimal(1000),
            contract_rate=Decimal(0),
            percentage=Decimal(1),
            rate_factor="one",
            index_factor="one",
            days_to_base=0,
            base_rate_factor=None,
        ),
        IndexLeg(
            value=Decimal(1000),
            contract_rate=Decimal(0),
            start_level=Decimal(0),
            index_factor="one",
            carry_factor="one",
            base_carry_factor="one",
            base_rate_factor="one",
            accrual_factor=None,
            day_base=252,
            is_linear=False,
            days_to_base=0,
            calendar_days_since_base=0,
        ),
        ExchangeLeg(
            value=Decimal(1000),
            contract_rate=Decimal(0),
            start_level=Decimal(0),
            spot_factor="one",
            helper_factor="one",
            carry_factor="one",
            base_carry_factor="one",
            base_rate_factor="one",
            spread_factor="one",
            base_spread_factor="one",
            is_inverse=False,
            days_to_base=0,
            calendar_days_since_base=0,
        ),
    ],
)
def test_every_kind_of_leg_is_priced(cls_leg: FloatingLeg | IndexLeg | ExchangeLeg) -> None:
    """A leg worth its base value, against a fixed leg of 900, loses 100 when owed.

    Parameters
    ----------
    cls_leg : FloatingLeg | IndexLeg | ExchangeLeg
        The active leg.
    """
    cls_swap = replace(_SWAP, active=cls_leg, calendar_days=(150, 149, 148, 145))
    assert _risk(OtcPosition(cls_swap, -1)) == Decimal("100.00")


def test_knock_out_in_a_scenario_pays_the_rebate() -> None:
    """Page 260: where the forward loses 1000, the barrier is reached and 30 come back."""
    cls_option = replace(
        _OPTION,
        notional=Decimal(1),
        knock_out=KnockBarrier(level=Decimal("5.5"), is_down=False, was_breached=False),
        rebate=Decimal(30),
    )
    assert _risk(OtcPosition(cls_option, 1), OtcPosition(_FORWARD, -1)) == Decimal("970.00")


@pytest.mark.parametrize(
    ("cls_contract", "str_match"),
    [
        (replace(_FORWARD, formula_id=155), "NDF1: .*155 is not covered"),
        (replace(_OPTION, formula_id=186), "FLX1: .*186 is not covered"),
        (replace(_FORWARD, days_to_maturity=3, rate_business_days=(3, 2, 1, 0)), "NDF1: "),
        (replace(_FORWARD, minimum_closeout_day=9), "NDF1: .*after the last day"),
    ],
)
def test_contract_this_version_cannot_close_raises(
    *, cls_contract: OtcForward | FlexibleOption, str_match: str
) -> None:
    """The error names the contract.

    Parameters
    ----------
    cls_contract : OtcForward | FlexibleOption
        The contract.
    str_match : str
        Part of the message.
    """
    with pytest.raises(UncoveredPositionError, match=str_match):
        _risk(OtcPosition(cls_contract, 1))


@pytest.mark.parametrize(
    "fn_build",
    [
        lambda: _risk(OtcPosition(replace(_FORWARD, spot_factor="absent"), 1)),
        lambda: _risk(OtcPosition(_FORWARD, 1), OtcPosition(_FORWARD, 1)),
        lambda: OtcPosition(_FORWARD, 0),
        lambda: replace(_FORWARD, notional=Decimal(0)),
        lambda: replace(_FORWARD, helper_factor="one"),
        lambda: replace(_OPTION, carry_factor="one"),
        lambda: replace(_OPTION, notional=Decimal("NaN")),
        lambda: _risk(OtcPosition(replace(_SWAP, active=_SWAP.passive, calendar_days=(1,)), 1)),
    ],
)
def test_wrong_input_raises(fn_build: Callable[[], object]) -> None:
    """A contract that would be counted wrong is refused.

    Parameters
    ----------
    fn_build : Callable[[], object]
        What is wrong.
    """
    with pytest.raises(ValueError, match="NDF1|FLX1|SWP1|contract appears twice"):
        fn_build()


def test_eligible_contract_raises() -> None:
    """No page read says a contract over the counter takes the liquidity resource."""
    with pytest.raises(UncoveredPositionError, match="NDF1"):
        calculate_balance(
            [],
            scenarios=_SCENARIOS,
            collateral=Decimal(0),
            liquidity=LiquidityResource(eligible=frozenset({"NDF1"}), limit=Decimal(1)),
            otc_positions=[OtcPosition(_FORWARD, 1)],
        )


@pytest.mark.parametrize(
    "fn_calculate",
    [
        lambda p: calculate_unallocated_risk([p], scenarios=_SCENARIOS, master_count=2),
        lambda p: calculate_participant_risk(
            {"a": [p]}, scenarios=_SCENARIOS, defaulting_customers=2
        ),
    ],
)
def test_other_margins_refuse_a_contract(
    fn_calculate: Callable[[OtcPosition], object],
) -> None:
    """Neither CORE1 nor CORE2 takes it.

    Parameters
    ----------
    fn_calculate : Callable[[OtcPosition], object]
        A calculation.
    """
    with pytest.raises(UncoveredPositionError):
        fn_calculate(OtcPosition(_FORWARD, 1))


def test_deposit_and_contract_on_one_factor_net_in_each_scenario() -> None:
    """Section 7.7.2, p. 347: where the forward loses 1000, the 200 units sell for 800."""
    cls_balance = calculate_balance(
        [],
        scenarios=_SCENARIOS,
        collateral=_deposit(independent=False),
        otc_positions=[OtcPosition(_FORWARD, 1)],
    )
    assert cls_balance.margin_call == Decimal("200.00")


def test_deposit_that_declares_the_factor_of_a_contract_independent_raises() -> None:
    """The independent factor is closed apart, and no page says how a contract enters."""
    with pytest.raises(UncoveredPositionError, match="NDF1"):
        calculate_balance(
            [],
            scenarios=_SCENARIOS,
            collateral=_deposit(independent=True),
            otc_positions=[OtcPosition(_FORWARD, 1)],
        )


@pytest.mark.parametrize("obj_day", [28.9, True, "1"])
def test_calendar_day_that_is_not_an_integer_raises(obj_day: object) -> None:
    """Every day is checked, not one sampled: a truncated day would move the term of a leg.

    Parameters
    ----------
    obj_day : object
        What is not a number of days.
    """
    with pytest.raises(TypeError):
        replace(_SWAP, calendar_days=(150, obj_day, 148, 147))


_INDEX_LEG = IndexLeg(
    value=Decimal(1000),
    contract_rate=Decimal(0),
    start_level=Decimal(0),
    index_factor="one",
    carry_factor="one",
    base_carry_factor="one",
    base_rate_factor="one",
    accrual_factor=None,
    day_base=252,
    is_linear=False,
    days_to_base=0,
    calendar_days_since_base=0,
)


@pytest.mark.parametrize(
    ("cls_position", "str_risk"),
    [
        (OtcPosition(replace(_SWAP, active=_INDEX_LEG), -1), "100.00"),
        (OtcPosition(_OPTION, 1), "0.00"),
    ],
)
def test_factor_with_an_empty_name_is_not_read_for_an_absent_one(
    *, cls_position: OtcPosition, str_risk: str
) -> None:
    """An absent input is absent, whatever other scenarios there are.

    Parameters
    ----------
    cls_position : OtcPosition
        A contract with inputs it does not have.
    str_risk : str
        The margin without the extra scenario.
    """
    cls_scenarios = Scenarios({**_SCENARIOS.levels, "": np.full((2, 4), 0.5)})
    cls_result = calculate_risk([], scenarios=cls_scenarios, otc_positions=[cls_position])
    assert cls_result.risk == Decimal(str_risk)


def test_written_flexible_option_raises() -> None:
    """Section 7.6.9, p. 342: its minimum margin applies, and this version does not have it."""
    with pytest.raises(UncoveredPositionError, match="minimum margin"):
        _risk(OtcPosition(_OPTION, -1))


@pytest.mark.parametrize(
    ("cls_first", "int_forward", "str_symbol"),
    [
        (
            replace(_SWAP, days_to_maturity=1, rate_business_days=(1, 0, 0, 0)),
            1,
            "SWP1",
        ),
        (
            replace(
                _OPTION,
                notional=Decimal(1),
                knock_out=KnockBarrier(level=Decimal("4.5"), is_down=False, was_breached=False),
                rebate=Decimal(30),
            ),
            -1,
            "FLX1",
        ),
    ],
)
def test_contract_that_settles_on_the_first_day_is_also_left_out(
    *, cls_first: Swap | FlexibleOption, int_forward: int, str_symbol: str
) -> None:
    """Section 7.6.7, p. 341: its gain must not be counted on to pay the forward's loss.

    Parameters
    ----------
    cls_first : Swap | FlexibleOption
        A contract paid on D+1: at maturity, or knocked out at today's price.
    int_forward : int
        The side of the forward that loses 1000.
    str_symbol : str
        The contract left out.
    """
    cls_result = calculate_risk(
        [],
        scenarios=_SCENARIOS,
        otc_positions=[OtcPosition(cls_first, 1), OtcPosition(_FORWARD, int_forward)],
    )
    assert (cls_result.risk, cls_result.left_out) == (Decimal("1000.00"), (str_symbol,))


def test_knock_out_that_today_reaches_in_some_rows_only_raises() -> None:
    """Today is one day: rows that disagree on it cannot say whether the rebate is due."""
    cls_option = replace(
        _OPTION,
        notional=Decimal(1),
        knock_out=KnockBarrier(level=Decimal("4.5"), is_down=False, was_breached=False),
        rebate=Decimal(30),
    )
    arr_spot = np.array([[4.0, 4, 4, 4], [5.0, 5, 4, 5]])
    cls_scenarios = Scenarios({**_SCENARIOS.levels, "spot": arr_spot})
    with pytest.raises(UncoveredPositionError, match="FLX1: .*today"):
        calculate_risk([], scenarios=cls_scenarios, otc_positions=[OtcPosition(cls_option, 1)])


def test_contract_with_no_days_of_saque_raises() -> None:
    """An empty count is a wrong input, named like any other."""
    with pytest.raises(ValueError, match="SWP1"):
        replace(_SWAP, active=_INDEX_LEG, rate_business_days=())


def test_fixed_leg_says_whether_it_has_started() -> None:
    """A default of "started" would price a leg that has not with the wrong term."""
    with pytest.raises(TypeError, match="days_to_base"):
        FixedLeg(value=Decimal(1), contract_rate=Decimal(0), rate_factor="one")  # type: ignore[call-arg]


def test_negative_calendar_day_raises() -> None:
    """No contract has a negative number of days left."""
    with pytest.raises(ValueError, match="SWP1"):
        replace(_SWAP, calendar_days=(150, 149, 148, -1))


_DISTINCT = Scenarios(
    {
        "spot": np.array([[5.0, 5.1, 5.2, 5.3]]),
        "rate": np.array([[1.10, 1.11, 1.12, 1.13]]),
        "carry": np.array([[1.02, 1.03, 1.04, 1.05]]),
        "index": np.array([[100.0, 101.0, 103.0, 106.0]]),
    }
)


@pytest.mark.parametrize(
    ("cls_contract", "float_value"),
    [
        (
            replace(
                _SWAP,
                active=FixedLeg(
                    value=Decimal(1000),
                    contract_rate=Decimal("0.12"),
                    rate_factor="rate",
                    days_to_base=0,
                ),
                passive=FloatingLeg(
                    value=Decimal(900),
                    contract_rate=Decimal("0.05"),
                    percentage=Decimal(1),
                    rate_factor="rate",
                    index_factor="index",
                    days_to_base=0,
                    base_rate_factor=None,
                ),
            ),
            1000 * 1.12 ** (100 / 252) / 1.12 - 900 * 103 / 100 * 1.05 ** (100 / 252),
        ),
        (
            replace(_FORWARD, rate_factor="rate", carry_factor="carry"),
            1000 * (5.2 / 1.04 - 5 / 1.12),
        ),
    ],
)
def test_each_factor_enters_its_own_term(
    *, cls_contract: Swap | OtcForward, float_value: float
) -> None:
    """Formulas 121, 122 and 152 by hand on D+2, with a different scenario for every term.

    The owed side is held, so that the value transferred is the margin.

    Parameters
    ----------
    cls_contract : Swap | OtcForward
        The contract.
    float_value : float
        Its value on D+2, by hand.
    """
    int_side = -1 if float_value > 0 else 1
    cls_result = calculate_risk(
        [], scenarios=_DISTINCT, otc_positions=[OtcPosition(cls_contract, int_side)]
    )
    assert float(cls_result.risk) == pytest.approx(abs(float_value), abs=0.01)


_COMPOSED = replace(
    _FORWARD,
    formula_id=153,
    rate_factor=None,
    helper_factor="helper",
    carry_factor="carry",
    spread_factor="spread",
    start_price=Decimal("1.08"),
)
_FOUR = Scenarios(
    {
        "spot": np.array([[1.10, 1.11, 1.15, 1.16]]),
        "helper": np.array([[5.0, 5.1, 5.2, 5.3]]),
        "carry": np.array([[1.02, 1.03, 1.04, 1.05]]),
        "spread": np.array([[0.97, 0.98, 0.99, 1.00]]),
    }
)


@pytest.mark.parametrize(
    ("int_formula", "float_value"),
    [
        (153, 5.2 * 1000 * (1 / 1.04 - 1.15 / (1.08 * 1.04 * 0.99))),
        (154, 5.2 * 1000 * (1 / 1.04 - 1.08 / (1.15 * 1.04 * 0.99))),
    ],
)
def test_each_factor_of_a_composed_forward_enters_its_own_term(
    *, int_formula: int, float_value: float
) -> None:
    """Formulas 153 and 154 by hand on D+2, with a different scenario for every term.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    float_value : float
        The value on D+2, by hand. The side that owes it is held.
    """
    int_side = -1 if float_value > 0 else 1
    cls_result = calculate_risk(
        [],
        scenarios=_FOUR,
        otc_positions=[OtcPosition(replace(_COMPOSED, formula_id=int_formula), int_side)],
    )
    assert float(cls_result.risk) == pytest.approx(abs(float_value), abs=0.01)


@pytest.mark.parametrize(
    "dict_change",
    [
        {"formula_id": 152, "helper_factor": None, "spread_factor": None, "rate_factor": None},
        {"formula_id": 152, "helper_factor": None, "rate_factor": "one"},
        {"rate_factor": "one"},
        {"spread_factor": None},
        {"helper_factor": None},
        {"carry_factor": None},
    ],
)
def test_forward_with_the_wrong_factors_raises(dict_change: dict[str, object]) -> None:
    """A factor the formula lacks is not ignored, and one it needs is not left out.

    Parameters
    ----------
    dict_change : dict[str, object]
        The wrong fields.
    """
    with pytest.raises(ValueError, match="NDF1"):
        replace(_COMPOSED, **dict_change)


_MARGIN = MinimumMargin(
    underlying="spot",
    envelope_down=Decimal("-0.2"),
    envelope_up=Decimal("0.2"),
    neutral_price=Decimal(5),
    minimum_delta=Decimal("0.1"),
)
_WRITTEN = replace(_OPTION, strike=Decimal(8), volatility_factor="tiny")
_LISTED = Option(
    symbol="LST1",
    formula_id=61,
    strike=Decimal(8),
    is_call=True,
    risk_factors={0: "spot", 1: "one", 4: "vol"},
    multiplier=Decimal(1),
    trading_unit=Decimal(1),
    daily_liquidity_limit=Decimal(1000),
    minimum_closeout_day=2,
    near_maturity_days=25,
    optimized_closeout=False,
    liquidity_transition_day=None,
    days_to_maturity=100,
    rate_business_days=_DAYS,
    underlying_traded_spot=False,
    independent_factors=frozenset(),
    independent_set=None,
)


def _written_risk(
    *tuple_positions: OtcPosition,
    float_spot: float = 4.0,
    tuple_margins: tuple[MinimumMargin, ...] = (_MARGIN,),
) -> Decimal:
    """Return the margin with the data of the minimum margin.

    Parameters
    ----------
    *tuple_positions : OtcPosition
        The positions.
    float_spot : float
        Price of the first scenario on D+2, the transfer day.
    tuple_margins : tuple[MinimumMargin, ...]
        The data of the minimum margin.

    Returns
    -------
    Decimal
        Reais.
    """
    arr_spot = np.array([[5.0, 5.0, float_spot, 5.0], [5.0, 5.0, 6.0, 5.0]])
    cls_scenarios = Scenarios(
        {**_SCENARIOS.levels, "spot": arr_spot, "tiny": np.full((2, 4), 1e-7)}
    )
    return calculate_risk(
        [], scenarios=cls_scenarios, otc_positions=tuple_positions, minimum_margins=tuple_margins
    ).risk


@pytest.mark.parametrize(
    ("cls_option", "str_delta", "float_spot", "str_risk"),
    [
        (_WRITTEN, "0.1", 4.0, "10.00"),
        (replace(_WRITTEN, strike=Decimal(2), is_call=False), "0.1", 4.0, "10.00"),
        (replace(_WRITTEN, strike=Decimal(2), is_call=False), "1", 4.0, "40.00"),
        (_WRITTEN, "0.1", 9.0, "100.00"),
        (replace(_WRITTEN, strike=Decimal(6)), "0.1", 4.0, "0.00"),
        (
            replace(_WRITTEN, days_to_maturity=2, rate_business_days=(2, 1, 0, 0)),
            "0.1",
            4.0,
            "10.00",
        ),
        (
            replace(
                _WRITTEN,
                knock_in=KnockBarrier(level=Decimal(3), is_down=True, was_breached=True),
            ),
            "0.1",
            4.0,
            "10.00",
        ),
    ],
)
def test_written_flexible_option_pays_the_minimum_margin(
    *, cls_option: FlexibleOption, str_delta: str, float_spot: float, str_risk: str
) -> None:
    """Formulas 1.22, section 6.1, by hand, for 100 units of an underlying at 5.

    Beyond the limit strike the set pays ``5 x delta x 0.2`` per unit, at most the worst payoff
    (``Pay_min``, 40 for the put struck at 2), and never less than its premium of the scenario
    (100 with the spot at 9). Inside the limit the rule does not apply.

    Parameters
    ----------
    cls_option : FlexibleOption
        The option written.
    str_delta : str
        Minimum delta.
    float_spot : float
        Spot of the first scenario on the transfer day.
    str_risk : str
        The margin.
    """
    tuple_margins = (replace(_MARGIN, minimum_delta=Decimal(str_delta)),)
    decimal_risk = _written_risk(
        OtcPosition(cls_option, -1), float_spot=float_spot, tuple_margins=tuple_margins
    )
    assert decimal_risk == Decimal(str_risk)


@pytest.mark.parametrize("int_step", [1, -1])
def test_written_flexible_options_of_two_maturities_add_in_any_order(int_step: int) -> None:
    """Each is a set of its own: 10 for one contract and 20 for two.

    Parameters
    ----------
    int_step : int
        Order of the positions.
    """
    cls_later = replace(
        _WRITTEN, symbol="FLX2", days_to_maturity=101, rate_business_days=(101, 100, 99, 98)
    )
    tuple_positions = (OtcPosition(_WRITTEN, -1), OtcPosition(cls_later, -2))
    assert _written_risk(*tuple_positions[::int_step]) == Decimal("30.00")


@pytest.mark.parametrize("int_step", [1, -1])
@pytest.mark.parametrize("int_quantity", [1, -1])
def test_written_flexible_option_that_shares_its_maturity_raises(
    *, int_quantity: int, int_step: int
) -> None:
    """Pages 86 to 89 do not say how options over the counter of one set are grouped.

    Parameters
    ----------
    int_quantity : int
        Side of the other flexible option.
    int_step : int
        Order of the positions.
    """
    tuple_positions = (
        OtcPosition(_WRITTEN, -1),
        OtcPosition(replace(_WRITTEN, symbol="FLX2"), int_quantity),
    )
    with pytest.raises(UncoveredPositionError, match="FLX.: .*shares"):
        _written_risk(*tuple_positions[::int_step])


@pytest.mark.parametrize("int_quantity", [1, -1])
def test_listed_option_beside_a_written_flexible_one_raises(int_quantity: int) -> None:
    """A listed option of the same underlying and maturity is the same set on p. 88.

    Parameters
    ----------
    int_quantity : int
        Side of the listed option.
    """
    with pytest.raises(UncoveredPositionError, match="FLX1: .*shares"):
        calculate_risk(
            [],
            scenarios=_SCENARIOS,
            option_positions=[OptionPosition(_LISTED, int_quantity)],
            otc_positions=[OtcPosition(replace(_WRITTEN, volatility_factor="vol"), -1)],
            minimum_margins=[_MARGIN],
        )


@pytest.mark.parametrize(
    "dict_change",
    [
        {"limit_barrier": Decimal(9)},
        {"knock_in": KnockBarrier(level=Decimal(3), is_down=True, was_breached=False)},
        {"knock_out": KnockBarrier(level=Decimal(3), is_down=True, was_breached=False)},
        {"notional": Decimal(1), "rebate": Decimal(1)},
        {"formula_id": 184, "exchange_factor": "one"},
        {
            "formula_id": 185,
            "exchange_factor": "one",
            "spread_factor": "zero",
            "carry_factor": "zero",
        },
    ],
)
def test_written_flexible_option_with_another_payoff_raises(
    dict_change: dict[str, object],
) -> None:
    """Step 3c is the plain intrinsic value, with no barrier, rebate or currency.

    Parameters
    ----------
    dict_change : dict[str, object]
        What makes the payoff another one.
    """
    with pytest.raises(UncoveredPositionError, match="FLX1: .*181 to 183"):
        _written_risk(OtcPosition(replace(_WRITTEN, **dict_change), -1))
