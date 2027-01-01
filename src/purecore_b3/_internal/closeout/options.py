"""Theoretical premium of listed options, and the minimum margin of short options.

Prices are approximations of models, so they are ``float64``. A premium is in reais per contract.

References
----------
.. [1] B3. *CORE – Fórmulas e Mapeamentos*, v1.22, December 2026. Option risk formulas, p. 15-19;
   pricing, p. 38-43; minimum margin, p. 85-91; normal distributions, p. 92-95.
   ``docs/method.md`` has the literal quote of each rule.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.utils.typing import TypeChecker, type_checker
from purecore_b3._internal.validation import require
from purecore_b3.errors import UncoveredPositionError


_FLOAT_MINIMUM = 1e-7
_FLOAT_EXPONENT_LIMIT = 300.0
_FLOAT_TOLERANCE = 1e-3
_FLOAT_NOISE = 1e-9

_TUPLE_A = (
    0.0352624965998911,
    0.700383064443688,
    6.37396220353165,
    33.912866078383,
    112.079291497871,
    221.213596169931,
    220.206867912376,
)
_TUPLE_B = (
    0.0883883476483184,
    1.75566716318264,
    16.064177579207,
    86.7807322029461,
    296.564248779674,
    637.333633378831,
    793.826512519948,
    440.413735824752,
)
_FLOAT_C1 = 2.506628274631
_FLOAT_Z = 7.07106781186547
_FLOAT_CUTOFF = 37.0
_ARR_NODES, _ARR_WEIGHTS = np.polynomial.legendre.leggauss(20)


@dataclass(frozen=True, kw_only=True, eq=False)
class OptionTerms(metaclass=TypeChecker):
    """What a premium depends on, for one option on one day of every scenario.

    Attributes
    ----------
    spot : NDArray[np.float64]
        Price of the underlying; for formula ``62`` the price of the underlying future.
    strike : float
        Exercise price.
    rate : NDArray[np.float64]
        Interest rate, annual and continuously compounded.
    carry : NDArray[np.float64]
        Cost of carry, annual and continuously compounded.
    volatility : NDArray[np.float64]
        Annual volatility of the option.
    business_days : int
        Days of saque left to maturity on the day being priced; ``0`` on the maturity day. On
        holding day ``t`` it is the days of saque from today to maturity less those up to the
        ``t``-th trading day, which can be more than ``t``. It is not ``days_to_maturity``, which
        counts trading days.
    is_call : bool
        A call or a put.
    multiplier : float
        Contract multiplier, the ``M`` of the formulas.
    trading_unit : float
        The ``N`` of formulas ``60`` and ``67``; ``1`` for the others.
    spread : NDArray[np.float64] | None
        Spread index of formula ``70``.
    exchange_rate : NDArray[np.float64] | None
        Exchange rate of the day of formula ``69``.
    """

    spot: NDArray[np.float64]
    strike: float
    rate: NDArray[np.float64]
    carry: NDArray[np.float64]
    volatility: NDArray[np.float64]
    business_days: int
    is_call: bool
    multiplier: float
    trading_unit: float = 1.0
    spread: NDArray[np.float64] | None = None
    exchange_rate: NDArray[np.float64] | None = None


@dataclass(frozen=True, kw_only=True)
class _Model(metaclass=TypeChecker):
    """How one risk formula of B3 fills the pricing formula.

    Attributes
    ----------
    rates : Callable[[OptionTerms], tuple[NDArray[np.float64], NDArray[np.float64]]]
        Interest rate and cost of carry the formula passes on.
    is_american : bool
        Whether the price comes from the American formula.
    has_unit : bool
        Whether the spot price is multiplied by ``N``.
    scale : str
        Optional term that multiplies the spot price.
    converter : str
        Optional term that multiplies the premium.
    """

    rates: Callable[[OptionTerms], tuple[NDArray[np.float64], NDArray[np.float64]]]
    is_american: bool = False
    has_unit: bool = False
    scale: str = ""
    converter: str = ""


_DICT_MODELS: dict[int, _Model] = {
    60: _Model(rates=lambda cls_terms: (cls_terms.rate, cls_terms.carry), has_unit=True),
    61: _Model(rates=lambda cls_terms: (cls_terms.rate, np.zeros_like(cls_terms.rate))),
    62: _Model(rates=lambda cls_terms: (cls_terms.rate, cls_terms.rate)),
    64: _Model(rates=lambda cls_terms: (cls_terms.rate, cls_terms.carry), is_american=True),
    65: _Model(rates=lambda cls_terms: (cls_terms.rate, cls_terms.rate), is_american=True),
    67: _Model(
        rates=lambda cls_terms: (np.zeros_like(cls_terms.rate), cls_terms.carry - cls_terms.rate),
        has_unit=True,
    ),
    69: _Model(
        rates=lambda cls_terms: (cls_terms.rate, cls_terms.rate),
        is_american=True,
        converter="exchange_rate",
    ),
    70: _Model(
        rates=lambda cls_terms: (cls_terms.rate, np.zeros_like(cls_terms.rate)), scale="spread"
    ),
}


@type_checker
def option_premiums(int_formula: int, *, cls_terms: OptionTerms) -> NDArray[np.float64]:
    """Return the premium of one contract in every scenario.

    Parameters
    ----------
    int_formula : int
        B3's risk formula.
    cls_terms : OptionTerms
        What the premium depends on.

    Returns
    -------
    NDArray[np.float64]
        Reais per contract. For formula ``67`` the daily flow is the change between two days.

    Raises
    ------
    UncoveredPositionError
        If this version does not have the formula.
    """
    if int_formula not in _DICT_MODELS:
        raise UncoveredPositionError(f"option risk formula {int_formula} is not covered")
    cls_model = _DICT_MODELS[int_formula]
    _check_terms(cls_terms, cls_model=cls_model)
    arr_unit = float(cls_terms.trading_unit) * _optional_term(cls_terms, str_name=cls_model.scale)
    arr_spot = np.atleast_1d(cls_terms.spot * arr_unit)
    arr_premium = (
        _price(cls_terms, cls_model=cls_model, arr_spot=arr_spot)
        * _optional_term(cls_terms, str_name=cls_model.converter)
        * cls_terms.multiplier
        * _one_per_scenario(arr_spot, cls_terms.rate, cls_terms.carry, cls_terms.volatility)
    )
    _require_finite(arr_premium, str_name="premium")
    return arr_premium


@type_checker
def di_option_premiums(
    *,
    long_future: NDArray[np.float64],
    short_future: NDArray[np.float64],
    strike_rate: float,
    volatility: NDArray[np.float64],
    notional: float,
    calendar_days: tuple[int, int],
    business_days: tuple[int, int],
    is_call: bool,
) -> NDArray[np.float64]:
    """Return the premium of an option on the DI1 future, formula ``63``.

    Parameters
    ----------
    long_future : NDArray[np.float64]
        Unit price (PU) of the underlying future, B3's ``F``.
    short_future : NDArray[np.float64]
        Unit price of the future that matures with the option, B3's ``K``.
    strike_rate : float
        Exercise rate, annual, as a fraction: ``0.12`` for 12%.
    volatility : NDArray[np.float64]
        Annual volatility of the option.
    notional : float
        Face value of the future, the ``N``.
    calendar_days : tuple[int, int]
        Calendar days to the maturity of the option and of the future.
    business_days : tuple[int, int]
        Days of saque left to the maturity of the option and of the future on the day being
        priced. On holding day ``t`` they are the days of saque from today to each maturity less
        those up to the ``t``-th trading day, not less ``t``.
    is_call : bool
        A call on the rate, or a put.

    Returns
    -------
    NDArray[np.float64]
        Reais per contract.
    """
    int_option, int_future = business_days
    require(0 <= int_option < int_future, message="the future must mature after the option")
    require(0 <= strike_rate < np.inf, message="strike rate cannot be negative")
    require(0 < notional < np.inf, message="notional must be positive")
    _require_positive(long_future, str_name="long future")
    long_future, short_future = np.atleast_1d(long_future, short_future)
    float_growth = (1 + strike_rate) ** ((int_future - int_option) / 252)
    float_sign = 1.0 if is_call else -1.0
    if int_option == 0:
        arr_premium = np.maximum(
            float_sign * (notional / float_growth - long_future), 0.0
        ) * _one_per_scenario(long_future, short_future, volatility)
        _require_finite(arr_premium, str_name="premium")
        return arr_premium
    int_option_calendar, int_future_calendar = calendar_days
    require(
        0 < int_option_calendar < int_future_calendar,
        message="the future must mature after the option",
    )
    float_tenor = (int_future_calendar - int_option_calendar) / 360
    float_strike = (float_growth - 1) / float_tenor
    arr_spot = (short_future / long_future - 1) / float_tenor
    _require_positive(arr_spot, str_name="forward rate")
    _require_finite(volatility, str_name="volatility")
    arr_zero = np.zeros_like(arr_spot)
    arr_price = _garman(
        arr_spot,
        arr_strike=np.asarray(float_strike),
        rate=arr_zero,
        carry=arr_zero,
        volatility=volatility,
        float_years=int_option_calendar / 360,
        float_sign=float_sign,
    )
    arr_premium = long_future * float_tenor / (1 + float_strike * float_tenor) * arr_price
    _require_finite(arr_premium, str_name="premium")
    return arr_premium


@type_checker
def _one_per_scenario(*arr_terms: NDArray[np.float64]) -> NDArray[np.float64]:
    """Return a one per scenario, refusing terms with different numbers of scenarios.

    On the maturity day the premium does not use every term, and NumPy would not see them.

    Parameters
    ----------
    *arr_terms : NDArray[np.float64]
        Terms with one value, or one per scenario.

    Returns
    -------
    NDArray[np.float64]
        Ones, in the common shape.
    """
    return np.ones(np.broadcast_shapes(*(arr_term.shape for arr_term in arr_terms)))


@type_checker
def _check_terms(cls_terms: OptionTerms, *, cls_model: _Model) -> None:
    """Refuse terms that would give a wrong premium with no error.

    Parameters
    ----------
    cls_terms : OptionTerms
        What the premium depends on.
    cls_model : _Model
        The formula.
    """
    _require_positive(cls_terms.spot, str_name="spot")
    for str_name in ("rate", "carry", "volatility"):
        _require_finite(getattr(cls_terms, str_name), str_name=str_name)
    _check_extra_factors(cls_terms, cls_model=cls_model)
    require(0 <= cls_terms.strike < np.inf, message="strike cannot be negative")
    require(cls_terms.business_days >= 0, message="business days cannot be negative")
    require(0 < cls_terms.multiplier < np.inf, message="multiplier must be positive")
    require(0 < cls_terms.trading_unit < np.inf, message="trading unit must be positive")
    require(
        cls_model.has_unit or cls_terms.trading_unit == 1,
        message="trading unit must be 1 in a formula without N",
    )


@type_checker
def _check_extra_factors(cls_terms: OptionTerms, *, cls_model: _Model) -> None:
    """Refuse a missing or non-positive spread index or exchange rate.

    Parameters
    ----------
    cls_terms : OptionTerms
        What the premium depends on.
    cls_model : _Model
        The formula.
    """
    for str_name in filter(None, (cls_model.scale, cls_model.converter)):
        _require_positive(_optional_term(cls_terms, str_name=str_name), str_name=str_name)


@type_checker
def _optional_term(cls_terms: OptionTerms, *, str_name: str) -> NDArray[np.float64]:
    """Return an optional factor of a formula, or one when the formula has none.

    Parameters
    ----------
    cls_terms : OptionTerms
        What the premium depends on.
    str_name : str
        Attribute to read, or an empty string.

    Returns
    -------
    NDArray[np.float64]
        The factor.
    """
    if not str_name:
        return np.asarray(1.0)
    arr_term = getattr(cls_terms, str_name)
    require(arr_term is not None, message=f"this formula needs {str_name}")
    return arr_term


@type_checker
def _require_finite(arr_values: NDArray[np.float64], *, str_name: str) -> None:
    """Refuse a missing, masked or infinite number.

    Parameters
    ----------
    arr_values : NDArray[np.float64]
        The numbers.
    str_name : str
        What they are, for the message.
    """
    require(
        arr_values.ndim <= 1
        and not np.ma.is_masked(arr_values)
        and bool(np.isfinite(arr_values).all()),
        message=f"{str_name}: must be one finite number per scenario",
    )


@type_checker
def _require_positive(arr_values: NDArray[np.float64], *, str_name: str) -> None:
    """Refuse a number that is missing, infinite, zero or negative.

    Parameters
    ----------
    arr_values : NDArray[np.float64]
        The numbers.
    str_name : str
        What they are, for the message.
    """
    _require_finite(arr_values, str_name=str_name)
    require(bool((arr_values > 0).all()), message=f"{str_name}: must be positive")


@type_checker
def _price(
    cls_terms: OptionTerms, *, cls_model: _Model, arr_spot: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Return the premium per unit: intrinsic value on the maturity day, the model before it.

    Parameters
    ----------
    cls_terms : OptionTerms
        What the premium depends on.
    cls_model : _Model
        The formula.
    arr_spot : NDArray[np.float64]
        Spot price, already scaled.

    Returns
    -------
    NDArray[np.float64]
        The premium.
    """
    if cls_terms.business_days == 0:
        float_sign = 1.0 if cls_terms.is_call else -1.0
        return np.maximum(float_sign * (arr_spot - cls_terms.strike), 0.0)
    return _model_price(cls_terms, cls_model=cls_model, arr_spot=arr_spot)


@type_checker
def _model_price(
    cls_terms: OptionTerms, *, cls_model: _Model, arr_spot: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Return the premium per unit before the maturity day.

    Parameters
    ----------
    cls_terms : OptionTerms
        What the premium depends on.
    cls_model : _Model
        The formula.
    arr_spot : NDArray[np.float64]
        Spot price, already scaled.

    Returns
    -------
    NDArray[np.float64]
        The premium.
    """
    if cls_model.is_american:
        return _american_price(cls_terms, cls_model=cls_model, arr_spot=arr_spot)
    arr_rate, arr_carry = cls_model.rates(cls_terms)
    return _garman(
        arr_spot,
        arr_strike=np.asarray(float(cls_terms.strike)),
        rate=arr_rate,
        carry=arr_carry,
        volatility=cls_terms.volatility,
        float_years=cls_terms.business_days / 252,
        float_sign=1.0 if cls_terms.is_call else -1.0,
    )


@type_checker
def _american_price(
    cls_terms: OptionTerms, *, cls_model: _Model, arr_spot: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Return the American premium; a put is priced as the mirrored call.

    Parameters
    ----------
    cls_terms : OptionTerms
        What the premium depends on.
    cls_model : _Model
        The formula.
    arr_spot : NDArray[np.float64]
        Spot price, already scaled.

    Returns
    -------
    NDArray[np.float64]
        The premium.
    """
    arr_strike = np.full_like(arr_spot, cls_terms.strike)
    arr_rate, arr_carry = cls_model.rates(cls_terms)
    if not cls_terms.is_call:
        arr_spot, arr_strike = arr_strike, arr_spot
        arr_rate, arr_carry = arr_carry, arr_rate
    return _american_call(
        arr_spot,
        arr_strike=arr_strike,
        rate=arr_rate,
        carry=arr_carry,
        volatility=cls_terms.volatility,
        float_years=cls_terms.business_days / 252,
    )


@type_checker
def _garman(
    arr_spot: NDArray[np.float64],
    *,
    arr_strike: NDArray[np.float64],
    rate: NDArray[np.float64],
    carry: NDArray[np.float64],
    volatility: NDArray[np.float64],
    float_years: float,
    float_sign: float,
) -> NDArray[np.float64]:
    """Return the generalised Black-Scholes premium, B3's ``P_G``.

    Parameters
    ----------
    arr_spot : NDArray[np.float64]
        Spot price.
    arr_strike : NDArray[np.float64]
        Exercise price.
    rate : NDArray[np.float64]
        Interest rate.
    carry : NDArray[np.float64]
        Cost of carry.
    volatility : NDArray[np.float64]
        Volatility.
    float_years : float
        Years to maturity.
    float_sign : float
        ``1`` for a call, ``-1`` for a put.

    Returns
    -------
    NDArray[np.float64]
        The premium.
    """
    arr_strike = np.where(arr_strike == 0, _FLOAT_MINIMUM, arr_strike)
    arr_volatility = np.where(volatility <= 0, _FLOAT_MINIMUM, volatility)
    arr_deviation = arr_volatility * np.sqrt(float_years)
    arr_drift = np.log(arr_spot / arr_strike) + (rate - carry) * float_years
    arr_d1 = float_sign * (arr_drift / arr_deviation + arr_deviation / 2)
    arr_d2 = float_sign * (arr_drift / arr_deviation - arr_deviation / 2)
    return float_sign * (
        arr_spot * np.exp(-carry * float_years) * _normal_cdf(arr_d1)
        - arr_strike * np.exp(-rate * float_years) * _normal_cdf(arr_d2)
    )


@type_checker
def _american_call(
    arr_spot: NDArray[np.float64],
    *,
    arr_strike: NDArray[np.float64],
    rate: NDArray[np.float64],
    carry: NDArray[np.float64],
    volatility: NDArray[np.float64],
    float_years: float,
) -> NDArray[np.float64]:
    """Return B3's American premium: European without carry, else Bjerksund and Stensland.

    Parameters
    ----------
    arr_spot : NDArray[np.float64]
        Spot price; the strike, for a put.
    arr_strike : NDArray[np.float64]
        Exercise price; the spot price, for a put.
    rate : NDArray[np.float64]
        Interest rate; the carry, for a put.
    carry : NDArray[np.float64]
        Cost of carry; the rate, for a put.
    volatility : NDArray[np.float64]
        Volatility.
    float_years : float
        Years to maturity.

    Returns
    -------
    NDArray[np.float64]
        The premium.

    Raises
    ------
    UncoveredPositionError
        If the approximation leaves the bounds of an American call.
    """
    arr_spot = np.where(arr_spot == 0, _FLOAT_MINIMUM, arr_spot)
    arr_strike = np.where(arr_strike == 0, _FLOAT_MINIMUM, arr_strike)
    arr_volatility = np.where(volatility <= 0, _FLOAT_MINIMUM, volatility)
    arr_european = _garman(
        arr_spot,
        arr_strike=arr_strike,
        rate=rate,
        carry=carry,
        volatility=volatility,
        float_years=float_years,
        float_sign=1.0,
    )
    with np.errstate(divide="ignore", invalid="ignore", over="ignore", under="ignore"):
        arr_early = _bjerksund_stensland(
            arr_spot,
            arr_strike=arr_strike,
            rate=rate,
            carry=np.where(carry > 0, carry, 1.0),
            volatility=arr_volatility,
            float_years=float_years,
        )
    arr_premium = np.where(carry > 0, arr_early, arr_european)
    arr_slack = _FLOAT_TOLERANCE * np.maximum(arr_spot, arr_strike)
    arr_floor = np.maximum(arr_european, np.where(carry > 0, arr_spot - arr_strike, 0.0))
    arr_is_bounded = (
        (arr_premium >= arr_floor - arr_slack)
        & (arr_premium >= -_FLOAT_NOISE * arr_strike)
        & ((carry <= 0) | (arr_premium <= arr_spot + arr_slack))
    )
    if not bool(arr_is_bounded.all()):
        raise UncoveredPositionError(
            "the American option approximation has no reliable value for these terms"
        )
    return np.maximum(arr_premium, 0.0)


@dataclass(frozen=True, kw_only=True, eq=False)
class _Boundary(metaclass=TypeChecker):
    """Terms and trigger prices of the American formula.

    Attributes
    ----------
    spot : NDArray[np.float64]
        Spot price.
    strike : NDArray[np.float64]
        Exercise price.
    rate : NDArray[np.float64]
        Interest rate.
    growth : NDArray[np.float64]
        Rate less cost of carry.
    volatility : NDArray[np.float64]
        Volatility.
    years : float
        Years to maturity, ``T``.
    first_years : float
        ``t1``.
    low : NDArray[np.float64]
        Trigger price ``I1``.
    high : NDArray[np.float64]
        Trigger price ``I2``.
    """

    spot: NDArray[np.float64]
    strike: NDArray[np.float64]
    rate: NDArray[np.float64]
    growth: NDArray[np.float64]
    volatility: NDArray[np.float64]
    years: float
    first_years: float
    low: NDArray[np.float64]
    high: NDArray[np.float64]


@type_checker
def _bjerksund_stensland(
    arr_spot: NDArray[np.float64],
    *,
    arr_strike: NDArray[np.float64],
    rate: NDArray[np.float64],
    carry: NDArray[np.float64],
    volatility: NDArray[np.float64],
    float_years: float,
) -> NDArray[np.float64]:
    """Return B3's ``Haug`` formula, for a positive cost of carry.

    Parameters
    ----------
    arr_spot : NDArray[np.float64]
        Spot price.
    arr_strike : NDArray[np.float64]
        Exercise price.
    rate : NDArray[np.float64]
        Interest rate.
    carry : NDArray[np.float64]
        Cost of carry, positive.
    volatility : NDArray[np.float64]
        Volatility, positive.
    float_years : float
        Years to maturity.

    Returns
    -------
    NDArray[np.float64]
        The premium.
    """
    float_first = 0.5 * (np.sqrt(5) - 1) * float_years
    arr_half = 0.5 - (rate - carry) / volatility**2
    arr_beta = arr_half + np.sqrt(arr_half**2 + 2 * rate / volatility**2)
    arr_far = arr_beta / (arr_beta - 1) * arr_strike
    arr_near = np.maximum(arr_strike, arr_strike * rate / carry)
    arr_low, arr_high = (
        _trigger_price(
            float_time,
            arr_near=arr_near,
            arr_far=arr_far,
            arr_strike=arr_strike,
            growth=rate - carry,
            volatility=volatility,
        )
        for float_time in (float_first, float_years)
    )
    cls_bounds = _Boundary(
        spot=arr_spot,
        strike=arr_strike,
        rate=rate,
        growth=rate - carry,
        volatility=volatility,
        years=float_years,
        first_years=float(float_first),
        low=arr_low,
        high=arr_high,
    )
    arr_value = _american_value(cls_bounds, arr_beta=arr_beta)
    return np.where(arr_spot >= arr_high, arr_spot - arr_strike, arr_value)


@type_checker
def _trigger_price(
    float_time: float,
    *,
    arr_near: NDArray[np.float64],
    arr_far: NDArray[np.float64],
    arr_strike: NDArray[np.float64],
    growth: NDArray[np.float64],
    volatility: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Return a trigger price, B3's ``I1`` or ``I2``.

    Parameters
    ----------
    float_time : float
        ``t1`` or ``T``.
    arr_near : NDArray[np.float64]
        ``B0``.
    arr_far : NDArray[np.float64]
        ``B`` at infinity.
    arr_strike : NDArray[np.float64]
        Exercise price.
    growth : NDArray[np.float64]
        Rate less cost of carry.
    volatility : NDArray[np.float64]
        Volatility.

    Returns
    -------
    NDArray[np.float64]
        The price.
    """
    arr_h = (
        -(growth * float_time + 2 * volatility * np.sqrt(float_time))
        * arr_strike**2
        / ((arr_far - arr_near) * arr_near)
    )
    return arr_near + (arr_far - arr_near) * (1 - np.exp(arr_h))


@type_checker
def _american_value(
    cls_bounds: _Boundary, *, arr_beta: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Return the sum of B3's formula below the upper trigger price.

    Parameters
    ----------
    cls_bounds : _Boundary
        Terms and trigger prices of the American formula.
    arr_beta : NDArray[np.float64]
        Exponent ``beta``.

    Returns
    -------
    NDArray[np.float64]
        The premium.
    """
    arr_one, arr_zero = np.asarray(1.0), np.asarray(0.0)
    arr_low, arr_high, arr_strike = cls_bounds.low, cls_bounds.high, cls_bounds.strike
    arr_alpha_low = (arr_low - arr_strike) * arr_low ** (-arr_beta)
    arr_alpha_high = (arr_high - arr_strike) * arr_high ** (-arr_beta)
    return (
        arr_alpha_high * cls_bounds.spot ** _cap(arr_beta, arr_base=cls_bounds.spot)
        - arr_alpha_high * _phi(cls_bounds, gamma=arr_beta, level=arr_high)
        + _phi(cls_bounds, gamma=arr_one, level=arr_high)
        - _phi(cls_bounds, gamma=arr_one, level=arr_low)
        - arr_strike * _phi(cls_bounds, gamma=arr_zero, level=arr_high)
        + arr_strike * _phi(cls_bounds, gamma=arr_zero, level=arr_low)
        + arr_alpha_low * _phi(cls_bounds, gamma=arr_beta, level=arr_low)
        - arr_alpha_low * _psi(cls_bounds, gamma=arr_beta, level=arr_low)
        + _psi(cls_bounds, gamma=arr_one, level=arr_low)
        - _psi(cls_bounds, gamma=arr_one, level=arr_strike)
        - arr_strike * _psi(cls_bounds, gamma=arr_zero, level=arr_low)
        + arr_strike * _psi(cls_bounds, gamma=arr_zero, level=arr_strike)
    )


@type_checker
def _lambda_kappa(
    cls_bounds: _Boundary, *, gamma: NDArray[np.float64]
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Return B3's ``lambda`` and ``k`` of one power of the spot price.

    Parameters
    ----------
    cls_bounds : _Boundary
        Terms and trigger prices of the American formula.
    gamma : NDArray[np.float64]
        Power.

    Returns
    -------
    tuple[NDArray[np.float64], NDArray[np.float64]]
        ``lambda`` and ``k``.
    """
    arr_variance = cls_bounds.volatility**2
    arr_lambda = (
        -cls_bounds.rate + gamma * cls_bounds.growth + 0.5 * gamma * (gamma - 1) * arr_variance
    )
    return arr_lambda, 2 * cls_bounds.growth / arr_variance + (2 * gamma - 1)


@type_checker
def _moneyness(
    cls_bounds: _Boundary,
    *,
    ratio: NDArray[np.float64],
    gamma: NDArray[np.float64],
    years: float,
    drift_sign: float = 1.0,
) -> NDArray[np.float64]:
    """Return the standardised log of a price ratio, B3's ``d``, ``e`` and ``f``.

    Parameters
    ----------
    cls_bounds : _Boundary
        Terms and trigger prices of the American formula.
    ratio : NDArray[np.float64]
        Price ratio.
    gamma : NDArray[np.float64]
        Power.
    years : float
        ``t1`` or ``T``.
    drift_sign : float
        ``-1`` in ``e3`` and ``e4``, which subtract the drift.

    Returns
    -------
    NDArray[np.float64]
        The point of the normal distribution.
    """
    arr_drift = (cls_bounds.growth + (gamma - 0.5) * cls_bounds.volatility**2) * years
    return (np.log(ratio) + drift_sign * arr_drift) / (cls_bounds.volatility * np.sqrt(years))


@type_checker
def _capped_power(
    arr_base: NDArray[np.float64], *, exponent: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Return a power with B3's limit on the exponent.

    Parameters
    ----------
    arr_base : NDArray[np.float64]
        Base.
    exponent : NDArray[np.float64]
        Exponent.

    Returns
    -------
    NDArray[np.float64]
        The power.
    """
    return arr_base ** _cap(exponent, arr_base=arr_base)


@type_checker
def _phi(
    cls_bounds: _Boundary, *, gamma: NDArray[np.float64], level: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Return B3's ``phi``.

    Parameters
    ----------
    cls_bounds : _Boundary
        Terms and trigger prices of the American formula.
    gamma : NDArray[np.float64]
        Power.
    level : NDArray[np.float64]
        ``H``.

    Returns
    -------
    NDArray[np.float64]
        The value.
    """
    arr_lambda, arr_kappa = _lambda_kappa(cls_bounds, gamma=gamma)
    arr_first, arr_second = (
        _moneyness(cls_bounds, ratio=arr_ratio, gamma=gamma, years=cls_bounds.first_years)
        for arr_ratio in (
            cls_bounds.spot / level,
            cls_bounds.high**2 / (cls_bounds.spot * level),
        )
    )
    return (
        np.exp(arr_lambda * cls_bounds.first_years)
        * _capped_power(cls_bounds.spot, exponent=gamma)
        * (
            _normal_cdf(-arr_first)
            - _capped_power(cls_bounds.high / cls_bounds.spot, exponent=arr_kappa)
            * _normal_cdf(-arr_second)
        )
    )


@type_checker
def _psi(
    cls_bounds: _Boundary, *, gamma: NDArray[np.float64], level: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Return B3's ``psi``.

    Parameters
    ----------
    cls_bounds : _Boundary
        Terms and trigger prices of the American formula.
    gamma : NDArray[np.float64]
        Power.
    level : NDArray[np.float64]
        ``H``.

    Returns
    -------
    NDArray[np.float64]
        The value.
    """
    arr_lambda, arr_kappa = _lambda_kappa(cls_bounds, gamma=gamma)
    arr_spot, arr_low, arr_high = cls_bounds.spot, cls_bounds.low, cls_bounds.high
    arr_direct, arr_mirror = arr_spot / arr_low, arr_high**2 / (arr_spot * arr_low)
    list_e = [
        _moneyness(
            cls_bounds,
            ratio=arr_ratio,
            gamma=gamma,
            years=cls_bounds.first_years,
            drift_sign=float_sign,
        )
        for arr_ratio, float_sign in (
            (arr_direct, 1.0),
            (arr_mirror, 1.0),
            (arr_direct, -1.0),
            (arr_mirror, -1.0),
        )
    ]
    list_f = [
        _moneyness(cls_bounds, ratio=arr_ratio, gamma=gamma, years=cls_bounds.years)
        for arr_ratio in (
            arr_spot / level,
            arr_high**2 / (arr_spot * level),
            arr_low**2 / (arr_spot * level),
            arr_spot * arr_low**2 / (level * arr_high**2),
        )
    ]
    float_rho = float(np.sqrt(cls_bounds.first_years / cls_bounds.years))
    list_weights = [
        np.asarray(1.0),
        -_capped_power(arr_high / arr_spot, exponent=arr_kappa),
        -_capped_power(arr_low / arr_spot, exponent=arr_kappa),
        _capped_power(arr_low / arr_high, exponent=arr_kappa),
    ]
    arr_sum = sum(
        arr_weight * _bivariate_cdf(-arr_e, arr_b=-arr_f, float_rho=float_sign * float_rho)
        for arr_weight, arr_e, arr_f, float_sign in zip(
            list_weights, list_e, list_f, (1.0, 1.0, -1.0, -1.0), strict=True
        )
    )
    return (
        np.exp(arr_lambda * cls_bounds.years) * _capped_power(arr_spot, exponent=gamma) * arr_sum
    )


@type_checker
def _cap(
    arr_exponent: NDArray[np.float64], *, arr_base: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Limit an exponent so that the power stays representable, B3's ``lim`` values.

    Parameters
    ----------
    arr_exponent : NDArray[np.float64]
        Exponent.
    arr_base : NDArray[np.float64]
        Base of the power; the limit applies only above one.

    Returns
    -------
    NDArray[np.float64]
        The exponent, limited.
    """
    arr_log = np.where(arr_base > 1, np.log(arr_base), 1.0)
    return np.where(
        arr_base > 1, np.minimum(arr_exponent, _FLOAT_EXPONENT_LIMIT / arr_log), arr_exponent
    )


@type_checker
def _normal_cdf(arr_x: NDArray[np.float64]) -> NDArray[np.float64]:
    """Return the standard normal distribution with the algorithm B3 prints.

    Parameters
    ----------
    arr_x : NDArray[np.float64]
        Points.

    Returns
    -------
    NDArray[np.float64]
        Probability of a value up to each point.
    """
    arr_y = np.minimum(np.abs(arr_x), 38.0)
    arr_exp = np.exp(-(arr_y**2) / 2)
    arr_fraction = arr_y + 1 / (arr_y + 2 / (arr_y + 3 / (arr_y + 4 / (arr_y + 0.65))))
    arr_tail = np.where(
        arr_y < _FLOAT_Z,
        arr_exp * np.polyval(_TUPLE_A, arr_y) / np.polyval(_TUPLE_B, arr_y),
        arr_exp / (arr_fraction * _FLOAT_C1),
    )
    arr_tail = np.where(arr_y > _FLOAT_CUTOFF, 0.0, arr_tail)
    return np.where(arr_x > 0, 1 - arr_tail, arr_tail)


@type_checker
def _bivariate_cdf(
    arr_a: NDArray[np.float64], *, arr_b: NDArray[np.float64], float_rho: float
) -> NDArray[np.float64]:
    """Return the bivariate normal distribution, B3's ``CBND`` for a correlation below 0.925.

    Parameters
    ----------
    arr_a : NDArray[np.float64]
        First point.
    arr_b : NDArray[np.float64]
        Second point.
    float_rho : float
        Correlation; the American formula only uses about 0.786, in both signs.

    Returns
    -------
    NDArray[np.float64]
        Probability that both variables are up to their points.
    """
    arr_a, arr_b = np.broadcast_arrays(arr_a, arr_b)
    float_arc = float(np.arcsin(float_rho))
    arr_sine = np.sin(float_arc * (_ARR_NODES + 1) / 2)
    arr_product = (arr_a * arr_b)[..., None]
    arr_square = ((arr_a**2 + arr_b**2) / 2)[..., None]
    arr_integral = np.exp((arr_sine * arr_product - arr_square) / (1 - arr_sine**2)) @ _ARR_WEIGHTS
    return arr_integral * float_arc / (4 * np.pi) + _normal_cdf(arr_a) * _normal_cdf(arr_b)


@dataclass(frozen=True, kw_only=True)
class OptionLeg(metaclass=TypeChecker):
    """One option position, for the minimum margin.

    Attributes
    ----------
    strike : float
        Exercise price.
    is_call : bool
        A call or a put.
    quantity : int
        Contracts; negative for a short (writer) position.
    multiplier : float
        Contract multiplier.
    scenario_premium : float
        Premium of one contract in the worst scenario, ``P_cen``.
    market_premium : float
        Premium of one contract at today's prices, ``P_p``.
    """

    strike: float
    is_call: bool
    quantity: int
    multiplier: float
    scenario_premium: float
    market_premium: float


@dataclass(frozen=True, kw_only=True)
class Underlying(metaclass=TypeChecker):
    """What the minimum margin needs about one underlying.

    Attributes
    ----------
    price : float
        Market price today, ``S``.
    neutral_price : float
        Price in CORE's neutral scenario.
    envelope_down : float
        Smallest return of the envelope scenarios, such as ``-0.15``.
    envelope_up : float
        Largest return of the envelope scenarios, such as ``0.15``.
    minimum_delta : float
        B3's minimum delta parameter.
    """

    price: float
    neutral_price: float
    envelope_down: float
    envelope_up: float
    minimum_delta: float


@type_checker
def minimum_margin_values(
    legs: Sequence[OptionLeg], *, cls_underlying: Underlying
) -> dict[bool, float]:
    """Return the value of the short options of each set the minimum margin applies to.

    Parameters
    ----------
    legs : Sequence[OptionLeg]
        Every option position on one underlying with one maturity.
    cls_underlying : Underlying
        The underlying.

    Returns
    -------
    dict[bool, float]
        By ``is_call``: B3's ``M*`` in reais, negative when it is a payment. It takes the place of
        the value of the short positions of that set. A set the rule disregards is not there.

    Raises
    ------
    UncoveredPositionError
        If the document does not say which short positions a long one covers.
    """
    _check_minimum_inputs(legs, cls_underlying=cls_underlying)
    float_low = cls_underlying.price * (1 + cls_underlying.envelope_down)
    float_high = cls_underlying.price * (1 + cls_underlying.envelope_up)
    float_payoff, is_beyond = _worst_payoff(
        legs, cls_underlying=cls_underlying, tuple_limits=(float_low, float_high)
    )
    if not (float_payoff < 0 and is_beyond):
        return {}
    dict_values = {
        is_call: _set_value(
            [cls_leg for cls_leg in legs if cls_leg.is_call == is_call],
            cls_underlying=cls_underlying,
            float_limit=float_limit,
            float_payoff=float_payoff,
        )
        for is_call, float_limit in ((True, float_high), (False, float_low))
    }
    return {
        is_call: float_value
        for is_call, float_value in dict_values.items()
        if float_value is not None
    }


@type_checker
def _set_value(
    legs: Sequence[OptionLeg],
    *,
    cls_underlying: Underlying,
    float_limit: float,
    float_payoff: float,
) -> float | None:
    """Return ``M*`` of the calls or of the puts.

    The document does not say which short positions a long one covers. The margin is linear in
    what is covered, so the two extreme choices bound every other one.

    Parameters
    ----------
    legs : Sequence[OptionLeg]
        Calls only, or puts only.
    cls_underlying : Underlying
        The underlying.
    float_limit : float
        Limit strike of the set.
    float_payoff : float
        Worst payoff, ``Pay_min``.

    Returns
    -------
    float | None
        Reais, or ``None`` when the rule disregards the set.

    Raises
    ------
    UncoveredPositionError
        If the choice of covered short positions changes the result, or long and short
        positions of different multipliers meet in the set.
    """
    _require_one_size(legs)
    if not _is_net_short(legs, float_limit=float_limit):
        return None
    float_return = cls_underlying.envelope_up if legs[0].is_call else cls_underlying.envelope_down
    float_floor = cls_underlying.price * cls_underlying.minimum_delta * abs(float_return)
    list_values = [
        max(
            _value_covering(
                legs,
                float_limit=float_limit,
                float_floor=float_floor,
                float_preference=float_preference,
            ),
            float(float_payoff),
        )
        for float_preference in (1.0, -1.0)
    ]
    _require_one_result(list_values)
    return list_values[0]


@type_checker
def _require_one_size(legs: Sequence[OptionLeg]) -> None:
    """Raise when contracts of different multipliers would cover each other.

    Parameters
    ----------
    legs : Sequence[OptionLeg]
        Calls only, or puts only.

    Raises
    ------
    UncoveredPositionError
        If the set has long and short positions and more than one multiplier.
    """
    has_both = len({cls_leg.quantity > 0 for cls_leg in legs}) > 1
    if has_both and len({cls_leg.multiplier for cls_leg in legs}) > 1:
        raise UncoveredPositionError(
            "minimum margin: contracts of different multipliers cannot cover each other"
        )


@type_checker
def _require_one_result(list_values: list[float]) -> None:
    """Raise when the choice of covered short positions changes the margin.

    Parameters
    ----------
    list_values : list[float]
        ``M*`` of the two extreme choices.

    Raises
    ------
    UncoveredPositionError
        If they differ.
    """
    if not np.isclose(list_values[0], list_values[1], rtol=1e-12, atol=1e-9):
        raise UncoveredPositionError(
            "minimum margin: which short options a long one covers is not stated"
        )


@type_checker
def _is_net_short(legs: Sequence[OptionLeg], *, float_limit: float) -> bool:
    """Return whether the minimum margin applies to the calls or to the puts, steps 2 and 4.

    How many contracts are covered does not depend on which ones are chosen.

    Parameters
    ----------
    legs : Sequence[OptionLeg]
        Calls only, or puts only, of one underlying and maturity.
    float_limit : float
        Limit strike of the set.

    Returns
    -------
    bool
        Whether a short is beyond the limit and more is left short than long.
    """
    dict_used = _covered_contracts(
        legs, float_limit=float_limit, float_floor=0.0, float_preference=1.0
    )
    is_beyond = any(
        cls_leg.quantity < 0 and _distance_beyond(cls_leg, strike=float_limit) > 0
        for cls_leg in legs
    )
    int_left = sum(int_quantity for _, int_quantity in _shorts_left(legs, dict_used=dict_used))
    return is_beyond and int_left > _long_within(legs, float_limit=float_limit)


@type_checker
def _shorts_left(
    legs: Sequence[OptionLeg], *, dict_used: dict[int, int]
) -> list[tuple[OptionLeg, int]]:
    """Return each short position and the contracts left in it after step 4.c.

    Parameters
    ----------
    legs : Sequence[OptionLeg]
        Calls only, or puts only.
    dict_used : dict[int, int]
        Contracts removed, by the index of the position.

    Returns
    -------
    list[tuple[OptionLeg, int]]
        Positions and positive quantities.
    """
    return [
        (cls_leg, int(-cls_leg.quantity - dict_used.get(int_index, 0)))
        for int_index, cls_leg in enumerate(legs)
        if cls_leg.quantity < 0
    ]


@type_checker
def _long_within(legs: Sequence[OptionLeg], *, float_limit: float) -> int:
    """Return the long contracts that are not beyond the limit, what step 4.b keeps.

    Parameters
    ----------
    legs : Sequence[OptionLeg]
        Calls only, or puts only.
    float_limit : float
        Limit strike of the set.

    Returns
    -------
    int
        Contracts.
    """
    return int(
        sum(
            cls_leg.quantity
            for cls_leg in legs
            if cls_leg.quantity > 0 and _distance_beyond(cls_leg, strike=float_limit) <= 0
        )
    )


@type_checker
def _check_minimum_inputs(legs: Sequence[OptionLeg], *, cls_underlying: Underlying) -> None:
    """Refuse an input that would turn the minimum margin off with no error.

    Parameters
    ----------
    legs : Sequence[OptionLeg]
        The positions.
    cls_underlying : Underlying
        The underlying.
    """
    require(
        0 < cls_underlying.price < np.inf and 0 < cls_underlying.neutral_price < np.inf,
        message="underlying prices must be positive",
    )
    require(
        -1 < cls_underlying.envelope_down <= 0 <= cls_underlying.envelope_up < np.inf,
        message="envelope returns must be on both sides of zero",
    )
    require(0 <= cls_underlying.minimum_delta <= 1, message="minimum delta must be from 0 to 1")
    for cls_leg in legs:
        require(0 <= cls_leg.strike < np.inf, message="strike cannot be negative")
        require(cls_leg.quantity != 0, message="quantity cannot be zero")
        require(0 < cls_leg.multiplier < np.inf, message="multiplier must be positive")
        require(
            0 <= cls_leg.scenario_premium < np.inf and 0 <= cls_leg.market_premium < np.inf,
            message="premiums cannot be negative",
        )


@type_checker
def _worst_payoff(
    legs: Sequence[OptionLeg], *, cls_underlying: Underlying, tuple_limits: tuple[float, float]
) -> tuple[float, bool]:
    """Return the worst payoff at maturity, and whether a price beyond a limit gives it.

    Parameters
    ----------
    legs : Sequence[OptionLeg]
        The positions.
    cls_underlying : Underlying
        The underlying.
    tuple_limits : tuple[float, float]
        Lower and upper limit strikes.

    Returns
    -------
    tuple[float, bool]
        Reais, negative for a loss, and the check of the price.
    """
    if not legs:
        return 0.0, False
    list_strikes = [float(cls_leg.strike) for cls_leg in legs]
    arr_prices = np.array(
        [
            min(list_strikes) * (1 + cls_underlying.envelope_down),
            *list_strikes,
            cls_underlying.neutral_price,
            max(list_strikes) * (1 + cls_underlying.envelope_up),
        ]
    )
    arr_payoff = np.sum(
        [
            cls_leg.quantity
            * cls_leg.multiplier
            * np.maximum((1 if cls_leg.is_call else -1) * (arr_prices - cls_leg.strike), 0.0)
            for cls_leg in legs
        ],
        axis=0,
    )
    float_worst = float(arr_payoff.min())
    arr_worst_prices = arr_prices[np.isclose(arr_payoff, float_worst, rtol=1e-12, atol=1e-9)]
    float_low, float_high = tuple_limits
    is_beyond = bool(((arr_worst_prices < float_low) | (arr_worst_prices > float_high)).any())
    return float_worst, is_beyond


@type_checker
def _distance_beyond(cls_leg: OptionLeg, *, strike: float) -> float:
    """Return how far out of the money a strike is from another: up for a call, down for a put.

    Parameters
    ----------
    cls_leg : OptionLeg
        The position.
    strike : float
        The reference.

    Returns
    -------
    float
        Positive when the position is farther out.
    """
    return float((1 if cls_leg.is_call else -1) * (cls_leg.strike - strike))


@type_checker
def _value_covering(
    legs: Sequence[OptionLeg],
    *,
    float_limit: float,
    float_floor: float,
    float_preference: float,
) -> float:
    """Return the value of the shorts of a set for one choice of covered contracts.

    The covered contracts keep the scenario premium. The net short share, ``P``, is that of what
    is left, and applies to what is left of each short position.

    Parameters
    ----------
    legs : Sequence[OptionLeg]
        Calls only, or puts only, of one underlying and maturity, net short.
    float_limit : float
        Limit strike of the set.
    float_floor : float
        ``S × delta × |envelope|``, per unit of the underlying.
    float_preference : float
        ``1`` covers first the shorts the rule raises most, ``-1`` those it raises least.

    Returns
    -------
    float
        Reais, negative.
    """
    dict_used = _covered_contracts(
        legs,
        float_limit=float_limit,
        float_floor=float_floor,
        float_preference=float_preference,
    )
    list_left = _shorts_left(legs, dict_used=dict_used)
    int_left = sum(int_quantity for _, int_quantity in list_left)
    float_share = (int_left - _long_within(legs, float_limit=float_limit)) / int_left
    return float(
        sum(
            _short_value(cls_leg, float_net=int_quantity * float_share, float_floor=float_floor)
            for cls_leg, int_quantity in list_left
        )
    )


@type_checker
def _covered_contracts(
    legs: Sequence[OptionLeg],
    *,
    float_limit: float,
    float_floor: float,
    float_preference: float,
) -> dict[int, int]:
    """Return the short contracts the disregarded long ones remove, step 4.c.

    The farthest long one reaches the fewest shorts, so it chooses first and as many contracts
    as possible are removed.

    Parameters
    ----------
    legs : Sequence[OptionLeg]
        Calls only, or puts only, of one underlying and maturity.
    float_limit : float
        Limit strike of the set.
    float_floor : float
        ``S × delta × |envelope|``, per unit of the underlying.
    float_preference : float
        ``1`` covers first the shorts the rule raises most, ``-1`` those it raises least.

    Returns
    -------
    dict[int, int]
        Contracts removed, by the index of the position.
    """
    list_far = [
        cls_leg
        for cls_leg in legs
        if cls_leg.quantity > 0 and _distance_beyond(cls_leg, strike=float_limit) > 0
    ]
    dict_used: dict[int, int] = {}
    for cls_long in sorted(list_far, key=lambda cls_leg: -_distance_beyond(cls_leg, strike=0.0)):
        list_beyond = [
            (int_index, cls_leg)
            for int_index, cls_leg in enumerate(legs)
            if cls_leg.quantity < 0 and _distance_beyond(cls_leg, strike=cls_long.strike) > 0
        ]
        list_beyond.sort(
            key=lambda tuple_short: (
                -float_preference * _raise_per_contract(tuple_short[1], float_floor=float_floor)
            )
        )
        _take(dict_used, list_beyond=list_beyond, int_taken=cls_long.quantity)
    return dict_used


@type_checker
def _raise_per_contract(cls_leg: OptionLeg, *, float_floor: float) -> float:
    """Return how much the minimum premium adds to one short contract.

    Parameters
    ----------
    cls_leg : OptionLeg
        The position.
    float_floor : float
        ``S × delta × |envelope|``, per unit of the underlying.

    Returns
    -------
    float
        Reais, zero when the scenario premium is already above the minimum.
    """
    float_minimum = float_floor * cls_leg.multiplier + cls_leg.market_premium
    return float(max(float_minimum - cls_leg.scenario_premium, 0.0))


@type_checker
def _take(
    dict_used: dict[int, int], *, list_beyond: list[tuple[int, OptionLeg]], int_taken: int
) -> None:
    """Mark short contracts as removed.

    Parameters
    ----------
    dict_used : dict[int, int]
        Contracts already removed, by position.
    list_beyond : list[tuple[int, OptionLeg]]
        Short positions a long one reaches.
    int_taken : int
        Contracts to remove.
    """
    for int_index, cls_leg in list_beyond:
        int_now = min(int_taken, -cls_leg.quantity - dict_used.get(int_index, 0))
        dict_used[int_index] = dict_used.get(int_index, 0) + int_now
        int_taken -= int_now


@type_checker
def _short_value(cls_leg: OptionLeg, *, float_net: float, float_floor: float) -> float:
    """Return the value of one short position with the minimum premium.

    Parameters
    ----------
    cls_leg : OptionLeg
        The position.
    float_net : float
        Its net short contracts, positive.
    float_floor : float
        ``S × delta × |envelope|``, per unit of the underlying.

    Returns
    -------
    float
        Reais, negative.
    """
    float_minimum = float_floor * cls_leg.multiplier + cls_leg.market_premium
    return float(
        min(
            cls_leg.quantity * cls_leg.scenario_premium,
            (cls_leg.quantity + float_net) * cls_leg.scenario_premium - float_net * float_minimum,
        )
    )
