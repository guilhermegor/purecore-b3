"""Options in the margin of CORE0.

With no days of term left to discount, the expected flows are the premiums of the option pricing,
taken from the same functions that the tests of the pricing check.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import numpy as np
from numpy.typing import NDArray
import pytest

from purecore_b3 import (
    DiTerms,
    Future,
    LiquidityResource,
    MinimumMargin,
    Option,
    OptionPosition,
    Position,
    Scenarios,
    UncoveredPositionError,
    UnitMargin,
    core1,
    core2,
)
from purecore_b3._internal.closeout import option_flows, options
from purecore_b3.core0 import (
    Asset,
    Collateral,
    CollateralAsset,
    SpotTrade,
    calculate_balance,
    calculate_risk,
)
from purecore_b3.theoretical_margin import MarginPosition, calculate_theoretical_margin


_INT_HORIZON = 4
_TUPLE_DAYS = (30, 29, 28, 27, 26)


def _paths(*list_rows: list[float]) -> NDArray[np.float64]:
    return np.array(list_rows, dtype=np.float64)


def _scenarios(**kwargs: NDArray[np.float64]) -> Scenarios:
    dict_levels = {
        "spot": _paths([100, 100, 100, 100, 100], [100, 110, 130, 130, 130]),
        "rate": np.full((2, 5), 1.0),
        "vol": np.full((2, 5), 0.2),
    }
    return Scenarios({**dict_levels, **kwargs})


def _option(**kwargs: object) -> Option:
    dict_option = {
        "symbol": "CALL130",
        "formula_id": 61,
        "strike": Decimal(130),
        "is_call": True,
        "risk_factors": {0: "spot", 1: "rate", 4: "vol"},
        "multiplier": Decimal(10),
        "trading_unit": Decimal(1),
        "daily_liquidity_limit": Decimal(1000),
        "minimum_closeout_day": 2,
        "days_to_maturity": 25,
        "near_maturity_days": 1,
        "rate_business_days": _TUPLE_DAYS,
        "optimized_closeout": False,
        "liquidity_transition_day": None,
        "independent_factors": frozenset(),
        "independent_set": None,
    }
    return Option(**{**dict_option, **kwargs})


def _premium(*, spot: float, day: int, strike: float = 130.0, is_call: bool = True) -> float:
    cls_terms = options.OptionTerms(
        spot=_paths([spot])[0],
        strike=strike,
        rate=_paths([0.0])[0],
        carry=_paths([0.0])[0],
        volatility=_paths([0.2])[0],
        business_days=_TUPLE_DAYS[day],
        is_call=is_call,
        multiplier=10.0,
    )
    return float(options.option_premiums(61, cls_terms=cls_terms)[0])


def _margin_data(**kwargs: object) -> MinimumMargin:
    dict_data = {
        "underlying": "spot",
        "envelope_down": Decimal("-0.2"),
        "envelope_up": Decimal("0.2"),
        "neutral_price": Decimal(100),
        "minimum_delta": Decimal(0),
    }
    return MinimumMargin(**{**dict_data, **kwargs})


def _risk(*positions: OptionPosition, **kwargs: object) -> Decimal:
    dict_kwargs = {"scenarios": _scenarios(), "minimum_margins": [_margin_data()], **kwargs}
    return calculate_risk([], option_positions=positions, **dict_kwargs).risk


def _future(**kwargs: object) -> Future:
    dict_future = {
        "symbol": "FUT",
        "formula_id": 10,
        "risk_factors": {7: "idx"},
        "multiplier": Decimal(10),
        "trading_unit": Decimal(1),
        "daily_liquidity_limit": Decimal(1000),
        "minimum_closeout_day": 2,
        "days_to_maturity": 25,
        "near_maturity_days": 1,
        "optimized_closeout": False,
        "liquidity_transition_day": None,
        "independent_factors": frozenset(),
        "independent_set": None,
    }
    return Future(**{**dict_future, **kwargs})


def _stock(**kwargs: object) -> Asset:
    dict_asset = {
        "symbol": "STOCK",
        "risk_factor": "spot",
        "settlement_days": 2,
        "daily_liquidity_limit": Decimal(1000000),
        "independent": False,
        "independent_set": None,
    }
    return Asset(**{**dict_asset, **kwargs})


def _purchase(**kwargs: object) -> SpotTrade:
    return SpotTrade(
        asset=_stock(**kwargs),
        quantity=30,
        settled=False,
        settlement_day=2,
        price=Decimal(100),
    )


def _balance_of_two_sets(*positions: OptionPosition, eligible: set[str]) -> Decimal:
    """Hold a future and options on ``spot``, out of the money, and on ``spot_b``, in it."""
    return calculate_balance(
        [Position(_future(minimum_closeout_day=3), 30)],
        option_positions=positions,
        scenarios=_scenarios(
            spot=_paths([100] * 5),
            spot_b=_paths([100] + [200] * 4),
            rate=np.full((1, 5), 1.0),
            vol=np.full((1, 5), 0.2),
            idx=_paths([100, 100, 100, 200, 200]),
        ),
        collateral=Decimal(0),
        liquidity=LiquidityResource(limit=Decimal(1_000_000), eligible=frozenset(eligible)),
        minimum_margins=[
            _margin_data(minimum_delta=Decimal(1)),
            _margin_data(underlying="spot_b", minimum_delta=Decimal(1)),
        ],
    ).balance


def _deposit(**kwargs: object) -> CollateralAsset:
    return CollateralAsset(asset=_stock(**kwargs), quantity=10, liquid=True)


def _expiring(*, maturity: int = 1, **kwargs: object) -> Option:
    days = tuple(max(maturity - day, 0) for day in range(5))
    return _option(
        strike=Decimal(100),
        days_to_maturity=maturity,
        near_maturity_days=0,
        rate_business_days=days,
        **kwargs,
    )


def _margin_call(*, quantity: int, idx: list[float], option: Option) -> Decimal:
    """Three calls struck at 100, with the underlying at 110, beside three futures."""
    return calculate_balance(
        [Position(_future(), 3)],
        option_positions=[OptionPosition(option, quantity)],
        scenarios=_scenarios(
            spot=_paths([100, 110, 110, 110, 110]),
            rate=np.full((1, 5), 1.0),
            vol=np.full((1, 5), 0.2),
            idx=_paths(idx),
        ),
        collateral=Decimal(0),
        minimum_margins=[_margin_data()],
    ).margin_call


def _two_delays(day: int = 2) -> tuple[OptionPosition, OptionPosition]:
    """Written calls far from the money: ``A`` is exercised on ``day``, ``B`` is traded on it."""
    dict_terms = {
        "days_to_maturity": day,
        "near_maturity_days": 0,
        "rate_business_days": tuple(max(day - done, 0) for done in range(5)),
        "underlying_traded_spot": True,
    }
    cls_exercised = _option(symbol="A", minimum_closeout_day=day, **dict_terms)
    cls_traded = _option(
        symbol="B",
        minimum_closeout_day=1,
        daily_liquidity_limit=Decimal(0),
        liquidity_transition_day=day,
        daily_liquidity_limit_after_transition=Decimal(1000),
        **dict_terms,
    )
    return OptionPosition(cls_exercised, -1), OptionPosition(cls_traded, -1)


def _margin_of_the_set(*positions: OptionPosition) -> Decimal:
    """Hold them beside a future that credits on D+4."""
    return calculate_balance(
        [Position(_future(minimum_closeout_day=3), 40)],
        option_positions=positions,
        scenarios=_scenarios(
            spot=_paths([100] * 5),
            rate=np.full((1, 5), 1.0),
            vol=np.full((1, 5), 0.2),
            idx=_paths([100, 100, 100, 101, 101]),
        ),
        collateral=Decimal(0),
        minimum_margins=[_margin_data(minimum_delta=Decimal(1))],
    ).margin_call


_EXPIRING_ON_D1 = {
    "days_to_maturity": 1,
    "near_maturity_days": 0,
    "rate_business_days": (1, 0, 0, 0, 0),
}


def _foreign(**kwargs: object) -> Option:
    dict_option = {
        "formula_id": 69,
        "strike": Decimal(100),
        "risk_factors": {0: "spot", 1: "rate", 3: "fx", 4: "vol"},
        "underlying_traded_spot": False,
    }
    return _option(**{**dict_option, **kwargs})


def _foreign_scenarios(*, idx: list[float]) -> Scenarios:
    """Underlying at 110, no interest, almost no volatility, and R$ 5 then R$ 6 per unit."""
    return _scenarios(
        spot=_paths([100, 110, 110, 110, 110]),
        rate=np.full((1, 5), 1.0),
        vol=np.zeros((1, 5)),
        fx=_paths([5, 5, 6, 6, 6]),
        idx=_paths(idx),
    )


def _di_terms(**kwargs: object) -> DiTerms:
    dict_terms = {
        "underlying_rate_factor": "future",
        "underlying_rate_business_days": (68, 67, 66, 65, 64),
        "calendar_days": (14, 13, 12, 11, 10),
        "underlying_calendar_days": (101, 100, 99, 98, 97),
    }
    return DiTerms(**{**dict_terms, **kwargs})


def _di_option(**kwargs: object) -> Option:
    dict_option = {
        "formula_id": 63,
        "strike": Decimal("0.10"),
        "risk_factors": {1: "short", 4: "vol"},
        "multiplier": Decimal(1),
        "trading_unit": Decimal(100000),
        "near_maturity_days": 0,
        "rate_business_days": (8, 7, 6, 5, 4),
        "underlying_traded_spot": False,
        "di_terms": _di_terms(),
    }
    return _option(**{**dict_option, **kwargs})


def _di_margin_call(
    cls_option: Option, *, short_factor: float, future_factor: float, volatility: float = 0.1
) -> Decimal:
    """Hold three bought options beside three futures that pay 60,000 on D+3."""
    return calculate_balance(
        [Position(_future(multiplier=Decimal(1000)), 3)],
        option_positions=[OptionPosition(cls_option, 3)],
        scenarios=_scenarios(
            spot=_paths([100] * 5),
            vol=np.full((1, 5), volatility),
            rate=np.full((1, 5), 1.0),
            short=np.full((1, 5), short_factor),
            future=np.full((1, 5), future_factor),
            idx=_paths([100, 100, 80, 80, 80]),
        ),
        collateral=Decimal(0),
    ).margin_call


def _binary(**kwargs: object) -> Option:
    return _option(**{"symbol": "CPM", "formula_id": 71, "risk_factors": {1: "rate"}, **kwargs})


def _unread_binary(**kwargs: object) -> Option:
    return _binary(risk_factors={1: "copom"}, **kwargs)


def _falling() -> Scenarios:
    return _scenarios(idx=_paths([100, 100, 80, 80, 80], [100, 100, 100, 100, 100]))


def test_written_option_pays_the_premium_of_the_closeout_day() -> None:
    """Three contracts bought back on D+2, in the scenario where the price rose."""
    decimal_risk = _risk(OptionPosition(_option(), -3))
    assert float(decimal_risk) == pytest.approx(3 * _premium(spot=130, day=2), abs=0.01)


def test_bought_option_requires_no_margin() -> None:
    """Selling it only brings money in."""
    assert _risk(OptionPosition(_option(), 3)) == 0


def test_daily_limit_splits_the_closeout_over_two_days() -> None:
    """One contract on D+2 and one on D+3, each at the premium of its day."""
    cls_option = _option(daily_liquidity_limit=Decimal(1))
    float_want = _premium(spot=130, day=2) + _premium(spot=130, day=3)
    float_got = float(_risk(OptionPosition(cls_option, -2), minimum_margins=[_margin_data()]))
    assert float_got == pytest.approx(float_want, abs=0.01)


def test_bought_option_offsets_a_written_one() -> None:
    """The same contract on both sides but one symbol apart nets to zero."""
    cls_other = _option(symbol="OTHER")
    assert _risk(OptionPosition(_option(), -3), OptionPosition(cls_other, 3)) == 0


def test_option_offsets_a_future_in_the_same_scenario() -> None:
    """A written call and a bought future lose in opposite scenarios."""
    cls_future = Future(
        symbol="FUT",
        formula_id=10,
        risk_factors={7: "spot"},
        multiplier=Decimal(10),
        trading_unit=Decimal(1),
        daily_liquidity_limit=Decimal(1000),
        minimum_closeout_day=2,
        days_to_maturity=25,
        near_maturity_days=1,
        optimized_closeout=False,
        liquidity_transition_day=None,
        independent_factors=frozenset(),
        independent_set=None,
    )
    cls_result = calculate_risk(
        [Position(cls_future, 3)],
        option_positions=[OptionPosition(_option(), -3)],
        scenarios=_scenarios(),
        minimum_margins=[_margin_data()],
    )
    assert cls_result.risk == 0


def test_collateral_reduces_the_margin_call() -> None:
    """The balance takes the premium from the cash deposited."""
    cls_balance = calculate_balance(
        [],
        option_positions=[OptionPosition(_option(), -3)],
        scenarios=_scenarios(),
        collateral=Decimal(1_000_000),
        minimum_margins=[_margin_data()],
    )
    assert float(cls_balance.balance) == pytest.approx(
        1_000_000 - 3 * _premium(spot=130, day=2), abs=0.01
    )


def test_option_near_maturity_is_also_left_out() -> None:
    """A bought call near maturity no longer protects the written one."""
    cls_near = _option(
        symbol="NEAR",
        days_to_maturity=3,
        near_maturity_days=3,
        rate_business_days=(3, 2, 1, 0, 0),
    )
    decimal_risk = _risk(OptionPosition(_option(), -3), OptionPosition(cls_near, 3))
    assert float(decimal_risk) == pytest.approx(3 * _premium(spot=130, day=2), abs=0.01)


def test_minimum_margin_raises_the_payment_of_a_far_option() -> None:
    """``S × delta × envelope`` plus today's premium, instead of a small scenario premium."""
    cls_scenarios = _scenarios(spot=_paths([100] * 5, [100, 101, 101, 101, 101]))
    decimal_risk = _risk(
        OptionPosition(_option(), -3),
        scenarios=cls_scenarios,
        minimum_margins=[_margin_data(minimum_delta=Decimal("0.05"))],
    )
    float_minimum = 100 * 0.05 * 0.2 * 10 + _premium(spot=100, day=0)
    assert float(decimal_risk) == pytest.approx(3 * float_minimum, abs=0.01)


def test_minimum_margin_that_does_not_bind_changes_nothing() -> None:
    """The scenario premium is already above the minimum."""
    with_rule = _risk(
        OptionPosition(_option(), -3),
        minimum_margins=[_margin_data(minimum_delta=Decimal("0.001"))],
    )
    assert with_rule == _risk(OptionPosition(_option(), -3))


def test_minimum_margin_over_two_days_raises() -> None:
    """No page says which day's premium the rule takes."""
    with pytest.raises(UncoveredPositionError, match="one day"):
        _risk(
            OptionPosition(_option(daily_liquidity_limit=Decimal(1)), -2),
            scenarios=_scenarios(spot=_paths([100] * 5, [100, 101, 101, 101, 101])),
            minimum_margins=[_margin_data(minimum_delta=Decimal("0.05"))],
        )


def test_written_option_without_minimum_margin_data_raises() -> None:
    """The margin could be understated."""
    with pytest.raises(UncoveredPositionError, match="MinimumMargin"):
        _risk(OptionPosition(_option(), -3), minimum_margins=[])


def test_two_data_for_one_underlying_raise() -> None:
    """One of them would be ignored."""
    with pytest.raises(ValueError, match="one MinimumMargin"):
        _risk(OptionPosition(_option(), -3), minimum_margins=[_margin_data()] * 2)


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"formula_id": 67}, "formula 67"),
        ({"independent_factors": frozenset({0})}, "independent"),
        ({"independent_set": "set"}, "independent"),
        (
            {
                "days_to_maturity": 2,
                "daily_liquidity_limit": Decimal(1),
                "rate_business_days": (2, 1, 0, 0, 0),
                "underlying_traded_spot": False,
            },
            "matures",
        ),
        ({"optimized_closeout": True, "daily_liquidity_limit": Decimal(1)}, "optimised"),
    ],
)
def test_option_outside_the_scope_raises(*, kwargs: dict[str, object], match: str) -> None:
    """What no rule here covers."""
    with pytest.raises(UncoveredPositionError, match=match):
        _risk(OptionPosition(_option(**kwargs), -3))


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"risk_factors": {0: "spot", 4: "vol"}}, "qualifiers"),
        ({"risk_factors": {0: "spot", 1: "rate", 4: "none"}}, "no scenario"),
        ({"rate_business_days": (30, 29)}, "every day"),
    ],
)
def test_option_with_missing_scenarios_raises(*, kwargs: dict[str, object], match: str) -> None:
    """A term left out never becomes a zero."""
    with pytest.raises(ValueError, match=match):
        _risk(OptionPosition(_option(**kwargs), -3))


@pytest.mark.parametrize(("name", "value"), [("rate", 0.0), ("spot", 0.0)])
def test_impossible_level_raises(*, name: str, value: float) -> None:
    """A factor or price that would give a premium with no error."""
    with pytest.raises(ValueError, match="positive|negative"):
        _risk(
            OptionPosition(_option(), -3), scenarios=_scenarios(**{name: np.full((2, 5), value)})
        )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"strike": Decimal(-1)},
        {"strike": Decimal("NaN")},
        {"rate_business_days": (30,)},
        {"rate_business_days": (30, 31, 28, 27, 26)},
        {"rate_business_days": (3, 2, 1, 0, -1)},
        {"multiplier": Decimal(0)},
    ],
)
def test_option_outside_its_ranges_raises(kwargs: dict[str, object]) -> None:
    """Refused when it is built."""
    with pytest.raises((ValueError, ArithmeticError), match="CALL130|invalid"):
        _option(**kwargs)


def test_option_position_with_no_contracts_raises() -> None:
    """As for a future."""
    with pytest.raises(ValueError, match="quantity"):
        OptionPosition(_option(), 0)


def test_a_symbol_held_twice_raises() -> None:
    """Quantities are added first."""
    with pytest.raises(ValueError, match="twice"):
        _risk(OptionPosition(_option(), -3), OptionPosition(replace(_option()), 1))


def test_option_that_expires_before_the_closeout_pays_the_intrinsic_value() -> None:
    """Section 7.4.2.1 (b), p. 258: three calls struck at 100, exercised at 110 on D+1."""
    cls_option = _option(
        strike=Decimal(100),
        days_to_maturity=1,
        rate_business_days=(1, 0, 0, 0, 0),
        underlying_traded_spot=False,
    )
    assert _risk(OptionPosition(cls_option, -3)) == Decimal("300.00")


def test_expiring_option_with_days_of_term_left_at_maturity_raises() -> None:
    """The premium of that day would not be the intrinsic value."""
    with pytest.raises(ValueError, match="rate_business_days"):
        _risk(OptionPosition(_option(days_to_maturity=1, rate_business_days=(3, 2, 1, 0, 0)), -3))


def test_mixed_trading_units_on_one_underlying_raise() -> None:
    """Their strikes are on different scales, and the rule could switch off with no error."""
    cls_other = _option(
        symbol="UNIT",
        formula_id=60,
        risk_factors={0: "spot", 1: "rate", 2: "rate", 4: "vol"},
        trading_unit=Decimal(2),
        strike=Decimal(260),
    )
    with pytest.raises(UncoveredPositionError, match="trading unit"):
        _risk(OptionPosition(_option(), -3), OptionPosition(cls_other, -3))


@pytest.mark.parametrize("order", [[0, 1], [1, 0]])
def test_minimum_margin_of_tied_scenarios_ignores_their_order(order: list[int]) -> None:
    """Neither row loses before the rule, and only the one where the call is cheap does after."""
    cls_result = calculate_risk(
        [Position(_future(), 3)],
        option_positions=[OptionPosition(_option(), -3)],
        scenarios=_scenarios(
            spot=_paths([100] * 5, [100] + [200] * 4)[order],
            idx=_paths([100] + [101] * 4, [100] + [200] * 4)[order],
        ),
        minimum_margins=[_margin_data(minimum_delta=Decimal(1))],
    )
    float_minimum = 100 * 0.2 * 10 + _premium(spot=100, day=0)
    assert float(cls_result.risk) == pytest.approx(3 * float_minimum - 30, abs=0.01)


def test_minimum_margin_is_applied_after_the_sub_portfolios() -> None:
    """Equation 7.21, p. 349: the portfolio without the future would add more, and is not worst."""
    cls_other = _option(symbol="B", risk_factors={0: "spot_b", 1: "rate", 4: "vol"})
    cls_result = calculate_risk(
        [Position(_future(days_to_maturity=3, near_maturity_days=3), 1)],
        option_positions=[OptionPosition(_option(), -1), OptionPosition(cls_other, -1)],
        scenarios=_scenarios(
            spot=_paths([100] + [160] * 4, [100] + [200] * 4),
            spot_b=_paths([100] + [160] * 4, [100] * 5),
            idx=_paths([100] + [80] * 4, [100] * 5),
        ),
        minimum_margins=[
            _margin_data(minimum_delta=Decimal(1)),
            _margin_data(underlying="spot_b", minimum_delta=Decimal(1)),
        ],
    )
    float_want = 200 + 2 * _premium(spot=160, day=2)
    assert float(cls_result.risk) == pytest.approx(float_want, abs=0.01)


def test_eligible_option_takes_part_in_the_liquidity_resource() -> None:
    """The premium paid on D+3 is covered by what the eligible future receives on D+4."""
    cls_balance = calculate_balance(
        [Position(_future(minimum_closeout_day=3), 3)],
        option_positions=[OptionPosition(_option(), -3)],
        scenarios=_scenarios(
            spot=_paths([100] + [130] * 4),
            rate=np.full((1, 5), 1.0),
            vol=np.full((1, 5), 0.2),
            idx=_paths([100, 100, 100, 200, 200]),
        ),
        collateral=Decimal(0),
        liquidity=LiquidityResource(
            limit=Decimal(1_000_000), eligible=frozenset({"FUT", "CALL130"})
        ),
        minimum_margins=[_margin_data()],
    )
    assert cls_balance.balance == 0


def test_option_with_a_stock_on_the_same_underlying_is_calculated() -> None:
    """3000 paid for the stock on D+2, and the premium of the call a day before the sale."""
    cls_option = OptionPosition(_option(), -3)
    decimal_risk = _risk(cls_option, asset_positions=[_purchase()])
    assert decimal_risk == _risk(cls_option) + Decimal(3000)


def test_option_on_the_factor_of_an_independent_stock_raises() -> None:
    """The stock is netted apart from the scenarios."""
    cls_scenarios = replace(
        _scenarios(), envelopes={"spot": (np.full(4, 50.0), np.full(4, 200.0))}
    )
    with pytest.raises(UncoveredPositionError, match="independent"):
        _risk(
            OptionPosition(_option(), -3),
            scenarios=cls_scenarios,
            asset_positions=[_purchase(independent=True)],
        )


@pytest.mark.parametrize("int_trades", [0, 3])
def test_core2_refuses_an_option(int_trades: int) -> None:
    """Only spot trades can be collateralised by the participant: never counted as zero."""
    own = [*[_purchase()] * int_trades, OptionPosition(_option(), -3)]
    with pytest.raises(UncoveredPositionError, match="OptionPosition"):
        core2.calculate_risk({"a": own}, scenarios=_scenarios(), defaulting_customers=2)


def test_theoretical_margin_sums_the_margin_per_unit_of_a_written_option() -> None:
    """It reads B3's figure per unit, and does not close out the option."""
    cls_unit = UnitMargin(
        instrument_id="CALL130",
        holding="short",
        holding_day=2,
        measure="required_margin",
        amount=Decimal("12.5"),
    )
    cls_held = MarginPosition(instrument_id="CALL130", holding="short", quantity=3)
    assert calculate_theoretical_margin([cls_held], unit_margins=[cls_unit]).total == Decimal(
        "37.5"
    )


def test_theoretical_margin_lists_an_option_without_margin_per_unit() -> None:
    """It is not in the total as a zero: the total says it is partial."""
    cls_held = MarginPosition(instrument_id="CALL130", holding="short", quantity=3)
    assert calculate_theoretical_margin([cls_held], unit_margins=[]).missing == (cls_held,)


def test_theoretical_margin_refuses_an_option_position() -> None:
    """It takes units of an instrument, not the option and its parameters."""
    with pytest.raises(TypeError):
        calculate_theoretical_margin([OptionPosition(_option(), -3)], unit_margins=[])


def test_pricing_error_names_the_option() -> None:
    """A carry of 100% for one day is beyond the American approximation."""
    cls_option = _option(
        formula_id=64,
        risk_factors={0: "spot", 1: "rate", 2: "carry", 4: "vol"},
        rate_business_days=(1,) * 5,
    )
    cls_scenarios = _scenarios(carry=np.full((2, 5), 2.0), vol=np.zeros((2, 5)))
    with pytest.raises(UncoveredPositionError, match="CALL130: the American"):
        _risk(OptionPosition(cls_option, -3), scenarios=cls_scenarios)


def test_mixed_multipliers_that_would_cover_each_other_name_the_underlying() -> None:
    """A bought call and a written one of another size, in one set."""
    cls_other = _option(symbol="BIG", multiplier=Decimal(100))
    with pytest.raises(UncoveredPositionError, match="spot: minimum margin"):
        _risk(OptionPosition(_option(), -30), OptionPosition(cls_other, 1))


@pytest.mark.parametrize(
    "kwargs",
    [
        {"rate_business_days": (30, 29, 28.9, 27, 26)},
        {"rate_business_days": (30, 29, 28, 27, np.float64(26.5))},
        {"independent_factors": frozenset({1.0})},
    ],
)
def test_option_with_a_float_where_an_integer_goes_raises(kwargs: dict[str, object]) -> None:
    """Never truncated: every element is checked, not one taken as a sample."""
    with pytest.raises(TypeError):
        _option(**kwargs)


def test_option_takes_numpy_integers() -> None:
    """The days counted with NumPy are stored as plain integers."""
    cls_option = _option(rate_business_days=tuple(np.array(_TUPLE_DAYS)))
    assert cls_option.rate_business_days == _TUPLE_DAYS


def test_minimum_margin_reduction_of_one_set_offsets_the_increase_of_another() -> None:
    """Step 6, p. 91: the calls on ``spot_b`` are worth less than ``Pay_min``, which caps them."""
    cls_other = _option(symbol="B", risk_factors={0: "spot_b", 1: "rate", 4: "vol"})
    decimal_risk = _risk(
        OptionPosition(_option(), -3),
        OptionPosition(cls_other, -1),
        scenarios=_scenarios(
            spot=_paths([100] * 5),
            spot_b=_paths([100] + [200] * 4),
            rate=np.full((1, 5), 1.0),
            vol=np.full((1, 5), 0.2),
        ),
        minimum_margins=[
            _margin_data(minimum_delta=Decimal(1)),
            _margin_data(underlying="spot_b", minimum_delta=Decimal(1)),
        ],
    )
    float_want = 3 * (100 * 0.2 * 10 + _premium(spot=100, day=0)) + (130 * 1.2 - 130) * 10
    assert float(decimal_risk) == pytest.approx(float_want, abs=0.01)


@pytest.mark.parametrize(
    ("maturity", "days"),
    [
        (3, (30, 29, 28, 27, 26)),
        (4, (30, 29, 28, 27, 26)),
        (3, (3, 2, 0, 0, 0)),
    ],
)
def test_terms_that_disagree_with_the_maturity_raise(
    *, maturity: int, days: tuple[int, ...]
) -> None:
    """Zero days left on the maturity day, and some on every day before it."""
    with pytest.raises(ValueError, match="rate_business_days"):
        _option(days_to_maturity=maturity, rate_business_days=days)


def test_reduction_of_an_eligible_set_reaches_the_liquidity_resource() -> None:
    """The eligible call pays ``Pay_min`` only, so the resource covers only that much."""
    cls_other = _option(symbol="B", risk_factors={0: "spot_b", 1: "rate", 4: "vol"})
    decimal_balance = _balance_of_two_sets(
        OptionPosition(_option(), -3), OptionPosition(cls_other, -1), eligible={"FUT", "B"}
    )
    float_ineligible = 3 * (100 * 0.2 * 10 + _premium(spot=100, day=0))
    assert float(decimal_balance) == pytest.approx(-float_ineligible, abs=0.01)


def test_set_that_is_only_partly_eligible_raises_when_the_rule_changes_it() -> None:
    """No page says how the replaced value of a set is split among its options."""
    cls_other = _option(symbol="C", strike=Decimal(131))
    with pytest.raises(UncoveredPositionError, match="eligible"):
        _balance_of_two_sets(
            OptionPosition(_option(), -3),
            OptionPosition(cls_other, -3),
            eligible={"FUT", "CALL130"},
        )


def test_collateral_pays_the_premium_of_a_written_option() -> None:
    """Ten shares are sold beside the reversal of the option: the balance gains their price."""
    cls_position = OptionPosition(_option(), -3)
    dict_kwargs = {
        "scenarios": _scenarios(),
        "collateral": Decimal(0),
        "option_positions": [cls_position],
        "minimum_margins": [_margin_data()],
    }
    decimal_alone = calculate_balance([], **dict_kwargs).balance
    decimal_covered = calculate_balance(
        [],
        **{**dict_kwargs, "collateral": Collateral(cash=Decimal(0), assets=[_deposit()])},
    ).balance
    assert decimal_covered > decimal_alone


def test_option_on_the_independent_factor_of_a_collateral_raises() -> None:
    """An option cannot be priced on a factor that the collateral fixes."""
    with pytest.raises(UncoveredPositionError):
        calculate_balance(
            [],
            scenarios=_scenarios(),
            collateral=Collateral(cash=Decimal(0), assets=[_deposit(independent=True)]),
            option_positions=[OptionPosition(_option(), -3)],
            minimum_margins=[_margin_data()],
        )


def test_collateral_with_the_symbol_of_an_option_raises() -> None:
    """One symbol is one thing."""
    with pytest.raises(ValueError, match="two different contracts or assets"):
        calculate_balance(
            [],
            scenarios=_scenarios(),
            collateral=Collateral(cash=Decimal(0), assets=[_deposit(symbol=_option().symbol)]),
            option_positions=[OptionPosition(_option(), 3)],
        )


@pytest.mark.parametrize("float_volatility", [0.0, -0.1])
def test_volatility_at_or_below_zero_is_the_minimum_value(float_volatility: float) -> None:
    """Formulas 1.22, section 3.2 a, p. 38: ``1e-7`` takes its place.

    Parameters
    ----------
    float_volatility : float
        Level of the scenarios.
    """
    list_risks = [
        _risk(
            OptionPosition(_option(), -3),
            scenarios=_scenarios(vol=np.full((2, 5), float_level)),
        )
        for float_level in (float_volatility, 1e-7)
    ]
    assert list_risks[0] == list_risks[1]


@pytest.mark.parametrize(
    ("quantity", "idx", "on_stock", "margin_call"),
    [
        (3, [100, 90, 90, 90, 90], True, 300),
        (3, [100, 90, 90, 90, 90], False, 0),
        (-3, [100, 100, 110, 110, 110], True, 0),
        (-3, [100, 100, 110, 110, 110], False, 300),
    ],
)
def test_exercise_of_a_stock_option_is_paid_a_day_later(
    *, quantity: int, idx: list[float], on_stock: bool, margin_call: int
) -> None:
    """Section 7.4.2.4 (a), p. 282-283: D+3 for a maturity on D+1, and D+2 for the others."""
    option = _expiring(underlying_traded_spot=on_stock)
    assert _margin_call(quantity=quantity, idx=idx, option=option) == margin_call


def test_stock_option_maturing_on_the_minimum_term_is_exercised_whole() -> None:
    """Up to the minimum term inclusive, whatever the daily limit."""
    cls_option = _expiring(
        maturity=2, daily_liquidity_limit=Decimal(1), underlying_traded_spot=True
    )
    assert _risk(OptionPosition(cls_option, -3)) == Decimal("900.00")


def test_payment_after_the_last_day_stays_on_it() -> None:
    """A maturity on D+3 of four days pays on D+4 instead of D+5."""
    cls_option = _expiring(maturity=3, minimum_closeout_day=4, underlying_traded_spot=True)
    assert _risk(OptionPosition(cls_option, -3)) == Decimal("900.00")


@pytest.mark.parametrize("maturity", [1, 2])
def test_option_expiring_by_the_minimum_term_must_say_its_underlying(maturity: int) -> None:
    """No silent default: the payment day depends on it."""
    with pytest.raises(UncoveredPositionError, match="CALL130: underlying_traded_spot"):
        _risk(OptionPosition(_expiring(maturity=maturity), -3))


def test_disagreement_about_one_underlying_raises() -> None:
    """One set of the minimum margin has one payment day."""
    cls_other = _expiring(symbol="B", underlying_traded_spot=False)
    with pytest.raises(ValueError, match="disagree on underlying_traded_spot"):
        _risk(
            OptionPosition(_expiring(underlying_traded_spot=True), -3),
            OptionPosition(cls_other, -1),
        )


@pytest.mark.parametrize(
    "field",
    [
        "strike",
        "multiplier",
        "trading_unit",
        "daily_liquidity_limit",
        "daily_liquidity_limit_after_transition",
    ],
)
def test_signalling_nan_names_the_field(field: str) -> None:
    """``float`` of it would raise without saying which one."""
    kwargs = {"liquidity_transition_day": 3, field: Decimal("sNaN")}
    with pytest.raises(ValueError, match=f"{field} must be"):
        _option(**kwargs)


@pytest.mark.parametrize("order", [slice(None), slice(None, None, -1)])
def test_minimum_margin_of_a_set_paid_on_two_days_raises(order: slice) -> None:
    """No page says how the correction is split, and the order must not choose."""
    with pytest.raises(UncoveredPositionError, match="paid on different days"):
        _margin_of_the_set(*_two_delays()[order])


@pytest.mark.parametrize("order", [slice(None), slice(None, None, -1)])
def test_option_silent_about_its_underlying_joins_one_that_says(order: slice) -> None:
    """Neither matures inside the window, so nothing depends on the field."""
    cls_said = _option(symbol="A", underlying_traded_spot=True)
    positions = (OptionPosition(cls_said, -3), OptionPosition(_option(symbol="B"), -3))
    decimal_risk = _risk(*positions[order])
    assert decimal_risk == _risk(OptionPosition(_option(), -6))


def test_two_answers_about_one_underlying_raise_whatever_the_maturity() -> None:
    """What the underlying is does not depend on the maturity."""
    cls_far = _option(symbol="FAR", underlying_traded_spot=False)
    with pytest.raises(ValueError, match="options on spot disagree"):
        _risk(
            OptionPosition(_expiring(underlying_traded_spot=True), -3),
            OptionPosition(cls_far, 1),
        )


@pytest.mark.parametrize(("on_stock", "margin_call"), [(True, 300), (False, 0)])
def test_exercise_on_the_minimum_term_is_paid_by_the_underlying(
    *, on_stock: bool, margin_call: int
) -> None:
    """A maturity on D+2 pays a stock on D+4, and the future debits on D+3."""
    option = _expiring(maturity=2, underlying_traded_spot=on_stock)
    idx = [100, 100, 90, 90, 90]
    assert _margin_call(quantity=3, idx=idx, option=option) == margin_call


@pytest.mark.parametrize("float_added", [0.0, 1e-12])
def test_float_residue_does_not_refuse_a_set_paid_on_two_days(float_added: float) -> None:
    """A change below the noise of the sums is no change."""
    int_delay = option_flows._find_set_delay(
        _two_delays(),
        arr_added=np.array([float_added]),
        int_day=2,
        int_horizon=_INT_HORIZON,
    )
    assert int_delay == 1


@pytest.mark.parametrize("order", [slice(None), slice(None, None, -1)])
def test_set_paid_on_the_last_day_by_both_delays_is_not_refused(order: slice) -> None:
    """Closing on D+3 of four, one day later and two days later are both D+4."""
    decimal_risk = _risk(
        *_two_delays(day=3)[order], minimum_margins=[_margin_data(minimum_delta=Decimal(1))]
    )
    assert float(decimal_risk) == pytest.approx(2 * 200, abs=0.01)


@pytest.mark.parametrize("formula_id", [62, 65])
def test_option_on_a_future_need_not_say_its_underlying(formula_id: int) -> None:
    """The formula says it: exercised on D+1 and paid on D+2."""
    cls_option = _expiring(formula_id=formula_id, risk_factors={0: "spot", 1: "rate", 4: "vol"})
    assert _risk(OptionPosition(cls_option, -3)) == Decimal("300.00")


@pytest.mark.parametrize("formula_id", [62, 63, 65, 69])
def test_option_on_a_future_cannot_be_on_a_spot_asset(formula_id: int) -> None:
    """True would pay its exercise a day late."""
    with pytest.raises(ValueError, match="CALL130: formula .* is an option on a future"):
        _option(formula_id=formula_id, underlying_traded_spot=True)


@pytest.mark.parametrize(
    ("kwargs", "margin_call"),
    [
        ({}, 300),
        (
            {
                "days_to_maturity": 1,
                "near_maturity_days": 0,
                "rate_business_days": (1,) + (0,) * 4,
            },
            600,
        ),
    ],
)
def test_bought_option_in_a_foreign_currency_is_converted_on_its_day(
    *, kwargs: dict[str, object], margin_call: int
) -> None:
    """``H_t`` times the premium, p. 19: 1800 sold or 1500 exercised; the future pays 2100."""
    cls_balance = calculate_balance(
        [Position(_future(), 3)],
        option_positions=[OptionPosition(_foreign(**kwargs), 3)],
        scenarios=_foreign_scenarios(idx=[100, 100, 30, 30, 30]),
        collateral=Decimal(0),
    )
    assert float(cls_balance.margin_call) == pytest.approx(margin_call, abs=0.01)


def test_written_option_in_a_foreign_currency_raises() -> None:
    """Section 6.1 does not say at which rate its minimum margin is compared."""
    with pytest.raises(UncoveredPositionError, match="CALL130: the minimum margin"):
        _risk(
            OptionPosition(_foreign(), -3),
            scenarios=_foreign_scenarios(idx=[100] * 5),
        )


@pytest.mark.parametrize("rate", [0.0, -5.0])
def test_exchange_rate_that_is_not_positive_raises(rate: float) -> None:
    """It would turn the premium into nothing, or into a debt."""
    cls_scenarios = replace(
        _foreign_scenarios(idx=[100] * 5),
        levels={**_foreign_scenarios(idx=[100] * 5).levels, "fx": np.full((1, 5), rate)},
    )
    with pytest.raises(ValueError, match="CALL130: exchange_rate"):
        _risk(OptionPosition(_foreign(), 3), scenarios=cls_scenarios)


@pytest.mark.parametrize(
    ("strike", "call", "put"),
    [("0.10", 757.79, 0.01), ("0.1375", 18.50, 35.48), ("0.175", 0.01, 760.77)],
)
def test_bought_di_options_reproduce_b3_premiums_through_the_closeout(
    *, strike: str, call: float, put: float
) -> None:
    """Sold on D+2: the call credits what the put does, plus B3's difference of premiums."""
    dict_factors = {"short_factor": 100000 / 99695.73, "future_factor": 100000 / 96701.03}
    decimal_call = _di_margin_call(_di_option(strike=Decimal(strike)), **dict_factors)
    decimal_put = _di_margin_call(
        _di_option(strike=Decimal(strike), is_call=False), **dict_factors
    )
    assert float(decimal_put - decimal_call) == pytest.approx(3 * (call - put), abs=6)


@pytest.mark.parametrize(
    ("is_call", "future_factor", "margin_call"),
    [
        (True, 1.25, "27272.72"),
        (True, 1.05, "60000.00"),
        (False, 1.05, "47012.98"),
    ],
)
def test_exercised_di_option_pays_the_difference_of_unit_prices(
    *, is_call: bool, future_factor: float, margin_call: str
) -> None:
    """A strike of 10% over 252 days is 90909.09; a factor of 1.25 puts the future at 80000."""
    cls_option = _di_option(
        is_call=is_call,
        days_to_maturity=1,
        rate_business_days=(1, 0, 0, 0, 0),
        di_terms=_di_terms(
            underlying_rate_business_days=(253, 252, 251, 250, 249),
            calendar_days=(1, 0, 0, 0, 0),
            underlying_calendar_days=(366, 365, 364, 363, 362),
        ),
    )
    decimal_got = _di_margin_call(cls_option, short_factor=1.0, future_factor=future_factor)
    assert decimal_got == Decimal(margin_call)


def test_written_di_option_raises() -> None:
    """Section 6.1 compares a price with strikes, and here the strike is a rate."""
    with pytest.raises(UncoveredPositionError, match="CALL130: the minimum margin"):
        _risk(
            OptionPosition(_di_option(), -3),
            scenarios=_scenarios(short=np.full((2, 5), 1.01), future=np.full((2, 5), 1.04)),
        )


def test_di_option_without_the_scenario_of_its_future_raises() -> None:
    """A factor left out never becomes a zero."""
    with pytest.raises(ValueError, match="no scenario"):
        _risk(OptionPosition(_di_option(), 3), scenarios=_scenarios(short=np.full((2, 5), 1.01)))


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"strike": Decimal("12.5")}, "0.125 for 12.5%"),
        ({"strike": Decimal(1)}, "0.125"),
        ({"multiplier": Decimal(10)}, "multiplier must be 1"),
        ({"di_terms": None}, "di_terms goes with formula 63"),
        ({"formula_id": 61}, "di_terms goes with formula 63"),
        (
            {"di_terms": _di_terms(underlying_rate_business_days=(8, 7, 6, 5, 4))},
            "mature after the option, in business days",
        ),
        (
            {"di_terms": _di_terms(underlying_calendar_days=(14, 13, 12, 11, 10))},
            "mature after the option, in calendar days",
        ),
        (
            {"di_terms": _di_terms(underlying_rate_business_days=(68, 66, 65, 64, 63))},
            "business days of the option and of the future do not count down",
        ),
        (
            {"di_terms": _di_terms(underlying_calendar_days=(101, 100, 99, 98, 90))},
            "calendar days of the option and of the future do not count down",
        ),
        (
            {"di_terms": _di_terms(calendar_days=(9, 8), underlying_calendar_days=(96, 95))},
            "calendar_days needs today",
        ),
        (
            {"di_terms": _di_terms(underlying_rate_factor="short")},
            "need different rate factors",
        ),
        (
            {"di_terms": _di_terms(calendar_days=(6, 5, 4, 3, 2))},
            "calendar days are at least the business days",
        ),
    ],
)
def test_di_option_with_wrong_terms_raises(*, kwargs: dict[str, object], match: str) -> None:
    """Refused when it is built."""
    with pytest.raises(ValueError, match=match):
        _di_option(**kwargs)


@pytest.mark.parametrize(
    "kwargs",
    [
        {
            "calendar_days": (10, 11, 12, 13, 14),
            "underlying_calendar_days": (97, 98, 99, 100, 101),
        },
        {
            "underlying_calendar_days": (101, 100, 99, 98, 99),
            "calendar_days": (14, 13, 12, 11, 12),
        },
        {
            "calendar_days": (14, 14, 14, 14, 14),
            "underlying_calendar_days": (101, 101, 101, 101, 101),
        },
    ],
)
def test_calendar_days_that_grow_raise(kwargs: dict[str, object]) -> None:
    """A constant gap does not make them count down."""
    with pytest.raises(ValueError, match="calendar days"):
        _di_option(di_terms=_di_terms(**kwargs))


def test_underlying_future_may_mature_inside_the_closeout_after_the_option() -> None:
    """The option matures on D+1 and its future on D+3."""
    cls_terms = _di_terms(
        underlying_rate_business_days=(3, 2, 1, 0, 0),
        calendar_days=(1, 0, 0, 0, 0),
        underlying_calendar_days=(3, 2, 1, 0, 0),
    )
    cls_option = _di_option(
        days_to_maturity=1, rate_business_days=(1, 0, 0, 0, 0), di_terms=cls_terms
    )
    assert cls_option.di_terms == cls_terms


def test_underlying_future_that_matures_with_the_option_raises() -> None:
    """It has to be live on the maturity day of the option."""
    with pytest.raises(ValueError, match="mature after the option"):
        _di_option(
            days_to_maturity=1,
            rate_business_days=(1, 0, 0, 0, 0),
            di_terms=_di_terms(
                underlying_rate_business_days=(1, 0, 0, 0, 0),
                calendar_days=(1, 0, 0, 0, 0),
                underlying_calendar_days=(1, 0, 0, 0, 0),
            ),
        )


def test_written_option_left_out_of_the_worst_sub_portfolio_still_raises() -> None:
    """Without the option and the near hedge the loss is larger than with both."""
    cls_option = _option(
        formula_id=69,
        risk_factors={0: "spot", 1: "rate", 3: "fx", 4: "vol"},
        near_maturity_days=30,
    )
    cls_scenarios = _scenarios(
        idx=_paths([100, 90, 90, 90, 90], [100, 90, 90, 90, 90]),
        spot=_paths([100, 90, 90, 90, 90], [100, 90, 90, 90, 90]),
        fx=np.full((2, 5), 5.0),
    )
    with pytest.raises(UncoveredPositionError, match="minimum margin"):
        calculate_risk(
            [
                Position(_future(), 100),
                Position(_future(symbol="HEDGE", near_maturity_days=30), -100),
            ],
            option_positions=[OptionPosition(cls_option, -1)],
            scenarios=cls_scenarios,
        )


def test_di_option_without_its_rate_factor_names_the_qualifier() -> None:
    """The package's error with the symbol, and not a ``KeyError``."""
    with pytest.raises(ValueError, match="CALL130: formula 63 needs risk factor qualifier 1"):
        _di_option(risk_factors={4: "vol"})


def test_margin_with_no_days_left_in_the_underlying_future() -> None:
    """The option is exercised on D+1 and its future matures on D+3, inside the closeout.

    The strike is 10% over the 2 days left on D+1, and a factor of 1.25 puts the future at
    80,000: three contracts receive 3 x (99,924.385 - 80,000) of the 60,000 the futures pay.
    """
    cls_option = _di_option(
        days_to_maturity=1,
        rate_business_days=(1, 0, 0, 0, 0),
        di_terms=_di_terms(
            underlying_rate_business_days=(3, 2, 1, 0, 0),
            calendar_days=(1, 0, 0, 0, 0),
            underlying_calendar_days=(3, 2, 1, 0, 0),
        ),
    )
    decimal_got = _di_margin_call(cls_option, short_factor=1.0, future_factor=1.25)
    assert float(decimal_got) == pytest.approx(
        60000 - 3 * (100000 / 1.1 ** (2 / 252) - 80000), abs=0.01
    )


@pytest.mark.parametrize(
    ("strike", "is_call", "volatility", "premium"),
    [
        ("0.10", True, 0.1, 757.79),
        ("0.10", False, 0.1, 0.01),
        ("0.1375", True, 0.1231, 18.50),
        ("0.1375", False, 0.1231, 35.48),
        ("0.175", True, 0.1, 0.01),
        ("0.175", False, 0.1, 760.77),
    ],
)
def test_each_b3_di_premium_comes_out_of_the_closeout(
    *, strike: str, is_call: bool, volatility: float, premium: float
) -> None:
    """Three options sold on D+2 take three premiums off the 60,000 the futures pay.

    The premiums are those of ``D11`` for 2027-01-04 in B3's file ``RE261223``, which states no
    volatility. The 0.1231 of the strike of 13.75% is implied from those premiums: the test shows
    that one volatility explains both the call and the put, not that its level is right. The other
    four are far from the money, where the volatility hardly counts.

    Parameters
    ----------
    strike : str
        Exercise rate.
    is_call : bool
        A call or a put on the rate.
    volatility : float
        Annual volatility.
    premium : float
        B3's premium per contract.
    """
    decimal_call = _di_margin_call(
        _di_option(strike=Decimal(strike), is_call=is_call),
        short_factor=100000 / 99695.73,
        future_factor=100000 / 96701.03,
        volatility=volatility,
    )
    assert (60000 - float(decimal_call)) / 3 == pytest.approx(premium, abs=0.011)


def test_a_bought_binary_option_adds_no_flow() -> None:
    """The manual gives a bought one a flow of zero, whatever the scenarios."""
    result = calculate_risk(
        [],
        option_positions=[OptionPosition(_binary(), 500)],
        scenarios=_scenarios(),
    )
    assert result.risk == Decimal("0.00")


def test_a_near_binary_option_stays_in_the_second_portfolio() -> None:
    """The manual of 30/11/2026 does not leave it out, section 7.6.8, p. 373."""
    near = _binary(days_to_maturity=1, near_maturity_days=1, rate_business_days=(1, 0, 0, 0, 0))
    result = calculate_risk(
        [],
        option_positions=[OptionPosition(near, 1), OptionPosition(_option(), 1)],
        scenarios=_scenarios(),
    )
    assert result.left_out == ()


def test_a_near_binary_option_is_not_left_out_with_only_the_hedge() -> None:
    """The near future that gains is left out, and the near bought 71 is not."""
    near = _binary(days_to_maturity=1, near_maturity_days=1, rate_business_days=(1, 0, 0, 0, 0))
    hedge = _future(symbol="HEDGE", days_to_maturity=3, near_maturity_days=3)
    result = calculate_risk(
        [Position(_future(), 3), Position(hedge, -3)],
        option_positions=[OptionPosition(near, 1)],
        scenarios=_falling(),
    )
    assert (result.left_out, result.risk > 0) == (("HEDGE",), True)


def test_a_written_binary_option_raises() -> None:
    """Its minimum margin is not settled."""
    with pytest.raises(UncoveredPositionError, match="formula 71"):
        calculate_risk(
            [], option_positions=[OptionPosition(_binary(), -1)], scenarios=_scenarios()
        )


def test_a_bought_binary_option_offsets_no_loss_and_needs_no_scenario() -> None:
    """The margin is the future's alone, and no matrix of the binary's factor is given."""
    alone = calculate_risk([Position(_future(), 3)], scenarios=_falling()).risk
    beside = calculate_risk(
        [Position(_future(), 3)],
        option_positions=[OptionPosition(_unread_binary(), 1000)],
        scenarios=_falling(),
    ).risk
    assert (beside, alone > 0) == (alone, True)


def test_a_bought_binary_option_stays_out_of_the_minimum_margin_set() -> None:
    """Named as the underlying of a written call of the same maturity, it offsets none of it."""
    dict_margin = {"minimum_margins": [_margin_data(minimum_delta=Decimal("0.5"))]}
    written = OptionPosition(_option(), -3)
    binary = OptionPosition(_binary(risk_factors={1: "spot"}), 3)
    assert _risk(written, binary, **dict_margin) == _risk(written, **dict_margin)


def test_a_near_written_binary_option_is_refused_before_the_sub_portfolios() -> None:
    """A second portfolio that left it out would pass it."""
    near = _binary(days_to_maturity=1, near_maturity_days=1, rate_business_days=(1, 0, 0, 0, 0))
    with pytest.raises(UncoveredPositionError, match="formula 71"):
        calculate_risk(
            [Position(_future(), 3)],
            option_positions=[OptionPosition(near, -1)],
            scenarios=_falling(),
        )


def test_core1_adds_nothing_for_a_bought_binary_option() -> None:
    """The risk of the unallocated trades is the future's alone."""
    alone = core1.calculate_risk(
        [Position(_future(), 3)], scenarios=_falling(), master_count=2
    ).risk
    beside = core1.calculate_risk(
        [Position(_future(), 3), OptionPosition(_unread_binary(), 1000)],
        scenarios=_falling(),
        master_count=2,
    ).risk
    assert (beside, alone > 0) == (alone, True)


def test_core1_refuses_a_written_binary_option() -> None:
    """The same refusal as CORE0."""
    with pytest.raises(UncoveredPositionError, match="formula 71"):
        core1.calculate_risk(
            [OptionPosition(_binary(), -1)], scenarios=_scenarios(), master_count=2
        )


def test_core2_refuses_a_binary_option() -> None:
    """A derivative is the customer's collateral."""
    with pytest.raises(UncoveredPositionError, match="OptionPosition"):
        core2.calculate_risk(
            {"a": [OptionPosition(_binary(), 1)]},
            scenarios=_scenarios(),
            defaulting_customers=2,
        )


def _deep(**kwargs: object) -> Option:
    """Return a call deep enough to be worth 300 on every day of a flat underlying."""
    return _option(**{"symbol": "CALL70", "strike": Decimal(70), **kwargs})


def _flat() -> Scenarios:
    return _scenarios(
        spot=np.full((2, 5), 100.0), vol=np.full((2, 5), 0.01), idx=np.full((2, 5), 100.0)
    )


def _bought(option: Option, *, unpaid: int = 300, quantity: int = 1) -> OptionPosition:
    return OptionPosition(option, quantity, unpaid_premium=Decimal(unpaid))


@pytest.mark.parametrize(("unpaid", "margin"), [(0, "0.00"), (300, "300.00")])
def test_an_unpaid_premium_is_paid_before_the_option_is_sold(*, unpaid: int, margin: str) -> None:
    """Paid on D+1, and the 300 of the sale come later."""
    position = _bought(_deep(), unpaid=unpaid)
    assert _risk(position, scenarios=_flat()) == Decimal(margin)


def test_the_unpaid_premium_of_a_left_out_option_stays_in_every_portfolio() -> None:
    """The future loses 600, and without the near option the 300 owed add to it."""
    near = _deep(
        days_to_maturity=1,
        near_maturity_days=1,
        rate_business_days=(1, 0, 0, 0, 0),
        underlying_traded_spot=False,
    )
    scenarios = _scenarios(
        spot=np.full((2, 5), 100.0),
        vol=np.full((2, 5), 0.01),
        idx=_paths([100, 100, 80, 80, 80], [100, 100, 100, 100, 100]),
    )
    result = calculate_risk(
        [Position(_future(), 3)], option_positions=[_bought(near)], scenarios=scenarios
    )
    assert (result.risk, result.left_out) == (Decimal("900.00"), ("CALL70",))


def test_an_unpaid_premium_takes_no_liquidity_resource() -> None:
    """Even with the option eligible, the debt is not among the eligible flows."""
    result = calculate_balance(
        [],
        option_positions=[_bought(_deep())],
        scenarios=_flat(),
        collateral=Decimal(0),
        liquidity=LiquidityResource(limit=Decimal(1000), eligible=frozenset({"CALL70"})),
    )
    assert result.margin_call == Decimal("300.00")


def test_a_bought_binary_option_may_have_an_unpaid_premium() -> None:
    """Its closeout pays nothing, and the premium is still owed."""
    assert _risk(_bought(_unread_binary()), scenarios=_flat()) == Decimal("300.00")


def test_core1_adds_the_unpaid_premiums_of_two_purchases() -> None:
    """Each trade has its own premium, and the sum of a side keeps both."""
    trades = [_bought(_deep()), _bought(_deep(), unpaid=200)]
    result = core1.calculate_risk(trades, scenarios=_flat(), master_count=2)
    assert result.risk == Decimal("500.00")


def test_an_unpaid_premium_does_not_change_the_minimum_margin() -> None:
    """The risk grows by the debt and nothing else."""
    written = OptionPosition(_option(), -3)
    dict_margin = {"minimum_margins": [_margin_data(minimum_delta=Decimal("0.5"))]}
    bought = _bought(_deep())
    paid = _bought(_deep(), unpaid=0)
    assert _risk(written, bought, **dict_margin) - _risk(written, paid, **dict_margin) == Decimal(
        "300.00"
    )


def test_a_written_option_cannot_have_an_unpaid_premium() -> None:
    """A premium to receive would lower the margin, and no text covers it."""
    with pytest.raises(ValueError, match="unpaid_premium"):
        OptionPosition(_option(), -1, unpaid_premium=Decimal(1))


@pytest.mark.parametrize("amount", ["-1", "NaN", "Infinity"])
def test_an_unpaid_premium_must_be_zero_or_more_and_finite(amount: str) -> None:
    """As every amount that goes in."""
    with pytest.raises(ValueError, match="unpaid_premium"):
        OptionPosition(_option(), 1, unpaid_premium=Decimal(amount))
