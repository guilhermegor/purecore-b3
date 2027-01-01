"""Cash collateral and liquidity resource, against the example of sections 7.6 and 7.7.

The collateral is the 139,896 of figure 7.77, p. 314. The eligible positions are figure 7.82,
p. 339, and all the positions are figure 7.83, p. 346, less the collateral.
"""

from collections.abc import Callable
import tracemalloc

import numpy as np
from numpy.typing import NDArray
import pytest

from purecore_b3._internal.closeout.losses import (
    Losses,
    find_worst_scenario,
    measure_losses,
    settle_next_day,
)


def _flows(*floats_accumulated: float) -> NDArray[np.float64]:
    """Return one scenario of daily flows from its accumulated values.

    Parameters
    ----------
    *floats_accumulated : float
        Accumulated flow on each day.

    Returns
    -------
    NDArray[np.float64]
        A matrix with a single row.
    """
    return np.diff(np.array([floats_accumulated], dtype=np.float64), prepend=0.0)


COLLATERAL = 139896.0
ELIGIBLE = _flows(232960, -48380, -48380, -48380, -13080, -13080, -13080)
POSITIONS = _flows(
    *np.array([372856, -18135, -131144, -95844, -95844, 28766, -63066]) - COLLATERAL
)
OTHERS = POSITIONS - ELIGIBLE


@pytest.fixture
def manual_losses() -> Losses:
    """Return the losses of the manual's portfolio with a resource limit of 30,000.

    Returns
    -------
    Losses
        One scenario.
    """
    return measure_losses(
        [ELIGIBLE, OTHERS], collateral=COLLATERAL, eligible=[ELIGIBLE], limit=30000.0
    )


def test_resource_of_the_manual_is_the_limit(manual_losses: Losses) -> None:
    """Section 7.7.1, p. 346: the smallest of 35,300, the dip of all positions and 30,000.

    Parameters
    ----------
    manual_losses : Losses
        The example.
    """
    assert manual_losses.resource.item() == 30000


def test_transitory_loss_of_the_manual_after_the_resource(manual_losses: Losses) -> None:
    """Section 7.7.1, p. 347: -68,078 + 30,000.

    Parameters
    ----------
    manual_losses : Losses
        The example.
    """
    assert manual_losses.transitory.item() == -38078


def test_balance_of_the_manual_is_its_aggregate_loss(manual_losses: Losses) -> None:
    """-63,066 - 38,078 is -101,144; page 347 prints -101,114, a typo.

    Parameters
    ----------
    manual_losses : Losses
        The example.
    """
    assert manual_losses.balance.item() == -101144


def test_resource_never_exceeds_what_the_eligible_positions_recover() -> None:
    """Section 7.6.5.1 and p. 264-265: what never comes back is not advanced."""
    cls_losses = measure_losses([ELIGIBLE], eligible=[ELIGIBLE], limit=1e9)
    assert cls_losses.resource.item() == 35300


def test_resource_never_exceeds_the_dip_of_all_positions() -> None:
    """Gains of the other positions already pay part of the eligible ones."""
    list_flows = [ELIGIBLE, _flows(*[40000] * 7)]
    cls_losses = measure_losses(list_flows, eligible=[ELIGIBLE], limit=1e9)
    assert cls_losses.resource.item() == 8380


def test_resource_does_not_change_the_permanent_loss() -> None:
    """Section 7.6.5.1, p. 339."""
    cls_losses = measure_losses([ELIGIBLE], eligible=[ELIGIBLE], limit=1e9)
    assert cls_losses.permanent.item() == -13080


def test_among_scenarios_with_no_loss_the_smallest_balance_is_the_worst() -> None:
    """With the collateral covering everything, scenario order must not pick the balance."""
    cls_losses = measure_losses([np.array([[-1.0], [-9.0], [-5.0]])], collateral=10.0)
    assert find_worst_scenario(cls_losses) == 1


def test_resource_never_covers_the_dip_of_positions_that_are_not_eligible() -> None:
    """Equation 7.14: another position's temporary need of cash stays in the margin."""
    list_flows = [ELIGIBLE, _flows(0, -10000, -10000, -10000, -10000, -10000, 0)]
    cls_losses = measure_losses(list_flows, eligible=[ELIGIBLE], limit=1e9)
    assert cls_losses.resource.item() == 35300


def test_rounding_noise_does_not_count_as_a_loss() -> None:
    """A loss of 1e-10 is zero on paper, so the smallest balance still decides."""
    arr_zero = np.zeros(2)
    cls_losses = Losses(
        permanent=arr_zero,
        transitory=np.array([-1e-10, 0.0]),
        worst_positions=arr_zero,
        needed=arr_zero,
        resource=arr_zero,
        balance=np.array([500.0, 100.0]),
    )
    assert find_worst_scenario(cls_losses) == 1


@pytest.mark.parametrize(
    ("float_limit", "float_loss"), [(0.0, -50000.0), (1000.0, -49000.0), (1e9, -21272.0)]
)
def test_resource_on_an_unsettled_purchase_matches_the_simulator(
    *, float_limit: float, float_loss: float
) -> None:
    """B3's simulator on 2026-12-28: 1,000 PETR4 bought at 50, sold at 28.728 in the worst.

    Parameters
    ----------
    float_limit : float
        Liquidity resource.
    float_loss : float
        B3's ``totalDeficitSurplus``.
    """
    arr_flows = _flows(0, -50000, -50000, -21272)
    cls_losses = measure_losses([arr_flows], eligible=[arr_flows], limit=float_limit)
    assert (cls_losses.permanent + cls_losses.transitory).item() == float_loss


def test_flow_settles_one_day_later_and_one_past_the_last_day_stays_on_it() -> None:
    """Section 7.4.1, p. 253: what would settle after D+T is represented on D+T."""
    arr_flows = settle_next_day(np.array([[1.0, 2.0, 4.0]]))
    assert arr_flows.tolist() == [[0.0, 1.0, 6.0]]


def test_scenarios_equal_to_eight_decimals_give_the_first_row() -> None:
    """``0.1 + 0.2`` is not below ``0.3``: noise does not pick the scenario."""
    arr_flows = np.array([[-0.3, 0.0], [-0.1, -0.2]])
    assert find_worst_scenario(measure_losses([arr_flows])) == 0


def test_losses_near_the_largest_float_are_still_ordered() -> None:
    """Rounding 1e301 to 8 decimals overflows, and two infinite losses would tie."""
    arr_flows = np.array([[-1e301], [-2e301]])
    assert find_worst_scenario(measure_losses([arr_flows])) == 1


def test_large_losses_a_float_can_tell_apart_do_not_tie() -> None:
    """Scaling 1e12 by 1e8 loses the last digits, and the smaller loss would win."""
    arr_flows = np.array([[-1000000000000.0299], [-1000000000000.03]])
    assert find_worst_scenario(measure_losses([arr_flows])) == 1


@pytest.mark.parametrize(
    ("fn_call", "list_expected"),
    [
        (lambda: settle_next_day(np.array([[0.0, 1e308, 1e308]])), [[0.0, 0.0, np.inf]]),
        (lambda: measure_losses([np.array([[1e308, 0.0]])], collateral=1e308).permanent, [0.0]),
    ],
    ids=["settlement", "collateral"],
)
def test_strict_numpy_settings_raise_nothing_new(
    *, fn_call: Callable[[], NDArray[np.float64]], list_expected: list[object]
) -> None:
    """The caller's ``np.errstate`` does not turn a defined result into ``FloatingPointError``.

    Parameters
    ----------
    fn_call : Callable[[], NDArray[np.float64]]
        A calculation whose addition leaves the float range.
    list_expected : list[object]
        Its result under default settings.
    """
    with np.errstate(all="raise"):
        assert fn_call().tolist() == list_expected


def test_the_positions_are_not_stacked() -> None:
    """Forty positions do not take forty matrices of memory."""
    list_flows = [np.ones((10_000, 10)) for _ in range(40)]
    tracemalloc.start()
    try:
        measure_losses(list_flows)
        int_peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert int_peak < 8 * list_flows[0].nbytes


@pytest.mark.parametrize("tuple_shape", [(1, 1), (1, 3), (5, 1), (7, 11)], ids=str)
def test_the_sum_of_the_positions_is_the_one_of_numpy(tuple_shape: tuple[int, int]) -> None:
    """Bit for bit, so that no margin moves.

    Parameters
    ----------
    tuple_shape : tuple[int, int]
        Scenarios and days.
    """
    cls_random = np.random.default_rng(0)
    list_flows = [-cls_random.random(tuple_shape) for _ in range(40)]
    arr_expected = np.cumsum(np.sum(list_flows, axis=0), axis=1)[:, -1]
    assert measure_losses(list_flows).permanent.tolist() == arr_expected.tolist()


@pytest.mark.parametrize(
    ("float_loss", "int_worst"),
    [(5e-324, 0), (1.7976931348623157e308, 1)],
    ids=["tiny", "largest"],
)
def test_ranking_raises_nothing_under_strict_numpy_settings(
    *, float_loss: float, int_worst: int
) -> None:
    """The spacing of an amount at an end of the float range is no error of the caller.

    Parameters
    ----------
    float_loss : float
        The larger loss, in the second scenario.
    int_worst : int
        The row picked: a loss that rounds to zero ties, and the first row is taken.
    """
    cls_losses = measure_losses([np.array([[0.0, 0.0], [-float_loss, 0.0]])])
    with np.errstate(all="raise"):
        assert find_worst_scenario(cls_losses) == int_worst
