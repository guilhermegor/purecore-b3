"""Independent implementation of CORE, the margin method of B3's clearing house.

Not sponsored, endorsed or reviewed by B3. The result is an estimate, and B3's own calculation is
the one that counts. The calculation is in :mod:`purecore_b3.core0`.
"""

from importlib.metadata import PackageNotFoundError, version

from purecore_b3.curves import convert_rates, interpolate_curve
from purecore_b3.errors import PurecoreB3Error, UncoveredPositionError
from purecore_b3.operations import Rolling, Structured
from purecore_b3.portfolio import (
    AccrualPending,
    AccrualStarted,
    CollateralBalance,
    Future,
    LiquidityResource,
    Position,
    RiskResult,
    Scenarios,
)
from purecore_b3.unit_margin import (
    Holding,
    InstrumentClass,
    Market,
    MaximumMargin,
    Measure,
    UnitMargin,
    calculate_haircut,
    calculate_required_margin,
    calculate_worst_scenario_loss,
)


try:
    __version__ = version("purecore-b3")
except PackageNotFoundError:  # pragma: no cover - source tree without an installed dist
    __version__ = "0.0.0"


__all__ = [
    "__version__",
    "AccrualPending",
    "AccrualStarted",
    "calculate_haircut",
    "calculate_required_margin",
    "calculate_worst_scenario_loss",
    "CollateralBalance",
    "convert_rates",
    "Future",
    "Holding",
    "InstrumentClass",
    "interpolate_curve",
    "LiquidityResource",
    "Market",
    "MaximumMargin",
    "Measure",
    "Position",
    "PurecoreB3Error",
    "RiskResult",
    "Rolling",
    "Scenarios",
    "Structured",
    "UncoveredPositionError",
    "UnitMargin",
]
