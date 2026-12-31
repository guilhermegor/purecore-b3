"""Independent implementation of CORE, the margin method of B3's clearing house.

Not sponsored, endorsed or reviewed by B3. The result is an estimate, and B3's own calculation is
the one that counts. The calculation is in :mod:`purecore_b3.core0`.
"""

from importlib.metadata import PackageNotFoundError, version

from purecore_b3.curves import convert_rates, interpolate_curve
from purecore_b3.errors import PurecoreB3Error, UncoveredPositionError
from purecore_b3.portfolio import (
    CollateralBalance,
    Future,
    LiquidityResource,
    MinimumMargin,
    Option,
    OptionPosition,
    Position,
    RiskResult,
    Scenarios,
)


try:
    __version__ = version("purecore-b3")
except PackageNotFoundError:  # pragma: no cover - source tree without an installed dist
    __version__ = "0.0.0"


__all__ = [
    "__version__",
    "CollateralBalance",
    "convert_rates",
    "Future",
    "interpolate_curve",
    "LiquidityResource",
    "MinimumMargin",
    "Option",
    "OptionPosition",
    "Position",
    "PurecoreB3Error",
    "RiskResult",
    "Scenarios",
    "UncoveredPositionError",
]
