"""Behaviour of B3's public margin simulator that the package's rules rest on.

These tests reach B3, so they run only with ``PURECORE_B3_SIMULATOR=1`` and ``integrations-b3``
installed: it is not a dependency of this package. B3 may refuse outside business days, and a
refusal fails the test. The amounts change with each session, so the tests hold relations; the
numbers of one session are in ``docs/validation.md``.
"""

from __future__ import annotations

from decimal import Decimal
import os
import time

import pytest


simulator = pytest.importorskip("integrations_b3.margin_simulator")

pytestmark = [
    pytest.mark.allow_network,
    pytest.mark.skipif(
        os.environ.get("PURECORE_B3_SIMULATOR") != "1",
        reason="set PURECORE_B3_SIMULATOR=1 to call B3's simulator",
    ),
]

_RESOURCE = 1_000_000
_PRICE = Decimal(10_000)


def _calculate(
    symbol: str, *, resource: int = 0, reference_data: object = None, **quantities: object
) -> object:
    """Send one position to the simulator, a few seconds after the last one.

    Parameters
    ----------
    symbol : str
        Trading code.
    resource : int
        Liquidity resource, in reais.
    reference_data : object
        One ``ReferenceData`` for both sides of a comparison; ``None`` fetches one.
    **quantities : object
        Other fields of ``RiskPosition``.

    Returns
    -------
    object
        The ``MarginResult`` of the simulator.
    """
    time.sleep(3)
    return simulator.calculate_risk(
        [simulator.RiskPosition(symbol, **quantities)],
        liquidity_resource=resource,
        reference_data=reference_data,
    )


def _index_symbols() -> tuple[object, str, str]:
    """Return the reference data with an ``IND`` and a ``WIN`` of its nearest common maturity.

    Returns
    -------
    tuple[object, str, str]
        The ``ReferenceData`` and the two trading codes.
    """
    cls_reference = simulator.fetch_reference_data()
    set_symbols = {
        str_symbol for cls_group in cls_reference.groups for str_symbol in cls_group.symbols
    }
    set_maturities = {
        str_symbol[3:]
        for str_symbol in set_symbols
        if str_symbol.startswith("IND") and f"WIN{str_symbol[3:]}" in set_symbols
    }
    str_maturity = min(
        set_maturities,
        key=lambda str_code: (str_code[1:], "FGHJKMNQUVXZ".index(str_code[0])),
        default="",
    ) or pytest.fail("no IND and WIN of the same maturity in the reference data")
    return cls_reference, f"IND{str_maturity}", f"WIN{str_maturity}"


def test_settled_long_stock_requires_nothing() -> None:
    """A stock bought and paid has no margin."""
    assert _calculate("BOVA11", long_quantity=100).risk_without_collateral == 0


def test_unsettled_purchase_without_resource_requires_the_whole_payment() -> None:
    """With no liquidity resource, the margin of a purchase at a price is the payment."""
    cls_result = _calculate("BOVA11", long_quantity=100, long_price=_PRICE)

    assert cls_result.risk_without_collateral == 100 * _PRICE


def test_resource_leaves_only_the_loss_of_an_unsettled_purchase() -> None:
    """With enough resource, less than the payment stays, and it grows one for one."""
    cls_reference = simulator.fetch_reference_data()
    list_deficits = [
        _calculate(
            "BOVA11",
            resource=_RESOURCE,
            reference_data=cls_reference,
            long_quantity=100,
            long_price=decimal_price,
        ).total_deficit_surplus
        for decimal_price in (_PRICE, _PRICE + 10)
    ]

    assert (
        -list_deficits[0] < 100 * _PRICE,
        round(list_deficits[0] - list_deficits[1], 2),
    ) == (True, Decimal(1000))


def test_resource_removes_the_part_of_the_payment_it_covers() -> None:
    """At a price above any sale value, the resource lowers the deposit by what it covers."""
    cls_reference = simulator.fetch_reference_data()
    cls_without, cls_with = (
        _calculate(
            "BOVA11",
            resource=int_resource,
            reference_data=cls_reference,
            long_quantity=100,
            long_price=_PRICE,
        )
        for int_resource in (0, _RESOURCE)
    )
    decimal_covered = cls_with.total_deficit_surplus - cls_without.total_deficit_surplus

    assert 0 < round(decimal_covered, 2) == round(cls_with.liquidity_resource, 2)


def test_long_of_an_index_offsets_five_minis() -> None:
    """One ``IND`` contract bought and five ``WIN`` sold of the same maturity net to nothing."""
    cls_reference, str_index, str_mini = _index_symbols()
    time.sleep(3)
    cls_result = simulator.calculate_risk(
        [
            simulator.RiskPosition(str_index, long_quantity=1),
            simulator.RiskPosition(str_mini, short_quantity=5),
        ],
        reference_data=cls_reference,
    )

    assert cls_result.risk_without_collateral == 0
