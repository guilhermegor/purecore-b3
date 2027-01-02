"""Risk of a participant's trades not allocated yet, by CORE1.

Covers the listed futures and options CORE0 covers, and was not compared with B3's simulator. Any
other instrument raises
:class:`~purecore_b3.errors.UncoveredPositionError`. A structured operation is not modelled: its
legs passed as futures are accepted, and the risk can then be lower than B3's.

Every position is closed on its own, so a gain never pays for a loss. No collateral enters, and
no liquidity resource: futures and options are never among the positions eligible for it.

The minimum margin of written options is not applied: B3's formulas limit it to CORE0 and CORE M.

The number is an estimate: this package is independent of B3, and B3's own calculation is the
one that counts.

References
----------
.. [1] B3. *Manual de Administração de Risco da Câmara B3*, 06/07/2026, section 7.8,
   p. 352-355.
   https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=352
.. [2] B3. *CORE – Fórmulas e Mapeamentos*, v1.22, December 2026, section 6.1, p. 85 (minimum
   margin).
   https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=85

   ``docs/method.md`` has the literal quote and the link of each rule.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from math import isfinite
from types import MappingProxyType

import numpy as np
from numpy.typing import NDArray

from purecore_b3._internal.closeout.losses import measure_losses
from purecore_b3._internal.closeout.market_risk import check_coverage, check_source_levels
from purecore_b3._internal.closeout.option_flows import (
    check_options,
    option_cash_flows,
    unpaid_flows,
)
from purecore_b3._internal.closeout.unallocated import find_worst_sum, repeat_worst
from purecore_b3._internal.utils.typing import TypeChecker, type_checker
from purecore_b3._internal.validation import require, validate_fields
from purecore_b3.core0.bonds import _AssetOrBond
from purecore_b3.core0.risk import (
    _find_fixed_factors,
    _portfolio_flows,
    _to_decimal,
    _truncate_to_cents,
)
from purecore_b3.errors import UncoveredPositionError
from purecore_b3.portfolio import (
    Future,
    Option,
    OptionPosition,
    OtcPosition,
    Position,
    Scenarios,
)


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
    positions: Sequence[_AssetOrBond | Position | OptionPosition | OtcPosition],
    *,
    scenarios: Scenarios,
    masters: Mapping[
        str, Sequence[_AssetOrBond | Position | OptionPosition | OtcPosition]
    ] = MappingProxyType({}),
    master_count: int,
) -> UnallocatedRisk:
    """Calculate the risk of the trades a participant has not allocated yet.

    Pass each trade, or the sum of the purchases and the sum of the sales of each contract.
    **Never pass a net quantity**: a purchase netted against a sale lowers the risk, and nothing
    here can tell.

    **The risk can be lower than B3's.** The purchases, the sales and each master account take
    the whole daily liquidity limit of a contract, each on its own. The manual does not say
    whether they share it. When their quantities together exceed the limit, a shared one closes
    later: in an example with 2,000 bought, 2,000 sold and a limit of 2,000, the risk is 1.25 to
    1.5 times this one.

    It can also be lower for a structured operation: B3 closes it as a structure, and its legs
    passed as separate futures are closed one by one.

    Parameters
    ----------
    positions : Sequence[_AssetOrBond | Position | OptionPosition | OtcPosition]
        Trades not indicated for an eligible master account: positive bought, negative sold. A
        contract may repeat. A premium still to pay goes in ``unpaid_premium``. Only futures and
        options are covered. A bought option is taken as
        paid.
    scenarios : Scenarios
        The path of every risk factor the contracts use.
    masters : Mapping[str, Sequence[_AssetOrBond | Position | OptionPosition | OtcPosition]]
        Trades indicated for each eligible master account, by any label of it. B3's criteria of
        eligibility are not checked here.
    master_count : int
        B3's ``Ni`` for the participant, 2 or more: how many master accounts are added. It has no
        default, also without ``masters``.

    Returns
    -------
    UnallocatedRisk
        The risk and the scenario that gives it.

    Raises
    ------
    ValueError
        If there is no trade or a master account has none, ``master_count`` is below 2, one symbol
        is described in two ways, or for the reasons of
        :func:`purecore_b3.core0.calculate_risk` about a risk factor or an amount.
    UncoveredPositionError
        If some position needs a rule this version does not have.
    """
    require(master_count >= _INT_MINIMUM_MASTERS, message="master_count must be 2 or more")
    dict_groups = {
        str_name: tuple(map(_require_listed, masters[str_name])) for str_name in sorted(masters)
    }
    tuple_unlinked = tuple(map(_require_listed, positions))
    require(
        bool(tuple_unlinked or dict_groups) and all(dict_groups.values()),
        message="there is no position, or a master account has none",
    )
    _check_contracts(
        [*tuple_unlinked, *(p for tuple_own in dict_groups.values() for p in tuple_own)],
        cls_scenarios=scenarios,
    )
    cls_worst = find_worst_sum(
        _measure_group(tuple_unlinked, cls_scenarios=scenarios),
        list_masters=[
            _measure_group(tuple_own, cls_scenarios=scenarios)
            for tuple_own in dict_groups.values()
        ],
        int_count=master_count,
        int_scenarios=len(next(iter(scenarios.levels.values()))),
    )
    float_total = cls_worst.unlinked + cls_worst.added
    require(isfinite(float_total), message="the amounts are too large to add up")
    list_names = list(dict_groups)
    return UnallocatedRisk(
        risk=_truncate_to_cents(_to_decimal(float_total)),
        unlinked_loss=_truncate_to_cents(_to_decimal(cls_worst.unlinked)),
        master_loss=_truncate_to_cents(_to_decimal(cls_worst.added)),
        worst_scenario=cls_worst.scenario,
        masters=tuple(sorted(list_names[int_row] for int_row in cls_worst.rows)),
    )


@type_checker
def _require_listed(
    cls_position: _AssetOrBond | Position | OptionPosition | OtcPosition,
) -> Position | OptionPosition:
    """Refuse a position that is not a listed future or option.

    Parameters
    ----------
    cls_position : _AssetOrBond | Position | OptionPosition | OtcPosition
        One trade.

    Returns
    -------
    Position | OptionPosition
        The same trade.

    Raises
    ------
    UncoveredPositionError
        If it is in an asset or over the counter.
    """
    if not isinstance(cls_position, Position | OptionPosition):
        raise UncoveredPositionError(
            f"{type(cls_position).__name__}: only listed futures and options are covered in CORE1"
        )
    return cls_position


@type_checker
def _check_symbols(positions: Sequence[Position | OptionPosition]) -> None:
    """Refuse one symbol described in two ways.

    Parameters
    ----------
    positions : Sequence[Position | OptionPosition]
        Every trade of the participant.
    """
    dict_contracts: dict[str, Future | Option] = {}
    for cls_position in positions:
        cls_contract = cls_position.contract
        require(
            dict_contracts.setdefault(cls_contract.symbol, cls_contract) == cls_contract,
            message=f"{cls_contract.symbol}: the same symbol is described differently",
        )


@type_checker
def _check_contracts(
    positions: Sequence[Position | OptionPosition], *, cls_scenarios: Scenarios
) -> None:
    """Refuse an uncovered contract, or one symbol described in two ways.

    Parameters
    ----------
    positions : Sequence[Position | OptionPosition]
        Every trade of the participant.
    cls_scenarios : Scenarios
        The scenarios.
    """
    _check_symbols(positions)
    tuple_futures = tuple(p for p in positions if isinstance(p, Position))
    for cls_position in tuple_futures:
        check_coverage(cls_position.future)
        check_source_levels(cls_position.future, cls_scenarios=cls_scenarios)
    check_options(
        [p for p in positions if isinstance(p, OptionPosition)],
        cls_scenarios=cls_scenarios,
        set_fixed=_find_fixed_factors(tuple_futures, asset_positions=(), deposited=()),
    )


@type_checker
def _measure_group(
    positions: Sequence[Position | OptionPosition], *, cls_scenarios: Scenarios
) -> list[NDArray[np.float64]]:
    """Return the aggregate loss of each position of one group, equations 7.28 and 7.29.

    Parameters
    ----------
    positions : Sequence[Position | OptionPosition]
        The trades of the group.
    cls_scenarios : Scenarios
        The scenarios.

    Returns
    -------
    list[NDArray[np.float64]]
        Reais, zero or negative, a value per scenario for each position.
    """
    list_losses = []
    for cls_position in _sum_sides(positions):
        list_flows = (
            [
                option_cash_flows(cls_position, cls_scenarios=cls_scenarios),
                *unpaid_flows([cls_position], cls_scenarios=cls_scenarios),
            ]
            if isinstance(cls_position, OptionPosition)
            else _portfolio_flows([cls_position], cls_scenarios=cls_scenarios)
        )
        arr_losses = measure_losses(list_flows).worst_positions
        bool_in_set = cls_position.contract.independent_set is not None
        list_losses.append(repeat_worst(arr_losses) if bool_in_set else arr_losses)
    return list_losses


@type_checker
def _sum_sides(
    positions: Sequence[Position | OptionPosition],
) -> list[Position | OptionPosition]:
    """Return one position bought and one sold per contract.

    Parameters
    ----------
    positions : Sequence[Position | OptionPosition]
        The trades.

    Returns
    -------
    list[Position | OptionPosition]
        The sums, with no netting between the two sides.
    """
    dict_trades: dict[tuple[str, bool], list[Position | OptionPosition]] = {}
    for cls_position in positions:
        tuple_key = (cls_position.contract.symbol, cls_position.quantity > 0)
        dict_trades.setdefault(tuple_key, []).append(cls_position)
    return [_merge_trades(list_trades) for list_trades in dict_trades.values()]


@type_checker
def _merge_trades(
    list_trades: list[Position | OptionPosition],
) -> Position | OptionPosition:
    """Return the trades of one side of a contract as one position.

    Parameters
    ----------
    list_trades : list[Position | OptionPosition]
        The trades, all bought or all written.

    Returns
    -------
    Position | OptionPosition
        The sum of the quantities and, in an option, of the premiums still to pay.
    """
    cls_first = list_trades[0]
    int_quantity = sum(cls_trade.quantity for cls_trade in list_trades)
    if isinstance(cls_first, Position):
        return replace(cls_first, quantity=int_quantity)
    decimal_owed = sum(
        (p.unpaid_premium for p in list_trades if isinstance(p, OptionPosition)), Decimal(0)
    )
    return replace(cls_first, quantity=int_quantity, unpaid_premium=decimal_owed)
