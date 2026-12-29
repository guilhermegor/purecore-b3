"""The package's own copy of the scenario levels."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.utils.typing import type_checker
from purecore_b3._internal.validation import require


_FLOAT_NOISE = 1e-9


@type_checker
def copy_levels(arr_levels: NDArray[np.float64], *, str_factor: str) -> NDArray[np.float64]:
    """Return a plain copy that a later change to the caller's matrix does not reach.

    Parameters
    ----------
    arr_levels : NDArray[np.float64]
        The caller's matrix. A subclass, such as a memory map, becomes a plain array.
    str_factor : str
        Name of the risk factor, for the message.

    Returns
    -------
    NDArray[np.float64]
        The copy, which refuses a write.
    """
    require(
        not np.ma.is_masked(arr_levels),
        message=f"{str_factor}: every level must be a finite number, and some are masked",
    )
    arr_copy = np.array(arr_levels, dtype=np.float64)
    arr_copy.setflags(write=False)
    return arr_copy


@type_checker
def check_envelopes(
    dict_envelopes: dict[str, tuple[NDArray[np.float64], NDArray[np.float64]]],
    *,
    int_horizon: int,
    dict_levels: dict[str, NDArray[np.float64]],
) -> None:
    """Refuse an envelope that cannot be the one of its factor.

    Parameters
    ----------
    dict_envelopes : dict[str, tuple[NDArray[np.float64], NDArray[np.float64]]]
        The inferior and the superior end of each factor that has them.
    int_horizon : int
        Days after today.
    dict_levels : dict[str, NDArray[np.float64]]
        The scenarios of every factor.

    Raises
    ------
    ValueError
        If some envelope is refused.
    """
    for str_factor, tuple_envelope in dict_envelopes.items():
        _check_envelope(
            tuple_envelope,
            str_factor=str_factor,
            int_horizon=int_horizon,
            dict_levels=dict_levels,
        )


@type_checker
def _check_envelope(
    tuple_envelope: tuple[NDArray[np.float64], NDArray[np.float64]],
    *,
    str_factor: str,
    int_horizon: int,
    dict_levels: dict[str, NDArray[np.float64]],
) -> None:
    """Refuse an envelope that cannot be the one of its factor.

    Parameters
    ----------
    tuple_envelope : tuple[NDArray[np.float64], NDArray[np.float64]]
        The inferior and the superior end.
    str_factor : str
        Name of the risk factor.
    int_horizon : int
        Days after today.
    dict_levels : dict[str, NDArray[np.float64]]
        The scenarios of every factor.

    Raises
    ------
    ValueError
        If an end does not have a finite level per day, the inferior one is above the superior
        one, or some scenario of the factor is outside them.
    """
    arr_inferior, arr_superior = tuple_envelope
    require(
        arr_inferior.shape == arr_superior.shape == (int_horizon,)
        and bool(np.isfinite(tuple_envelope).all())
        and bool((arr_inferior <= arr_superior).all()),
        message=f"{str_factor}: each envelope needs a finite level per day from D+1, inferior "
        "first",
    )
    arr_levels = dict_levels.get(str_factor)
    require(
        arr_levels is None
        or bool(
            (arr_levels[:, 1:] >= arr_inferior - _FLOAT_NOISE * np.abs(arr_inferior)).all()
            and (arr_levels[:, 1:] <= arr_superior + _FLOAT_NOISE * np.abs(arr_superior)).all()
        ),
        message=f"{str_factor}: a scenario is outside the envelope",
    )
