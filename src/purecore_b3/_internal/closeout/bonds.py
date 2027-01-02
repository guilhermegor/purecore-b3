"""Cash of closing private fixed income spot trades.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.4.2.3,
   p. 280-281, figure 7.38.
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=280
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.utils.typing import type_checker


@type_checker
def measure_bond_trades(
    trades: Sequence[tuple[int, float]], *, prices: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Return ``Q x (P1 - PN)`` on D+1, the one flow of figure 7.38.

    Parameters
    ----------
    trades : Sequence[tuple[int, float]]
        Units, positive when bought, and the traded price ``PN`` of each trade.
    prices : NDArray[np.float64]
        Price of the bond: a row per scenario, and a column per day from today to ``T``.

    Returns
    -------
    NDArray[np.float64]
        Reais: a row per scenario, and a column per day from D+1.
    """
    arr_flows = np.zeros_like(prices[:, 1:])
    for int_quantity, float_price in trades:
        arr_flows[:, 0] += int_quantity * (prices[:, 1] - float_price)
    return arr_flows
