"""Which quantities the optimised closeout leaves open on each day, as an **estimate**.

B3's manual leaves rules of this strategy open, and a prototype of this reading did not match B3's
simulator in every portfolio, see ``docs/decisions.md``. Nothing in the package calls this module:
a margin that needs it is still refused.

One principal risk factor (PFR) is handled per call.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.4.2.7,
   p. 317-332.
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=317

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from math import copysign, floor, inf

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.utils.typing import TypeChecker, type_checker
from purecore_b3._internal.validation import require


@dataclass(frozen=True, kw_only=True)
class Instrument(metaclass=TypeChecker):
    """An instrument exposed to the PFR.

    Attributes
    ----------
    unit_exposure : float
        Exposure of one contract to the PFR, B3's ``ExpUnit``. Not zero.
    days_to_maturity : int
        The contract is gone at the start of the day after this one.
    daily_limits : Sequence[int]
        Most contracts closed or used to immunise on each day, D+1 to D+T: zero before the first
        day of closeout, and with the liquidity transition already applied. ``T`` entries.
    """

    unit_exposure: float
    days_to_maturity: int
    daily_limits: Sequence[int]


@dataclass(frozen=True, kw_only=True)
class Structured(metaclass=TypeChecker):
    """A structured operation, such as an FRC.

    Attributes
    ----------
    long_leg : str
        Instrument whose position the operation closes.
    short_legs : Sequence[str]
        The short leg on each day, D+1 to D+T.
    daily_limits : Sequence[int]
        Most operations on each day, D+1 to D+T.
    """

    long_leg: str
    short_legs: Sequence[str]
    daily_limits: Sequence[int]


@dataclass(frozen=True, kw_only=True)
class Rolling(metaclass=TypeChecker):
    """A structured rolling operation, such as the DR1.

    Attributes
    ----------
    short_leg : str
        The maturity rolled out of.
    long_leg : str
        The maturity rolled into.
    day : int
        The only day, D+t, on which it is traded, before the last day of the horizon.
    limit : int
        Most operations on that day.
    """

    short_leg: str
    long_leg: str
    day: int
    limit: int


@type_checker
def estimate_open_quantities(
    quantities: Mapping[str, int],
    *,
    instruments: Mapping[str, Instrument],
    immunisation: Sequence[str | None],
    structured: Sequence[Structured] = (),
    rolling: Sequence[Rolling] = (),
) -> dict[str, NDArray[np.float64]]:
    """Return the contracts open at the start of each day under the optimised closeout.

    The quantities closed or traded on a day are the difference to the next day. What is still
    open on D+T is closed on D+T.

    Parameters
    ----------
    quantities : Mapping[str, int]
        Signed contracts of the portfolio's positions in this PFR.
    instruments : Mapping[str, Instrument]
        Every instrument of the positions and of the operations.
    immunisation : Sequence[str | None]
        The immunisation instrument on each day, D+1 to D+T; ``None`` when there is none. Its
        length is the horizon ``T``.
    structured : Sequence[Structured]
        The structured operations.
    rolling : Sequence[Rolling]
        The rolling operations.

    Returns
    -------
    dict[str, NDArray[np.float64]]
        For each instrument, the signed contracts open for D+1 to D+T.

    Raises
    ------
    ValueError
        If a series does not have ``T`` entries, a unit exposure is zero or not finite, a limit
        is negative, a position has no instrument or has already matured, an operation names
        an unknown instrument or trades a matured one, the horizon is empty, or a rolling day is
        not before the last day of the horizon.
    """
    int_horizon = len(immunisation)
    _check_inputs(
        quantities,
        instruments=instruments,
        int_horizon=int_horizon,
        structured=structured,
        rolling=rolling,
    )
    _check_names(immunisation, instruments=instruments, structured=structured, rolling=rolling)
    dict_held = {str_name: quantities.get(str_name, 0) for str_name in instruments}
    dict_held.update(quantities)
    list_days = [_expire(dict_held, int_day=1, instruments=instruments)]
    for int_day in range(1, int_horizon):
        dict_traded = _trade_day(
            list_days[-1],
            int_day=int_day,
            instruments=instruments,
            str_immunisation=immunisation[int_day - 1],
            structured=structured,
            rolling=rolling,
        )
        list_days.append(_expire(dict_traded, int_day=int_day + 1, instruments=instruments))
    return {
        str_name: np.array([dict_day[str_name] for dict_day in list_days], dtype=np.float64)
        for str_name in instruments
    }


@type_checker
def _check_inputs(
    quantities: Mapping[str, int],
    *,
    instruments: Mapping[str, Instrument],
    int_horizon: int,
    structured: Sequence[Structured],
    rolling: Sequence[Rolling],
) -> None:
    """Refuse inputs that would change or drop quantities without a warning.

    Parameters
    ----------
    quantities : Mapping[str, int]
        Signed contracts of the positions.
    instruments : Mapping[str, Instrument]
        The instruments.
    int_horizon : int
        Last day of the closeout.
    structured : Sequence[Structured]
        The structured operations.
    rolling : Sequence[Rolling]
        The rolling operations.
    """
    require(int_horizon > 0, message="the horizon needs at least one day")
    require(
        all(0 < cls_item.day < int_horizon for cls_item in rolling),
        message="every rolling day must be before the last day of the horizon",
    )
    list_series = [cls_item.daily_limits for cls_item in instruments.values()]
    list_series += [cls_item.daily_limits for cls_item in structured]
    list_names = [cls_item.short_legs for cls_item in structured]
    require(
        all(len(seq_series) == int_horizon for seq_series in list_series)
        and all(len(seq_names) == int_horizon for seq_names in list_names),
        message="every daily series needs one entry per day of the horizon",
    )
    require(
        all(0 < abs(cls_item.unit_exposure) < inf for cls_item in instruments.values()),
        message="unit_exposure must be finite and not zero",
    )
    list_limits = [int_limit for seq_series in list_series for int_limit in seq_series]
    list_limits += [cls_item.limit for cls_item in rolling]
    require(all(int_limit >= 0 for int_limit in list_limits), message="a limit cannot be negative")
    require(
        all(
            str_name in instruments and instruments[str_name].days_to_maturity > 0
            for str_name in quantities
        ),
        message="every position needs an instrument that has not matured",
    )


@type_checker
def _check_names(
    immunisation: Sequence[str | None],
    *,
    instruments: Mapping[str, Instrument],
    structured: Sequence[Structured],
    rolling: Sequence[Rolling],
) -> None:
    """Refuse an operation on an instrument that was not given.

    Parameters
    ----------
    immunisation : Sequence[str | None]
        The immunisation instrument of each day.
    instruments : Mapping[str, Instrument]
        The instruments.
    structured : Sequence[Structured]
        The structured operations.
    rolling : Sequence[Rolling]
        The rolling operations.
    """
    set_names = {str_name for str_name in immunisation if str_name is not None}
    set_names.update(cls_item.long_leg for cls_item in structured)
    set_names.update(str_name for cls_item in structured for str_name in cls_item.short_legs)
    set_names.update(cls_item.short_leg for cls_item in rolling)
    set_names.update(cls_item.long_leg for cls_item in rolling)
    require(
        set_names <= set(instruments),
        message=f"unknown instrument: {sorted(set_names - set(instruments))}",
    )


@type_checker
def _expire(
    dict_held: Mapping[str, int], *, int_day: int, instruments: Mapping[str, Instrument]
) -> dict[str, int]:
    """Return the contracts still alive at the start of a day.

    Parameters
    ----------
    dict_held : Mapping[str, int]
        Signed contracts.
    int_day : int
        The day, D+t.
    instruments : Mapping[str, Instrument]
        The instruments.

    Returns
    -------
    dict[str, int]
        Signed contracts, zero where the instrument has matured.
    """
    return {
        str_name: int_quantity if int_day <= instruments[str_name].days_to_maturity else 0
        for str_name, int_quantity in dict_held.items()
    }


@type_checker
def _require_live(
    int_traded: int, *, int_day: int, str_name: str, instruments: Mapping[str, Instrument]
) -> None:
    """Refuse a trade in a matured instrument, even one that a later trade undoes.

    Parameters
    ----------
    int_traded : int
        Contracts traded; zero is not a trade.
    int_day : int
        The day, D+t.
    str_name : str
        The instrument traded.
    instruments : Mapping[str, Instrument]
        The instruments.
    """
    require(
        not int_traded or int_day <= instruments[str_name].days_to_maturity,
        message=f"D+{int_day}: an operation trades a matured instrument ({str_name})",
    )


@type_checker
def _trade_day(
    dict_held: dict[str, int],
    *,
    int_day: int,
    instruments: Mapping[str, Instrument],
    str_immunisation: str | None,
    structured: Sequence[Structured],
    rolling: Sequence[Rolling],
) -> dict[str, int]:
    """Return the contracts held after the operations of one day, items (ii) to (xii).

    Parameters
    ----------
    dict_held : dict[str, int]
        Signed contracts at the start of the day.
    int_day : int
        The day, D+t.
    instruments : Mapping[str, Instrument]
        The instruments.
    str_immunisation : str | None
        The immunisation instrument of the day.
    structured : Sequence[Structured]
        The structured operations.
    rolling : Sequence[Rolling]
        The rolling operations.

    Returns
    -------
    dict[str, int]
        Signed contracts.
    """
    dict_left = {
        str_name: cls_item.daily_limits[int_day - 1] for str_name, cls_item in instruments.items()
    }
    bool_leaves_today = all(
        abs(int_quantity) <= dict_left[str_name] for str_name, int_quantity in dict_held.items()
    )
    if bool_leaves_today:
        return dict.fromkeys(dict_held, 0)
    dict_new = dict(dict_held)
    _close(
        dict_new,
        dict_left=dict_left,
        instruments=instruments,
        float_exposure=_exposure(dict_new, instruments=instruments),
    )
    _immunise(
        dict_new,
        int_day=int_day,
        str_name=str_immunisation,
        dict_left=dict_left,
        instruments=instruments,
    )
    _close_pairs(dict_new, dict_left=dict_left, instruments=instruments)
    _trade_structured(dict_new, int_day=int_day, instruments=instruments, structured=structured)
    _roll(dict_new, int_day=int_day, rolling=rolling, instruments=instruments)
    return dict_new


@type_checker
def _round(float_contracts: float) -> int:
    """Round to the nearest contract, halves away from zero.

    Parameters
    ----------
    float_contracts : float
        Signed contracts.

    Returns
    -------
    int
        Signed contracts.
    """
    return int(copysign(floor(abs(float_contracts) + 0.5), float_contracts))


@type_checker
def _exposure(dict_held: Mapping[str, int], *, instruments: Mapping[str, Instrument]) -> float:
    """Return the directional exposure to the PFR.

    Parameters
    ----------
    dict_held : Mapping[str, int]
        Signed contracts.
    instruments : Mapping[str, Instrument]
        The instruments.

    Returns
    -------
    float
        Long exposure plus short exposure.
    """
    return sum(
        (
            int_quantity * instruments[str_name].unit_exposure
            for str_name, int_quantity in dict_held.items()
        ),
        0.0,
    )


@type_checker
def _closing_order(
    dict_held: Mapping[str, int], *, instruments: Mapping[str, Instrument]
) -> list[str]:
    """Return the instruments held, the first to mature first, then by name.

    Parameters
    ----------
    dict_held : Mapping[str, int]
        Signed contracts.
    instruments : Mapping[str, Instrument]
        The instruments.

    Returns
    -------
    list[str]
        Names.
    """
    return sorted(
        (str_name for str_name, int_quantity in dict_held.items() if int_quantity),
        key=lambda str_name: (instruments[str_name].days_to_maturity, str_name),
    )


@type_checker
def _close(
    dict_held: dict[str, int],
    *,
    dict_left: dict[str, int],
    instruments: Mapping[str, Instrument],
    float_exposure: float,
    fn_round: Callable[[float], int] | None = None,
) -> None:
    """Close contracts whose exposure has the sign of an amount, up to that amount.

    Parameters
    ----------
    dict_held : dict[str, int]
        Signed contracts, changed in place.
    dict_left : dict[str, int]
        Limit still unused on the day, changed in place.
    instruments : Mapping[str, Instrument]
        The instruments.
    float_exposure : float
        Signed exposure to take out.
    fn_round : Callable[[float], int] | None
        How to turn the exposure into contracts; ``None`` rounds to the nearest.
    """
    fn_contracts = fn_round or _round
    float_remaining = float_exposure
    for str_name in _closing_order(dict_held, instruments=instruments):
        float_unit = instruments[str_name].unit_exposure
        float_signed_unit = copysign(float_unit, float_unit * dict_held[str_name])
        int_closed = min(
            abs(dict_held[str_name]),
            dict_left[str_name],
            fn_contracts(max(float_remaining / float_signed_unit, 0.0)),
        )
        int_signed = int(copysign(int_closed, dict_held[str_name]))
        dict_held[str_name] -= int_signed
        dict_left[str_name] -= int_closed
        float_left = float_remaining - int_signed * float_unit
        float_remaining = copysign(
            max(float_left * copysign(1.0, float_exposure), 0.0), float_exposure
        )


@type_checker
def _immunise(
    dict_held: dict[str, int],
    *,
    int_day: int,
    str_name: str | None,
    dict_left: dict[str, int],
    instruments: Mapping[str, Instrument],
) -> None:
    """Trade the immunisation instrument against the residual exposure, item (vii).

    Parameters
    ----------
    dict_held : dict[str, int]
        Signed contracts, changed in place.
    int_day : int
        The day, D+t.
    str_name : str | None
        The immunisation instrument of the day.
    dict_left : dict[str, int]
        Limit still unused on the day, changed in place.
    instruments : Mapping[str, Instrument]
        The instruments.
    """
    if str_name is None:
        return
    float_needed = -_exposure(dict_held, instruments=instruments)
    int_needed = _round(float_needed / instruments[str_name].unit_exposure)
    int_traded = max(-dict_left[str_name], min(dict_left[str_name], int_needed))
    _require_live(int_traded, int_day=int_day, str_name=str_name, instruments=instruments)
    dict_held[str_name] += int_traded
    dict_left[str_name] -= abs(int_traded)


@type_checker
def _close_pairs(
    dict_held: dict[str, int],
    *,
    dict_left: dict[str, int],
    instruments: Mapping[str, Instrument],
) -> None:
    """Close together long and short exposures that offset each other, item (viii).

    Parameters
    ----------
    dict_held : dict[str, int]
        Signed contracts, changed in place.
    dict_left : dict[str, int]
        Limit still unused on the day, changed in place.
    instruments : Mapping[str, Instrument]
        The instruments.
    """
    list_closeable = [
        copysign(
            min(abs(int_quantity), dict_left[str_name]),
            int_quantity * instruments[str_name].unit_exposure,
        )
        * abs(instruments[str_name].unit_exposure)
        for str_name, int_quantity in dict_held.items()
    ]
    float_matched = min(
        sum((float_one for float_one in list_closeable if float_one > 0), 0.0),
        -sum((float_one for float_one in list_closeable if float_one < 0), 0.0),
    )
    float_first, _ = sorted(
        (float_matched, -float_matched),
        key=lambda float_side: max(
            (
                abs(instruments[str_name].unit_exposure)
                for str_name, int_quantity in dict_held.items()
                if int_quantity * instruments[str_name].unit_exposure * float_side > 0
                and dict_left[str_name]
            ),
            default=0.0,
        ),
        reverse=True,
    )
    float_before = _exposure(dict_held, instruments=instruments)
    _close(
        dict_held,
        dict_left=dict_left,
        instruments=instruments,
        float_exposure=float_first,
        fn_round=floor,
    )
    _close(
        dict_held,
        dict_left=dict_left,
        instruments=instruments,
        float_exposure=_exposure(dict_held, instruments=instruments) - float_before,
    )


@type_checker
def _trade_structured(
    dict_held: dict[str, int],
    *,
    int_day: int,
    instruments: Mapping[str, Instrument],
    structured: Sequence[Structured],
) -> None:
    """Trade the structured operations, items (ix) and (x).

    The short legs are netted before they are rounded to contracts.

    Parameters
    ----------
    dict_held : dict[str, int]
        Signed contracts, changed in place.
    int_day : int
        The day, D+t.
    instruments : Mapping[str, Instrument]
        The instruments.
    structured : Sequence[Structured]
        The structured operations.
    """
    dict_short_legs: dict[str, float] = {}
    for cls_operation in sorted(
        structured, key=lambda cls_one: instruments[cls_one.long_leg].days_to_maturity
    ):
        str_long = cls_operation.long_leg
        str_short = cls_operation.short_legs[int_day - 1]
        int_quantity = min(abs(dict_held[str_long]), cls_operation.daily_limits[int_day - 1])
        int_signed = _cap_to_mismatch(
            int(copysign(int_quantity, -dict_held[str_long])),
            dict_held=dict_held,
            float_unit=instruments[str_long].unit_exposure,
            int_maturity=instruments[str_short].days_to_maturity,
            dict_short_legs=dict_short_legs,
            instruments=instruments,
        )
        _require_live(int_signed, int_day=int_day, str_name=str_short, instruments=instruments)
        dict_held[str_long] += int_signed
        float_introduced = int_signed * instruments[str_long].unit_exposure
        dict_short_legs[str_short] = dict_short_legs.get(str_short, 0.0) - float_introduced
    _add_exposures(dict_held, dict_exposures=dict_short_legs, instruments=instruments)


@type_checker
def _cap_to_mismatch(
    int_signed: int,
    *,
    dict_held: Mapping[str, int],
    float_unit: float,
    int_maturity: int,
    dict_short_legs: Mapping[str, float],
    instruments: Mapping[str, Instrument],
) -> int:
    """Limit a structured operation while the short leg matures with the first position.

    In that case it only reduces the exposure left after that day. Otherwise as many operations
    as the limits and positions allow are traded.

    Parameters
    ----------
    int_signed : int
        Signed contracts the limit and the position allow.
    dict_held : Mapping[str, int]
        Signed contracts.
    float_unit : float
        Unit exposure of the long leg.
    int_maturity : int
        Days to the maturity of the short leg.
    dict_short_legs : Mapping[str, float]
        Exposure of the short legs already traded on the day and not yet in contracts.
    instruments : Mapping[str, Instrument]
        The instruments.

    Returns
    -------
    int
        Signed contracts to trade.
    """
    list_first = _closing_order(dict_held, instruments=instruments)[:1]
    if [instruments[str_name].days_to_maturity for str_name in list_first] != [int_maturity]:
        return int_signed
    float_held = _exposure(
        {
            str_name: int_held
            for str_name, int_held in dict_held.items()
            if instruments[str_name].days_to_maturity > int_maturity
        },
        instruments=instruments,
    )
    float_mismatch = float_held + sum(
        (
            float_exposure
            for str_name, float_exposure in dict_short_legs.items()
            if instruments[str_name].days_to_maturity > int_maturity
        ),
        0.0,
    )
    float_signed_unit = copysign(float_unit, int_signed * float_unit)
    int_cap = min(abs(int_signed), _round(max(-float_mismatch / float_signed_unit, 0.0)))
    return int(copysign(int_cap, int_signed))


@type_checker
def _add_exposures(
    dict_held: dict[str, int],
    *,
    dict_exposures: Mapping[str, float],
    instruments: Mapping[str, Instrument],
) -> None:
    """Add to each instrument the contracts that carry an exposure.

    Parameters
    ----------
    dict_held : dict[str, int]
        Signed contracts, changed in place.
    dict_exposures : Mapping[str, float]
        Signed exposure to add, by instrument.
    instruments : Mapping[str, Instrument]
        The instruments.
    """
    for str_name, float_exposure in dict_exposures.items():
        dict_held[str_name] += _round(float_exposure / instruments[str_name].unit_exposure)


@type_checker
def _roll(
    dict_held: dict[str, int],
    *,
    int_day: int,
    rolling: Sequence[Rolling],
    instruments: Mapping[str, Instrument],
) -> None:
    """Move the exposure about to mature to the next maturity, items (xi) and (xii).

    Parameters
    ----------
    dict_held : dict[str, int]
        Signed contracts, changed in place.
    int_day : int
        The day, D+t.
    rolling : Sequence[Rolling]
        The rolling operations.
    instruments : Mapping[str, Instrument]
        The instruments.
    """
    for cls_rolling in [cls_one for cls_one in rolling if cls_one.day == int_day]:
        int_maturity = instruments[cls_rolling.short_leg].days_to_maturity
        float_expiring = _exposure(
            {
                str_name: int_quantity
                for str_name, int_quantity in dict_held.items()
                if instruments[str_name].days_to_maturity == int_maturity
            },
            instruments=instruments,
        )
        int_needed = _round(float_expiring / instruments[cls_rolling.short_leg].unit_exposure)
        int_traded = max(-cls_rolling.limit, min(cls_rolling.limit, int_needed))
        _require_live(
            int_traded, int_day=int_day, str_name=cls_rolling.short_leg, instruments=instruments
        )
        _require_live(
            int_traded, int_day=int_day, str_name=cls_rolling.long_leg, instruments=instruments
        )
        dict_held[cls_rolling.short_leg] -= int_traded
        dict_held[cls_rolling.long_leg] += int_traded
