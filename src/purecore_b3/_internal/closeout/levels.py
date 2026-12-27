"""The package's own copy of the scenario levels."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.utils.typing import type_checker
from purecore_b3._internal.validation import require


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
