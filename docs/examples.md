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

## Do vértice à margem

Os cenários da B3 vêm por vértice. Aqui são dois cenários, quatro dias (hoje a D+3) e três vértices. O dólar futuro vence em
26 dias úteis, e cada dia do encerramento encurta o prazo em um.

```python
from decimal import Decimal

import numpy as np

from purecore_b3 import Future, Position, Scenarios
from purecore_b3.core0 import calculate_risk
from purecore_b3.curves import convert_rates, interpolate_curve

business_days = [6, 26, 44]
calendar_days = [12, 40, 68]
today = [0.1365, 0.1366, 0.1366]
up = [0.1423, 0.1427, 0.1441]
coupon_today = [0.0655, 0.0562, 0.0560]
coupon_up = [0.1655, 0.1480, 0.1249]

rate = convert_rates(
    np.array([[today] * 4, [today, up, up, up]]),
    days=business_days,
    year_base=252,
    compounding="compound",
)
coupon = convert_rates(
    np.array([[coupon_today] * 4, [coupon_today, coupon_up, coupon_up, coupon_up]]),
    days=calendar_days,
    year_base=360,
    compounding="simple",
)
remaining = [26, 25, 24, 23]
scenarios = Scenarios(
    {
        "dólar": np.array([[5.6478] * 4, [5.6478, 4.97, 4.97, 4.97]]),
        "juro": interpolate_curve(rate, vertex_days=business_days, target_days=remaining),
        "cupom": interpolate_curve(coupon, vertex_days=business_days, target_days=remaining),
    }
)
dollar = Future(
    symbol="DOLG27",
    formula_id=1,
    risk_factors={0: "dólar", 1: "juro", 2: "cupom"},
    multiplier=Decimal(50),
    trading_unit=Decimal(1000),
    daily_liquidity_limit=Decimal(10000),
    minimum_closeout_day=2,
    days_to_maturity=26,
    near_maturity_days=1,
    optimized_closeout=False,
)

result = calculate_risk([Position(dollar, 1)], scenarios=scenarios)
print(result.risk)  # 36499.24
```
