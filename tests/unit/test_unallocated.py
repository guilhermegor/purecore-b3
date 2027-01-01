"""Equation 7.35 on losses written by hand."""

import numpy as np
import pytest

from purecore_b3._internal.closeout.unallocated import WorstSum, find_worst_sum


def test_the_largest_master_accounts_are_picked_in_each_scenario() -> None:
    """Row 0 adds -5 and -4 of three accounts, row 1 only -6: row 0 wins with the other -1."""
    result = find_worst_sum(
        [np.array([-1.0, -2.0])],
        list_masters=[
            [np.array([-5.0, 0.0])],
            [np.array([-1.0, -6.0])],
            [np.array([-4.0, 0.0])],
        ],
        int_count=2,
        int_scenarios=2,
    )
    assert result == WorstSum(scenario=0, unlinked=-1.0, added=-9.0, rows=(0, 2))


def test_no_master_account_leaves_the_other_trades() -> None:
    """With nothing to add, the worst row of the other trades wins."""
    result = find_worst_sum(
        [np.array([-1.0, -2.0])], list_masters=[], int_count=2, int_scenarios=2
    )
    assert result == WorstSum(scenario=1, unlinked=-2.0, added=0.0, rows=())


@pytest.mark.parametrize("losses", [(-0.019999995, -0.02), (-0.02, -0.019999995)])
def test_rounded_tie_takes_the_larger_loss_in_any_order(losses: tuple[float, float]) -> None:
    """Both round to -0.02, and only one is a full two cents."""
    result = find_worst_sum([np.array(losses)], list_masters=[], int_count=2, int_scenarios=2)
    assert result.unlinked == -0.02


def test_master_account_with_only_float_noise_is_not_listed() -> None:
    """A loss below 8 decimals is no loss."""
    result = find_worst_sum(
        [np.array([-1.0])], list_masters=[[np.array([-1e-12])]], int_count=2, int_scenarios=1
    )
    assert result.rows == ()
