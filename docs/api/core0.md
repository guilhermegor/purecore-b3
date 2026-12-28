# **`core0`**

Módulo `purecore_b3.core0`: margem de posições alocadas, com garantia depositada pelo comitente.

> **Veja também:** [Tipos](portfolio.md) · [Método](../method.md) · [Erros](errors.md)

---

## `calculate_risk(positions, *, scenarios, liquidity=None)`

Calcula a margem de uma carteira de futuros antes de qualquer garantia e devolve um `RiskResult`.

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `positions` | sequência de `Position` | a carteira, com cada contrato no máximo uma vez |
| `scenarios` | `Scenarios` | o caminho de cada fator de risco que os contratos usam |
| `liquidity` | `LiquidityResource` ou `None` | o recurso de liquidez, se alguma posição é elegível |

As posições já devem estar marcadas ao preço de ajuste de hoje: o ajuste de hoje não entra no
resultado.

Levanta `ValueError` para carteira vazia, contrato repetido ou fator de risco ausente, e
`UncoveredPositionError` para uma posição que precisa de uma regra que esta versão não tem.

## `calculate_balance(positions, *, scenarios, collateral, liquidity=None)`

Calcula o saldo de garantias e a chamada de margem, com o dinheiro depositado, e devolve um
`CollateralBalance`. `collateral` é um `Decimal` em reais, zero ou mais. Os outros parâmetros são os de
`calculate_risk`.

```python
from decimal import Decimal

import numpy as np

from purecore_b3 import Future, Position, Scenarios
from purecore_b3.core0 import calculate_balance

corn = Future(
    symbol="CCMH27",
    formula_id=10,
    risk_factors={7: "corn"},
    multiplier=Decimal(450),
    trading_unit=Decimal(1),
    daily_liquidity_limit=Decimal(2000),
    minimum_closeout_day=2,
    days_to_maturity=54,
    near_maturity_days=3,
    optimized_closeout=False,
)
result = calculate_balance(
    [Position(corn, 1)],
    scenarios=Scenarios({"corn": np.array([[70.0, 69.0, 68.0, 68.0]])}),
    collateral=Decimal("500"),
)
print(result.balance, result.margin_call)
```

## `LiquidityResource(*, limit, eligible)`

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `limit` | `Decimal` | o `VRL` do comitente no CORE0, em reais |
| `eligible` | `frozenset[str]` | símbolos das posições do grupo elegível |

A B3 define os instrumentos elegíveis. O pacote não confere: veja [Decisões](../decisions.md).

## `CollateralBalance`

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `balance` | `Decimal` | excesso de garantia se positivo, déficit se negativo |
| `margin_call` | `Decimal` | o déficit, zero se não houver |
| `permanent_loss` | `Decimal` | parte da chamada que continua perdida no fim do encerramento |
| `transitory_loss` | `Decimal` | parte da chamada que é falta temporária de caixa |
| `worst_scenario` | `int` | linha dos cenários de onde vem o saldo |
| `left_out` | `tuple[str, ...]` | contratos perto do vencimento fora da pior carteira |
