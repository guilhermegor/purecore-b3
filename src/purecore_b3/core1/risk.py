"""Risk of a participant's trades not allocated yet, by CORE1.

Covers the listed futures CORE0 covers. Every other position raises
:class:`~purecore_b3.errors.UncoveredPositionError`.

Every position is closed on its own, so a gain never pays for a loss. No collateral enters, and
no liquidity resource: a future is never among the positions eligible for it.

The number is an estimate: this package is independent of B3, and B3's own calculation is the
one that counts.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.8,
   p. 352-355.
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=352

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from math import isfinite
from types import MappingProxyType

from purecore_b3._internal.closeout.losses import measure_losses
from purecore_b3._internal.closeout.market_risk import check_coverage, check_source_levels
from purecore_b3._internal.utils.typing import TypeChecker, type_checker
from purecore_b3._internal.validation import require, validate_fields
from purecore_b3.core0.risk import _portfolio_flows, _to_decimal, _truncate_to_cents
from purecore_b3.portfolio import Future, Position, Scenarios


_INT_MINIMUM_MASTERS = 2


@dataclass(frozen=True)
class UnallocatedRisk(metaclass=TypeChecker):
    """Risk of a participant's unallocated trades, in reais. Every amount is zero or positive.

    Amounts are truncated to cents, so the two losses can add up to one cent less than the risk
    or, at the edge of a cent, one more.

    Attributes
    ----------
    risk : Decimal
        Risk without collateral, equation 7.35.
    unlinked_loss : Decimal
        Part from the trades not indicated for an eligible master account.
    master_loss : Decimal
        Part from the master accounts in :attr:`masters`.
    worst_scenario : int
        Row of the scenario that gives this risk, counted from 0. With independent factors or
        sets it does not rebuild the risk on its own, as in
        :attr:`~purecore_b3.portfolio.RiskResult.worst_scenario`.
    masters : tuple[str, ...]
        Master accounts added in that scenario, sorted by name. One with no loss in it is not
        listed.
    """

    risk: Decimal
    unlinked_loss: Decimal
    master_loss: Decimal
    worst_scenario: int
    masters: tuple[str, ...]

    def __post_init__(self) -> None:
        """Refuse a field of the wrong type."""
        validate_fields(self)


@type_checker
def calculate_risk(
    positions: Sequence[Position],
    *,
    scenarios: Scenarios,
    masters: Mapping[str, Sequence[Position]] = MappingProxyType({}),
    master_count: int | None = None,
) -> UnallocatedRisk:
    """Calculate the risk of the trades a participant has not allocated yet.

    Pass each trade, or the sum of the purchases and the sum of the sales of each contract.
    **Never pass a net quantity**: a purchase netted against a sale lowers the risk, and nothing
    here can tell.

    Parameters
    ----------
    positions : Sequence[Position]
        Trades not indicated for an eligible master account: positive bought, negative sold. A
        contract may repeat.
    scenarios : Scenarios
        The path of every risk factor the contracts use.
    masters : Mapping[str, Sequence[Position]]
        Trades indicated for each eligible master account, by any label of it. B3's criteria of
        eligibility are not checked here.
    master_count : int | None
        B3's ``Ni`` for the participant, 2 or more: how many master accounts are added. Needed
        with ``masters``.

    Returns
    -------
    UnallocatedRisk
        The risk and the scenario that gives it.

    Raises
    ------
    ValueError
        If there is no trade or a master account has none, ``master_count`` is missing or below
        2, one symbol is described in two ways, or for the reasons of
        :func:`purecore_b3.core0.calculate_risk` about a risk factor or an amount.
    UncoveredPositionError
        If some position needs a rule this version does not have.
    """
    _check_master_count(master_count, bool_needed=bool(masters))
    dict_groups = {str_name: tuple(masters[str_name]) for str_name in sorted(masters)}
    tuple_unlinked = tuple(positions)
    require(
        bool(tuple_unlinked or dict_groups) and all(dict_groups.values()),
        message="there is no position, or a master account has none",
    )
    _check_contracts(
        [*tuple_unlinked, *(p for tuple_own in dict_groups.values() for p in tuple_own)],
        cls_scenarios=scenarios,
    )
    list_unlinked = _measure_group(tuple_unlinked, cls_scenarios=scenarios)
    dict_losses = {
        str_name: _measure_group(tuple_own, cls_scenarios=scenarios)
        for str_name, tuple_own in dict_groups.items()
    }
    list_added = [
        sum(sorted(tuple_row)[:master_count])
        for tuple_row in zip(*dict_losses.values(), strict=True)
    ] or [0.0] * len(list_unlinked)
    list_total = [a + b for a, b in zip(list_unlinked, list_added, strict=True)]
    require(all(map(isfinite, list_total)), message="the amounts are too large to add up")
    int_worst = min(range(len(list_total)), key=lambda k: round(list_total[k], 8))
    list_chosen = sorted(dict_losses, key=lambda n: dict_losses[n][int_worst])[:master_count]
    return UnallocatedRisk(
        risk=_truncate_to_cents(_to_decimal(list_total[int_worst])),
        unlinked_loss=_truncate_to_cents(_to_decimal(list_unlinked[int_worst])),
        master_loss=_truncate_to_cents(_to_decimal(list_added[int_worst])),
        worst_scenario=int_worst,
        masters=tuple(sorted(n for n in list_chosen if dict_losses[n][int_worst] < 0)),
    )


@type_checker
def _check_master_count(int_count: int | None, *, bool_needed: bool) -> None:
    """Refuse a missing or too small number of master accounts.

    Parameters
    ----------
    int_count : int | None
        B3's ``Ni``.
    bool_needed : bool
        Whether there are master accounts.
    """
    require(
        not bool_needed if int_count is None else int_count >= _INT_MINIMUM_MASTERS,
        message="master_count must be 2 or more when there are master accounts",
    )


@type_checker
def _check_contracts(positions: Sequence[Position], *, cls_scenarios: Scenarios) -> None:
    """Refuse an uncovered contract, or one symbol described in two ways.

    Parameters
    ----------
    positions : Sequence[Position]
        Every trade of the participant.
    cls_scenarios : Scenarios
        The scenarios.
    """
    dict_futures: dict[str, Future] = {}
    for cls_position in positions:
        cls_future = cls_position.future
        require(
            dict_futures.setdefault(cls_future.symbol, cls_future) == cls_future,
            message=f"{cls_future.symbol}: the same symbol is described differently",
        )
        check_coverage(cls_future)
        check_source_levels(cls_future, cls_scenarios=cls_scenarios)


@type_checker
def _measure_group(positions: Sequence[Position], *, cls_scenarios: Scenarios) -> list[float]:
    """Return the aggregate loss of one group of trades, equations 7.28, 7.29 and 7.34.

    Parameters
    ----------
    positions : Sequence[Position]
        The trades of the group.
    cls_scenarios : Scenarios
        The scenarios.

    Returns
    -------
    list[float]
        Reais, zero or negative, a value per scenario.
    """
    list_losses = [
        measure_losses(
            _portfolio_flows([cls_position], cls_scenarios=cls_scenarios)
        ).worst_positions.tolist()
        for cls_position in _sum_sides(positions)
    ]
    int_scenarios = len(next(iter(cls_scenarios.levels.values())))
    return [sum(tuple_row) for tuple_row in zip(*list_losses, strict=True)] or [
        0.0
    ] * int_scenarios


@type_checker
def _sum_sides(positions: Sequence[Position]) -> list[Position]:
    """Return one position bought and one sold per contract.

    Parameters
    ----------
    positions : Sequence[Position]
        The trades.

    Returns
    -------
    list[Position]
        The sums, with no netting between the two sides.
    """
    dict_futures = {p.future.symbol: p.future for p in positions}
    dict_sums: dict[tuple[str, bool], int] = {}
    for cls_position in positions:
        tuple_key = (cls_position.future.symbol, cls_position.quantity > 0)
        dict_sums[tuple_key] = dict_sums.get(tuple_key, 0) + cls_position.quantity
    return [
        Position(dict_futures[str_symbol], int_quantity)
        for (str_symbol, _), int_quantity in dict_sums.items()
    ]
