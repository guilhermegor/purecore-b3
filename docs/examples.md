# **Exemplos**

Receitas por tarefa. A segunda continua a primeira, e a terceira continua a segunda: rode na ordem.

> **Veja também:** [Uso](usage.md) · [Referência da API](api/index.md)

---

## Margem de um futuro

```python
from decimal import Decimal

import numpy as np

from purecore_b3 import Future, Position, Scenarios
from purecore_b3.core0 import calculate_risk

corn = Future(
    symbol="CCMH27",
    formula_id=10,  # futuro baseado em curva forward
    risk_factors={7: "milho"},  # 7 é o qualificador da B3 para a curva forward
    multiplier=Decimal(450),
    trading_unit=Decimal(1),
    daily_liquidity_limit=Decimal(2000),
    minimum_closeout_day=2,
    days_to_maturity=54,
    near_maturity_days=3,
    optimized_closeout=False,
    liquidity_transition_day=None,
    independent_factors=frozenset(),
    independent_set=None,
)
scenarios = Scenarios(
    {
        "milho": np.array(
            [
                [72.83, 70.10, 67.35, 66.00],  # um cenário por linha: hoje, D+1, D+2, D+3
                [72.83, 75.20, 77.49, 78.00],
            ]
        )
    }
)

result = calculate_risk([Position(corn, 10)], scenarios=scenarios)
print(result.risk)  # 24660.00
print(result.worst_scenario)  # 0
```

## Posições que se compensam

Ganhos e perdas do mesmo cenário se somam. A quantidade negativa é de quem ganha quando o preço de
ajuste cai. Continuando o exemplo anterior:

```python
from dataclasses import replace

may = replace(corn, symbol="CCMK27", risk_factors={7: "milho de maio"})
scenarios = Scenarios(
    {
        "milho": np.array([[72.83, 70.10, 67.35, 66.00]]),
        "milho de maio": np.array([[71.30, 69.00, 66.80, 65.50]]),
    }
)

result = calculate_risk([Position(corn, 10), Position(may, -10)], scenarios=scenarios)
print(result.risk)  # 4410.00
```

## Saber o que ficou de fora

Uma posição que esta versão não cobre levanta erro com o código do contrato:

```python
from purecore_b3 import UncoveredPositionError

gold = replace(corn, symbol="OZ1G27", formula_id=4)
try:
    calculate_risk([Position(gold, 1)], scenarios=scenarios)
except UncoveredPositionError as err:
    print(err)  # OZ1G27: risk formula 4 is not covered
```
