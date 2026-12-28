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

!!! warning "O prazo de cada dia é o do calendário"
    A coluna `t` é a `t`-ésima sessão de negociação da B3, e o prazo de uma taxa nessa coluna é contado
    em dias úteis a partir da data dessa sessão, não `prazo de hoje - t`. Depois de 23/12/2026, de D+1
    a D+10, já passaram 2, 3, 4, 6, 7, 8, 9, 10, 11 e 12 dias úteis, porque 24/12 e 31/12 não têm
    sessão. É uma leitura, que nenhum documento da B3 escreve, e o pacote não conhece o
    calendário. Ver [Decisões](decisions.md).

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

swap = replace(corn, symbol="SCCF27", formula_id=13)
try:
    calculate_risk([Position(swap, 1)], scenarios=scenarios)
except UncoveredPositionError as err:
    print(err)  # SCCF27: risk formula 13 is not covered
```

## Do vértice à margem

Os cenários da B3 vêm por vértice, e cada curva tem os seus. Aqui são dois cenários, quatro dias (hoje a D+3).
O índice futuro vence em 36 dias úteis, e o exemplo supõe que não há dia útil sem sessão: só assim
cada dia do encerramento encurta o prazo em um.

```python
from decimal import Decimal

import numpy as np

from purecore_b3 import Future, Position, Scenarios
from purecore_b3.core0 import calculate_risk
from purecore_b3.curves import convert_rates, interpolate_curve

pre_days = [26, 44]
carry_days = [1, 36]
pre_today, pre_up = [0.1366, 0.1366], [0.1427, 0.1441]
carry_today, carry_up = [0.1365, 0.0018], [0.1465, 0.0118]

rate = convert_rates(
    np.array([[pre_today] * 4, [pre_today, pre_up, pre_up, pre_up]]),
    days=pre_days,
    year_base=252,
    compounding="compound",
)
carry = convert_rates(
    np.array([[carry_today] * 4, [carry_today, carry_up, carry_up, carry_up]]),
    days=carry_days,
    year_base=252,
    compounding="compound",
)
remaining = [36, 35, 34, 33]
scenarios = Scenarios(
    {
        "ibovespa": np.array([[166987.0] * 4, [166987.0, 136929.34, 136929.34, 136929.34]]),
        "juro": interpolate_curve(rate, vertex_days=pre_days, target_days=remaining),
        "custo": interpolate_curve(carry, vertex_days=carry_days, target_days=remaining),
    }
)
index = Future(
    symbol="INDG27",
    formula_id=8,
    risk_factors={0: "ibovespa", 1: "juro", 2: "custo"},
    multiplier=Decimal(1),
    trading_unit=Decimal(1),
    daily_liquidity_limit=Decimal(10000),
    minimum_closeout_day=2,
    days_to_maturity=36,
    near_maturity_days=1,
    optimized_closeout=False,
    liquidity_transition_day=None,
    independent_factors=frozenset(),
    independent_set=None,
)

result = calculate_risk([Position(index, 1)], scenarios=scenarios)
print(result.risk)  # 30821.03
```

## Dias do vértice em cada data

Este exemplo só interpola em dias de saque dados. **Não é a entrada de `Scenarios`**: lá a coluna `t` é a
`t`-ésima sessão. Em 23/12/2026 o último vértice abaixo tem prazo 26 e o alvo começa em 25; na entrada de
`Scenarios` o D+1, que é 28/12, teria o alvo 23, e não 24.

`convert_rates` usa uma lista de dias por chamada. Quando os dias corridos de um vértice mudam de um dia para
o outro, chame uma vez por dia e junte as colunas. Aqui os vértices guardam 6 e 26 dias de saque, contados de
hoje (23/12/2026) e dos três dias de saque seguintes. Nos cenários da B3 não é assim:
use os dias do arquivo, os mesmos em todos os dias. Veja
[Decisões](decisions.md#os-dias-de-um-vertice-em-d1-d2-e-seguintes-os-do-arquivo).

```python
import numpy as np

from purecore_b3.curves import convert_rates, interpolate_curve

calendar_days = [[12, 40], [12, 40], [9, 37], [9, 37]]  # hoje, D+1, D+2, D+3
rates = np.array([[[0.0655, 0.0562]] * 4])  # (cenários, dias, vértices)

factors = np.stack(
    [
        convert_rates(rates[:, day], days=days, year_base=360, compounding="simple")
        for day, days in enumerate(calendar_days)
    ],
    axis=1,
)
coupon = interpolate_curve(factors, vertex_days=[6, 26], target_days=[25, 24, 23, 22])
print(coupon.round(6))  # [[1.006041 1.005838 1.005154 1.004947]]
```

Se a base de interpolação da curva também muda de um dia para o outro, como numa curva interpolada em dias
corridos, a interpolação também é uma chamada por dia:

```python
targets = [37, 36, 33, 32]
joined = np.column_stack(
    [
        interpolate_curve(factors[:, [day]], vertex_days=days, target_days=[targets[day]])
        for day, days in enumerate(calendar_days)
    ]
)
print(joined.shape)  # (1, 4)
```
