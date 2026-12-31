"""Equation 7.35 on losses written by hand."""

import numpy as np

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
